"""build — graphe d'imports Python + coordinateur multi-langage → `scripts.jsonl`.

Port de vault `gen_scripts_index.py`, DÉCOUPLÉ du vault (correctifs #3/#4/#5/#6/#7, D6) :
  - périmètre = `config.include`/`config.exclude` via `core.walk` (plus de `PERIMETER` en dur) ;
  - câblage non-import = globs `config.wiring_sources` (externes) + littéraux de chaîne intra-périmètre
    (cas subprocess, toujours actif car générique et sans vault) — remplace settings/skills/git en dur ;
  - plus de `@contract.command` ni `roots.vault_root` ; `subsystem_of` vient de `codemap.layout`.

`build()` produit les lignes Python ; `generate()` **fusionne** Python + TypeScript (#9, via
`typescript_imports.build`) en UN seul `scripts.jsonl` selon `config.engines`. L'assemblage commun
(câblage, orphelinage, sous-systèmes) vit dans `graph/assemble.py`. Manifest de SHA sources
(`core.hashing`) → fraîcheur par hash ; trace `engines`+dispo tree-sitter (R2) pour rebuild à l'install de
`[ts]`. Mécanique pure : détecte l'orphelinage, jamais la suppression.
"""
from __future__ import annotations

import ast
import json
import re
from pathlib import Path

from codemap import SCHEMA_VERSION
from codemap.config import Config
from codemap.core.hashing import sha_text
from codemap.core.jsonl import write_jsonl
from codemap.core.pyast import parse_cached
from codemap.core.walk import iter_files
from codemap.graph import typescript_imports
from codemap.graph.assemble import Wiring, assemble_rows
from codemap.layout import subsystem_of

_MAIN_RE = re.compile(r"""if\s+__name__\s*==\s*["']__main__["']""")
_DATE_PREFIX = re.compile(r"^\d{4}-\d{2}-\d{2}_")


def infer_kind(rel: str, src: str) -> str:
    parts = Path(rel).parts
    name = Path(rel).name
    if "hooks" in parts:
        return "hook"
    if name.startswith("test_") or name.endswith("_test.py"):
        return "test"
    if "migrations" in parts or _DATE_PREFIX.match(name):
        return "migration"
    if any("fixture" in part for part in parts):
        return "fixture"
    if _MAIN_RE.search(src):
        return "cli"
    return "lib"


def local_imports(src: str, stems: set[str]) -> set[str]:
    """Stems de modules importés qui résolvent vers un fichier DU PÉRIMÈTRE."""
    tree = parse_cached(src)   # parse-once (partagé avec symbols/calls/entrypoints)
    if tree is None:
        return set()
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                # DERNIER segment = stem du module (`import pkg.sub.mod` → `mod`). Le legacy prenait le
                # 1er segment, correct seulement pour un layout plat (sys.path) ; un vrai package
                # (`from codemap.symbols import X`) exige le dernier segment. Cf. weak-points #14.
                stem = a.name.split(".")[-1]
                if stem in stems:
                    found.add(stem)
        elif isinstance(node, ast.ImportFrom):
            if node.module:  # `from pkg.sub.mod import X` → module « pkg.sub.mod », stem = `mod`
                stem = node.module.split(".")[-1]
                if stem in stems:
                    found.add(stem)
            for a in node.names:  # `from pkg import mod` / `from . import mod` → nom = module importé
                if a.name in stems:
                    found.add(a.name)
    return found


def _str_literals(src: str) -> set[str]:
    """Littéraux de chaîne d'un .py (un chemin construit par `Path("x.py")` apparaît en littéral nu ;
    la prose de docstring n'égale jamais le basename exact → pas de faux câblage narratif)."""
    tree = parse_cached(src)   # parse-once (même arbre que local_imports sur ce fichier)
    if tree is None:
        return set()
    return {n.value for n in ast.walk(tree)
            if isinstance(n, ast.Constant) and isinstance(n.value, str)}


def _py_pairs(root: Path, config: Config) -> list[tuple[Path, str]]:
    """Fichiers .py du périmètre (énumération unique, réutilisée par build() et le manifest)."""
    return list(iter_files(root, suffixes=(".py",), include=config.include,
                           extra_exclude=set(config.exclude)))


