"""typescript_calls — graphe d'APPELS ordonné TypeScript → `calls.jsonl` (moteur `calls-ts-v1`).

Jumeau TS de `graph/calls.py` : même contrat de sortie FIGÉ (1 ligne/site d'appel, `resolution`+`confidence`,
arête `indirect` signalée, `branch`/`order` pour l'ordre d'exécution) — `flow.py` est agnostique au langage
et consomme py+ts d'un même `calls.jsonl`. Ce qui change, c'est le SUBSTRAT : tree-sitter (best-effort) au
lieu de l'AST Python, et la résolution s'appuie sur les **liaisons d'import nommées** de TS (plus précises
que Python : `import {foo} from './x'` lie exactement `foo`), avec **suivi des barrels** (`export … from`)
pour retrouver la vraie définition derrière un ré-export.

Doctrine d'honnêteté (héritée du canal `signals`, identique au moteur Python) : appel vers un package tiers
(`react`, `@xterm/*`, méthode `.map`/`.push` d'objet natif) → **omis** ; appel intra-projet non résolvable
(instance non typée, dispatch dynamique) → arête **`indirect`** signalée (`via`), jamais inventée. tree-sitter
absent → `build()`/`find_entrypoints()` renvoient `[]` (dégradation gracieuse, comme le graphe d'imports TS).
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from codemap.config import Config
from codemap.engines.typescript_ts import _string_value, _text
from codemap.graph.typescript_imports import (
    _load_aliases,
    _parsers,
    ts_pairs,
)
from codemap.graph.typescript_imports import _resolve as _resolve_spec

ENGINE = "calls-ts-v1"

# Frontières de scope : les appels d'une fonction/arrow imbriquée ne s'exécutent pas inline (comme les
# closures Python). On ne descend PAS dedans quand on collecte les appels d'un corps.
_SCOPE_BOUNDARIES = frozenset({
    "function_declaration", "generator_function_declaration", "arrow_function",
    "function_expression", "method_definition", "class_declaration", "class",
})
# Nœuds de contrôle qui introduisent une garde/branche dans la pile (parité `branch` avec le moteur Python).
_BRANCH_NODES = frozenset({
    "if_statement", "for_statement", "for_in_statement", "while_statement", "do_statement",
    "try_statement", "catch_clause", "switch_statement", "switch_case", "switch_default",
})
# Profondeur max de suivi de barrel (`export … from` en chaîne) — garde anti-boucle.
_FOLLOW_MAX = 4


# ---------- lookups dérivés de symbols.jsonl (résolution des callees) ----------

class _Lut:
    """Tables de résolution depuis `symbols.jsonl`, restreintes aux symboles TS. Les `reexport` (barrels)
    sont EXCLUS : ce ne sont pas des définitions mais des pointeurs — les compter comme « propriétaires »
    d'un nom créerait une fausse ambiguïté. Le suivi de barrel se fait séparément (`_follow`)."""

    def __init__(self, symbols: list[dict]) -> None:
        self.module_syms: dict[str, dict[str, str]] = {}          # file -> {name -> kind} (module-scope)
        self.class_methods: dict[str, dict[str, set[str]]] = {}   # file -> {classe -> {méthodes}}
        self.module_defs_by_name: dict[str, list[str]] = {}       # nom -> [fichiers] (résolution heuristic)
        self.method_names: set[str] = set()                       # tout nom de méthode du projet
        self.method_owners: dict[str, list[str]] = {}             # méthode -> ["file::Classe.méthode"]
        for s in symbols:
            if s.get("lang") != "typescript" or s["kind"] == "reexport":
                continue
            f, name, scope, kind = s["file"], s["name"], s["scope"], s["kind"]
            if scope == "module":
                self.module_syms.setdefault(f, {})[name] = kind
                if kind in ("function", "class", "const", "type"):
                    self.module_defs_by_name.setdefault(name, []).append(f)
            else:  # scope == nom de classe → méthode
                self.class_methods.setdefault(f, {}).setdefault(scope, set()).add(name)
                self.method_names.add(name)
                self.method_owners.setdefault(name, []).append(f"{f}::{scope}.{name}")


# ---------- extraction des ré-exports (suivi de barrel) ----------

