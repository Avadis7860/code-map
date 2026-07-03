"""Tests de flow — découverte d'entry points, BFS borné, honnêteté des indirects, rendu Mermaid."""
from __future__ import annotations

from pathlib import Path

from codemap import flow
from codemap import symbols as symmod
from codemap.config import Config
from codemap.graph import calls

CS = Path(__file__).parent / "fixtures" / "calls_sample"


def _index(tmp_path: Path) -> Path:
    out = tmp_path / ".codemap"
    symmod.build(CS, out, engines=["python"])
    calls.generate(CS, out, Config())
    return out


def test_find_entrypoints_route_and_cli():
    eps = calls.find_entrypoints(CS, Config())
    ops = {e["operation"]: e for e in eps}
    # route : handler imbriqué décoré @app.get("/ping")
    assert "GET /ping" in ops
    assert ops["GET /ping"]["entry"] == "web.py::make_router.ping"
    assert ops["GET /ping"]["kind"] == "route"
    # cli : valeur d'une table de dispatch (HANDLERS = {"a": local_fn})
    assert "cli:a" in ops
    assert ops["cli:a"]["entry"] == "app.py::local_fn"


def test_list_operations(tmp_path: Path):
    res = flow.list_operations(_index(tmp_path))
    assert any(o["operation"] == "GET /ping" for o in res["operations"])
    assert res["engine"] == "calls-py-v1"


def test_flow_from_route_traverses_nested_handler(tmp_path: Path):
    res = flow.flow(_index(tmp_path), "GET /ping")
    assert res["ok"] is True
    assert res["entry"] == "web.py::make_router.ping"
    ids = {n["id"] for n in res["nodes"]}
    assert "web.py::make_router.ping" in ids
    assert "pkg/util.py::helper" in ids  # le handler appelle util.helper (import résolu)


def test_flow_by_explicit_id_and_suffix(tmp_path: Path):
    out = _index(tmp_path)
    assert flow.flow(out, "app.py::direct_call")["ok"] is True     # id complet
    assert flow.flow(out, "direct_call")["ok"] is True             # suffixe toléré


def test_flow_includes_indirect_as_signalled_leaf(tmp_path: Path):
    """Un flot passant par un dispatch garde l'arête `indirect` (to=None) — trou signalé, pas caché."""
    res = flow.flow(_index(tmp_path), "dispatch_inline")
    indirect = [e for e in res["edges"] if e["resolution"] == "indirect"]
    assert indirect and indirect[0]["to"] is None
    assert indirect[0]["via"] == "dispatch-table:HANDLERS"


def test_flow_bounded_by_depth(tmp_path: Path):
    out = _index(tmp_path)
    shallow = flow.flow(out, "GET /ping", max_depth=0)
    # depth 0 : on émet les arêtes du seul entry, sans descendre plus loin
    assert shallow["stats"]["max_depth"] == 0
    assert shallow["ok"] is True


def test_flow_unknown_entry(tmp_path: Path):
    res = flow.flow(_index(tmp_path), "n-existe-pas")
    assert res["ok"] is False
    assert "introuvable" in res["reason"]


def test_to_mermaid_solid_and_dashed(tmp_path: Path):
    res = flow.flow(_index(tmp_path), "dispatch_inline")
    mm = flow.to_mermaid(res)
    assert mm.startswith("flowchart TD")
    assert "-.->" in mm            # arête indirecte en pointillé
    assert "dispatch-table:HANDLERS" in mm


def test_to_mermaid_error_is_comment():
    assert flow.to_mermaid({"ok": False, "reason": "x"}).startswith("%%")
