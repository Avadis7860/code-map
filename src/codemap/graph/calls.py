"""calls — graphe d'APPELS ordonné Python → `calls.jsonl`.

Jumeau de `graph/build.py`, mais là où `build` produit un graphe d'IMPORTS **non ordonné** (1 ligne par
fichier), `calls` produit un graphe d'EXÉCUTION **ordonné** (1 ligne par site d'appel) : pour chaque
fonction/méthode du périmètre, on descend dans son corps, on collecte les `ast.Call` **dans l'ordre
source** avec la **pile de branches** englobantes, et on résout la cible via un résolveur 3-tiers backé par
le graphe d'imports + `symbols.jsonl`.

Doctrine d'honnêteté (héritée du canal `signals` de front-map) : un appel vers stdlib/tiers est **omis** ;
un appel intra-projet **non résolvable** (dispatch dynamique, registre, méthode d'instance non typée) est
émis comme arête **`indirect`** signalée (`via` pointe le suspect), jamais inventé ni tronqué en silence.
Contrat de sortie figé : `docs/schema-contract.md` (§ `calls.jsonl`). Manifest de SHA sources → fraîcheur
par hash (comme `scripts.manifest.json`).
"""
from __future__ import annotations

import ast
import builtins
import json
from pathlib import Path

from codemap import SCHEMA_VERSION
from codemap.config import Config
from codemap.core.hashing import sha_text
from codemap.core.jsonl import write_jsonl
from codemap.core.pyast import parse_cached
from codemap.graph.build import _py_pairs
from codemap.symbols import load_symbols

ENGINE = "calls-py-v1"

# Noms builtin (appels omis : hors périmètre projet).
_BUILTINS = frozenset(dir(builtins))

# Champs de nœuds de contrôle qui introduisent une garde/branche dans la pile.
_BRANCH_FIELDS = frozenset({"body", "orelse", "finalbody", "handlers", "cases"})
_BRANCH_NODES = (
    ast.If, ast.For, ast.AsyncFor, ast.While, ast.Try, ast.With, ast.AsyncWith, ast.Match,
)
# Frontières de scope : on n'y descend PAS (les appels d'une closure ne s'exécutent pas inline ;
# les fonctions imbriquées ne sont pas des symboles → pas de caller connu à qui les attribuer).
_SCOPE_BOUNDARIES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)


# ---------- lookups dérivés de symbols.jsonl (résolution des callees) ----------

class _Lut:
    """Tables de résolution construites une fois depuis `symbols.jsonl`."""

    def __init__(self, symbols: list[dict]) -> None:
        # file -> {name -> kind} pour les symboles module-scope (cibles de `direct`/`import`).
        self.module_syms: dict[str, dict[str, str]] = {}
        # file -> {classe -> {méthodes}} (cibles de `self`).
        self.class_methods: dict[str, dict[str, set[str]]] = {}
        # nom module-scope -> [fichiers] (résolution `heuristic` d'un nom nu cross-fichier).
        self.module_defs_by_name: dict[str, list[str]] = {}
        # tout nom de méthode du projet (discrimine `instance-method` interne vs objet externe).
        self.method_names: set[str] = set()
        # nom de méthode -> ["file::Classe.méthode"] (résolution `heuristic` d'un appel d'instance
        # non typé : si un seul propriétaire → arête proposée en confiance basse ; sinon candidats).
        self.method_owners: dict[str, list[str]] = {}
        for s in symbols:
            f, name, scope, kind = s["file"], s["name"], s["scope"], s["kind"]
            if scope == "module":
                self.module_syms.setdefault(f, {})[name] = kind
                if kind in ("function", "class"):
                    self.module_defs_by_name.setdefault(name, []).append(f)
            else:  # scope == nom de classe → méthode
                self.class_methods.setdefault(f, {}).setdefault(scope, set()).add(name)
                self.method_names.add(name)
                self.method_owners.setdefault(name, []).append(f"{f}::{scope}.{name}")