def _reexports(root_node: Any, src: bytes) -> tuple[dict[str, tuple[str, str]], list[str]]:
    """Ré-exports d'un fichier : (nommés `{exporté -> (spec, origine)}`, étoilés `[spec, …]`).
    `export {a as b} from './x'` → exporté `b`, origine `a`, spec `./x`. `export * from './y'` → étoilé."""
    named: dict[str, tuple[str, str]] = {}
    star: list[str] = []
    for node in root_node.named_children:
        if node.type != "export_statement":
            continue
        source = node.child_by_field_name("source")
        if source is None:
            continue
        spec = _string_value(src, source)
        clause = next((c for c in node.named_children if c.type == "export_clause"), None)
        if clause is None:  # `export * from`
            star.append(spec)
            continue
        for es in clause.named_children:
            if es.type != "export_specifier":
                continue
            name = es.child_by_field_name("name")
            alias = es.child_by_field_name("alias")
            if name is None:
                continue
            origin = _text(src, name)
            exported = _text(src, alias) if alias is not None else origin
            named[exported] = (spec, origin)
    return named, star


def _follow(
    file: str | None, name: str, rx: dict[str, tuple[dict[str, tuple[str, str]], list[str]]],
    aliases: list, perimeter: set[str], lut: _Lut, depth: int = 0,
) -> tuple[str | None, str]:
    """Suit `name` à travers les barrels depuis `file` → `(fichier de définition, nom d'origine)`.
    S'arrête dès que `name` est défini module-scope dans `file` (le barrel pointait là), ou après avoir
    remonté une chaîne de `export … from`. Renvoie le couple d'origine inchangé si non traçable (ré-export
    d'un tiers)."""
    if file is None or depth > _FOLLOW_MAX:
        return file, name
    if name in lut.module_syms.get(file, {}):     # défini ici → c'est la vraie cible
        return file, name
    named, star = rx.get(file, ({}, []))
    if name in named:                              # ré-export nommé → saute à l'origine
        spec, origin = named[name]
        tgt = _resolve_spec(spec, file, aliases, perimeter)
        if tgt is not None:
            return _follow(tgt, origin, rx, aliases, perimeter, lut, depth + 1)
    for spec in star:                              # `export *` → cherche le nom dans chaque source
        tgt = _resolve_spec(spec, file, aliases, perimeter)
        if tgt is not None and name in lut.module_syms.get(tgt, {}):
            return tgt, name
    return file, name


# ---------- liaisons d'import d'un fichier ----------

def _import_bindings(
    root_node: Any, src: bytes, importer: str, aliases: list, perimeter: set[str],
    rx: dict, lut: _Lut,
) -> tuple[dict[str, tuple[str, str]], dict[str, str]]:
    """(names, modules) du PÉRIMÈTRE pour un fichier :
    - `names[bound] = (file, orig)` : symbole importé nommément (`import {foo} from './x'`, `import Foo`
      default) résolu à sa vraie définition (barrels suivis) — pour résoudre le nom nu `bound()` ;
    - `modules[ns] = file` : `import * as ns from './x'` → pour résoudre `ns.attr()`.
    Un import hors périmètre (bare package `react`) n'entre dans aucune table (l'appel sera omis)."""
    names: dict[str, tuple[str, str]] = {}
    modules: dict[str, str] = {}
    for node in root_node.named_children:
        if node.type != "import_statement":
            continue
        source = node.child_by_field_name("source")
        clause = node.child_by_field_name("clause") or next(
            (c for c in node.named_children if c.type == "import_clause"), None)
        if source is None or clause is None:
            continue
        tgt = _resolve_spec(_string_value(src, source), importer, aliases, perimeter)
        if tgt is None:
            continue  # bare / hors périmètre → omis
        for c in clause.named_children:
            if c.type == "identifier":                       # `import Foo from` (default)
                f, orig = _follow(tgt, "default", rx, aliases, perimeter, lut)
                names[_text(src, c)] = (f or tgt, orig)
            elif c.type == "namespace_import":               # `import * as ns from`
                nm = c.named_children[0] if c.named_children else None
                if nm is not None:
                    modules[_text(src, nm)] = tgt
            elif c.type == "named_imports":                  # `import {a, b as c} from`
                for spec in c.named_children:
                    if spec.type != "import_specifier":
                        continue
                    name = spec.child_by_field_name("name")
                    alias = spec.child_by_field_name("alias")
                    if name is None:
                        continue
                    orig = _text(src, name)
                    bound = _text(src, alias) if alias is not None else orig
                    f, real = _follow(tgt, orig, rx, aliases, perimeter, lut)
                    names[bound] = (f or tgt, real)
    return names, modules


# ---------- collecte ordonnée des appels d'un corps (avec pile de branches) ----------

