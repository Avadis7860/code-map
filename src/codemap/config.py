"""config — chargement de `.codemap.toml` (configuration du repo cible).

Remplace tout le vault-specific câblé en dur (correctifs #3/#4/#5/#7) par une config **déclarative** à
la racine du repo indexé. Absente → défauts génériques (repo entier, sous-système = 1er segment, pas de
câblage). Les flags CLI surchargent la config. `tomllib` stdlib → zéro dépendance.
"""
from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

CONFIG_FILENAME = ".codemap.toml"


@dataclass(frozen=True)
class Config:
    """Config résolue d'un repo cible (défauts = comportement générique)."""

    include: list[str] = field(default_factory=list)       # globs POSIX d'inclusion ; [] = tout
    exclude: list[str] = field(default_factory=list)       # segments de répertoire exclus en plus
    engines: str = "auto"                                  # auto | python | ts | both
    subsystem_strategy: str = "top-segment"                # top-segment | depth:N
    subsystem_split: list[str] = field(default_factory=list)   # préfixes éclatés d'un niveau
    wiring_sources: list[str] = field(default_factory=list)    # globs de fichiers scannés (câblage)
    git_last_commit: bool = False                          # enrichissement git (opt-in, shell-out)

    @staticmethod
    def load(root: Path) -> "Config":
        """Charge `<root>/.codemap.toml` s'il existe, sinon renvoie les défauts."""
        p = Path(root) / CONFIG_FILENAME
        if not p.is_file():
            return Config()
        data = tomllib.loads(p.read_text(encoding="utf-8"))
        peri = data.get("perimeter", {})
        eng = data.get("engines", {})
        sub = data.get("subsystem", {})
        wir = data.get("wiring", {})
        git = data.get("git", {})
        return Config(
            include=list(peri.get("include", [])),
            exclude=list(peri.get("exclude", [])),
            engines=eng.get("select", "auto"),
            subsystem_strategy=sub.get("strategy", "top-segment"),
            subsystem_split=list(sub.get("split", [])),
            wiring_sources=list(wir.get("sources", [])),
            git_last_commit=bool(git.get("last_commit", False)),
        )
