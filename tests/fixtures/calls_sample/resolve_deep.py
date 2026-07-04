"""Fixture P3 : profondeur de résolution — fonction locale (closure), alias de fonction, inférence de
type locale bornée (ctor & annotation), et prudence sur réaffectation (empoisonnement)."""
from pkg import models


def uses_local():
    def helper():          # fonction locale (closure) — désormais un symbole (P1)
        return 1
    return helper()        # appel de fonction locale → resolution "local"


def uses_alias():
    fn = models.Widget     # alias d'un symbole résolvable (classe importée)
    return fn()            # → "local", kind "ctor", callee pkg/models.py::Widget


def uses_alias_local():
    def inner():
        return 2
    g = inner              # alias d'une fonction locale
    return g()             # → "local" vers resolve_deep.py::uses_alias_local.inner


def type_from_ctor():
    w = models.Widget()    # inférence de type : w : Widget
    return w.paint()       # → "local" pkg/models.py::Widget.paint (PAS heuristic)


def type_from_annotation(w: models.Widget):  # type déclaré par annotation
    return w.paint()       # → "local" pkg/models.py::Widget.paint


def reassigned_is_conservative(flag):
    x = models.Widget()
    x = something_else()   # noqa: F821 — réaffecté → binding empoisonné (on ne devine plus)
    return x.paint()       # NE doit PAS être "local" : retombe en heuristic (Widget.paint, owner unique)


def builtin_name_untyped_omitted(cfg):
    return cfg.get("k")    # receveur NON typé + nom builtin (dict.get) → OMIS, même si Store.get existe


def builtin_name_typed_resolves():
    s = models.Store()     # type inféré : s : Store
    return s.get("k")      # receveur TYPÉ → résolu "local" pkg/models.py::Store.get (l'inférence passe AVANT)
