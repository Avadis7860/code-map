"""typescript_imports — graphe d'imports TypeScript (résolution specifiers relatifs + alias tsconfig). #9.

Jumeau TS de `graph/build.py` : le vault n'avait AUCUN graphe d'imports TS (`imports`/`callers` ne
marchaient que pour Python). Réutilise le parser tree-sitter de `engines.typescript_ts` (best-effort :
tree-sitter absent → `build()` renvoie `[]`, jamais d'exception). Extrait `import … from`, `export … from`
(re-export), `import()` dynamique, `require()` ; résout les spécifieurs :
  - **alias tsconfig** (`@/*` → `src/*`) lus dans le vrai `tsconfig.json` du repo cible (la SoT que Vite
    lit déjà — zéro config dupliquée, auto-adaptation par projet) ;
  - **relatif** (`./`, `../`) contre le dossier de l'importeur ;
  - **extensions** `.ts/.tsx/.mts/.cts` puis **barrels** `index.*` ;
  - **bare packages** (`react`, `@xterm/...`, CSS d'un package) → ignorés (hors périmètre, comme stdlib).
`import type` **compte comme une arête** (un consommateur de types casse aussi quand la cible change).
Émet le MÊME schéma que le graphe Python (assemblage commun dans `graph/assemble.py`).
"""
from __future__ import annotations

import json
import posixpath
import re
import sys
from pathlib import Path
from typing import Any

from codemap.config import Config
from codemap.core.walk import iter_files
from codemap.engines.typescript_ts import _LANG_OF, _parsers, _text
from codemap.graph.assemble import Wiring, assemble_rows
from codemap.layout import subsystem_of

# Suffixes du périmètre TS (D4) ; `.d.ts` (déclarations pures) exclu comme dans l'extracteur de symboles.
TS_SUFFIXES = (".ts", ".tsx", ".mts", ".cts")
TS_SKIP_SUFFIX = ".d.ts"
# Extensions tentées à la résolution (le périmètre ne contient que TS_SUFFIXES → seules celles-ci matchent).
_RESOLVE_EXTS = (".ts", ".tsx", ".mts", ".cts")
_QUOTES = ("'", '"', "`")
_TEST_RE = re.compile(r"\.(test|spec)\.[mc]?tsx?$")


def available() -> bool:
    """True si tree-sitter est installé (le graphe TS produira des arêtes)."""
    return _parsers() is not None


def ts_pairs(root: Path, config: Config) -> list[tuple[Path, str]]:
    """Fichiers TS du périmètre (skip `.d.ts`) — énumération unique, réutilisée par build() et le manifest."""
    return [(p, rel) for p, rel in iter_files(root, suffixes=TS_SUFFIXES, include=config.include,
                                              extra_exclude=set(config.exclude))
            if not rel.endswith(TS_SKIP_SUFFIX)]


# ---------- extraction des spécifieurs (tree-sitter) ----------

def _string_value(src: bytes, node: Any) -> str:
    """Contenu d'un nœud `string` tree-sitter, quotes retirées."""
    raw = _text(src, node)
    return raw[1:-1] if len(raw) >= 2 and raw[0] in _QUOTES else raw


def _specifiers(root_node: Any, src: bytes) -> list[str]:
    """Spécifieurs d'import d'un arbre : `import … from`, `export … from`, `import()`/`require()` (récursif —
    un `import()` dynamique vit dans un corps de fonction, ex. `React.lazy(() => import('…'))`)."""
    specs: list[str] = []
    stack = [root_node]
    while stack:
        node = stack.pop()
        t = node.type
        if t in ("import_statement", "export_statement"):
            s = node.child_by_field_name("source")
            if s is not None:
                specs.append(_string_value(src, s))
        elif t == "call_expression":
            fn = node.child_by_field_name("function")
            if fn is not None and (fn.type == "import"
                                   or (fn.type == "identifier" and _text(src, fn) == "require")):
                args = node.child_by_field_name("arguments")
                if args is not None:
                    for a in args.named_children:
                        if a.type == "string":
                            specs.append(_string_value(src, a))
                            break
        stack.extend(node.named_children)
    return specs


