"""Fixture : le fichier appelant — exerce chaque chemin de résolution du graphe d'appels."""
import json

from pkg import models, util
from pkg import other as other_mod


def local_fn():
    return 0


HANDLERS = {"a": local_fn}  # table de dispatch : valeur = nom nu (pattern cockpit `{"gate": _h_gate}`)


def other():
    return 1


def direct_call():
    local_fn()       # même fichier, module-scope → `direct`
    return other()   # idem


def qualified():
    util.helper()          # `import` : util.helper → pkg/util.py::helper
    a = util.shared()      # collision tranchée : → pkg/util.py::shared
    b = other_mod.shared()  # → pkg/other.py::shared (PAS util.shared)
    return a, b


def bare_name():
    return only_here()  # noqa: F821 — nom nu non importé → `heuristic` vers pkg/other.py::only_here


def instance_calls(w, g):
    w.paint()         # instance-method, propriétaire unique → `heuristic` Widget.paint
    return g.build()  # instance-method AMBIGU (Gadget/Sprocket) → `indirect` + candidats


def dispatch_inline(cmd):
    return HANDLERS[cmd]()  # func = subscript → `indirect` dispatch-table:HANDLERS


def dispatch_two_step(cmd):
    h = HANDLERS[cmd]  # affectation depuis une indirection
    return h()         # appel du nom local → `indirect` dispatch-table:HANDLERS (deux-temps)


def externals(p):
    print("x")         # builtin → omis
    json.dumps({})     # module stdlib hors périmètre → omis
    return p.strip()   # méthode d'objet externe → omis


def branching(x):
    if x:
        local_fn()     # branch = ["If:body"]
    for _i in x:
        other()        # branch = ["For:body"]


def make_widget():
    return models.Widget()  # `import` + classe → kind == "ctor"
