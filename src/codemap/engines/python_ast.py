"""python_ast — extracteur de symboles Python. Moteur `ast-py-v1` (stdlib-pur).

Port de vault `lib/symindex.py` (partie EXTRACTION uniquement — la requête/le schéma partent dans
`symbols.py`, correctif #1). Extrait via `ast` : fonctions, méthodes, classes, consts (UPPER),
signatures, 1re ligne de docstring, hash du segment source. Skip silencieux si `SyntaxError`.

À COMPLÉTER : porter `extract_file` + `_sig`/`_lead` depuis symindex, sous l'interface `Extractor`.
"""
from __future__ import annotations

from codemap.engines.base import Symbol

ENGINE = "ast-py-v1"
SUFFIXES = (".py",)
KINDS = frozenset({"function", "method", "class", "type", "const", "module"})


class PythonAstExtractor:
    """Implémente `engines.base.Extractor` pour Python via `ast`."""

    engine = ENGINE
    suffixes = SUFFIXES

    def available(self) -> bool:
        return True  # stdlib, toujours dispo

    def extract_file(self, src: str, rel: str) -> list[Symbol]:
        raise NotImplementedError("port: symindex.extract_file (vault lib/symindex.py)")
