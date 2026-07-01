"""build — graphe d'imports Python + câblage + cycle de vie → `scripts.jsonl`.

Port de vault `gen_scripts_index.py`, DÉCOUPLÉ du vault (correctifs #3/#4/#5/#6/#7) :
  - périmètre = `Config.include`/`exclude` (plus de `PERIMETER` en dur) ;
  - câblage non-import = `Config.wiring_sources` (globs) au lieu de settings/skills/git en dur ;
  - plus de décorateurs `@contract.command` (le dispatcher vault n'existe pas ici).

Produit 1 ligne/fichier : `imports` (AST local), `imported_by` (inverse), `wired_in` (basename cité par
chaîne de chemin dans une source de câblage), `kind`, `status`, `is_orphan`, `test`. Manifest de SHA
sources → fraîcheur par hash (`core.hashing`).

À COMPLÉTER : porter `build`/`local_imports`/`infer_kind`/`str_literals` ; brancher `Config`.
"""
from __future__ import annotations

from pathlib import Path

from codemap.config import Config

EXEMPT_KINDS = frozenset({"test", "migration", "fixture"})


def build(root: Path, config: Config) -> list[dict]:
    """Construit les records `scripts.jsonl` (1/fichier) pour le périmètre de `config`."""
    raise NotImplementedError("port: gen_scripts_index.build, périmètre/câblage via Config")


def generate(root: Path, out_dir: Path, config: Config) -> dict:
    """Écrit `scripts.jsonl` + `scripts.manifest.json` ; renvoie un résumé (count, by_status, orphans)."""
    raise NotImplementedError("port: gen_scripts_index.generate → core.jsonl + core.hashing")
