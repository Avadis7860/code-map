"""Passe transverse T — durcissement tests & déterminisme (verrouille les invariants tissés dans P1-P7).

Quatre contrats, chacun sans fixture jusqu'ici :
  1. **Déterminisme cross-OS (CRLF)** — le MÊME projet, écrit en `\\r\\n` ou en `\\n`, produit des index
     **byte-identiques** (jsonl + manifests). Verrouille le correctif multi-OS #11 : la lecture
     newline-universel (`Path.read_text`) neutralise `git core.autocrlf` — pas de faux-diff selon l'hôte.
  2. **Contrat CLI** — TOUT verbe de lecture, via `main(argv)`, sort **rc 0** avec un corps JSON portant
     `ok` (bool) + `schema_version` ; l'échec logique reste dans le corps (`ok:false`), jamais dans rc.
     C'est le contrat exact que parse le consommateur cockpit (enveloppe uniforme P6).
  3. **Non-régression de ranking `where`** — sur un corpus au score conçu, l'ordre et le tie-break
     (score ↓, puis fichier, puis ligne) sont épinglés → un changement de pondération casse le test.
  4. **Volume** — l'élagage du walk (P4) tient à l'échelle : un `node_modules` de centaines de fichiers
     n'est ni énuméré ni indexé (invariant de comptage déterministe, pas de wall-clock flaky).
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from codemap import SCHEMA_VERSION, symbols
from codemap.cli import main
from codemap.config import Config
from codemap.core.walk import iter_files
from codemap.graph import build as graph_build
from codemap.graph import calls as graph_calls

# Un mini-projet Python réaliste : import cross-fichier (résolution de callee), appel, closure — de quoi
# exercer les quatre couches d'index (symbols/scripts/calls/rollup) et donc leur déterminisme.
_PROJECT = {
    "app/util.py": (
        "def helper(x):\n"
        "    \"\"\"Le helper partagé.\"\"\"\n"
        "    return x + 1\n"
    ),
    "app/main.py": (
        "from app.util import helper\n"
        "\n"
        "def run(n):\n"
        "    def inner():\n"
        "        return helper(n)\n"
        "    return inner()\n"
    ),
}

_INDEX_FILES = ("symbols.jsonl", "scripts.jsonl", "calls.jsonl",
                "symbols.manifest.json", "scripts.manifest.json", "calls.manifest.json")


def _materialize(root: Path, *, newline: str) -> None:
    """Écrit `_PROJECT` sous `root` avec la terminaison de ligne voulue (en BYTES : pas de re-traduction)."""
    for rel, text in _PROJECT.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(text.replace("\n", newline).encode("utf-8"))


def _build_index(root: Path) -> Path:
    idx = root / ".codemap"
    cfg = Config.load(root)
    symbols.build(root, idx, engines=[cfg.engines], include=cfg.include, exclude=cfg.exclude)
    graph_build.generate(root, idx, cfg)
    graph_calls.generate(root, idx, cfg)
    return idx


# -- 1. déterminisme cross-OS (CRLF ≡ LF) ----------------------------------------------------------

def test_crlf_index_is_byte_identical_to_lf(tmp_path: Path):
    """Le même projet en CRLF et en LF → index byte-identiques (jsonl + manifests). Verrouille #11 :
    aucun faux-diff d'index selon `core.autocrlf` / l'OS de la machine qui construit."""
    lf, crlf = tmp_path / "lf", tmp_path / "crlf"
    _materialize(lf, newline="\n")
    _materialize(crlf, newline="\r\n")
    lf_idx, crlf_idx = _build_index(lf), _build_index(crlf)
    for name in _INDEX_FILES:
        a, b = (lf_idx / name), (crlf_idx / name)
        assert a.is_file() and b.is_file(), f"{name} absent d'un des deux index"
        assert a.read_bytes() == b.read_bytes(), f"{name} diffère entre CRLF et LF (déterminisme rompu)"


def test_index_output_carries_no_carriage_return(tmp_path: Path):
    """Sortie POSIX pure : aucun `\\r` dans les jsonl produits, même à partir d'une source CRLF."""
    idx = _build_index(_crlf_root(tmp_path))
    for name in _INDEX_FILES:
        assert b"\r" not in (idx / name).read_bytes(), f"{name} contient un CR (newline non normalisé)"