def _collect_calls(body: Any) -> list[tuple[int, int, Any, tuple[str, ...]]]:
    """Tous les `call_expression` sous `body`, dans l'ordre source, chacun avec sa pile de branches. Ne
    descend PAS dans les fonctions/arrow imbriquées (frontières de scope)."""
    out: list[tuple[int, int, Any, tuple[str, ...]]] = []

    def walk(node: Any, branch: tuple[str, ...]) -> None:
        for child in node.named_children:
            if child.type in _SCOPE_BOUNDARIES:
                continue
            child_branch = (*branch, child.type) if child.type in _BRANCH_NODES else branch
            if child.type == "call_expression":
                out.append((child.start_point[0] + 1, child.start_point[1], child, child_branch))
            walk(child, child_branch)

    walk(body, ())
    return out


# ---------- résolution d'un site d'appel → arête ----------

def _edge(callee: str | None, name: str, resolution: str, confidence: str,
          kind: str = "call", via: str | None = None, candidates: list[str] | None = None) -> dict:
    return {"callee": callee, "callee_name": name, "resolution": resolution,
            "confidence": confidence, "kind": kind, "via": via, "candidates": candidates or []}


def _kind_of(module_kind: str) -> str:
    return "ctor" if module_kind == "class" else "call"


def _resolve(
    func: Any, src: bytes, file: str, cls: str | None,
    names: dict[str, tuple[str, str]], modules: dict[str, str], lut: _Lut, local_funcs: set[str],
    caller_qual: str,
) -> dict | None:
    """Résout l'expression appelée `func` → dict d'arête, ou `None` si l'appel est OMIS (tiers/natif/global).
    Une arête `indirect` (callee null + `via`) est un trou SIGNALÉ, pas une omission."""
    t = func.type

    if t == "identifier":
        name = _text(src, func)
        if name in local_funcs:                              # fonction/arrow locale (closure) → résolue
            return _edge(f"{file}::{caller_qual}.{name}", name, "local", "high")
        if name in names:                                    # importé nommément (barrels suivis)
            tfile, orig = names[name]
            k = lut.module_syms.get(tfile, {}).get(orig)
            if k is not None:
                return _edge(f"{tfile}::{orig}", name, "import", "high", _kind_of(k))
            return None  # importé mais pas un symbole indexé (const/type ré-exporté d'un tiers) → omis
        if name in lut.module_syms.get(file, {}):            # défini module-scope dans CE fichier
            return _edge(f"{file}::{name}", name, "direct", "high", _kind_of(lut.module_syms[file][name]))
        if name in lut.module_defs_by_name:                  # nom résolu ailleurs (ré-export/global projet)
            files = lut.module_defs_by_name[name]
            if len(files) == 1:
                return _edge(f"{files[0]}::{name}", name, "heuristic", "low",
                             _kind_of(lut.module_syms[files[0]][name]))
            return _edge(None, name, "indirect", "low", "indirect",
                         f"ambiguous:{name}", [f"{f}::{name}" for f in files])
        return None  # global (`fetch`, `setTimeout`), variable locale, tiers non nommé → omis

    if t == "member_expression":
        obj = func.child_by_field_name("object")
        prop = func.child_by_field_name("property")
        attr = _text(src, prop) if prop is not None else ""
        if obj is None or not attr:
            return None
        if obj.type == "this":                               # this.method()
            if attr in lut.class_methods.get(file, {}).get(cls or "", set()):
                return _edge(f"{file}::{cls}.{attr}", attr, "self", "high")
            return _edge(None, attr, "indirect", "low", "indirect", f"this-method-unresolved:{attr}")
        if obj.type == "identifier":
            b = _text(src, obj)
            if b in modules:                                 # ns.attr() (import * as ns)
                tfile = modules[b]
                k = lut.module_syms.get(tfile, {}).get(attr)
                if k is not None:
                    return _edge(f"{tfile}::{attr}", attr, "import", "high", _kind_of(k))
                return None  # namespace du périmètre mais attr non indexé → omis
            # instance de type inconnu (AST-only) : nom de méthode à propriétaire UNIQUE → arête basse ;
            # sinon trou signalé avec candidats ; nom absent des méthodes projet → objet natif → omis.
            if attr in lut.method_names:
                owners = lut.method_owners[attr]
                if len(owners) == 1:
                    return _edge(owners[0], attr, "heuristic", "low")
                return _edge(None, attr, "indirect", "low", "indirect", f"instance-method:{attr}", owners)
            return None
        # base = résultat d'un appel/subscript : type inconnu. On ne signale QUE si `attr` est une méthode
        # projet (sinon méthode native chaînée `foo().trim()` → bruit, omis).
        if obj.type in ("call_expression", "subscript_expression"):
            if attr in lut.method_names:
                return _edge(None, attr, "indirect", "low", "indirect", f"chained:{attr}")
            return None
        return None  # chaîne d'attributs profonde → omis

    if t == "subscript_expression":                          # handlers[cmd]() → dispatch dynamique
        base = func.child_by_field_name("object")
        nm = _text(src, base) if base is not None and base.type == "identifier" else "<subscript>"
        return _edge(None, nm, "indirect", "low", "indirect", f"dispatch-table:{nm}")
    if t == "call_expression":                               # factory()() → dynamique
        return _edge(None, "<dynamic>", "indirect", "low", "indirect", "dynamic-call")
    return None