def _file_specifiers(src: str, rel: str, parsers: dict[str, Any]) -> list[str]:
    lang = _LANG_OF.get(Path(rel).suffix, "typescript")
    parser = parsers.get(lang) or parsers["typescript"]
    data = src.encode("utf-8", "replace")
    try:
        tree = parser.parse(data)
    except Exception:  # noqa: BLE001 — parse échoué → aucun spécifieur, jamais d'exception remontée
        return []
    return _specifiers(tree.root_node, data)


# ---------- résolution des spécifieurs ----------

def _strip_jsonc(text: str) -> str:
    """Retire commentaires `//` et `/* */` (hors chaînes) + virgules traînantes → JSON parsable. tsconfig
    est du JSONC ; `tomllib`/`json` stdlib ne le tolèrent pas."""
    out: list[str] = []
    i, n = 0, len(text)
    in_str = False
    quote = ""
    while i < n:
        c = text[i]
        if in_str:
            out.append(c)
            if c == "\\" and i + 1 < n:
                out.append(text[i + 1])
                i += 2
                continue
            if c == quote:
                in_str = False
            i += 1
            continue
        if c in ('"', "'"):
            in_str, quote = True, c
            out.append(c)
            i += 1
            continue
        if c == "/" and i + 1 < n and text[i + 1] == "/":
            while i < n and text[i] != "\n":
                i += 1
            continue
        if c == "/" and i + 1 < n and text[i + 1] == "*":
            i += 2
            while i + 1 < n and not (text[i] == "*" and text[i + 1] == "/"):
                i += 1
            i += 2
            continue
        out.append(c)
        i += 1
    return re.sub(r",(\s*[}\]])", r"\1", "".join(out))


# Profondeur max de suivi de `extends` (chaîne de tsconfig de base) — garde anti-boucle.
_EXTENDS_MAX = 5


def _read_compiler_options(cfg: Path, depth: int = 0) -> dict:
    """`compilerOptions` d'un tsconfig, chaîne `extends` **fusionnée** (enfant gagnant, cas très courant :
    un `tsconfig.json` de repo étend une base partagée qui porte `baseUrl`/`paths`). JSONC-tolérant. Absent/
    illisible/boucle → `{}`. Note : `baseUrl` est résolu relativement au tsconfig **racine** (repo) — le cas
    d'un `baseUrl` défini dans une base d'un AUTRE dossier est rare (aucun corpus) et différé."""
    if depth > _EXTENDS_MAX or not cfg.is_file():
        return {}
    try:
        data = json.loads(_strip_jsonc(cfg.read_text(encoding="utf-8", errors="replace")))
    except Exception as e:  # noqa: BLE001
        print(f"codemap: {cfg.name} illisible ({e}) — résolution d'alias TS partielle", file=sys.stderr)
        return {}
    parent: dict = {}
    ext = data.get("extends")
    if isinstance(ext, str):
        ep = cfg.parent / ext
        if not ep.name.endswith(".json"):  # `extends` peut omettre l'extension `.json`
            ep = ep.with_name(ep.name + ".json")
        parent = _read_compiler_options(ep, depth + 1)
    return {**parent, **(data.get("compilerOptions") or {})}  # enfant gagnant


def _load_aliases(root: Path) -> list[tuple[str, str | None, list[str]]]:
    """Lit `root/tsconfig.json` (JSONC-tolérant, chaîne `extends` fusionnée) → liste `(prefix, suffix|None,
    targets)` résolue contre `baseUrl`. `suffix=None` = mapping exact (sans `*`) ; sinon `*` (prefix/suffix
    autour). Absent/illisible → `[]` (fallback relatif-seul, jamais de crash)."""
    if not (root / "tsconfig.json").is_file():
        return []
    co = _read_compiler_options(root / "tsconfig.json")
    base = posixpath.normpath(co.get("baseUrl") or ".")
    paths = co.get("paths") or {}
    aliases: list[tuple[str, str | None, list[str]]] = []
    for key, targets in paths.items():
        if not isinstance(targets, list):
            continue
        norm = [posixpath.normpath(posixpath.join(base, t)) for t in targets if isinstance(t, str)]
        if "*" in key:
            prefix, _, suffix = key.partition("*")
            aliases.append((prefix, suffix, norm))
        else:
            aliases.append((key, None, norm))
    return aliases