def _crlf_root(tmp_path: Path) -> Path:
    root = tmp_path / "src"
    _materialize(root, newline="\r\n")
    return root


# -- 2. contrat CLI : enveloppe uniforme sur TOUT verbe de lecture ---------------------------------

# (argv-après-verbe, sans --root/--out qui sont ajoutés par le harnais) pour chaque verbe de lecture.
_READ_VERBS = [
    ["where", "helper"],
    ["callers", "app/util.py"],
    ["callers", "helper", "--transitive"],
    ["paths", "run", "helper"],
    ["imports", "app/main.py"],
    ["flow", "--list"],
    ["subsystems"],
    ["subsystem", "app"],
]


def _run(argv: list[str], capsys) -> tuple[int, dict]:
    rc = main(argv)
    return rc, json.loads(capsys.readouterr().out)


def _verb_id(v: list[str]) -> str:
    return v[0] + ("-transitive" if "--transitive" in v else "")


@pytest.mark.parametrize("verb", _READ_VERBS, ids=_verb_id)
def test_read_verb_envelope_is_uniform(tmp_path: Path, capsys, verb):
    """Chaque verbe de lecture : rc 0, corps JSON avec `ok` bool + `schema_version` courant. Le cockpit
    parse ce corps quel que soit rc → l'uniformité de l'enveloppe EST le contrat inter-repos."""
    root = tmp_path / "src"
    _materialize(root, newline="\n")
    idx = _build_index(root)
    rc, payload = _run([*verb, "--root", str(root), "--out", str(idx)], capsys)
    assert rc == 0, f"{verb} n'a pas rendu rc 0 (la convention est : succès logique dans le corps)"
    assert isinstance(payload.get("ok"), bool), f"{verb} : `ok` absent ou non-booléen"
    assert payload.get("schema_version") == SCHEMA_VERSION, f"{verb} : schema_version manquant/faux"


@pytest.mark.parametrize("verb", _READ_VERBS, ids=_verb_id)
def test_read_verb_without_index_degrades_cleanly(tmp_path: Path, capsys, verb):
    """Sans index bâti, tout verbe de lecture dégrade proprement : rc 0, `ok:false`, raison actionnable —
    jamais un traceback ni un vide TROMPEUR (read_jsonl rend `[]` sur fichier absent)."""
    empty = tmp_path / "empty"
    empty.mkdir()
    rc, payload = _run([*verb, "--root", str(empty), "--out", str(empty / ".codemap")], capsys)
    assert rc == 0
    assert payload["ok"] is False and "index absent" in payload["reason"]


def test_logical_failure_stays_rc_zero(tmp_path: Path, capsys):
    """Échec logique (chemin A→B inexistant) : `ok:false` dans le corps, mais rc RESTE 0 (convention P6 :
    le consommateur lit `ok`, pas le code de sortie)."""
    root = tmp_path / "src"
    _materialize(root, newline="\n")
    idx = _build_index(root)
    rc, payload = _run(["paths", "helper", "run", "--root", str(root), "--out", str(idx)], capsys)
    assert rc == 0 and payload["ok"] is False


# -- 3. non-régression de ranking `where` ----------------------------------------------------------

# Corpus au score CONÇU pour la requête « parse config file » (3 tokens) : couverture pondérée + bonus nom.
_RANK_PROJECT = {
    "rank/mod.py": (
        "def parse_config_file(path):\n"           # nom={parse,config,file} → couverture 3/3, bonus max → 1.0
        "    return path\n"
        "\n"
        "def parse_config(path):\n"                # nom={parse,config}, lead couvre file → cov 3/3, bonus 2/3
        "    \"\"\"Reads config file.\"\"\"\n"
        "    return path\n"
        "\n"
        "def parse(data):\n"                        # nom={parse}, lead couvre config → cov 2/3, bonus 1/3
        "    \"\"\"Handle config.\"\"\"\n"
        "    return data\n"
        "\n"
        "def reader(p):\n"                          # nom={reader}, lead couvre file → cov 1/3, bonus 0
        "    \"\"\"Open file.\"\"\"\n"
        "    return p\n"
        "\n"
        "def unrelated(q):\n"                       # aucun token → score 0 → hors résultats
        "    \"\"\"Nothing here.\"\"\"\n"
        "    return q\n"
    ),
}