# ---------- tables d'imports par fichier (résolution `import`) ----------

def _import_tables(tree: ast.AST, stems: set[str]) -> tuple[dict[str, str], dict[str, tuple[str, str]]]:
    """Depuis l'AST d'un fichier : (modules, names) restreints au PÉRIMÈTRE.

    - `modules[bound] = stem` : nom lié à un module du périmètre (`from codemap import symbols`,
      `import x`, `import pkg.mod as m`) → pour résoudre `bound.attr()`.
    - `names[bound] = (stem, orig)` : symbole importé nommément d'un module du périmètre
      (`from codemap.graph.build import build`) → pour résoudre le nom nu `bound()`.
    Un import hors périmètre n'entre dans aucune table (l'appel sera omis, pas faussé)."""
    modules: dict[str, str] = {}
    names: dict[str, tuple[str, str]] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                bound = a.asname or a.name.split(".")[0]
                stem = a.name.split(".")[-1] if a.asname else a.name.split(".")[0]
                if stem in stems:
                    modules[bound] = stem
        elif isinstance(node, ast.ImportFrom):
            mod_stem = node.module.split(".")[-1] if node.module else None
            for a in node.names:
                bound = a.asname or a.name
                if a.name in stems:  # on importe un sous-module DU périmètre (`from pkg import mod`)
                    modules[bound] = a.name
                elif mod_stem in stems:  # on importe un symbole d'un module du périmètre
                    names[bound] = (mod_stem, a.name)
    return modules, names


# ---------- collecte ordonnée des appels d'un corps (avec pile de branches) ----------

def _collect_calls(fn: ast.AST) -> list[tuple[int, int, ast.Call, tuple[str, ...]]]:
    """Tous les `ast.Call` du corps de `fn`, dans l'ordre source, chacun avec sa pile de branches.

    Ne descend PAS dans les fonctions/lambdas imbriquées (frontières de scope). Descend dans les
    compréhensions (leurs appels s'exécutent inline)."""
    out: list[tuple[int, int, ast.Call, tuple[str, ...]]] = []

    def walk(node: ast.AST, branch: tuple[str, ...]) -> None:
        for field, value in ast.iter_fields(node):
            children = value if isinstance(value, list) else [value]
            annotate = isinstance(node, _BRANCH_NODES) and field in _BRANCH_FIELDS
            child_branch = (*branch, f"{type(node).__name__}:{field}") if annotate else branch
            for child in children:
                if not isinstance(child, ast.AST) or isinstance(child, _SCOPE_BOUNDARIES):
                    continue
                if isinstance(child, ast.Call):
                    out.append((child.lineno, child.col_offset, child, child_branch))
                walk(child, child_branch)

    # On part des statements du corps (pas de la signature/décorateurs, qui ne sont pas du flot).
    for stmt in getattr(fn, "body", []):
        walk(stmt, ())
    return out


def _rhs_via(node: ast.AST) -> str | None:
    """`via` d'une affectation dont le RHS est une indirection (subscript / getattr) — sinon None."""
    if isinstance(node, ast.Subscript):
        return _dispatch_via(node)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "getattr":
        return "getattr"
    return None


def _indirect_locals(fn: ast.AST) -> dict[str, str]:
    """Noms locaux affectés depuis une indirection PUIS appelés → signale le dispatch en DEUX temps
    (`h = _HANDLERS[cmd]` ; `h(settings, args)`). Ne descend pas dans les scopes imbriqués."""
    out: dict[str, str] = {}

    def walk(node: ast.AST) -> None:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 \
                and isinstance(node.targets[0], ast.Name):
            via = _rhs_via(node.value)
            if via:
                out[node.targets[0].id] = via
        for child in ast.iter_child_nodes(node):
            if not isinstance(child, _SCOPE_BOUNDARIES):
                walk(child)

    for stmt in getattr(fn, "body", []):
        walk(stmt)
    return out


# ---------- résolution d'un site d'appel → arête ----------

