"""Tests de graph/calls — graphe d'appels ordonné : résolution 3-tiers, honnêteté, ordre/branche.

Chaque test cible un chemin de résolution de la fixture `calls_sample`. mypy ignore les fixtures
(packages=["codemap"]) ; on assemble les symboles via l'extracteur réel pour rester fidèle au pipeline.
"""
from __future__ import annotations

import json
from pathlib import Path

from codemap import symbols as symmod
from codemap.config import Config
from codemap.engines.python_ast import PythonAstExtractor
from codemap.graph import calls
from codemap.graph.build import _py_pairs

CS = Path(__file__).parent / "fixtures" / "calls_sample"


def _symbols() -> list[dict]:
    ext = PythonAstExtractor()
    syms: list[dict] = []
    for p, rel in _py_pairs(CS, Config()):
        syms += ext.extract_file(p.read_text(encoding="utf-8"), rel)  # type: ignore[arg-type]
    return syms


def _rows() -> list[dict]:
    return calls.build(CS, Config(), _symbols())


def _edges(rows: list[dict], caller_suffix: str, callee_name: str | None = None) -> list[dict]:
    return [r for r in rows
            if r["caller"].endswith(caller_suffix)
            and (callee_name is None or r["callee_name"] == callee_name)]


def test_direct_same_file():
    (e,) = _edges(_rows(), "app.py::direct_call", "local_fn")
    assert e["resolution"] == "direct"
    assert e["callee"] == "app.py::local_fn"
    assert e["confidence"] == "high"


def test_import_qualified_and_collision_disambiguation():
    rows = _rows()
    (helper,) = _edges(rows, "app.py::qualified", "helper")
    assert helper["resolution"] == "import"
    assert helper["callee"] == "pkg/util.py::helper"
    # `shared` existe dans util.py ET other.py — le qualifieur de module tranche :
    shared = _edges(rows, "app.py::qualified", "shared")
    targets = {e["callee"] for e in shared}
    assert targets == {"pkg/util.py::shared", "pkg/other.py::shared"}
    assert all(e["resolution"] == "import" for e in shared)


def test_self_method():
    (e,) = _edges(_rows(), "pkg/models.py::Widget.render", "paint")
    assert e["resolution"] == "self"
    assert e["callee"] == "pkg/models.py::Widget.paint"


def test_heuristic_bare_name():
    (e,) = _edges(_rows(), "app.py::bare_name", "only_here")
    assert e["resolution"] == "heuristic"
    assert e["callee"] == "pkg/other.py::only_here"
    assert e["confidence"] == "low"


def test_heuristic_instance_method_unique_owner():
    (e,) = _edges(_rows(), "app.py::instance_calls", "paint")
    assert e["resolution"] == "heuristic"
    assert e["callee"] == "pkg/models.py::Widget.paint"
    assert e["confidence"] == "low"


def test_indirect_instance_method_ambiguous_lists_candidates():
    (e,) = _edges(_rows(), "app.py::instance_calls", "build")
    assert e["resolution"] == "indirect"
    assert e["callee"] is None
    assert e["via"] == "instance-method:build"
    assert set(e["candidates"]) == {"pkg/models.py::Gadget.build", "pkg/models.py::Sprocket.build"}


def test_indirect_dispatch_table_inline():
    (e,) = _edges(_rows(), "app.py::dispatch_inline", "HANDLERS")
    assert e["resolution"] == "indirect"
    assert e["via"] == "dispatch-table:HANDLERS"


def test_indirect_dispatch_table_two_step():
    """`h = HANDLERS[cmd]` ; `h()` — le dispatch en deux temps est suivi via le mini-flot local."""
    (e,) = _edges(_rows(), "app.py::dispatch_two_step", "h")
    assert e["resolution"] == "indirect"
    assert e["via"] == "dispatch-table:HANDLERS"


def test_externals_are_omitted_not_signalled():
    """builtin / module stdlib / méthode d'objet externe → OMIS (aucune arête), pas un faux indirect."""
    assert _edges(_rows(), "app.py::externals") == []


def test_ctor_kind():
    (e,) = _edges(_rows(), "app.py::make_widget", "Widget")
    assert e["kind"] == "ctor"
    assert e["callee"] == "pkg/models.py::Widget"


def test_order_and_branch_stack():
    rows = _rows()
    branch_edges = sorted(_edges(rows, "app.py::branching"), key=lambda r: r["order"])
    assert [e["callee_name"] for e in branch_edges] == ["local_fn", "other"]
    assert branch_edges[0]["order"] == 0
    assert branch_edges[0]["branch"] == ["If:body"]
    assert branch_edges[1]["branch"] == ["For:body"]


