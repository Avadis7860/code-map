"""typescript_ts — extracteur de symboles TypeScript/TSX. Moteur `tree-sitter-ts-v1`.

Port de vault `lib/tsindex.py`. Même schéma `Symbol` FIGÉ que le moteur Python (jumeau) : classes,
méthodes, fonctions (dont arrow assignées), types/interfaces/enums, consts. tree-sitter est chargé en
LAZY et la dégradation est GRACIEUSE : lib absente → `available()` False, `extract_file` renvoie `[]`
(la carte TS est un enrichissement best-effort, jamais un point de casse).

Dépendance optionnelle : `pip install 'code-map[ts]'` (roues pré-compilées, pas de compilation native).

À COMPLÉTER : porter le chargement lazy des parsers + `extract_file` depuis tsindex.
"""
from __future__ import annotations

from codemap.engines.base import Symbol

ENGINE = "tree-sitter-ts-v1"
SUFFIXES = (".ts", ".tsx", ".mts", ".cts")
SKIP_SUFFIX = ".d.ts"  # déclarations pures = bruit pour une carte du code réel


class TypeScriptExtractor:
    """Implémente `engines.base.Extractor` pour TS/TSX via tree-sitter (best-effort)."""

    engine = ENGINE
    suffixes = SUFFIXES

    def available(self) -> bool:
        raise NotImplementedError("port: tsindex._parsers/available (chargement lazy tree-sitter)")

    def extract_file(self, src: str, rel: str) -> list[Symbol]:
        raise NotImplementedError("port: tsindex.extract_file (vault lib/tsindex.py)")
