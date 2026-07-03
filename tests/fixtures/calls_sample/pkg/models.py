"""Fixture : classes (cibles `self`, `heuristic` instance-method unique, `indirect` ambigu)."""


class Widget:
    def paint(self):  # nom de méthode UNIQUE dans le projet → heuristique d'instance résolvable
        return "paint"

    def render(self):
        return self.paint()  # self.<méthode> de la classe englobante → résolution `self`


class Gadget:
    def build(self):  # `build` défini aussi dans Sprocket → nom AMBIGU (2 propriétaires)
        return "gadget"


class Sprocket:
    def build(self):
        return "sprocket"
