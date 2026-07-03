"""Tests du cache de parse (`core.pyast`) — mémoïsation par contenu + parse-once de bout en bout."""
from __future__ import annotations

import ast
from pathlib import Path

from codemap.config import Config
from codemap.core import pyast
from codemap.graph import build as graph_build
from codemap.graph import calls as graph_calls

FIXTURES = Path(__file__).parent / "fixtures"


def test_parse_cached_memoizes_by_content():
    pyast.clear_cache()
    src = "x = 1\n"
    a = pyast.parse_cached(src)
    b = pyast.parse_cached(src)
    assert a is b  # même contenu → même arbre (mémoïsé), pas re-parsé


def test_parse_cached_syntax_error_is_none_and_cached():
    pyast.clear_cache()
    assert pyast.parse_cached("def (:\n") is None  # best-effort, jamais d'exception
    assert pyast.parse_cached("def (:\n") is None  # None mémoïsé (sentinelle _MISS distingue absent)


def test_clear_cache_resets():
    pyast.clear_cache()
    a = pyast.parse_cached("y = 2\n")
    pyast.clear_cache()
    b = pyast.parse_cached("y = 2\n")
    assert a is not b  # après vidage, re-parse


def test_build_parses_each_file_once(monkeypatch, tmp_path):
    """Sur un build complet (symbols → graph → calls → entrypoints), chaque fichier n'est `ast.parse`é
    qu'UNE fois grâce au cache — fin des 4-5× re-parse."""
    # symbols.build + graph + calls partagent le cache ; on compte les vrais appels à ast.parse.
    calls_count = {"n": 0}
    real_parse = ast.parse

    def counting_parse(src, *a, **k):
        calls_count["n"] += 1
        return real_parse(src, *a, **k)

    monkeypatch.setattr(pyast.ast, "parse", counting_parse)
    pyast.clear_cache()

    # 2 fichiers python dans un périmètre jetable
    (tmp_path / "a.py").write_text("from b import helper\n\ndef run():\n    return helper()\n",
                                   encoding="utf-8")
    (tmp_path / "b.py").write_text("def helper():\n    return 1\n", encoding="utf-8")
    out = tmp_path / ".codemap"
    cfg = Config.load(tmp_path)

    from codemap import symbols
    symbols.build(tmp_path, out, engines=["python"])
    graph_build.generate(tmp_path, out, cfg)
    graph_calls.generate(tmp_path, out, cfg)

    # 2 fichiers uniques → 2 parses exactement (symbols, imports, str-literals, calls, entrypoints partagent)
    assert calls_count["n"] == 2, f"attendu 2 parses (1/fichier), obtenu {calls_count['n']}"
