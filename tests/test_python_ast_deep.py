"""Tests de l'extraction RÉCURSIVE (schema 1.1) — verrouille les cas jusqu'ici manqués : portées
imbriquées (closures/classes), champs de classe (`kind:"field"`), décorateurs, type alias, async."""
from __future__ import annotations

from pathlib import Path

from codemap.engines.python_ast import PythonAstExtractor

FIXTURES = Path(__file__).parent / "fixtures"


def _syms():
    src = (FIXTURES / "py_deep" / "deep.py").read_text(encoding="utf-8")
    return {s["name"]: s for s in PythonAstExtractor().extract_file(src, "py_deep/deep.py")}


def test_captures_nested_function_closure():
    by = _syms()
    assert "make_counter" in by and by["make_counter"]["kind"] == "function"
    # la closure `tick` est désormais un symbole, sous la portée de sa fonction-usine
    assert "tick" in by
    assert by["tick"]["kind"] == "function" and by["tick"]["scope"] == "make_counter"


def test_captures_nested_class_and_its_members():
    by = _syms()
    assert by["Meta"]["kind"] == "class" and by["Meta"]["scope"] == "Gizmo"
    assert by["describe"]["kind"] == "method" and by["describe"]["scope"] == "Gizmo.Meta"
    assert by["VERSION"]["kind"] == "const" and by["VERSION"]["scope"] == "Gizmo.Meta"


def test_captures_dataclass_fields():
    by = _syms()
    assert by["label"]["kind"] == "field" and by["label"]["scope"] == "Gizmo"
    assert by["label"]["signature"] == "label: str"
    assert by["count"]["kind"] == "field" and by["count"]["signature"] == "count: int"


def test_captures_decorators():
    by = _syms()
    assert by["Gizmo"].get("decorators") == ["dataclass"]
    assert by["ready"].get("decorators") == ["property"]
    assert by["spawn"].get("decorators") == ["staticmethod"]
    # un symbole sans décorateur n'a PAS la clé (additif, jsonl lean)
    assert "decorators" not in by["make_counter"]


def test_captures_type_alias():
    by = _syms()
    assert by["Widgetish"]["kind"] == "type" and by["Widgetish"]["scope"] == "module"


def test_async_marked_in_signature():
    by = _syms()
    assert by["fetch_all"]["kind"] == "function"
    assert by["fetch_all"]["signature"].startswith("async fetch_all(")


def test_module_const_still_captured():
    by = _syms()
    assert by["MAX_GIZMOS"]["kind"] == "const" and by["MAX_GIZMOS"]["scope"] == "module"


def test_local_variables_not_emitted():
    # une variable locale non-UPPER dans une fonction ne doit PAS devenir un symbole (bruit)
    src = "def f():\n    tmp = 1\n    return tmp\n"
    names = {s["name"] for s in PythonAstExtractor().extract_file(src, "x.py")}
    assert names == {"f"}
