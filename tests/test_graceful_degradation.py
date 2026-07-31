"""dégradation gracieuse — index absent : les verbes de LECTURE rendent un message actionnable
(« lance `codemap build` »), jamais un traceback ni un vide trompeur. Parité docs-map/front-map.

Couvre aussi l'EMPRUNT en worktree : les index dérivés ne sont pas versionnés, `git worktree add` ne les
emporte donc pas — un verbe de lecture emprunte celui du répertoire de travail principal et l'annonce sur
stderr, au lieu de renvoyer « index absent » là où tout le travail se fait."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from codemap import cli
from codemap.core import roots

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


# --- emprunt d'index en worktree liée ---------------------------------------------------------------

def _fake_worktree(tmp_path: Path, name: str = "essai") -> tuple[Path, Path]:
    """Fabrique le layout d'une worktree LIÉE **à la main**, sans aucun binaire git :

        principal/.git/worktrees/<name>/commondir   contient `../..`  → principal/.git
        detachee/.git                               contient `gitdir: <abs>/principal/.git/worktrees/<name>`

    C'est exactement ce qu'écrit `git worktree add` — le tester ainsi garde le cœur stdlib-pur (les tests
    ne dépendent pas de la présence de git, ni de sa version)."""
    principal = tmp_path / "principal"
    detachee = tmp_path / "detachee"
    gitdir = principal / ".git" / "worktrees" / name
    gitdir.mkdir(parents=True)
    (gitdir / "commondir").write_text("../..\n", encoding="utf-8")
    detachee.mkdir()
    (detachee / ".git").write_text(f"gitdir: {gitdir}\n", encoding="utf-8")
    return principal, detachee


def _build_index_at(root: Path, index_dir: Path) -> None:
    """Bâtit un index complet à partir de la fixture de graphe (source réelle, pas un JSONL fabriqué)."""
    from codemap import rollup, symbols
    from codemap.config import Config
    from codemap.graph import build as graph_build

    gs = Path(__file__).parent / "fixtures" / "graph_sample"
    symbols.build(gs, index_dir, engines=["python"])
    graph_build.generate(gs, index_dir, Config())
    rollup.generate(gs, index_dir, Config())


def test_main_worktree_root_resolves_linked_worktree(tmp_path: Path):
    principal, detachee = _fake_worktree(tmp_path)
    assert roots.main_worktree_root(detachee) == principal.resolve()


@pytest.mark.parametrize("wreck", ["repo-normal", "gitfile-illisible", "commondir-absent"], ids=str)
def test_main_worktree_root_is_none_on_anything_unexpected(tmp_path: Path, wreck: str):
    """Fail-soft : aucune racine DEVINÉE. La moindre déviation rend None (l'appelant garde son
    comportement d'origine), plutôt qu'un chemin plausible mais faux."""
    if wreck == "repo-normal":
        (tmp_path / ".git").mkdir()                       # repo classique : `.git` est un RÉPERTOIRE
    elif wreck == "gitfile-illisible":
        (tmp_path / ".git").write_text("ceci n'est pas un gitfile\n", encoding="utf-8")
    else:
        gitdir = tmp_path / "ailleurs"                    # gitfile valide mais sans `commondir`
        gitdir.mkdir()
        (tmp_path / ".git").write_text(f"gitdir: {gitdir}\n", encoding="utf-8")
    assert roots.main_worktree_root(tmp_path) is None


def test_read_verb_borrows_main_index_from_worktree(tmp_path: Path, capsys):
    """LE TROU REFERMÉ : dans une worktree sans index (cas par défaut, les index sont gitignorés), un verbe
    de lecture répond en empruntant l'index du principal — et l'annonce sur stderr."""
    principal, detachee = _fake_worktree(tmp_path)
    _build_index_at(principal, principal / ".codemap")
    assert not (detachee / ".codemap").exists()           # la worktree n'a hérité de rien : c'est le défaut

    rc = cli.main(["where", "helper", "--root", str(detachee)])
    cap = capsys.readouterr()
    assert rc == 0
    assert json.loads(cap.out).get("results")             # avant : `ok:false` → grep à l'aveugle
    assert "emprunté" in cap.err and str(principal) in cap.err   # fraîcheur annoncée, jamais prétendue
    assert "emprunté" not in cap.out                      # le JSON (contrat figé) n'a PAS bougé


def test_borrow_warning_is_emitted_once(tmp_path: Path, capsys):
    """`main()` résout deux fois (garde `needs_index`, puis le handler) : sans la garde de premier appel,
    l'avertissement sortirait en double."""
    principal, detachee = _fake_worktree(tmp_path)
    _build_index_at(principal, principal / ".codemap")

    cli.main(["where", "helper", "--root", str(detachee)])
    assert capsys.readouterr().err.count("emprunté") == 1


@pytest.mark.parametrize("verbe", ["build", "map"])
def test_writing_verbs_never_borrow_in_worktree(tmp_path: Path, capsys, verbe: str):
    """L'anti-régression qui compte : un verbe qui ÉCRIT n'emprunte jamais — il écrirait l'index de la
    feature dans le répertoire principal (corruption silencieuse de celui de `dev`).

    `map` est le piège : son nom ne dit pas qu'il écrit, mais `render.build_repo_map` appelle
    `symbols.build`. Le critère est « le verbe écrit-il dans `index_dir` ? », pas son nom."""
    principal, detachee = _fake_worktree(tmp_path)
    _build_index_at(principal, principal / ".codemap")
    avant = (principal / ".codemap" / "symbols.jsonl").read_bytes()
    (detachee / "module_cobaye.py").write_text("def sonde():\n    return 1\n", encoding="utf-8")

    rc = cli.main([verbe, "--root", str(detachee)])
    capsys.readouterr()
    assert rc == 0
    assert (detachee / ".codemap" / "symbols.jsonl").is_file()          # écrit CHEZ ELLE
    assert (principal / ".codemap" / "symbols.jsonl").read_bytes() == avant   # le principal intact


def test_no_borrow_when_main_has_no_index_either(tmp_path: Path, capsys):
    """Rien à emprunter ⇒ le message honnête d'aujourd'hui, mot pour mot. On ne remplace pas un silence
    par un mensonge."""
    _, detachee = _fake_worktree(tmp_path)
    rc = cli.main(["where", "helper", "--root", str(detachee)])
    cap = capsys.readouterr()
    assert rc == 0
    assert json.loads(cap.out)["ok"] is False
    assert "codemap build" in json.loads(cap.out)["reason"]
    assert cap.err == ""                                  # aucun avertissement : rien n'a été emprunté