def test_where_ranking_order_is_pinned(tmp_path: Path):
    """L'ordre de ranking est déterministe et strictement décroissant en score ; le corpus zéro-score est
    exclu. Épingle la pondération de `_score` (couverture 0.7 + bonus nom 0.3) — un changement la casse."""
    root = tmp_path / "rank"
    for rel, text in _RANK_PROJECT.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    idx = _build_index(root)
    from codemap.query import where
    res = where(idx, "parse config file", top_k=10)
    names = [r["name"] for r in res["results"]]
    assert names == ["parse_config_file", "parse_config", "parse", "reader"]
    assert "unrelated" not in names                       # score 0 → jamais dans la fenêtre
    scores = [r["score"] for r in res["results"]]
    assert scores == sorted(scores, reverse=True)         # monotone décroissant
    assert res["results"][0]["score"] == 1.0              # match plein = plafond
    assert res["total"] == 4                              # 4 symboles au score > 0 (unrelated exclu)


def test_where_tiebreak_is_file_then_line(tmp_path: Path):
    """À score égal, le tie-break est (fichier, ligne) — ordre TOTAL déterministe, pas dépendant de l'ordre
    d'insertion. Deux `widget` de score 1.0 dans deux fichiers → l'alphabétiquement premier gagne."""
    root = tmp_path / "tie"
    (root / "a_mod.py").parent.mkdir(parents=True, exist_ok=True)
    (root / "a_mod.py").write_text("def widget():\n    return 1\n", encoding="utf-8")
    (root / "b_mod.py").write_text("def widget():\n    return 2\n", encoding="utf-8")
    idx = _build_index(root)
    from codemap.query import where
    res = where(idx, "widget", top_k=10)
    files = [r["file"] for r in res["results"] if r["name"] == "widget"]
    assert files == ["a_mod.py", "b_mod.py"]              # score égal → tri par fichier


# -- 4. volume : l'élagage du walk tient à l'échelle -----------------------------------------------

def test_walk_pruning_holds_at_volume(tmp_path: Path):
    """Un `node_modules` de 300 fichiers n'est ni énuméré ni indexé : le walk élague à la descente, donc
    le coût ne dépend PAS de la taille du sous-arbre exclu (invariant de comptage, pas de wall-clock)."""
    root = tmp_path / "big"
    (root / "src").mkdir(parents=True)
    for i in range(3):
        (root / "src" / f"m{i}.py").write_text(f"def f{i}():\n    return {i}\n", encoding="utf-8")
    nm = root / "node_modules" / "pkg" / "dist"
    nm.mkdir(parents=True)
    for i in range(300):
        (nm / f"chunk{i}.py").write_text(f"junk = {i}\n", encoding="utf-8")
    got = [rel for _, rel in iter_files(root, suffixes=(".py",))]
    assert got == ["src/m0.py", "src/m1.py", "src/m2.py"]   # SEULS les sources — node_modules élagué en masse


def test_build_ignores_volume_subtree(tmp_path: Path):
    """Bout-en-bout : un build sur le même repo n'indexe que les 3 sources (le sous-arbre volumineux exclu
    ne pollue ni symbols.jsonl ni le rollup)."""
    root = tmp_path / "big2"
    (root / "src").mkdir(parents=True)
    for i in range(3):
        (root / "src" / f"m{i}.py").write_text(f"def f{i}():\n    return {i}\n", encoding="utf-8")
    nm = root / "node_modules"
    nm.mkdir()
    for i in range(300):
        (nm / f"chunk{i}.py").write_text(f"junk = {i}\n", encoding="utf-8")
    idx = _build_index(root)
    files = {json.loads(x)["file"] for x in (idx / "symbols.jsonl").read_text(encoding="utf-8").splitlines()}
    assert files == {"src/m0.py", "src/m1.py", "src/m2.py"}
    assert not any("node_modules" in f for f in files)
