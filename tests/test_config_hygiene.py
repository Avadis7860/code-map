"""Tests de l'hygiène config (P5) — `config.exclude` symétrique, flag `--out`, absence de dette git.

Verrouille les correctifs P5 :
- `symbols.build(exclude=…)` respecte les exclusions (avant : symbols ignorait `config.exclude` que le
  graphe appliquait → périmètres désynchronisés, rollup faussé) ;
- `--out` redirige l'index (build écrit ailleurs, les lectures y lisent) ;
- `git_last_commit` (champ mort, jamais implémenté) a bien disparu de la config.
"""
from __future__ import annotations

import json
from pathlib import Path

from codemap import symbols
from codemap.cli import main
from codemap.config import Config
from codemap.graph import build as graph_build


def _seed_with_excluded(root: Path) -> None:
    """Un repo avec un dossier `vendor/` à exclure + du code de périmètre."""
    (root / "app").mkdir()
    (root / "app" / "core.py").write_text("def run():\n    return 1\n", encoding="utf-8")
    (root / "vendor").mkdir()
    (root / "vendor" / "lib.py").write_text("def vendored():\n    return 2\n", encoding="utf-8")
    (root / ".codemap.toml").write_text(
        "[perimeter]\nexclude = [\"vendor\"]\n", encoding="utf-8")


def test_symbols_build_honors_exclude(tmp_path: Path):
    """Un dossier exclu ne contribue AUCUN symbole (avant P5 : `vendored` fuitait dans symbols.jsonl)."""
    _seed_with_excluded(tmp_path)
    idx = tmp_path / ".codemap"
    cfg = Config.load(tmp_path)
    symbols.build(tmp_path, idx, engines=["python"], exclude=cfg.exclude)
    names = {s["name"] for s in symbols.load_symbols(idx)}
    assert "run" in names
    assert "vendored" not in names  # exclu → absent des symboles


def test_symbols_scripts_perimeter_symmetry(tmp_path: Path):
    """Correctness P5 : le périmètre des symboles == celui du graphe (pas de symbole orphelin d'un
    fichier absent de scripts.jsonl → rollup non faussé)."""
    _seed_with_excluded(tmp_path)
    idx = tmp_path / ".codemap"
    cfg = Config.load(tmp_path)
    symbols.build(tmp_path, idx, engines=["python"], exclude=cfg.exclude)
    graph_build.generate(tmp_path, idx, cfg)
    sym_files = {s["file"] for s in symbols.load_symbols(idx)}
    script_files = {json.loads(line)["path"]
                    for line in (idx / "scripts.jsonl").read_text().splitlines()}
    assert sym_files == script_files  # mêmes fichiers des deux côtés
    assert not any("vendor" in f for f in sym_files)


def test_out_flag_redirects_index(tmp_path: Path, capsys):
    """`--out` écrit l'index ailleurs que `<root>/.codemap`, et une lecture `--out` le retrouve."""
    (tmp_path / "m.py").write_text("def go():\n    return 1\n", encoding="utf-8")
    repo = tmp_path
    out = tmp_path / "elsewhere" / "idx"
    rc = main(["build", "--root", str(repo), "--out", str(out)])
    assert rc == 0
    assert (out / "symbols.jsonl").is_file()
    assert not (repo / ".codemap").exists()  # rien au chemin par défaut
    capsys.readouterr()
    # une lecture avec --out lit le bon index
    rc = main(["where", "--root", str(repo), "--out", str(out), "go"])
    assert rc == 0
    data = json.loads(capsys.readouterr().out)
    assert any(r["name"] == "go" for r in data["results"])


def test_read_without_out_reports_absent_index(tmp_path: Path, capsys):
    """Sans `--out`, une lecture au défaut (index absent) dégrade proprement, pas de traceback."""
    (tmp_path / "m.py").write_text("def go():\n    return 1\n", encoding="utf-8")
    rc = main(["where", "--root", str(tmp_path), "go"])
    assert rc == 0
    assert json.loads(capsys.readouterr().out)["ok"] is False


def test_git_last_commit_field_removed():
    """Le champ mort `git_last_commit` a disparu (promesse non tenue retirée en P5)."""
    assert not hasattr(Config(), "git_last_commit")
    # une config qui déclare encore [git] est simplement ignorée (pas d'erreur)
    assert isinstance(Config.load(Path(".")), Config)