def build(root: Path, config: Config) -> list[dict]:
    """Construit les records `scripts.jsonl` (1/fichier `.py`) pour le périmètre de `config`."""
    root = Path(root)
    pairs = _py_pairs(root, config)
    rels = [rel for _, rel in pairs]
    srcs = {rel: p.read_text(encoding="utf-8", errors="replace") for p, rel in pairs}

    stem_to_rels: dict[str, list[str]] = {}
    for r in rels:
        stem_to_rels.setdefault(Path(r).stem, []).append(r)
    stems = set(stem_to_rels)

    # imports locaux (arêtes directes) + inversion (imported_by)
    imports: dict[str, set[str]] = {}
    importers: dict[str, set[str]] = {r: set() for r in rels}
    for r in rels:
        targets = {t for s in local_imports(srcs[r], stems) for t in stem_to_rels[s] if t != r}
        imports[r] = targets
        for t in targets:
            importers[t].add(r)

    # sources de câblage (non-import) : (id_source, texte, sous-système, littéraux .py | None)
    wiring: list[Wiring] = []
    for glob in config.wiring_sources:  # externes (D6) — remplace settings/skills/git en dur
        for p in sorted(root.glob(glob)):
            if p.is_file():
                rel = p.relative_to(root).as_posix()
                wiring.append((rel, p.read_text(encoding="utf-8", errors="replace"),
                               subsystem_of(rel, config), None))
    for r in rels:  # intra-périmètre : un .py cite le basename d'un autre (subprocess) — toujours actif
        wiring.append((r, srcs[r], subsystem_of(r, config), _str_literals(srcs[r])))

    kinds = {r: infer_kind(r, srcs[r]) for r in rels}
    tests = {r: (pair[0] if (pair := stem_to_rels.get(f"test_{Path(r).stem}")) else None) for r in rels}
    return assemble_rows(rels, imports, importers, wiring, kinds, tests, config=config)


def _summary(rows: list[dict]) -> dict:
    by_status: dict[str, int] = {}
    for r in rows:
        by_status[r["status"]] = by_status.get(r["status"], 0) + 1
    return {"count": len(rows), "by_status": by_status,
            "orphans": [r["path"] for r in rows if r["is_orphan"]]}


def generate(root: Path, out_dir: Path, config: Config) -> dict:
    """Écrit `scripts.jsonl` (Python + TypeScript fusionnés) + `scripts.manifest.json` ; renvoie un résumé.

    Les langages actifs viennent de `config.engines` (`auto|python|ts|both`). Le graphe TS (#9) n'est
    ajouté que si tree-sitter est disponible ; sa dispo est tracée dans le manifest pour qu'un `.ts` graphé
    sans arêtes (faute de `[ts]`) soit re-généré après installation (R2, comme `symbols.build`)."""
    from codemap.engines import resolve_engines  # local : évite de tirer les extracteurs à l'import

    root, out_dir = Path(root), Path(out_dir)
    keys = resolve_engines(root, config.engines)

    rows: list[dict] = []
    sources: dict[str, str] = {}
    ts_available = False

    if "python" in keys:
        rows += build(root, config)
        for p, rel in _py_pairs(root, config):
            sources[rel] = sha_text(p.read_text(encoding="utf-8", errors="replace"))

    if "ts" in keys:
        rows += typescript_imports.build(root, config)
        ts_available = typescript_imports.available()
        for p, rel in typescript_imports.ts_pairs(root, config):
            sources[rel] = sha_text(p.read_text(encoding="utf-8", errors="replace"))

    write_jsonl(out_dir / "scripts.jsonl", rows)
    # Manifest : MÊME énumération que build() → ensemble hashé == ensemble indexé (fraîcheur par hash).
    # `engines`/`ts_available` : la dispo tree-sitter fait partie de la signature (R2).
    (out_dir / "scripts.manifest.json").write_text(
        json.dumps({"schema_version": SCHEMA_VERSION, "engines": keys,
                    "ts_available": ts_available, "sources": sources},
                   indent=2, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    return _summary(rows)
