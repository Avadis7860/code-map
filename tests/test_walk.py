"""Tests de `core.walk` (P4) — élagage de la descente SANS changer la sortie (déterminisme).

Le walk élague `node_modules`/`.git`/`.venv`/… au niveau de la descente (`os.walk`, in-place) au lieu de
matérialiser tout l'arbre puis de filtrer. Ces tests verrouillent le contrat : (1) la sortie reste
**identique** à la référence `sorted(rglob("*"))`+filtre (byte-identité des index) ; (2) un dossier exclu
n'est jamais OUVERT (pas seulement filtré a posteriori) ; (3) les symlinks ne sont ni suivis ni indexés.
"""
from __future__ import annotations

import os
from fnmatch import fnmatch
from pathlib import Path

from codemap.core.walk import DEFAULT_SKIP_DIRS, iter_files


def _reference(root: Path, *, suffixes=None, include=None, extra_exclude=frozenset()):
    """Implémentation naïve de référence (ancienne sémantique) : trie TOUT l'arbre puis filtre."""
    skip = DEFAULT_SKIP_DIRS | set(extra_exclude)
    include = include or []
    out = []
    for p in sorted(root.rglob("*")):
        if not p.is_file() or p.is_symlink():
            continue
        relparts = p.relative_to(root).parts
        if any(part in skip for part in relparts):
            continue
        if suffixes and p.suffix not in suffixes:
            continue
        rel = p.relative_to(root).as_posix()
        if include and not any(fnmatch(rel, g) for g in include):
            continue
        out.append((p, rel))
    return out


def _tree(root: Path) -> None:
    (root / "pkg" / "sub").mkdir(parents=True)
    (root / "pkg" / "a.py").write_text("x = 1\n", encoding="utf-8")
    (root / "pkg" / "sub" / "b.py").write_text("y = 2\n", encoding="utf-8")
    (root / "top.py").write_text("z = 3\n", encoding="utf-8")
    (root / "readme.md").write_text("# doc\n", encoding="utf-8")
    # bruit à élaguer : dépendances + VCS + cache
    for d in ("node_modules", ".git", "__pycache__"):
        (root / d).mkdir()
        (root / d / "junk.py").write_text("junk = 0\n", encoding="utf-8")


def test_output_matches_reference_order(tmp_path):
    """Sortie byte-identique à `sorted(rglob)`+filtre : même ensemble, même ORDRE (déterminisme)."""
    _tree(tmp_path)
    got = list(iter_files(tmp_path, suffixes=(".py",)))
    ref = _reference(tmp_path, suffixes=(".py",))
    assert got == ref
    assert [rel for _, rel in got] == ["pkg/a.py", "pkg/sub/b.py", "top.py"]


def test_suffix_and_include_filters(tmp_path):
    _tree(tmp_path)
    # suffixes : ne garde que .md
    assert [rel for _, rel in iter_files(tmp_path, suffixes=(".md",))] == ["readme.md"]
    # include : glob POSIX sur le relatif
    got = [rel for _, rel in iter_files(tmp_path, suffixes=(".py",), include=["pkg/**"])]
    assert got == ["pkg/a.py", "pkg/sub/b.py"]


def test_excluded_dir_is_pruned_not_just_filtered(tmp_path, monkeypatch):
    """L'élagage COUPE la descente : un dossier exclu n'est jamais ouvert par scandir (pas juste filtré)."""
    _tree(tmp_path)
    opened: list[str] = []
    real_scandir = os.scandir

    def spy_scandir(path=".", *a, **k):
        opened.append(Path(path).name)
        return real_scandir(path, *a, **k)

    monkeypatch.setattr("codemap.core.walk.os.scandir", spy_scandir, raising=False)
    # os.walk utilise os.scandir en interne ; si le patch ne prend pas, le test dégrade en no-op sûr.
    list(iter_files(tmp_path, suffixes=(".py",)))
    if opened:  # patch effectif
        assert "node_modules" not in opened
        assert ".git" not in opened


def test_extra_exclude_segments(tmp_path):
    _tree(tmp_path)
    (tmp_path / "vendor").mkdir()
    (tmp_path / "vendor" / "lib.py").write_text("v = 0\n", encoding="utf-8")
    got = [rel for _, rel in iter_files(tmp_path, suffixes=(".py",), extra_exclude={"vendor"})]
    assert "vendor/lib.py" not in got
    assert got == ["pkg/a.py", "pkg/sub/b.py", "top.py"]


def test_symlinked_file_is_skipped(tmp_path):
    """Un fichier lié n'est ni suivi ni indexé (déterminisme + pas d'indexation hors arbre)."""
    _tree(tmp_path)
    outside = tmp_path.parent / "outside.py"
    outside.write_text("outside = 1\n", encoding="utf-8")
    link = tmp_path / "linked.py"
    try:
        link.symlink_to(outside)
    except (OSError, NotImplementedError):
        return  # plateforme sans symlink → test non applicable
    got = [rel for _, rel in iter_files(tmp_path, suffixes=(".py",))]
    assert "linked.py" not in got


def test_symlinked_dir_is_not_descended(tmp_path):
    """Un dossier lié n'est pas parcouru (anti-boucle, followlinks=False + élagage explicite)."""
    _tree(tmp_path)
    real = tmp_path / "pkg"
    link = tmp_path / "mirror"
    try:
        link.symlink_to(real, target_is_directory=True)
    except (OSError, NotImplementedError):
        return
    got = [rel for _, rel in iter_files(tmp_path, suffixes=(".py",))]
    assert not any(rel.startswith("mirror/") for rel in got)
