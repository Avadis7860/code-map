"""Tests de render — carte markdown bornée, méthodes repliées, troncature signalée."""
from __future__ import annotations

import shutil
from pathlib import Path

from codemap.render import build_repo_map, render_map

FIXTURES = Path(__file__).parent / "fixtures"


def test_render_folds_methods_and_groups(tmp_path: Path):
    shutil.copytree(FIXTURES / "py_sample", tmp_path / "pkg")
    res = build_repo_map(tmp_path, engine="python")
    md = res["rendered"]
    assert md is not None
    assert "Carte du code réel" in md
    assert "Sprocket{spin}" in md          # méthode repliée sous la classe
    assert "assemble" in md and "GADGET_LIMIT" in md
    assert res["symbol_count"] >= 4


def test_empty_repo_returns_none(tmp_path: Path):
    res = build_repo_map(tmp_path, engine="python")
    assert res["rendered"] is None
    assert res["symbol_count"] == 0


def test_truncation_is_signalled():
    rows = [{"name": f"fn{i}", "kind": "function", "signature": f"fn{i}()",
             "file": "a.py", "line": i, "scope": "module", "lang": "python",
             "lead": "", "hash": ""} for i in range(20)]
    md = render_map(rows, max_per_file=5)
    assert "+15" in md  # 20 - 5 signalé, pas de cap silencieux


def test_private_symbols_excluded():
    rows = [{"name": "_hidden", "kind": "function", "signature": "_hidden()", "file": "a.py",
             "line": 1, "scope": "module", "lang": "python", "lead": "", "hash": ""}]
    md = render_map(rows)
    assert "0 symboles publics" in md