def _resolve(
    call: ast.Call, file: str, cls: str | None,
    modules: dict[str, str], names: dict[str, tuple[str, str]],
    stem_to_rels: dict[str, list[str]], lut: _Lut, indirect_locals: dict[str, str],
) -> dict | None:
    """Résout `call.func` → dict d'arête (sans les champs de position), ou `None` si l'appel est OMIS
    (stdlib/tiers/builtin/objet externe). Une arête `indirect` (callee null + `via`) est un trou SIGNALÉ,
    pas une omission."""
    func = call.func

    def edge(callee: str | None, name: str, resolution: str, confidence: str,
             kind: str = "call", via: str | None = None, candidates: list[str] | None = None) -> dict:
        return {"callee": callee, "callee_name": name, "resolution": resolution,
                "confidence": confidence, "kind": kind, "via": via, "candidates": candidates or []}

    def find_module_sym(stem: str, attr: str) -> tuple[str | None, list[str]]:
        """Cherche `attr` module-scope dans le(s) fichier(s) du `stem` → (fichier unique|None, candidats)."""
        hits = [f for f in stem_to_rels.get(stem, []) if attr in lut.module_syms.get(f, {})]
        if len(hits) == 1:
            return hits[0], []
        return None, hits

    # --- nom nu : foo() ---
    if isinstance(func, ast.Name):
        name = func.id
        if name in indirect_locals:  # liaison locale depuis une indirection (h = _HANDLERS[c]; h()) — shadow
            return edge(None, name, "indirect", "low", "indirect", indirect_locals[name])
        if name in lut.module_syms.get(file, {}):  # défini module-scope dans CE fichier
            kind = "ctor" if lut.module_syms[file][name] == "class" else "call"
            return edge(f"{file}::{name}", name, "direct", "high", kind)
        if name in names:  # importé nommément d'un module du périmètre
            stem, orig = names[name]
            hit, cands = find_module_sym(stem, orig)
            if hit:
                kind = "ctor" if lut.module_syms[hit][orig] == "class" else "call"
                return edge(f"{hit}::{orig}", name, "import", "high", kind)
            if cands:
                return edge(None, name, "indirect", "low", "indirect",
                            f"ambiguous:{orig}", [f"{f}::{orig}" for f in cands])
            return None  # importé mais pas un symbole indexé (const/ré-export) → on n'invente rien
        if name in _BUILTINS:
            return None  # builtin → omis
        if name in lut.module_defs_by_name:  # nom nu résolu ailleurs (ré-export/wildcard) → heuristique
            files = lut.module_defs_by_name[name]
            if len(files) == 1:
                kind = "ctor" if lut.module_syms[files[0]][name] == "class" else "call"
                return edge(f"{files[0]}::{name}", name, "heuristic", "low", kind)
            return edge(None, name, "indirect", "low", "indirect",
                        f"ambiguous:{name}", [f"{f}::{name}" for f in files])
        return None  # inconnu (variable locale, tiers non importé nommément) → omis

    # --- attribut : base.attr() ---
    if isinstance(func, ast.Attribute):
        attr = func.attr
        base = func.value
        if isinstance(base, ast.Name):
            b = base.id
            if b in ("self", "cls"):
                methods = lut.class_methods.get(file, {}).get(cls or "", set())
                if attr in methods:
                    return edge(f"{file}::{cls}.{attr}", attr, "self", "high")
                return edge(None, attr, "indirect", "low", "indirect", f"self-method-unresolved:{attr}")
            if b in modules:  # module du périmètre → import qualifié (tranche les collisions)
                stem = modules[b]
                hit, cands = find_module_sym(stem, attr)
                if hit:
                    kind = "ctor" if lut.module_syms[hit][attr] == "class" else "call"
                    return edge(f"{hit}::{attr}", attr, "import", "high", kind)
                if cands:
                    return edge(None, attr, "indirect", "low", "indirect",
                                "ambiguous-module-attr", [f"{f}::{attr}" for f in cands])
                return None  # module du périmètre mais attr non indexé (variable de module) → omis
            # base = variable locale (instance) : type inconnu (hors périmètre AST-only). Si le nom de
            # méthode a un PROPRIÉTAIRE UNIQUE dans le projet → arête proposée (heuristic/low) ; sinon
            # trou signalé avec les candidats. Nom absent des méthodes projet → objet externe → omis.
            if attr in lut.method_names:
                owners = lut.method_owners[attr]
                if len(owners) == 1:
                    return edge(owners[0], attr, "heuristic", "low")
                return edge(None, attr, "indirect", "low", "indirect",
                            f"instance-method:{attr}", owners)
            return None  # méthode d'objet externe (.read_text, .append…) → omis
        # base = résultat d'un subscript/appel : type inconnu. On ne signale QUE si `attr` matche une
        # méthode projet (sinon c'est une méthode stdlib chaînée — `foo().strip()` — → bruit, omis).
        if isinstance(base, ast.Subscript):  # d[k].attr()
            if attr in lut.method_names:
                return edge(None, attr, "indirect", "low", "indirect", _dispatch_via(base))
            return None
        if isinstance(base, ast.Call):  # factory().attr() / registry().attr()
            if attr in lut.method_names:
                return edge(None, attr, "indirect", "low", "indirect", _call_via(base, attr))
            return None
        return None  # chaîne d'attributs profonde → omis (bruit)

    # --- func est lui-même dynamique ---
    if isinstance(func, ast.Subscript):  # _HANDLERS[cmd]()
        return edge(None, _sub_name(func), "indirect", "low", "indirect", _dispatch_via(func))
    if isinstance(func, ast.Call):  # getattr(x, n)() / factory()()
        return edge(None, "<dynamic>", "indirect", "low", "indirect", _call_via(func, None))
    return None