def _resolve_file(base: str, perimeter: set[str]) -> str | None:
    """Un chemin-base rel (sans extension garantie) → fichier du périmètre : exact, +extension, /index.*."""
    if base in perimeter:
        return base
    for ext in _RESOLVE_EXTS:
        if base + ext in perimeter:
            return base + ext
    for ext in _RESOLVE_EXTS:
        cand = posixpath.join(base, "index" + ext)
        if cand in perimeter:
            return cand
    return None


def _first_resolved(bases: list[str], perimeter: set[str]) -> str | None:
    for b in bases:
        hit = _resolve_file(b, perimeter)
        if hit is not None:
            return hit
    return None


def _resolve(spec: str, importer_rel: str, aliases: list[tuple[str, str | None, list[str]]],
             perimeter: set[str]) -> str | None:
    """Spécifieur → chemin rel POSIX du périmètre, ou None (alias non résolu / bare / CSS / hors périmètre).
    Un alias qui matche mais ne résout pas → None (pas de repli relatif : l'intention était l'alias)."""
    for prefix, suffix, targets in aliases:
        if suffix is None:  # mapping exact
            if spec == prefix:
                return _first_resolved(targets, perimeter)
            continue
        if spec.startswith(prefix) and spec.endswith(suffix) and len(spec) >= len(prefix) + len(suffix):
            middle = spec[len(prefix): len(spec) - len(suffix)] if suffix else spec[len(prefix):]
            return _first_resolved([t.replace("*", middle) for t in targets], perimeter)
    if spec.startswith("."):
        base = posixpath.normpath(posixpath.join(posixpath.dirname(importer_rel), spec))
        return _resolve_file(base, perimeter)
    return None  # bare package (hors périmètre)


# ---------- kind / test ----------

def _ts_kind(rel: str) -> str:
    return "test" if _TEST_RE.search(Path(rel).name) else "lib"


def _paired_test(rel: str, stem_to_rels: dict[str, list[str]]) -> str | None:
    """Test apparié `X.test.ts`/`X.spec.ts` d'un `X.ts` (stem `X.test`/`X.spec`, Path.stem = tout sauf la
    dernière extension)."""
    stem = Path(rel).stem
    for pair in (stem_to_rels.get(f"{stem}.test"), stem_to_rels.get(f"{stem}.spec")):
        if pair:
            return pair[0]
    return None


# ---------- build ----------

def build(root: Path, config: Config) -> list[dict]:
    """Records `scripts.jsonl` (1/fichier TS) pour le périmètre. `[]` si tree-sitter absent (dégradation
    gracieuse : sans parser il n'y a aucune arête et tout paraîtrait orphelin — un faux résultat pire que
    l'absence ; le manifest trace `ts_available=False` → rebuild à l'install de `[ts]`)."""
    root = Path(root)
    parsers = _parsers()
    pairs = ts_pairs(root, config)
    rels = [rel for _, rel in pairs]
    if not parsers:
        return []
    perimeter = set(rels)
    aliases = _load_aliases(root)
    srcs = {rel: p.read_text(encoding="utf-8", errors="replace") for p, rel in pairs}

    stem_to_rels: dict[str, list[str]] = {}
    for r in rels:
        stem_to_rels.setdefault(Path(r).stem, []).append(r)

    imports: dict[str, set[str]] = {}
    importers: dict[str, set[str]] = {r: set() for r in rels}
    for r in rels:
        targets: set[str] = set()
        for spec in _file_specifiers(srcs[r], r, parsers):
            hit = _resolve(spec, r, aliases, perimeter)
            if hit is not None and hit != r:
                targets.add(hit)
        imports[r] = targets
        for t in targets:
            importers[t].add(r)

    # Câblage EXTERNE uniquement (ex. `index.html` cite `src/main.tsx` → l'entrée n'est pas orpheline).
    # Pas de câblage intra-fichier par basename : le TS ne cite pas des chemins pour un subprocess (litéraux
    # None → citation par littéral désactivée dans assemble).
    wiring: list[Wiring] = []
    for glob in config.wiring_sources:
        for p in sorted(root.glob(glob)):
            if p.is_file():
                rel = p.relative_to(root).as_posix()
                wiring.append((rel, p.read_text(encoding="utf-8", errors="replace"),
                               subsystem_of(rel, config), None))

    kinds = {r: _ts_kind(r) for r in rels}
    tests = {r: _paired_test(r, stem_to_rels) for r in rels}
    return assemble_rows(rels, imports, importers, wiring, kinds, tests, config=config)
