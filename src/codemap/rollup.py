"""rollup — vue d'altitude par sous-système → `code-map.jsonl`. Moteur `code-map-v1`.

Port de vault `gen_code_map.py`, généralisé (correctifs #4/#7/#8). Join `symbols.jsonl` × `scripts.jsonl`
→ 1 record par sous-système : fichiers, comptes, `depends_on`/`depended_on_by`, orphelins, symboles
partagés. **Référence** les niveaux bas, ne recopie jamais leurs lignes. Skip idempotent par hash des
sources (`code-map.manifest.json`).

Deux généralisations vs vault :
  - `subsystem_of` piloté par `Config` (`top-segment`/`depth:N`/`split`) au lieu de la logique
    `.claude/scripts` + `services/` en dur (#4) ;
  - consomme `symbols.jsonl` quel que soit le langage (py+ts déjà unifiés) — plus de Python-only (#8).

À COMPLÉTER : porter `build_map`/`generate`, brancher `subsystem_of(config)` + `dup_names`.
"""
from __future__ import annotations

from pathlib import Path

from codemap.config import Config

ENGINE = "code-map-v1"


def subsystem_of(rel: str, config: Config) -> str:
    """Étiquette de sous-système d'un chemin, selon la stratégie de `config` (générique, pas de vault)."""
    raise NotImplementedError("port+généralisation: gen_scripts_index.subsystem_of via Config.subsystem_*")


def build_map(symbols: list[dict], scripts: list[dict], config: Config) -> list[dict]:
    """Join pur symboles × graphe → records par sous-système (schéma figé code-map-v1)."""
    raise NotImplementedError("port: gen_code_map.build_map")


def generate(root: Path, index_dir: Path, config: Config, *, force: bool = False) -> dict:
    """Écrit `code-map.jsonl` (+ manifest) ; skip si sources inchangées. Renvoie un résumé."""
    raise NotImplementedError("port: gen_code_map.generate → core.jsonl + core.hashing")
