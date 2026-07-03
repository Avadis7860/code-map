"""Fixture : second module (collision `shared` + cible `heuristic` de nom nu `only_here`)."""


def shared():  # collision homonyme avec util.shared
    return "other"


def only_here():  # défini une seule fois dans le projet → résolution heuristique d'un nom nu
    return 42
