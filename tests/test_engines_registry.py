"""Tests de engines/__init__ — registre + détection + résolution."""
from __future__ import annotations

from pathlib import Path

from codemap.engines import detect_engines, registry, resolve_engines

FIXTURES = Path(__file__).parent / "fixtures"


def test_registry_has_both_engines():
    reg = registry()
    assert set(reg) == {"python", "ts"}
    assert reg["python"].engine == "ast-py-v1"
    assert reg["ts"].engine == "tree-sitter-ts-v1"


def test_detect_on_fixtures():
    # fixtures/ contient py_sample/*.py ET ts_sample/*.ts → les deux détectés, ordre stable.
    got = detect_engines(FIXTURES)
    assert got == ["python", "ts"]


def test_detect_python_only(tmp_path: Path):
    (tmp_path / "a.py").write_text("x = 1\n")
    assert detect_engines(tmp_path) == ["python"]


def test_resolve_variants(tmp_path: Path):
    (tmp_path / "a.py").write_text("x = 1\n")
    assert resolve_engines(tmp_path, "auto") == ["python"]
    assert resolve_engines(tmp_path, "both") == ["python", "ts"]
    assert resolve_engines(tmp_path, "ts") == ["ts"]
    # auto sur un dossier vide → défaut python
    assert resolve_engines(tmp_path / "nope", "auto") == ["python"]
