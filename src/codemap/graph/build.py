"""build — graphe d'imports Python + câblage + cycle de vie → `scripts.jsonl`.

Port de vault `gen_scripts_index.py`, DÉCOUPLÉ du vault (correctifs #3/#4/#5/#6/#7, D6) :
  - périmètre = `config.include`/`config.exclude` via `core.walk` (plus de `PERIMETER` en dur) ;
  - câblage non-import = globs `config.wiring_sources` (externes) + littéraux de chaîne intra-périmètre
    (cas subprocess, toujours actif car générique et sans vault) — remplace settings/skills/git en dur ;
  - plus de `@contract.command` ni `roots.vault_root` ; `subsystem_of` vient de `codemap.layout`.

Produit 1 ligne/fichier `.py` : `imports` (AST local), `imported_by` (inverse), `wired_in` (basename cité
par chaîne de chemin dans une source de câblage), `kind`, `status`, `is_orphan`, `test`. Manifest de SHA
sources (`core.hashing`) → fraîcheur par hash. Mécanique pure : détecte l'orphelinage, jamais la suppression.
"""
from __future__ import annotations

import ast
import json
import re
from pathlib import Path

from codemap.config import Config
from codemap.core.hashing import sha_text
from codemap.core.jsonl import write_jsonl
from codemap.core.walk import iter_files
from codemap.layout import subsystem_of

_MAIN_RE = re.compile(r"""if\s+__name__\s*==\s*["']__main__["']""")
_DATE_PREFIX = re.compile(r"^\d{4}-\d{2}-\d{2}_")
EXEMPT_KINDS = frozenset({"test", "migration", "fixture"})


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
    try:
        tree = ast.parse(src)
    except SyntaxError:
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
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return set()
    return {n.value for n in ast.walk(tree)
            if isinstance(n, ast.Constant) and isinstance(n.value, str)}


def build(root: Path, config: Config) -> list[dict]:
    """Construit les records `scripts.jsonl` (1/fichier `.py`) pour le périmètre de `config`."""
    root = Path(root)
    exclude = set(config.exclude)
    pairs = list(iter_files(root, suffixes=(".py",), include=config.include, extra_exclude=exclude))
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
    wiring: list[tuple[str, str, str, set[str] | None]] = []
    for glob in config.wiring_sources:  # externes (D6) — remplace settings/skills/git en dur
        for p in sorted(root.glob(glob)):
            if p.is_file():
                rel = p.relative_to(root).as_posix()
                wiring.append((rel, p.read_text(encoding="utf-8", errors="replace"),
                               subsystem_of(rel, config), None))
    for r in rels:  # intra-périmètre : un .py cite le basename d'un autre (subprocess) — toujours actif
        wiring.append((r, srcs[r], subsystem_of(r, config), _str_literals(srcs[r])))

    rows: list[dict] = []
    for r in rels:
        name = Path(r).name
        kind = infer_kind(r, srcs[r])
        consumer_src: dict[str, str] = {imp: subsystem_of(imp, config) for imp in importers[r]}
        needle = "/" + name
        generic = name == "__init__.py"  # basename générique : pas de câblage par basename
        for sid, text, sub, literals in wiring:
            if sid == r:
                continue
            if not generic and (needle in text or (literals is not None and name in literals)):
                consumer_src.setdefault(sid, sub)
        subsystems = sorted(set(consumer_src.values()))
        consumers = len(consumer_src)

        if kind in EXEMPT_KINDS:
            is_orphan, status = False, "exempt"
        elif consumers == 0:
            is_orphan, status = True, "orphan"
        elif len(subsystems) >= 2:
            is_orphan, status = False, "multi-tool"
        else:
            is_orphan, status = False, "indispensable"

        test = stem_to_rels.get(f"test_{Path(r).stem}")
        rows.append({
            "path": r,
            "kind": kind,
            "imports": sorted(imports[r]),
            "imported_by": sorted(importers[r]),
            "wired_in": sorted(s for s in consumer_src if s not in importers[r]),
            "consumers": consumers,
            "subsystems": subsystems,
            "status": status,
            "is_orphan": is_orphan,
            "test": test[0] if test else None,
        })
    return rows


def generate(root: Path, out_dir: Path, config: Config) -> dict:
    """Écrit `scripts.jsonl` + `scripts.manifest.json` (SHA sources) ; renvoie un résumé."""
    root, out_dir = Path(root), Path(out_dir)
    rows = build(root, config)
    write_jsonl(out_dir / "scripts.jsonl", rows)
    # Manifest : MÊME énumération que build() → ensemble hashé == ensemble indexé (fraîcheur par hash).
    exclude = set(config.exclude)
    sources = {rel: sha_text(p.read_text(encoding="utf-8", errors="replace"))
               for p, rel in iter_files(root, suffixes=(".py",), include=config.include,
                                        extra_exclude=exclude)}
    (out_dir / "scripts.manifest.json").write_text(
        json.dumps({"sources": sources}, indent=2, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    by_status: dict[str, int] = {}
    for r in rows:
        by_status[r["status"]] = by_status.get(r["status"], 0) + 1
    return {"count": len(rows), "by_status": by_status,
            "orphans": [r["path"] for r in rows if r["is_orphan"]]}
