"""query — les verbes de navigation (lecture seule). Consomme les index, ne les écrit pas.

Port de vault `code_map.py`, décorateurs `@contract.command` RETIRÉS (#6) : les fonctions `cmd_*`
restent la source de vérité, exposées par le CLI unifié (`cli.py`). Chaque verbe renvoie un dict stable
+ `engine`.

  where <intention>   → symbols.query_symbols        (ast-py-v1 / tree-sitter-ts-v1)
  callers <cible>     → scripts.jsonl (imported_by + wired_in)
  imports <cible>     → scripts.jsonl (imports)
  subsystems          → code-map.jsonl (vue d'altitude)
  subsystem <nom>     → code-map.jsonl (détail, + symboles optionnels)

À COMPLÉTER : porter cmd_where/callers/imports/subsystems/subsystem + `_resolve_files`.
"""
from __future__ import annotations

from pathlib import Path


def where(index_dir: Path, intent: str, *, kind=None, top_k: int = 5) -> dict:
    raise NotImplementedError("port: code_map.cmd_where → symbols.query_symbols")


def callers(index_dir: Path, target: str) -> dict:
    raise NotImplementedError("port: code_map.cmd_callers + _resolve_files")


def imports(index_dir: Path, target: str) -> dict:
    raise NotImplementedError("port: code_map.cmd_imports + _resolve_files")


def subsystems(index_dir: Path) -> dict:
    raise NotImplementedError("port: code_map.cmd_subsystems")


def subsystem(index_dir: Path, name: str, *, with_symbols: bool = False) -> dict:
    raise NotImplementedError("port: code_map.cmd_subsystem")
