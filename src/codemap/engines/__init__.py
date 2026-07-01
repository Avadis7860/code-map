"""engines — registre des moteurs d'extraction + détection par repo.

Port de `repomap.detect_engines` / `_resolve_engines` (vault), généralisé. Le registre mappe une clé
de moteur ("python", "ts") vers son `Extractor`. `detect_engines(root)` inspecte les extensions
présentes pour ne lancer que les moteurs pertinents.

À COMPLÉTER à l'extraction : brancher `PythonAstExtractor` / `TypeScriptExtractor` une fois portés.
"""
from __future__ import annotations

from pathlib import Path

from codemap.engines.base import Extractor

ENGINE_KEYS = ("auto", "python", "ts", "both")


def registry() -> dict[str, Extractor]:
    """Map clé→Extractor. Lazy pour ne pas importer tree-sitter tant qu'on n'extrait pas de TS."""
    raise NotImplementedError("port: brancher python_ast + typescript_ts — cf. docs/weak-points.md #1")


def detect_engines(root: Path) -> list[str]:
    """Clés de moteurs pertinentes pour `root` selon les extensions présentes."""
    raise NotImplementedError("port: repomap.detect_engines (vault) — généraliser via core.walk")


def resolve_engines(root: Path, select: str) -> list[str]:
    """Résout `select` ('auto'|'python'|'ts'|'both') en liste concrète de clés."""
    raise NotImplementedError("port: repomap._resolve_engines (vault)")
