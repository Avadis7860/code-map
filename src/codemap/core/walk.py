"""walk — parcours de fichiers avec exclusions + filtre d'inclusion (socle partagé).

Correctif #10 : le vault avait deux `_iter_*` divergents (symindex/tsindex) mélangeant `Path.match()`
et `startswith()`. Ici, une **seule** sémantique documentée, réutilisée par tous les moteurs.

Sémantique d'inclusion : `include` = liste de globs POSIX évalués sur le chemin RELATIF. Un chemin est
gardé s'il matche au moins un glob (via `fnmatch` sur la forme POSIX). `include` vide = tout garder.
`extra_exclude` = segments de répertoire exclus EN PLUS des défauts.
"""
from __future__ import annotations

from collections.abc import Iterator
from fnmatch import fnmatch
from pathlib import Path

# Répertoires jamais indexés (dérivés, dépendances, caches).
DEFAULT_SKIP_DIRS = frozenset({
    ".git", ".venv", "venv", "__pycache__", "node_modules", ".cache",
    ".mypy_cache", ".pytest_cache", ".ruff_cache", "dist", "build", ".codemap",
})


def iter_files(
    root: Path,
    *,
    suffixes: tuple[str, ...] | None = None,
    include: list[str] | None = None,
    extra_exclude: frozenset[str] | set[str] = frozenset(),
) -> Iterator[tuple[Path, str]]:
    """Itère `(chemin_absolu, chemin_relatif_posix)` sous `root`.

    - `suffixes` : ne garder que ces extensions (ex. `(".py",)`), ou tout si `None`.
    - `include` : globs POSIX d'inclusion (voir sémantique du module) ; vide = tout.
    - `extra_exclude` : segments de répertoire exclus en plus de `DEFAULT_SKIP_DIRS`.
    """
    root = Path(root)
    skip = DEFAULT_SKIP_DIRS | set(extra_exclude)
    include = include or []
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        relparts = p.relative_to(root).parts
        if any(part in skip for part in relparts):
            continue
        if suffixes and p.suffix not in suffixes:
            continue
        rel = p.relative_to(root).as_posix()
        if include and not any(fnmatch(rel, g) for g in include):
            continue
        yield p, rel
