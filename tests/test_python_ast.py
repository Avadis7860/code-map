"""Tests de engines/python_ast (ast-py-v1) — extraction sur la fixture py_sample."""
from __future__ import annotations

from pathlib import Path

from codemap.engines.python_ast import PythonAstExtractor

FIXTURES = Path(__file__).parent / "fixtures"


def _syms():
    src = (FIXTURES / "py_sample" / "widget.py").read_text(encoding="utf-8")
    return PythonAstExtractor().extract_file(src, "py_sample/widget.py")


def test_extracts_all_kinds():
    by_name = {s["name"]: s for s in _syms()}
    assert set(by_name) == {"GADGET_LIMIT", "Sprocket", "spin", "assemble"}
    assert by_name["GADGET_LIMIT"]["kind"] == "const"
    assert by_name["Sprocket"]["kind"] == "class"
    assert by_name["spin"]["kind"] == "method"
    assert by_name["assemble"]["kind"] == "function"


def test_method_scope_and_signature():
    spin = next(s for s in _syms() if s["name"] == "spin")
    assert spin["scope"] == "Sprocket"
    assert spin["signature"] == "spin(self, turns: int) -> int"
    assert spin["lead"] == "Fait tourner le sprocket."
    assert spin["file"] == "py_sample/widget.py"
    assert spin["lang"] == "python"


def test_hash_is_stable_and_nonempty():
    a = {s["name"]: s["hash"] for s in _syms()}
    b = {s["name"]: s["hash"] for s in _syms()}
    assert a == b
    assert all(a.values())  # aucun hash vide


def test_syntax_error_yields_empty():
    assert PythonAstExtractor().extract_file("def (:\n", "bad.py") == []


def test_available_true():
    assert PythonAstExtractor().available() is True