# ---------- callers (fonctions/méthodes/arrow-consts du périmètre) ----------

def _arrow_body(val: Any) -> Any:
    """Corps d'une arrow/function-expression : `statement_block` OU expression concise (`() => foo()`)."""
    return val.child_by_field_name("body")


def _local_funcs(body: Any) -> set[str]:
    """Fonctions/arrow-consts définies DIRECTEMENT dans `body` (closures appelables) — sans descendre les
    scopes imbriqués. Un nom lié ici et appelé plus bas résout en arête `local`."""
    out: set[str] = set()

    def walk(node: Any) -> None:
        for child in node.named_children:
            if child.type in ("function_declaration", "generator_function_declaration"):
                nm = child.child_by_field_name("name")
                if nm is not None:
                    out.add(nm.text.decode("utf-8", "replace"))
                continue  # frontière de scope : recensée, pas descendue
            if child.type in ("arrow_function", "function_expression", "method_definition",
                              "class_declaration", "class"):
                continue
            if child.type == "lexical_declaration":
                for d in child.named_children:
                    if d.type == "variable_declarator":
                        nm = d.child_by_field_name("name")
                        val = d.child_by_field_name("value")
                        if nm is not None and val is not None and val.type in (
                                "arrow_function", "function_expression"):
                            out.add(nm.text.decode("utf-8", "replace"))
            walk(child)

    walk(body)
    return out


def _iter_callers(root_node: Any, src: bytes) -> list[tuple[str, str | None, Any]]:
    """(qualname, classe|None, nœud-corps) pour chaque fonction/méthode/arrow-const module-scope. Les
    qualnames s'alignent sur les ids de `symbols.jsonl` (`file::name`, `file::Classe.méthode`)."""
    out: list[tuple[str, str | None, Any]] = []

    def handle(node: Any) -> None:
        if node.type in ("function_declaration", "generator_function_declaration"):
            nm = node.child_by_field_name("name")
            body = node.child_by_field_name("body")
            if nm is not None and body is not None:
                out.append((_text(src, nm), None, body))
        elif node.type in ("class_declaration", "abstract_class_declaration"):
            nm = node.child_by_field_name("name")
            body = node.child_by_field_name("body")
            if nm is None or body is None:
                return
            cls = _text(src, nm)
            for m in body.named_children:
                if m.type == "method_definition":
                    mn = m.child_by_field_name("name")
                    mb = m.child_by_field_name("body")
                    if mn is not None and mb is not None:
                        out.append((f"{cls}.{_text(src, mn)}", cls, mb))
        elif node.type in ("lexical_declaration", "variable_declaration"):
            for d in node.named_children:
                if d.type != "variable_declarator":
                    continue
                nm = d.child_by_field_name("name")
                val = d.child_by_field_name("value")
                if nm is None or val is None or val.type not in ("arrow_function", "function_expression"):
                    continue
                body = _arrow_body(val)
                if body is not None:
                    out.append((_text(src, nm), None, body))

    for node in root_node.named_children:
        target = node
        if node.type == "export_statement":
            decl = node.child_by_field_name("declaration")
            if decl is None:
                continue
            target = decl
        handle(target)
    return out


# ---------- build ----------

