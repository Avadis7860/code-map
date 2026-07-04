"""Tests P6 — surface de requête & contrat inter-repos.

Verrouille : (1) l'**enveloppe uniforme** (`ok`+`schema_version` sur tout verbe de lecture) et le flag
`--schema-version` de négociation ; (2) la **pagination `where`** (`total`+`offset` → fin de la troncature
silencieuse) ; (3) les **callers transitifs** (maille symbole, calls.jsonl) et les **chemins A→B** ;
(4) le **budget de tokens** de `map`. Fixture partagée : `calls_sample` (chaînes d'appels résolues).
"""
from __future__ import annotations

import json
from pathlib import Path

from codemap import SCHEMA_VERSION, flow, render
from codemap import symbols as symmod
from codemap.cli import main
from codemap.config import Config
from codemap.graph import calls
from codemap.query import where

CS = Path(__file__).parent / "fixtures" / "calls_sample"


def _index(tmp_path: Path) -> Path:
    out = tmp_path / ".codemap"
    symmod.build(CS, out, engines=["python"])
    calls.generate(CS, out, Config())
    return out


# -- enveloppe uniforme & négociation de version ---------------------------------------------------

def test_schema_version_flag(capsys):
    """`codemap --schema-version` imprime la version du contrat et sort (rc 0), sans index."""
    rc = None
    try:
        main(["--schema-version"])
    except SystemExit as exc:
        rc = exc.code
    assert rc in (0, None)
    assert capsys.readouterr().out.strip() == SCHEMA_VERSION


def test_emit_envelope_carries_ok_and_schema_version(tmp_path: Path, capsys):
    """Tout verbe JSON sort rc 0 et porte `ok` + `schema_version` (enveloppe uniforme)."""
    out = _index(tmp_path)
    rc = main(["where", "helper", "--root", str(tmp_path), "--out", str(out)])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True
    assert payload["schema_version"] == SCHEMA_VERSION


def test_okfalse_payload_keeps_its_ok_false(tmp_path: Path, capsys):
    """Un échec logique (paths introuvable) garde `ok:false` malgré le défaut `ok:true` de l'enveloppe."""
    out = _index(tmp_path)
    main(["paths", "nope_a", "nope_b", "--root", str(tmp_path), "--out", str(out)])
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is False
    assert payload["schema_version"] == SCHEMA_VERSION


# -- where : pagination (total + offset) -----------------------------------------------------------

def test_where_reports_total_and_paginates(tmp_path: Path):
    out = _index(tmp_path)
    full = where(out, "helper call", top_k=50)
    total = full["total"]
    assert total >= 2                              # plusieurs matches sur la fixture
    page = where(out, "helper call", top_k=1, offset=0)
    assert page["total"] == total                  # `total` INDÉPENDANT de la fenêtre (fin de troncature)
    assert len(page["results"]) == 1 and page["offset"] == 0
    # la 2e page ne recoupe pas la 1re et reste dans le total
    page2 = where(out, "helper call", top_k=1, offset=1)
    assert page2["offset"] == 1
    if total >= 2:
        assert page2["results"][0] != page["results"][0]


# -- callers --transitive : maille symbole (calls.jsonl) -------------------------------------------

def test_transitive_callers_resolves_and_walks_back(tmp_path: Path):
    out = _index(tmp_path)
    res = flow.transitive_callers(out, "helper")   # pkg/util.py::helper
    assert res["ok"] is True
    assert res["resolved"] == ["pkg/util.py::helper"]
    labels = {c["label"] for c in res["callers"]}
    assert "qualified" in labels                   # app.py::qualified appelle util.helper (import résolu)
    # depths croissants, cible exclue de ses propres callers
    assert all(c["depth"] >= 1 for c in res["callers"])
    assert res["stats"]["count"] == len(res["callers"])


def test_transitive_callers_unknown_symbol(tmp_path: Path):
    res = flow.transitive_callers(_index(tmp_path), "n_existe_pas")
    assert res["ok"] is False and "introuvable" in res["reason"]


def test_transitive_callers_only_resolved_edges(tmp_path: Path):
    """Une arête `indirect` (callee null) n'ouvre pas de remontée : dispatch_inline atteint HANDLERS par un
    saut indirect → il n'apparaît PAS comme caller transitif de local_fn via cette arête."""
    out = _index(tmp_path)
    res = flow.transitive_callers(out, "local_fn")
    labels = {c["label"] for c in res["callers"]}
    assert "direct_call" in labels                 # arête directe local_fn ← direct_call
    assert "dispatch_inline" not in labels         # seulement via indirect (non traversé)


# -- paths A→B : chemin d'appel le plus court ------------------------------------------------------

def test_paths_shortest_direct(tmp_path: Path):
    out = _index(tmp_path)
    res = flow.paths(out, "direct_call", "local_fn")
    assert res["ok"] is True
    ids = [n["label"] for n in res["path"]]
    assert ids[0] == "direct_call" and ids[-1] == "local_fn"
    assert res["stats"]["length"] == 1             # arête directe


def test_paths_no_route(tmp_path: Path):
    out = _index(tmp_path)
    res = flow.paths(out, "local_fn", "direct_call")   # local_fn est une feuille → pas de chemin retour
    assert res["ok"] is False and "aucun chemin" in res["reason"]


def test_paths_unknown_endpoint(tmp_path: Path):
    res = flow.paths(_index(tmp_path), "direct_call", "n_existe_pas")
    assert res["ok"] is False and "introuvable" in res["reason"]


# -- map : budget de tokens ------------------------------------------------------------------------

def test_map_token_budget_truncates_and_signals():
    rows = symmod.load_symbols(_index_for_render())
    full = render.render_map(rows)
    bounded = render.render_map(rows, max_tokens=40)
    assert len(bounded) < len(full)
    assert "budget 40 tokens" in bounded            # troncature SIGNALÉE (jamais silencieuse)


def _index_for_render() -> Path:
    # rendu = pur (liste de symboles) → on réutilise l'index du repo courant, déjà bâti par la suite
    import tempfile

    tmp = Path(tempfile.mkdtemp())
    out = tmp / ".codemap"
    symmod.build(CS, out, engines=["python"])
    return out
