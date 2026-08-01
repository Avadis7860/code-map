"""Tests du verbe `check` — l'auto-diagnostic de l'index local (parité avec docs-map / front-map).

Ce que ces tests verrouillent, et qui ne l'est nulle part ailleurs :
- `check` **sait rougir** : un diagnostic qui ne distingue pas frais de périmé n'est pas un diagnostic ;
- il couvre **exactement** le périmètre de `build` — sinon il rendrait un verdict sur un autre jeu de
  fichiers que l'index, un faux vert par construction ;
- il diagnostique l'index **local** sans jamais l'emprunter au répertoire principal (le faux vert le plus
  coûteux : « tu n'as pas d'index ici » deviendrait un verdict vert sur l'index d'un autre).
"""
from __future__ import annotations

import json
from pathlib import Path

from codemap import query, symbols
from codemap.cli import main
from codemap.config import Config


def _seed(root: Path) -> None:
    (root / "app").mkdir()
    (root / "app" / "core.py").write_text("def run():\n    return 1\n", encoding="utf-8")
    (root / "app" / "util.py").write_text("def helper():\n    return 2\n", encoding="utf-8")


def _build(root: Path) -> Path:
    index_dir = root / ".codemap"
    symbols.build(root, index_dir, engines=["auto"])
    return index_dir


def test_index_absent_est_dit_honnetement(tmp_path: Path):
    """Jamais un vide trompeur : `ok:false` + le remède nommé."""
    _seed(tmp_path)
    res = query.check(tmp_path / ".codemap", tmp_path, Config())
    assert res["ok"] is False
    assert "index absent" in res["reason"]
    assert "codemap build" in res["reason"]


def test_index_frais_est_vert(tmp_path: Path):
    _seed(tmp_path)
    index_dir = _build(tmp_path)
    res = query.check(index_dir, tmp_path, Config())
    assert res["ok"] is True, res
    assert res["files"] == 2
    assert "stale" not in res and "added" not in res and "removed" not in res


def test_fichier_modifie_est_nomme_en_stale(tmp_path: Path):
    """LE cas qui compte : `check` doit dire QUEL fichier a bougé, pas seulement « pas frais »."""
    _seed(tmp_path)
    index_dir = _build(tmp_path)
    (tmp_path / "app" / "core.py").write_text("def run():\n    return 42\n", encoding="utf-8")
    res = query.check(index_dir, tmp_path, Config())
    assert res["ok"] is False
    assert res["stale"] == ["app/core.py"]


def test_fichier_ajoute_et_fichier_supprime_sont_distingues(tmp_path: Path):
    """`added` et `removed` ne sont pas `stale` : trois causes, remèdes identiques mais diagnostic honnête."""
    _seed(tmp_path)
    index_dir = _build(tmp_path)
    (tmp_path / "app" / "util.py").unlink()
    (tmp_path / "app" / "neuf.py").write_text("def neuf():\n    return 3\n", encoding="utf-8")
    res = query.check(index_dir, tmp_path, Config())
    assert res["ok"] is False
    assert res["removed"] == ["app/util.py"]
    assert res["added"] == ["app/neuf.py"]
    assert "stale" not in res


def test_contrat_perime_est_signale_meme_si_les_sources_n_ont_pas_bouge(tmp_path: Path):
    """R2 : au bump de schéma, les symboles réutilisés par hash seraient PÉRIMÉS — sources bougées ou non."""
    _seed(tmp_path)
    index_dir = _build(tmp_path)
    man_path = index_dir / "symbols.manifest.json"
    man = json.loads(man_path.read_text(encoding="utf-8"))
    man["schema_version"] = "0.0.1-ancien"
    man_path.write_text(json.dumps(man), encoding="utf-8")
    res = query.check(index_dir, tmp_path, Config())
    assert res["ok"] is False
    assert "contrat" in res["reason"]


def test_manifest_illisible_ne_leve_pas(tmp_path: Path):
    _seed(tmp_path)
    index_dir = _build(tmp_path)
    (index_dir / "symbols.manifest.json").write_text("{pas du json", encoding="utf-8")
    res = query.check(index_dir, tmp_path, Config())
    assert res["ok"] is False
    assert "illisible" in res["reason"]


def test_rollup_en_retard_est_signale(tmp_path: Path):
    """Les verbes d'altitude (`subsystems`) lisent `code-map.jsonl` : en retard, ils MENTENT sans le dire."""
    _seed(tmp_path)
    index_dir = _build(tmp_path)
    (index_dir / "code-map.manifest.json").write_text(
        json.dumps({"sources": {"symbols.jsonl": "sha-perime", "scripts.jsonl": ""}}), encoding="utf-8")
    res = query.check(index_dir, tmp_path, Config())
    assert res["ok"] is False
    assert "rollup" in res["reason"]


def test_check_couvre_exactement_le_perimetre_de_build(tmp_path: Path):
    """L'anti-faux-vert structurel : `check` et `build` énumèrent le MÊME jeu, `exclude` compris."""
    _seed(tmp_path)
    (tmp_path / "vendor").mkdir()
    (tmp_path / "vendor" / "lib.py").write_text("def vendored():\n    return 9\n", encoding="utf-8")
    (tmp_path / ".codemap.toml").write_text("[perimeter]\nexclude = [\"vendor\"]\n", encoding="utf-8")
    cfg = Config.load(tmp_path)
    index_dir = tmp_path / ".codemap"
    man = symbols.build(tmp_path, index_dir, engines=[cfg.engines], include=cfg.include,
                        exclude=cfg.exclude)
    _keys, _avail, cur = symbols.source_state(tmp_path, engines=[cfg.engines], include=cfg.include,
                                              exclude=cfg.exclude)
    assert set(cur) == set(man["file_hashes"])
    assert "vendor/lib.py" not in cur
    assert query.check(index_dir, tmp_path, cfg)["ok"] is True


def test_check_ne_juge_que_l_index_local_jamais_celui_du_principal(tmp_path: Path, monkeypatch, capsys):
    """Anti-emprunt : dans une worktree sans index, `check` dit « absent » — il n'hérite pas d'un vert."""
    principal = tmp_path / "principal"
    principal.mkdir()
    _seed(principal)
    _build(principal)
    worktree = tmp_path / "worktree"
    worktree.mkdir()
    _seed(worktree)
    monkeypatch.setattr("codemap.core.roots.main_worktree_root", lambda _root: principal)
    rc = main(["check", "--root", str(worktree)])
    out = json.loads(capsys.readouterr().out)
    assert rc == 1
    assert out["ok"] is False
    assert "index absent" in out["reason"]


def test_cli_rend_0_si_frais_1_sinon(tmp_path: Path, capsys):
    """Parité de code de retour avec `docsmap check` / `frontmap check` — un shell peut brancher dessus."""
    _seed(tmp_path)
    _build(tmp_path)
    assert main(["check", "--root", str(tmp_path)]) == 0
    capsys.readouterr()
    (tmp_path / "app" / "core.py").write_text("def run():\n    return 7\n", encoding="utf-8")
    assert main(["check", "--root", str(tmp_path)]) == 1
    assert json.loads(capsys.readouterr().out)["stale"] == ["app/core.py"]