def _sub_name(sub: ast.Subscript) -> str:
    return sub.value.id if isinstance(sub.value, ast.Name) else "<subscript>"


def _dispatch_via(sub: ast.Subscript) -> str:
    return f"dispatch-table:{_sub_name(sub)}"


def _call_via(call: ast.Call, attr: str | None) -> str:
    """Nomme le mécanisme d'un appel dont la base est elle-même un appel."""
    f = call.func
    if isinstance(f, ast.Name):
        if f.id == "getattr":
            return "getattr"
        if f.id.endswith("_registry") or f.id.endswith("registry"):
            return f"registry:{f.id}"
        return f"dynamic-call:{f.id}"
    if isinstance(f, ast.Attribute):
        # ex. router_registry().get(...) : la base de .get est un Call → on nomme le registre.
        if isinstance(f.value, ast.Call) and isinstance(f.value.func, ast.Name):
            return f"registry:{f.value.func.id}"
        return f"dynamic-call:{f.attr}"
    return "dynamic-call"


# ---------- découverte des points d'entrée (racines de flot) ----------

# Décorateurs de route (FastAPI/Flask/Starlette…) → une fonction décorée = une opération HTTP.
_ROUTE_METHODS = frozenset({"get", "post", "put", "delete", "patch", "head", "options",
                            "websocket", "route"})
# Décorateurs de verbe CLI (click/typer : `@app.command()`, `@cli.command("name")`).
_CMD_METHODS = frozenset({"command"})
# Enregistrement FONCTIONNEL de route (non-décorateur) : `app.add_url_rule/add_api_route/add_route(path, fn)`.
_ROUTE_REGISTER = frozenset({"add_url_rule", "add_api_route", "add_route"})


def _route_of(dec: ast.expr) -> tuple[str, str] | None:
    """(méthode, chemin) si `dec` est `@<x>.get("/path")` — sinon None."""
    if isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute) \
            and dec.func.attr in _ROUTE_METHODS:
        path = ""
        if dec.args and isinstance(dec.args[0], ast.Constant) and isinstance(dec.args[0].value, str):
            path = dec.args[0].value
        return dec.func.attr, path
    return None


