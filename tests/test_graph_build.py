"""Tests de graph/build — imports, cycle de vie, câblage config-driven (fixture graph_sample)."""
from __future__ import annotations

from pathlib import Path

from codemap.config import Config
from codemap.graph.build import build, generate

GS = Path(__file__).parent / "fixtures" / "graph_sample"


def _rows(config: Config | None = None) -> dict[str, dict]:
    return {r["path"]: r for r in build(GS, config or Config())}


def test_imports_and_inverse():
    rows = _rows()
    util = rows["a/util.py"]
    assert set(util["imported_by"]) >= {"b/main.py", "c/worker.py", "test_util.py"}
    assert rows["b/main.py"]["imports"] == ["a/util.py"]


def test_dotted_package_import_resolves():
    """`from a.util import f` (import package pointé) doit résoudre vers a/util.py — #14."""
    rows = _rows()
    assert rows["d/deep.py"]["imports"] == ["a/util.py"]
    assert "d/deep.py" in rows["a/util.py"]["imported_by"]


def test_kind_inference():
    rows = _rows()
    assert rows["b/main.py"]["kind"] == "cli"     # if __name__ == "__main__"
    assert rows["a/util.py"]["kind"] == "lib"
    assert rows["test_util.py"]["kind"] == "test"


def test_multi_tool_and_pairing():
    rows = _rows()
    util = rows["a/util.py"]
    assert util["status"] == "multi-tool"          # consommé par sous-systèmes b, c, .
    assert set(util["subsystems"]) >= {"b", "c"}
    assert util["test"] == "test_util.py"          # pairing test_<stem>


def test_orphan_without_wiring():
    dead = _rows(Config())["dead.py"]
    assert dead["is_orphan"] is True
    assert dead["status"] == "orphan"


def test_external_wiring_marks_consumed():
    dead = _rows(Config(wiring_sources=["*.json"]))["dead.py"]
    assert dead["wired_in"] == ["wire.json"]        # cité par ./dead.py dans wire.json
    assert dead["is_orphan"] is False


def test_generate_writes_index_and_manifest(tmp_path: Path):
    out = tmp_path / ".codemap"
    res = generate(GS, out, Config())
    assert (out / "scripts.jsonl").is_file()
    assert (out / "scripts.manifest.json").is_file()
    assert res["count"] >= 5
    assert res["by_status"]["orphan"] >= 1
