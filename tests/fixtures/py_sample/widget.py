"""Fixture Python minimale (noms fictifs — ne JAMAIS utiliser de vrais basenames du projet)."""

GADGET_LIMIT = 7


class Sprocket:
    """Un sprocket de démonstration."""

    def spin(self, turns: int) -> int:
        """Fait tourner le sprocket."""
        return turns * GADGET_LIMIT


def assemble(count: int) -> Sprocket:
    """Construit un sprocket assemblé."""
    return Sprocket()
