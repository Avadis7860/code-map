"""render — carte markdown PORTABLE d'un repo (prête à injecter dans un prompt worker).

Port de vault `lib/repomap.py` (partie RENDU + orchestration multi-moteur). Produit un markdown BORNÉ,
groupé répertoire → fichier → surface publique (classes+méthodes repliées, fonctions, types, consts),
avec **troncatures signalées** (jamais de cap silencieux). Best-effort : moteur absent → carte vide,
jamais d'erreur.

C'est la sortie que le cockpit injecte au dispatch d'une task dev (la RÉALITÉ du code, face à
l'INTENTION d'`architecture.md`).

À COMPLÉTER : porter `render_map`/`build_repo_map`/`_short_sig` ; brancher le build multi-moteur de
`symbols.py`.
"""
from __future__ import annotations

from pathlib import Path

_SIG_MAX = 60


def render_map(symbols: list[dict], *, engine_label: str = "",
               max_files: int = 60, max_per_file: int = 14) -> str:
    """Carte markdown bornée depuis une liste de symboles. Troncatures signalées."""
    raise NotImplementedError("port: repomap.render_map")


def build_repo_map(root: Path, *, index_dir: Path | None = None, engine: str = "auto",
                   include: list[str] | None = None, max_files: int = 60,
                   max_per_file: int = 14) -> dict:
    """Construit + rend la carte d'un repo. Renvoie {engines, symbol_count, file_count, rendered}."""
    raise NotImplementedError("port: repomap.build_repo_map → symbols.build")
