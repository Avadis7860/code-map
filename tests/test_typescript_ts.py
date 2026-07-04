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


def test_symbol_enrichers_p7():
    """#P7 : const non-UPPER (objet/tableau), membres d'enum, namespace + membre, `export default` anonyme,
    re-exports barrel (nommé + aliasé) → tous surfacés comme symboles au bon `kind`/`scope`."""
    ext = TypeScriptExtractor()
    if not ext.available():
        pytest.skip("extra [ts] absent — tree-sitter non installé")
    src = (FIXTURES / "ts_sample" / "enriched.ts").read_text(encoding="utf-8")
    syms = ext.extract_file(src, "ts_sample/enriched.ts")
    by_name = {s["name"]: s for s in syms}
    # const objet/tableau non-UPPER (avant P7 : seuls les UPPER étaient captés)
    assert by_name["settings"]["kind"] == "const" and by_name["order"]["kind"] == "const"
    # enum + ses membres (scope = enum)
    assert by_name["Phase"]["kind"] == "type"
    members = {s["name"]: s for s in syms if s["scope"] == "Phase"}
    assert set(members) == {"Idle", "Running", "Done"} and all(m["kind"] == "field" for m in members.values())
    # namespace + membre (scope = namespace)
    assert by_name["Geo"]["kind"] == "type"
    assert by_name["project"]["kind"] == "function" and by_name["project"]["scope"] == "Geo"
    # export default anonyme → nommé "default"
    assert by_name["default"]["kind"] == "function"
    # re-exports barrel : nommé `reticulate`, aliasé `warp as blink` → nom EXPORTÉ `blink`
    assert by_name["reticulate"]["kind"] == "reexport"
    assert by_name["blink"]["kind"] == "reexport" and "→ ./util" in by_name["blink"]["signature"]


def test_reexports_excluded_from_call_targets():
    """Un `reexport` (pointeur de barrel) n'est PAS une définition : il doit être EXCLU du LUT de résolution
    d'appels (sinon fausse ambiguïté « deux propriétaires de reticulate »)."""
    from codemap.graph.typescript_calls import _Lut
    ext = TypeScriptExtractor()
    if not ext.available():
        pytest.skip("extra [ts] absent")
    src = (FIXTURES / "ts_sample" / "enriched.ts").read_text(encoding="utf-8")
    syms = ext.extract_file(src, "ts_sample/enriched.ts")
    lut = _Lut(syms)
    assert "reticulate" not in lut.module_defs_by_name  # le reexport n'entre pas comme définition
    assert "settings" in lut.module_defs_by_name        # mais un const réel, oui
