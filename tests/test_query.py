"""Tests de query — verbes de navigation en lecture seule (index complet sur graph_sample)."""
from __future__ import annotations

from pathlib import Path

import pytest

from codemap import query, rollup, symbols
from codemap.config import Config
from codemap.graph import build as graph_build

GS = Path(__file__).parent / "fixtures" / "graph_sample"


@pytest.fixture
def idx(tmp_path: Path) -> Path:
    i = tmp_path / ".codemap"
    symbols.build(GS, i, engines=["python"])
    graph_build.generate(GS, i, Config())
    rollup.generate(GS, i, Config())
    return i


def test_where_finds_symbol(idx: Path):
    res = query.where(idx, "helper")  # util.f a le lead "Le helper partagé."
    assert res["results"]
    assert any(r["name"] == "f" for r in res["results"])


def test_callers_of_file(idx: Path):
    res = query.callers(idx, "a/util.py")
    callers = {c["path"] for f in res["files"] for c in f["callers"]}
    assert {"b/main.py", "c/worker.py", "test_util.py"} <= callers


def test_imports_of_file(idx: Path):
    res = query.imports(idx, "b/main.py")
    assert res["files"][0]["imports"] == ["a/util.py"]


def test_subsystems_and_detail(idx: Path):
    subs = {s["subsystem"] for s in query.subsystems(idx)["subsystems"]}
    assert {"a", "b", "c"} <= subs
    detail = query.subsystem(idx, "a", with_symbols=True)
    assert detail["subsystem"]["subsystem"] == "a"
    assert any(s["name"] == "f" for s in detail["symbols"])


def test_unknown_subsystem_errors(idx: Path):
    res = query.subsystem(idx, "zzz")
    # enveloppe uniforme P6 : échec logique = `ok:false`+`reason` (plus `error`)
    assert res["ok"] is False and "a" in res["available"]
