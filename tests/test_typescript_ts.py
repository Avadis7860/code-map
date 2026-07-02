"""Tests de engines/typescript_ts (tree-sitter-ts-v1) — extraction + dégradation gracieuse.

Le test d'extraction est skippé proprement si l'extra [ts] est absent ; le test de dégradation, lui,
doit passer DANS TOUS LES CAS (c'est la garantie best-effort)."""
from __future__ import annotations

from pathlib import Path

import pytest

from codemap.engines.typescript_ts import TypeScriptExtractor

FIXTURES = Path(__file__).parent / "fixtures"


def test_graceful_when_unavailable(monkeypatch):
    """tree-sitter indisponible → available() False ET extract_file == [] (jamais d'exception)."""
    import codemap.engines.typescript_ts as mod

    monkeypatch.setattr(mod, "_PARSERS", {})  # simule lib absente
    ext = TypeScriptExtractor()
    assert ext.available() is False
    assert ext.extract_file("export const X = 1;", "x.ts") == []


def test_extraction_when_available():
    ext = TypeScriptExtractor()
    if not ext.available():
        pytest.skip("extra [ts] absent — tree-sitter non installé")
    src = (FIXTURES / "ts_sample" / "widget.ts").read_text(encoding="utf-8")
    by_name = {s["name"]: s for s in ext.extract_file(src, "ts_sample/widget.ts")}
    assert set(by_name) >= {"GADGET_LIMIT", "Sprocket", "spin", "assemble"}
    assert by_name["GADGET_LIMIT"]["kind"] == "const"
    assert by_name["Sprocket"]["kind"] == "class"
    assert by_name["spin"]["kind"] == "method"
    assert by_name["spin"]["scope"] == "Sprocket"
    assert by_name["assemble"]["kind"] == "function"
    assert all(s["lang"] == "typescript" for s in by_name.values())
