"""Tests de rollup — join symboles×graphe par sous-système + skip idempotent (fixture graph_sample)."""
from __future__ import annotations

from pathlib import Path

from codemap import rollup, symbols
from codemap.config import Config
from codemap.core.jsonl import read_jsonl
from codemap.graph import build as graph_build

GS = Path(__file__).parent / "fixtures" / "graph_sample"


def _build_indexes(tmp_path: Path) -> Path:
    idx = tmp_path / ".codemap"
    symbols.build(GS, idx, engines=["python"])
    graph_build.generate(GS, idx, Config())
    return idx


def test_rollup_by_subsystem(tmp_path: Path):
    idx = _build_indexes(tmp_path)
    res = rollup.generate(GS, idx, Config())
    assert res["skipped"] is False
    rows = {r["subsystem"]: r for r in read_jsonl(idx / "code-map.jsonl")}
    assert {"a", "b", "c", "."} <= set(rows)
    # b (main.py) importe util (sous-système a) → dépendance sortante
    assert "a" in rows["b"]["depends_on"]
    # a (util.py) est consommé par b et c → dépendance entrante
    assert {"b", "c"} <= set(rows["a"]["depended_on_by"])
    # dead.py est orphelin, dans le sous-système racine "."
    assert "dead.py" in rows["."]["orphans"]


def test_idempotent_skip(tmp_path: Path):
    idx = _build_indexes(tmp_path)
    rollup.generate(GS, idx, Config())
    again = rollup.generate(GS, idx, Config())
    assert again["skipped"] is True


def test_force_rebuilds(tmp_path: Path):
    idx = _build_indexes(tmp_path)
    rollup.generate(GS, idx, Config())
    forced = rollup.generate(GS, idx, Config(), force=True)
    assert forced["skipped"] is False
