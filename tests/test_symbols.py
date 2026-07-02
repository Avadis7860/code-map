"""Tests de symbols — build agnostique/incrémental, déterminisme, tokenize, query."""
from __future__ import annotations

import shutil
from pathlib import Path

from codemap import symbols

FIXTURES = Path(__file__).parent / "fixtures"


def _seed(tmp_path: Path) -> Path:
    """Copie py_sample + ts_sample dans un repo jetable."""
    shutil.copytree(FIXTURES / "py_sample", tmp_path / "pysrc")
    shutil.copytree(FIXTURES / "ts_sample", tmp_path / "tssrc")
    return tmp_path


def test_single_symbols_file_merges_languages(tmp_path: Path):
    root = _seed(tmp_path)
    idx = root / ".codemap"
    man = symbols.build(root, idx, engines=["auto"])
    assert (idx / "symbols.jsonl").is_file()
    assert not (idx / "python").exists() and not (idx / "ts").exists()  # D1 : pas de sous-dossier
    syms = symbols.load_symbols(idx)
    langs = {s["lang"] for s in syms}
    assert "python" in langs
    # ts présent seulement si tree-sitter installé (dégradation gracieuse sinon)
    if "typescript" in man["available"] and man["available"].get("ts"):
        assert "typescript" in langs


def test_double_build_byte_identical(tmp_path: Path):
    root = _seed(tmp_path)
    idx = root / ".codemap"
    symbols.build(root, idx, engines=["auto"])
    b1 = (idx / "symbols.jsonl").read_bytes()
    m1 = (idx / "symbols.manifest.json").read_bytes()
    res = symbols.build(root, idx, engines=["auto"])
    b2 = (idx / "symbols.jsonl").read_bytes()
    m2 = (idx / "symbols.manifest.json").read_bytes()
    assert b1 == b2  # symbols.jsonl déterministe
    assert m1 == m2  # manifest déterministe (pas de project_root absolu — R4)
    assert res["_reused_files"] > 0 and res["_parsed_files"] == 0  # 2e build : tout réutilisé


def test_tokenize_accents_and_camel():
    assert tokenize_has("résoudreCamelCase", ["resoudre", "camel", "case"])
    assert "the" not in symbols.tokenize("the widget")  # stopword retiré


def tokenize_has(text, expected):
    toks = symbols.tokenize(text)
    return all(e in toks for e in expected)


def test_query_bounded_and_ranked(tmp_path: Path):
    root = _seed(tmp_path)
    idx = root / ".codemap"
    symbols.build(root, idx, engines=["python"])
    res = symbols.query_symbols(idx, "sprocket", top_k=5)
    assert res["results"]
    top = res["results"][0]
    assert 0.0 < top["score"] <= 1.0
    assert top["name"] in {"Sprocket", "assemble"}
