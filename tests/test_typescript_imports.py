"""Tests de graph/typescript_imports (#9) — résolution alias/relatif/barrel, import type, import()
dynamique, bare ignoré, orphelin, pairing test, fusion py+ts. Le test de dégradation gracieuse passe DANS
TOUS LES CAS ; les assertions d'arêtes sont skippées si l'extra [ts] (tree-sitter) est absent."""
from __future__ import annotations

from pathlib import Path

import pytest

from codemap.config import Config
from codemap.graph import typescript_imports
from codemap.graph.build import generate

TS_GS = Path(__file__).parent / "fixtures" / "ts_graph_sample"

MAIN = "src/app/main.ts"
UTIL = "src/lib/util.ts"
TYPES = "src/lib/types.ts"
INDEX = "src/lib/index.ts"
HELPER = "src/app/helper.ts"
LAZY = "src/app/lazy.ts"
DEAD = "src/lib/dead.ts"
MAIN_TEST = "src/app/main.test.ts"


def _rows(config: Config | None = None) -> dict[str, dict]:
    return {r["path"]: r for r in typescript_imports.build(TS_GS, config or Config())}


def _require_ts() -> None:
    if not typescript_imports.available():
        pytest.skip("extra [ts] absent — tree-sitter non installé")


def test_load_aliases_follows_tsconfig_extends(tmp_path: Path):
    """#P7 : les alias `paths` d'une base partagée arrivent par `extends` (cas courant : le tsconfig repo
    étend une base qui porte baseUrl/paths). Sans suivi de `extends`, `@/*` ne résoudrait pas."""
    (tmp_path / "tsconfig.base.json").write_text(
        '{"compilerOptions":{"baseUrl":".","paths":{"@/*":["src/*"]}}}', encoding="utf-8")
    # le tsconfig repo n'a AUCUN paths propre — tout vient de la base
    (tmp_path / "tsconfig.json").write_text('{"extends":"./tsconfig.base"}', encoding="utf-8")  # sans .json
    aliases = typescript_imports._load_aliases(tmp_path)
    assert ("@/", "", ["src/*"]) in aliases  # prefix "@/", cible "src/*" (base résolue par extends)


def test_graceful_when_unavailable(monkeypatch):
    """tree-sitter indisponible → build() == [] (jamais d'exception, jamais de faux orphelins)."""
    import codemap.engines.typescript_ts as ts_mod

    monkeypatch.setattr(ts_mod, "_PARSERS", {})  # simule lib absente
    assert typescript_imports.available() is False
    assert typescript_imports.build(TS_GS, Config()) == []


def test_relative_and_alias_and_type_and_dynamic_edges():
    """main.ts : relatif (./helper), alias (@/lib/util), import type (@/lib/types), barrel (@/lib→index),
    import() dynamique (./lazy) → 5 arêtes ; `react` + `./style.css` ignorés (hors périmètre)."""
    _require_ts()
    rows = _rows()
    assert rows[MAIN]["imports"] == sorted([HELPER, UTIL, TYPES, INDEX, LAZY])
    assert all(not p.startswith("react") for p in rows[MAIN]["imports"])  # bare ignoré


def test_inverse_edges():
    _require_ts()
    rows = _rows()
    assert MAIN in rows[UTIL]["imported_by"]       # arête directe
    assert INDEX in rows[UTIL]["imported_by"]       # via re-export du barrel
    assert set(rows[INDEX]["imports"]) >= {UTIL, TYPES}
    assert rows[INDEX]["imported_by"] == [MAIN]     # @/lib → index.ts


def test_kind_and_test_pairing():
    _require_ts()
    rows = _rows()
    assert rows[MAIN]["kind"] == "lib"
    assert rows[MAIN_TEST]["kind"] == "test"
    assert rows[MAIN_TEST]["status"] == "exempt"    # un test sans consommateur n'est pas orphelin
    assert rows[MAIN]["test"] == MAIN_TEST           # pairing X.ts ↔ X.test.ts


def test_orphan_detected():
    _require_ts()
    dead = _rows()[DEAD]
    assert dead["is_orphan"] is True
    assert dead["status"] == "orphan"


def test_generate_merges_python_and_typescript(tmp_path: Path):
    """generate(engines=both) → UN scripts.jsonl portant à la fois les .py et les .ts."""
    _require_ts()
    out = tmp_path / ".codemap"
    generate(TS_GS, out, Config(engines="both"))
    paths = {r["path"] for r in _read_jsonl(out / "scripts.jsonl")}
    assert MAIN in paths                       # ligne TS
    assert "tooling/gen.py" in paths           # ligne Python — fusion dans le même fichier
    man = _read_json(out / "scripts.manifest.json")
    assert man["engines"] == ["python", "ts"]
    assert man["ts_available"] is True
    assert MAIN in man["sources"] and "tooling/gen.py" in man["sources"]


def test_generate_deterministic(tmp_path: Path):
    """Deux générations consécutives → scripts.jsonl byte-identique."""
    _require_ts()
    a, b = tmp_path / "a", tmp_path / "b"
    generate(TS_GS, a, Config(engines="both"))
    generate(TS_GS, b, Config(engines="both"))
    assert (a / "scripts.jsonl").read_bytes() == (b / "scripts.jsonl").read_bytes()


def _read_jsonl(path: Path) -> list[dict]:
    import json
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _read_json(path: Path) -> dict:
    import json
    return json.loads(path.read_text(encoding="utf-8"))
