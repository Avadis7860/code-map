"""engines — registre des moteurs d'extraction + détection par repo.

Port de `repomap.detect_engines` / `_resolve_engines` (vault), généralisé via `core.walk` (correctif #1).
Le registre mappe une clé ("python", "ts") vers son `Extractor`. `detect_engines(root)` inspecte les
extensions présentes pour ne retenir que les moteurs pertinents. Le moteur TS est TOUJOURS dans le
registre même si tree-sitter est absent : la détection se fait par présence de fichiers, et le build
dégrade gracieusement (0 symbole) — la dispo réelle est tracée dans le manifest (cf. symbols.build, R2).
"""
from __future__ import annotations

from pathlib import Path

from codemap.core.walk import iter_files
from codemap.engines.base import Extractor
from codemap.engines.python_ast import PythonAstExtractor
from codemap.engines.typescript_ts import TypeScriptExtractor

ENGINE_KEYS = ("auto", "python", "ts", "both")
_ORDER = ("python", "ts")  # ordre stable de sortie (déterminisme)


def registry() -> dict[str, Extractor]:
    """Map clé→Extractor. Les constructeurs n'importent pas tree-sitter (lazy dans TypeScriptExtractor)."""
    return {"python": PythonAstExtractor(), "ts": TypeScriptExtractor()}


def detect_engines(root: Path) -> list[str]:
    """Clés de moteurs pertinentes pour `root` selon les extensions présentes (ordre python, ts)."""
    reg = registry()
    suffix_to_key = {suf: key for key, ext in reg.items() for suf in ext.suffixes}
    skip_by_key = {key: ext.skip_suffixes for key, ext in reg.items()}
    found: set[str] = set()
    for p, rel in iter_files(Path(root), suffixes=tuple(suffix_to_key)):
        key = suffix_to_key.get(p.suffix)
        if key is None or any(rel.endswith(s) for s in skip_by_key[key]):
            continue
        found.add(key)
        if len(found) == len(reg):
            break
    return [k for k in _ORDER if k in found]


def resolve_engines(root: Path, select: str) -> list[str]:
    """Résout `select` ('auto'|'python'|'ts'|'both') en liste concrète de clés (ordre stable)."""
    if select == "auto":
        return detect_engines(root) or ["python"]
    if select == "both":
        return list(_ORDER)
    return [select]
