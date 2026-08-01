"""Tests du signal de péremption aux verbes de LECTURE — « cet index a-t-il prévenu ? ».

Distinct de `test_check.py`, qui prouve que le verbe `check` sait rougir *quand on le tape*. Le défaut
mesuré le 2026-08-01 est ailleurs : **personne ne le tape avant une question**. Les agents lisent par
`where`/`subsystem`/`callers`, et ces verbes servaient des adresses fausses avec l'autorité d'un index et
**0 octet sur stderr**. Spécimen réel : dans `task-map`, `codemap where` rendait 3 lignes fausses sur 16
pour `src/taskmap/graph.py` (+9 chacune) en répondant `"ok": true`.

Ce que ces tests verrouillent, et qui ne l'est nulle part ailleurs :
- une lecture sur index périmé **écrit sur stderr**, et stdout reste **strictement** le contrat JSON ;
- l'avertissement sort **une fois** par invocation, pas une par verbe traversé ;
- un index **emprunté** au répertoire principal ne déclenche PAS le signal (sinon tout le diff d'une
  worktree serait « périmé », par-dessus un avertissement qui dit déjà exactement cela) ;
- le cap de la liste **s'annonce** (invariant maison : jamais de cap silencieux).
"""
from __future__ import annotations

import json
from pathlib import Path

from codemap import symbols
from codemap.cli import main


def _seed(root: Path, n: int = 2) -> None:
    (root / "app").mkdir()
    for i in range(n):
        (root / "app" / f"mod{i}.py").write_text(f"def f{i}():\n    return {i}\n", encoding="utf-8")


def _build(root: Path) -> Path:
    index_dir = root / ".codemap"
    symbols.build(root, index_dir, engines=["auto"])
    return index_dir


def test_une_lecture_sur_index_frais_ne_dit_rien(tmp_path: Path, capsys):
    """Le silence est le cas normal — un signal qui parle tout le temps devient du bruit qu'on fait taire."""
    _seed(tmp_path)
    _build(tmp_path)
    main(["where", "f0", "--root", str(tmp_path)])
    assert capsys.readouterr().err == ""


def test_une_lecture_sur_index_perime_AVERTIT(tmp_path: Path, capsys):
    """LE test du défaut du 2026-08-01 : la même commande, le même vert, et pas un mot."""
    _seed(tmp_path)
    _build(tmp_path)
    (tmp_path / "app" / "mod0.py").write_text("import os\n\n\ndef f0():\n    return os\n", encoding="utf-8")
    main(["where", "f0", "--root", str(tmp_path)])
    err = capsys.readouterr().err
    assert "index périmé" in err
    assert "app/mod0.py" in err
    assert "codemap build" in err


def test_stdout_reste_strictement_le_contrat_json(tmp_path: Path, capsys):
    """Le canal est la décision porteuse : l'enveloppe JSON est un contrat inter-consommateurs (le cockpit
    l'appelle en boîte noire). Un champ de plus = un bump = un rebuild d'index partout."""
    _seed(tmp_path)
    _build(tmp_path)
    (tmp_path / "app" / "mod1.py").write_text("def f1():\n    return 99\n", encoding="utf-8")
    main(["where", "f1", "--root", str(tmp_path)])
    cap = capsys.readouterr()
    assert cap.err, "le test ne prouve rien si l'index n'est pas périmé"
    payload = json.loads(cap.out)                      # lève si stderr avait fui dans stdout
    assert "stale" not in payload and "warning" not in payload


def test_un_fichier_jamais_indexe_est_signale_comme_tel(tmp_path: Path, capsys):
    """`∅` (jamais indexé) ≠ `≠` (modifié) : le premier n'apparaît dans AUCUN hit. Restreindre le signal
    aux fichiers cités serait muet là où le silence est le plus dangereux — le vide confiant."""
    _seed(tmp_path)
    _build(tmp_path)
    (tmp_path / "app" / "neuf.py").write_text("def tout_neuf():\n    return 1\n", encoding="utf-8")
    main(["subsystems", "--root", str(tmp_path)])
    err = capsys.readouterr().err
    assert "∅" in err
    assert "app/neuf.py" in err


def test_le_cap_de_la_liste_s_annonce(tmp_path: Path, capsys):
    """Invariant maison : jamais de cap silencieux. 8 fichiers périmés, 5 nommés, le reste COMPTÉ."""
    _seed(tmp_path, n=8)
    _build(tmp_path)
    for i in range(8):
        (tmp_path / "app" / f"mod{i}.py").write_text(f"def f{i}():\n    return {i + 100}\n", encoding="utf-8")
    main(["where", "f0", "--root", str(tmp_path)])
    err = capsys.readouterr().err
    assert "8 modifié(s)" in err
    assert "+3 autre(s)" in err


def test_l_avertissement_sort_UNE_fois_par_invocation(tmp_path: Path, capsys):
    """Point d'appel unique dans `main()`, pas un câblage verbe par verbe : le second dériverait au
    prochain verbe ajouté, et doublerait le message sur les verbes qui re-résolvent."""
    _seed(tmp_path)
    _build(tmp_path)
    (tmp_path / "app" / "mod0.py").write_text("def f0():\n    return 42\n", encoding="utf-8")
    main(["where", "f0", "--root", str(tmp_path)])
    assert capsys.readouterr().err.count("index périmé") == 1


def test_un_index_EMPRUNTE_ne_declenche_pas_le_signal(tmp_path: Path, monkeypatch, capsys):
    """Une worktree lit l'index du principal : hacher SON code contre CE manifest rendrait tout le diff de
    la feature « périmé », par-dessus un `⚠ index emprunté` qui dit déjà exactement cela."""
    principal = tmp_path / "principal"
    principal.mkdir()
    _seed(principal)
    _build(principal)
    worktree = tmp_path / "worktree"
    worktree.mkdir()
    _seed(worktree)
    (worktree / "app" / "feature.py").write_text("def neuve():\n    return 1\n", encoding="utf-8")
    monkeypatch.setattr("codemap.core.roots.main_worktree_root", lambda _root: principal)
    main(["where", "f0", "--root", str(worktree)])
    err = capsys.readouterr().err
    assert "index emprunté" in err
    assert "index périmé" not in err


def test_index_absent_dit_absent_et_pas_perime(tmp_path: Path, capsys):
    """Deux verdicts distincts pour deux situations distinctes : « pas d'index » est déjà rendu sur stdout
    par la garde `needs_index`, l'empiler d'un « périmé » embrouillerait le remède."""
    _seed(tmp_path)
    rc = main(["where", "f0", "--root", str(tmp_path)])
    cap = capsys.readouterr()
    assert rc == 0
    assert "index absent" in json.loads(cap.out)["reason"]
    assert "index périmé" not in cap.err