def build(root: Path, config: Config, symbols: list[dict]) -> list[dict]:
    """Records `calls.jsonl` (1/site d'appel TS) pour le périmètre. `[]` si tree-sitter absent (dégradation
    gracieuse : sans parser, aucune arête — un faux vide plutôt qu'un faux graphe)."""
    root = Path(root)
    parsers = _parsers()
    pairs = ts_pairs(root, config)
    if not parsers:
        return []
    perimeter = {rel for _, rel in pairs}
    aliases = _load_aliases(root)
    lut = _Lut(symbols)

    trees: dict[str, Any] = {}
    srcs: dict[str, bytes] = {}
    rx: dict[str, tuple[dict, list]] = {}
    from codemap.engines.typescript_ts import _LANG_OF
    for p, rel in pairs:
        data = p.read_text(encoding="utf-8", errors="replace").encode("utf-8", "replace")
        parser = parsers.get(_LANG_OF.get(Path(rel).suffix, "typescript")) or parsers["typescript"]
        try:
            tree = parser.parse(data)
        except Exception:  # noqa: BLE001 — best-effort
            continue
        trees[rel] = tree
        srcs[rel] = data
        rx[rel] = _reexports(tree.root_node, data)

    rows: list[dict] = []
    for _, rel in pairs:
        tree = trees.get(rel)
        if tree is None:
            continue
        data = srcs[rel]
        names, modules = _import_bindings(tree.root_node, data, rel, aliases, perimeter, rx, lut)
        for qual, cls, body in _iter_callers(tree.root_node, data):
            local_funcs = _local_funcs(body)
            sites = _collect_calls(body)
            sites.sort(key=lambda s: (s[0], s[1]))
            for order, (line, _col, call, branch) in enumerate(sites):
                func = call.child_by_field_name("function")
                if func is None:
                    continue
                resolved = _resolve(func, data, rel, cls, names, modules, lut, local_funcs, qual)
                if resolved is None:
                    continue
                rows.append({
                    "caller": f"{rel}::{qual}", **resolved,
                    "line": line, "order": order, "branch": list(branch), "lang": "typescript",
                })
    return rows


# ---------- découverte des points d'entrée TS (racines de flot) ----------

_ROUTE_FACTORIES = frozenset({"createRoute", "createRootRoute", "createFileRoute"})
_JSX = frozenset({"jsx_element", "jsx_self_closing_element"})


def _object_pairs(obj: Any, src: bytes) -> dict[str, Any]:
    """`{clé: valeur}` d'un nœud `object` → {clé: nœud-valeur} (clés `property_identifier`/`string`)."""
    out: dict[str, Any] = {}
    for pair in obj.named_children:
        if pair.type != "pair":
            continue
        key = pair.child_by_field_name("key")
        val = pair.child_by_field_name("value")
        if key is None or val is None:
            continue
        k = _string_value(src, key) if key.type == "string" else _text(src, key)
        out[k] = val
    return out


def _jsx_name(node: Any, src: bytes) -> str | None:
    """Nom du composant d'un élément JSX (`<Foo .../>` → `Foo`) — ouvrant ou auto-fermant."""
    opening = node if node.type == "jsx_self_closing_element" else node.child_by_field_name("open_tag")
    target = opening or node
    nm = target.child_by_field_name("name")
    return _text(src, nm) if nm is not None else None


def _string_lit(node: Any, src: bytes) -> str | None:
    return _string_value(src, node) if node is not None and node.type == "string" else None


def _entry_component(val: Any, src: bytes) -> str | None:
    """Identifiant de composant d'une valeur de route : `component: Foo` (identifier) ou
    `element: <Foo/>` (JSX)."""
    if val.type == "identifier":
        return _text(src, val)
    if val.type in _JSX:
        return _jsx_name(val, src)
    if val.type == "parenthesized_expression" and val.named_children:
        return _entry_component(val.named_children[0], src)
    return None


def _find_route_objects(root_node: Any, src: bytes) -> list[tuple[str, str]]:
    """Tous les objets de config de route du fichier → [(path|"" , composant)]. Couvre tanstack
    (`createRoute({path, component})`) ET react-router (`{path, element: <C/>}`) : tout `object` portant
    une clé `path` (string) ET une clé `component`/`element` résoluble en composant."""
    out: list[tuple[str, str]] = []
    stack = [root_node]
    while stack:
        node = stack.pop()
        if node.type == "object":
            pairs = _object_pairs(node, src)
            path = _string_lit(pairs.get("path"), src)
            comp_val = pairs.get("component") or pairs.get("element")
            comp = _entry_component(comp_val, src) if comp_val is not None else None
            if comp is not None and ("path" in pairs or "component" in pairs):
                out.append((path or "", comp))
        stack.extend(node.named_children)
    return out