def _command_of(dec: ast.expr, default: str) -> str | None:
    """Nom du verbe si `dec` est `@<x>.command` / `@<x>.command("name")` (click/typer) — sinon None."""
    target = dec.func if isinstance(dec, ast.Call) else dec
    if not (isinstance(target, ast.Attribute) and target.attr in _CMD_METHODS):
        return None
    if isinstance(dec, ast.Call):
        if dec.args and isinstance(dec.args[0], ast.Constant) and isinstance(dec.args[0].value, str):
            return dec.args[0].value
        for kw in dec.keywords:
            if kw.arg == "name" and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
                return kw.value.value
    return default


def _argparse_verbs(tree: ast.Module, rel: str) -> list[dict]:
    """argparse : `v = <x>.add_parser("verb", …)` (liaison locale) puis `v.set_defaults(func=NAME)`
    → une opération `cli:verb` de racine `NAME`. Gère aussi la forme chaînée `add_parser(...).set_defaults`.
    C'est le pattern CLI Python le plus courant (code-map lui-même) — invisible aux décorateurs/dispatch."""
    parser_verb: dict[str, str] = {}
    for node in ast.walk(tree):
        if (isinstance(node, ast.Assign) and len(node.targets) == 1
                and isinstance(node.targets[0], ast.Name)
                and isinstance(node.value, ast.Call)
                and isinstance(node.value.func, ast.Attribute)
                and node.value.func.attr == "add_parser"
                and node.value.args and isinstance(node.value.args[0], ast.Constant)
                and isinstance(node.value.args[0].value, str)):
            parser_verb[node.targets[0].id] = node.value.args[0].value

    out: list[dict] = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == "set_defaults"):
            continue
        handler = next((kw.value.id for kw in node.keywords
                        if kw.arg == "func" and isinstance(kw.value, ast.Name)), None)
        if handler is None:
            continue
        recv = node.func.value
        verb: str | None = None
        if isinstance(recv, ast.Name):                          # v.set_defaults(...) (liaison locale)
            verb = parser_verb.get(recv.id)
        elif (isinstance(recv, ast.Call) and isinstance(recv.func, ast.Attribute)  # forme chaînée
              and recv.func.attr == "add_parser" and recv.args
              and isinstance(recv.args[0], ast.Constant) and isinstance(recv.args[0].value, str)):
            verb = recv.args[0].value
        out.append({"operation": f"cli:{verb or handler}",
                    "entry": f"{rel}::{handler}", "kind": "cli"})
    return out


def _functional_routes(tree: ast.Module, rel: str) -> list[dict]:
    """Routes enregistrées par APPEL (non-décorateur) : `app.add_url_rule(path, view_func=fn)` /
    `router.add_api_route(path, fn)` → une opération `ROUTE <path>` de racine `fn`."""
    out: list[dict] = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr in _ROUTE_REGISTER):
            continue
        path = (node.args[0].value if node.args and isinstance(node.args[0], ast.Constant)
                and isinstance(node.args[0].value, str) else "")
        handler = next((a.id for a in node.args[1:] if isinstance(a, ast.Name)), None)
        if handler is None:
            handler = next((kw.value.id for kw in node.keywords
                            if kw.arg in ("view_func", "endpoint", "handler")
                            and isinstance(kw.value, ast.Name)), None)
        if handler is None:
            continue
        out.append({"operation": f"ROUTE {path}" if path else f"ROUTE {handler}",
                    "entry": f"{rel}::{handler}", "kind": "route"})
    return out


