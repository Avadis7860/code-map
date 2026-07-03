"""dégradation gracieuse — index absent : les verbes de LECTURE rendent un message actionnable
(« lance `codemap build` »), jamais un traceback ni un vide trompeur. Parité docs-map/front-map."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from codemap import cli

READ_CMDS = [
    ["where", "helper"],
    ["callers", "a/util.py"],
    ["imports", "b/main.py"],
    ["subsystems"],
    ["subsystem", "a"],
]


@pytest.mark.parametrize("argv", READ_CMDS, ids=[c[0] for c in READ_CMDS])
def test_read_verbs_degrade_when_index_absent(tmp_path: Path, capsys, argv):
    # tmp_path n'a AUCUN .codemap/ — l'index n'a jamais été bâti.
    rc = cli.main([*argv, "--root", str(tmp_path)])       # ne doit PAS lever (avant : traceback sur `where`)
    out = json.loads(capsys.readouterr().out)             # sortie JSON propre, pas un traceback
    assert rc == 0
    assert out["ok"] is False
    assert "codemap build" in out["reason"]               # message actionnable, nomme la commande de sortie


def test_where_works_once_index_built(tmp_path: Path, capsys):
    # Contrôle positif : une fois l'index bâti, le même verbe répond normalement (garde non intrusive).
    from codemap import rollup, symbols
    from codemap.config import Config
    from codemap.graph import build as graph_build

    gs = Path(__file__).parent / "fixtures" / "graph_sample"
    idx = tmp_path / ".codemap"
    symbols.build(gs, idx, engines=["python"])
    graph_build.generate(gs, idx, Config())
    rollup.generate(gs, idx, Config())

    rc = cli.main(["where", "helper", "--root", str(tmp_path)])
    out = json.loads(capsys.readouterr().out)
    assert rc == 0
    assert out.get("results")                             # la garde laisse passer quand l'index existe