_ROOT_FACTORIES = frozenset({"createRoot", "hydrateRoot"})


def _is_bootstrap_render(fn: Any, src: bytes) -> bool:
    """True si `fn` est le `.render` d'un montage d'app RÉEL : `createRoot(el).render` / `hydrateRoot(...)`
    ou `ReactDOM.render`. On EXCLUT le `render(<X/>)` nu de `@testing-library` (fréquent dans les `.test.tsx`)
    — un rendu de test n'est pas un point d'entrée d'application."""
    if fn is None or fn.type != "member_expression":
        return False
    prop = fn.child_by_field_name("property")
    if prop is None or _text(src, prop) != "render":
        return False
    obj = fn.child_by_field_name("object")
    if obj is None:
        return False
    if obj.type == "call_expression":                 # createRoot(el).render(...)
        inner = obj.child_by_field_name("function")
        return inner is not None and inner.type == "identifier" and _text(src, inner) in _ROOT_FACTORIES
    if obj.type == "identifier":                       # ReactDOM.render(...)
        return _text(src, obj) == "ReactDOM"
    return False


def _find_bootstrap(root_node: Any, src: bytes) -> list[str]:
    """Bootstrap d'app : `createRoot(el).render(<App/>)` / `ReactDOM.render(<App/>, el)` → composant racine.
    Analogue frontend du bloc `__main__` (le point où l'app démarre)."""
    out: list[str] = []
    stack = [root_node]
    while stack:
        node = stack.pop()
        if node.type == "call_expression" and _is_bootstrap_render(
                node.child_by_field_name("function"), src):
            args = node.child_by_field_name("arguments")
            for a in (args.named_children if args is not None else []):
                comp = _jsx_name(a, src) if a.type in _JSX else None
                if comp is not None:
                    out.append(comp)
                    break
        stack.extend(node.named_children)
    return out


def find_entrypoints(root: Path, config: Config, symbols: list[dict]) -> list[dict]:
    """Opérations TS = racines de flot auto-découvertes :
    - **route** : `createRoute({path, component})` (tanstack) / `{path, element:<C/>}` (react-router) —
      le composant est résolu en son id `file::Composant` via les liaisons d'import du fichier de routes ;
    - **cli** (bootstrap) : `createRoot(el).render(<App/>)` → le composant racine de l'app.
    Un composant non résolu (défini hors périmètre) est ignoré (pas d'entrée fantôme). Trié, dédupliqué."""
    root = Path(root)
    parsers = _parsers()
    pairs = ts_pairs(root, config)
    if not parsers:
        return []
    perimeter = {rel for _, rel in pairs}
    aliases = _load_aliases(root)
    lut = _Lut(symbols)
    from codemap.engines.typescript_ts import _LANG_OF

    eps: list[dict] = []
    for p, rel in pairs:
        data = p.read_text(encoding="utf-8", errors="replace").encode("utf-8", "replace")
        parser = parsers.get(_LANG_OF.get(Path(rel).suffix, "typescript")) or parsers["typescript"]
        try:
            tree = parser.parse(data)
        except Exception:  # noqa: BLE001
            continue
        root_node = tree.root_node
        rx = {rel: _reexports(root_node, data)}
        names, _mods = _import_bindings(root_node, data, rel, aliases, perimeter, rx, lut)

        def _entry_id(comp: str, rel: str = rel, names: dict = names) -> str | None:
            if comp in names:                          # composant importé → son fichier de définition
                tfile, orig = names[comp]
                if orig in lut.module_syms.get(tfile, {}):
                    return f"{tfile}::{orig}"
            if comp in lut.module_syms.get(rel, {}):   # composant défini dans CE fichier
                return f"{rel}::{comp}"
            return None

        for path, comp in _find_route_objects(root_node, data):
            entry = _entry_id(comp)
            if entry is not None:
                op = f"route {path}" if path else f"route {comp}"
                eps.append({"operation": op, "entry": entry, "kind": "route"})
        for comp in _find_bootstrap(root_node, data):
            entry = _entry_id(comp)
            if entry is not None:
                eps.append({"operation": f"app:{comp}", "entry": entry, "kind": "cli"})

    seen: set[tuple[str, str, str]] = set()
    uniq: list[dict] = []
    for e in eps:
        key = (e["kind"], e["operation"], e["entry"])
        if key not in seen:
            seen.add(key)
            uniq.append(e)
    uniq.sort(key=lambda e: (e["kind"], e["operation"], e["entry"]))
    return uniq