def _main_entry(tree: ast.Module, rel: str) -> list[dict]:
    """`if __name__ == "__main__":` appelant une fonction du module → cette fonction est une racine de flot.
    Capture le 1ᵉʳ appel à un `Name` sous le bloc main (ex. `main()`, `sys.exit(main())`)."""
    module_fns = {n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    for node in tree.body:
        if not (isinstance(node, ast.If) and _is_main_guard(node.test)):
            continue
        for call in ast.walk(node):
            if isinstance(call, ast.Call):
                fn = (call.func.id if isinstance(call.func, ast.Name) else None)
                if fn and fn in module_fns:
                    return [{"operation": f"cli:{fn}", "entry": f"{rel}::{fn}", "kind": "cli"}]
    return []


def _is_main_guard(test: ast.expr) -> bool:
    """True si `test` est `__name__ == "__main__"`."""
    return (isinstance(test, ast.Compare) and isinstance(test.left, ast.Name)
            and test.left.id == "__name__" and len(test.comparators) == 1
            and isinstance(test.comparators[0], ast.Constant)
            and test.comparators[0].value == "__main__")


def find_entrypoints(root: Path, config: Config) -> list[dict]:
    """Opérations = racines de flot, auto-découvertes (le lecteur ne devine pas où commence un flot) :
    - **route** : décorateur `@router.get/post/websocket(...)` OU enregistrement fonctionnel
      (`add_api_route`/`add_url_rule`) → une entrée HTTP ;
    - **cli** : table de dispatch module-scope (`{"gate": _h_gate}`), **argparse** (`add_parser`↔
      `set_defaults(func=)`), **click/typer** (`@app.command()`), ou bloc `__main__` → un verbe.
    Déterministe, générique (aucun nom en dur). Dédupliqué + trié (ordre stable)."""
    root = Path(root)
    eps: list[dict] = []
    for p, rel in _py_pairs(root, config):
        tree = parse_cached(p.read_text(encoding="utf-8", errors="replace"))  # parse-once
        if tree is None:
            continue
        for qualname, _cls, fn in _caller_bodies(tree):
            for dec in getattr(fn, "decorator_list", []):
                route = _route_of(dec)
                if route:
                    method, path = route
                    op = f"{method.upper()} {path}" if path else f"{method.upper()} {qualname}"
                    eps.append({"operation": op, "entry": f"{rel}::{qualname}", "kind": "route"})
                    break
                verb = _command_of(dec, qualname.split(".")[-1])
                if verb is not None:
                    eps.append({"operation": f"cli:{verb}",
                                "entry": f"{rel}::{qualname}", "kind": "cli"})
                    break
        for node in tree.body:  # tables de dispatch module-scope : {str: Name}
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Dict):
                for k, v in zip(node.value.keys, node.value.values, strict=False):
                    if isinstance(k, ast.Constant) and isinstance(k.value, str) and isinstance(v, ast.Name):
                        eps.append({"operation": f"cli:{k.value}",
                                    "entry": f"{rel}::{v.id}", "kind": "cli"})
        eps += _argparse_verbs(tree, rel)
        eps += _functional_routes(tree, rel)
        eps += _main_entry(tree, rel)
    # dédup (une même opération peut être vue par 2 patterns) puis tri stable
    seen: set[tuple[str, str, str]] = set()
    uniq: list[dict] = []
    for e in eps:
        key = (e["kind"], e["operation"], e["entry"])
        if key not in seen:
            seen.add(key)
            uniq.append(e)
    uniq.sort(key=lambda e: (e["kind"], e["operation"], e["entry"]))
    return uniq


# ---------- build / generate ----------

def _direct_nested_functions(fn: ast.AST) -> list[ast.AST]:
    """Fonctions imbriquées DIRECTEMENT dans `fn` (à n'importe quelle profondeur de branche, mais pas
    dans une fonction plus profonde) — ex. les handlers `@router.get` d'une factory `make_router()`."""
    res: list[ast.AST] = []

    def w(node: ast.AST) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                res.append(child)  # frontière : sa propre imbrication est traitée quand on l'émet
            elif not isinstance(child, (ast.Lambda, ast.ClassDef)):
                w(child)

    w(fn)
    return res


