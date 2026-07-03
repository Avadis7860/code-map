"""Fixture riche (schema 1.1) : portées imbriquées, champs de classe, décorateurs, type alias, async.
Noms fictifs — ne JAMAIS utiliser de vrais basenames du projet."""
from dataclasses import dataclass
from typing import TypeAlias

Widgetish: TypeAlias = int            # type alias annoté (module-scope)

MAX_GIZMOS = 12                       # const module


@dataclass
class Gizmo:                          # classe (décorée) avec champs annotés
    label: str
    count: int = 0

    @property
    def ready(self) -> bool:          # décorateur @property
        return self.count > 0

    @staticmethod
    def spawn() -> "Gizmo":           # décorateur @staticmethod
        return Gizmo("none")

    class Meta:                       # classe IMBRIQUÉE
        VERSION = 3                   # const d'une classe imbriquée

        def describe(self) -> str:    # méthode d'une classe imbriquée
            return "meta"


def make_counter(start: int):        # fonction-usine avec closure
    def tick() -> int:                # CLOSURE (fonction imbriquée)
        return start + 1
    return tick


async def fetch_all() -> list:       # coroutine (marqueur async)
    return []