# ---------- P3 : profondeur de résolution (fonction locale, alias, inférence de type locale) ----------

def test_local_function_call_resolves():
    """Appel d'une fonction locale (closure) — jusqu'ici omis en silence — désormais résolu `local`."""
    (e,) = _edges(_rows(), "resolve_deep.py::uses_local", "helper")
    assert e["resolution"] == "local"
    assert e["callee"] == "resolve_deep.py::uses_local.helper"
    assert e["confidence"] == "high"


def test_function_alias_to_imported_symbol():
    """`fn = models.Widget ; fn()` — l'alias est suivi jusqu'à la cible réelle (classe importée)."""
    (e,) = _edges(_rows(), "resolve_deep.py::uses_alias", "fn")
    assert e["resolution"] == "local"
    assert e["callee"] == "pkg/models.py::Widget"
    assert e["kind"] == "ctor"


def test_function_alias_to_local_function():
    """`g = inner ; g()` — alias vers une fonction locale → cible imbriquée pointée."""
    (e,) = _edges(_rows(), "resolve_deep.py::uses_alias_local", "g")
    assert e["resolution"] == "local"
    assert e["callee"] == "resolve_deep.py::uses_alias_local.inner"


def test_type_inference_from_constructor():
    """`w = models.Widget() ; w.paint()` — méthode résolue par le type inféré (PAS heuristic)."""
    (e,) = _edges(_rows(), "resolve_deep.py::type_from_ctor", "paint")
    assert e["resolution"] == "local"
    assert e["callee"] == "pkg/models.py::Widget.paint"


def test_type_inference_from_annotation():
    """`def f(w: models.Widget): w.paint()` — le type déclaré résout la méthode."""
    (e,) = _edges(_rows(), "resolve_deep.py::type_from_annotation", "paint")
    assert e["resolution"] == "local"
    assert e["callee"] == "pkg/models.py::Widget.paint"


def test_reassignment_poisons_type_inference():
    """`x = Widget() ; x = something() ; x.paint()` — nom réaffecté → binding empoisonné : on NE devine
    plus par type (retombée honnête sur l'heuristique d'owner unique, jamais une arête `local` inventée)."""
    (e,) = _edges(_rows(), "resolve_deep.py::reassigned_is_conservative", "paint")
    assert e["resolution"] == "heuristic"  # PAS "local" : la réaffectation a désarmé l'inférence
    assert e["callee"] == "pkg/models.py::Widget.paint"


# ---------- v1.6.0 : dé-bruitage — nom de méthode BUILTIN sur receveur non typé → externe → OMIS ----------

def test_builtin_method_name_untyped_is_omitted_despite_project_owner():
    """`cfg.get("k")` sur un receveur NON typé : `get` est un nom builtin (dict.get) — omis comme
    `.read_text`, MÊME si `Store.get` existe dans le projet (la collision de nom ne fabrique plus une fausse
    arête indirect). C'est le fix du bruit `.get` (263 arêtes sur cockpit)."""
    assert _edges(_rows(), "resolve_deep.py::builtin_name_untyped_omitted", "get") == []


def test_builtin_method_name_typed_still_resolves():
    """`s = models.Store() ; s.get("k")` — receveur TYPÉ : l'inférence de type passe AVANT l'exclusion builtin
    → l'appel projet légitime reste résolu (`local`), on ne le perd pas."""
    (e,) = _edges(_rows(), "resolve_deep.py::builtin_name_typed_resolves", "get")
    assert e["resolution"] == "local"
    assert e["callee"] == "pkg/models.py::Store.get"


def test_genuine_dynamic_dispatch_still_signalled():
    """Garde-fou anti-sur-omission : le vrai dispatch dynamique (dispatch-table) reste `indirect` — on n'a pas
    élargi l'omission au-delà des noms builtin."""
    (e,) = _edges(_rows(), "app.py::dispatch_inline", "HANDLERS")
    assert e["resolution"] == "indirect" and e["via"] == "dispatch-table:HANDLERS"


def test_generate_writes_index_and_manifest(tmp_path: Path):
    out = tmp_path / ".codemap"
    symmod.build(CS, out, engines=["python"])  # calls.generate lit symbols.jsonl
    res = calls.generate(CS, out, Config())
    assert (out / "calls.jsonl").is_file()
    man = json.loads((out / "calls.manifest.json").read_text(encoding="utf-8"))
    assert man["engine"] == "calls-py-v1"
    assert man["edges_resolved"] > 0
    assert man["edges_indirect"] > 0
    assert 0.0 < man["indirect_ratio"] < 1.0
    assert res["caller_count"] > 0
