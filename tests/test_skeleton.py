"""Fumée du squelette : le package s'importe et le CLI se câble (avant tout port de logique).

Ces tests garantissent que la STRUCTURE tient (imports, parser, socle core) pendant qu'on porte les
couches une par une. Ils seront complétés par les vrais tests de correction au fur et à mesure.
"""
from __future__ import annotations

from pathlib import Path

import pytest


def test_package_imports():
    import codemap

    assert codemap.__version__


def test_cli_parser_builds_and_lists_subcommands():
    from codemap.cli import build_parser

    parser = build_parser()
    # Les sous-commandes attendues sont câblées.
    subactions = [a for a in parser._actions if a.dest == "cmd"]
    assert subactions, "aucune sous-commande câblée"
    choices = set(subactions[0].choices)
    assert {"build", "map", "where", "callers", "imports", "subsystems", "subsystem"} <= choices


def test_core_socle_is_functional(tmp_path: Path):
    """Le socle core/ est porté (pas un stub) : hashing, jsonl, roots doivent marcher."""
    from codemap.core import hashing, jsonl, roots

    assert hashing.sha_text("abc") == hashing.sha_text("abc")
    assert hashing.sha_text("abc") != hashing.sha_text("abd")

    p = tmp_path / "x.jsonl"
    n = jsonl.write_jsonl(p, [{"a": 1}, {"b": "é"}])
    assert n == 2
    assert jsonl.read_jsonl(p) == [{"a": 1}, {"b": "é"}]

    # roots : un dossier avec .git est reconnu comme racine.
    (tmp_path / ".git").mkdir()
    assert roots.project_root(start=tmp_path) == tmp_path.resolve()


@pytest.mark.parametrize("layer", ["symbols", "rollup", "render", "query"])
def test_higher_layers_are_stubbed_pending_port(layer: str):
    """Les couches hautes existent et s'importent, même si leur logique n'est pas encore portée."""
    mod = __import__(f"codemap.{layer}", fromlist=["_"])
    assert mod is not None