def _caller_bodies(tree: ast.Module) -> list[tuple[str, str | None, ast.AST]]:
    """(qualname, classe|None, nœud-fonction) pour chaque fonction/méthode, **imbriquées incluses** :
    le corps d'un handler imbriqué EST un flot d'exécution (routes FastAPI en factory). Les top-level et
    méthodes s'alignent sur les ids de `symbols.jsonl` ; les imbriquées portent un qualname pointé
    (`make_router.handler`) et ne sont que des *callers* (jamais des cibles résolues)."""
    out: list[tuple[str, str | None, ast.AST]] = []

    def emit(fn: ast.AST, qual: str, cls: str | None) -> None:
        out.append((qual, cls, fn))
        for nested in _direct_nested_functions(fn):
            emit(nested, f"{qual}.{nested.name}", None)  # type: ignore[attr-defined]

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            emit(node, node.name, None)
        elif isinstance(node, ast.ClassDef):
            for sub in node.body:
                if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    emit(sub, f"{node.name}.{sub.name}", node.name)
    return out


def build(root: Path, config: Config, symbols: list[dict]) -> list[dict]:
    """Construit les records `calls.jsonl` (1/site d'appel Python) pour le périmètre de `config`."""
    root = Path(root)
    pairs = _py_pairs(root, config)
    stem_to_rels: dict[str, list[str]] = {}
    for _, rel in pairs:
        stem_to_rels.setdefault(Path(rel).stem, []).append(rel)
    stems = set(stem_to_rels)
    lut = _Lut(symbols)

    rows: list[dict] = []
    for p, rel in pairs:
        tree = parse_cached(p.read_text(encoding="utf-8", errors="replace"))  # parse-once
        if tree is None:
            continue  # best-effort, comme les autres moteurs
        modules, names = _import_tables(tree, stems)
        for qualname, cls, fn in _caller_bodies(tree):
            indirect_locals = _indirect_locals(fn)
            sites = _collect_calls(fn)
            sites.sort(key=lambda s: (s[0], s[1]))
            for order, (line, _col, call, branch) in enumerate(sites):
                resolved = _resolve(call, rel, cls, modules, names, stem_to_rels, lut, indirect_locals)
                if resolved is None:
                    continue  # appel omis (stdlib/tiers/builtin)
                rows.append({
                    "caller": f"{rel}::{qualname}", **resolved,
                    "line": line, "order": order, "branch": list(branch), "lang": "python",
                })
    return rows


def generate(root: Path, out_dir: Path, config: Config) -> dict:
    """Écrit `calls.jsonl` + `calls.manifest.json` (fraîcheur par hash) ; renvoie un résumé.

    Lit `symbols.jsonl` (déjà bâti par `symbols.build` en amont dans le pipeline) pour la résolution des
    callees. Reconstruction complète (la résolution est cross-fichier → pas de réutilisation par fichier)."""
    root, out_dir = Path(root), Path(out_dir)
    symbols = load_symbols(out_dir)
    rows = build(root, config, symbols)

    sources = {rel: sha_text(p.read_text(encoding="utf-8", errors="replace"))
               for p, rel in _py_pairs(root, config)}
    resolved = sum(1 for r in rows if r["resolution"] != "indirect")
    indirect = len(rows) - resolved
    callers = len({r["caller"] for r in rows})
    entrypoints = find_entrypoints(root, config)

    write_jsonl(out_dir / "calls.jsonl", rows)
    manifest = {
        "schema_version": SCHEMA_VERSION,
        "engine": ENGINE,
        "sources": sources,
        "edges_resolved": resolved,
        "edges_indirect": indirect,
        "indirect_ratio": round(indirect / len(rows), 3) if rows else 0.0,
        "caller_count": callers,
        "entrypoints": entrypoints,
    }
    (out_dir / "calls.manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    return {"edges": len(rows), "edges_resolved": resolved, "edges_indirect": indirect,
            "indirect_ratio": manifest["indirect_ratio"], "caller_count": callers,
            "entrypoint_count": len(entrypoints)}
