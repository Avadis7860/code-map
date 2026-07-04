"""walk — parcours de fichiers avec exclusions + filtre d'inclusion (socle partagé).

Correctif #10 : le vault avait deux `_iter_*` divergents (symindex/tsindex) mélangeant `Path.match()`
et `startswith()`. Ici, une **seule** sémantique documentée, réutilisée par tous les moteurs.

Sémantique d'inclusion : `include` = liste de globs POSIX évalués sur le chemin RELATIF. Un chemin est
gardé s'il matche au moins un glob (via `fnmatch` sur la forme POSIX). `include` vide = tout garder.
`extra_exclude` = segments de répertoire exclus EN PLUS des défauts.

Perf (P4) : la descente **coupe** les répertoires exclus au lieu de matérialiser tout l'arbre puis de
filtrer. `os.walk` (via `os.scandir`) élague `dirnames` in-place → `node_modules`/`.git`/`.venv` ne sont
JAMAIS énumérés (sur le cockpit : ~19 k chemins stat'és → ~85 fichiers pertinents, ×7 passes/build). La
sortie reste **byte-identique** : les fichiers gardés sont re-triés par leur `Path` (même clé que l'ancien
`sorted(rglob("*"))`) avant d'être émis → l'ordre des lignes de `symbols.jsonl` (et donc les rollups
committés) ne bouge pas. Garde symlink : on ne suit pas les liens (anti-boucle, pas d'indexation hors
arbre) — `os.walk(followlinks=False)` pour les dossiers, saut explicite des fichiers liés.
"""
from __future__ import annotations

import os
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

    Ordre de sortie : trié par `Path` (clé identique à l'ancien `sorted(root.rglob("*"))`) → déterminisme
    cross-OS et byte-identité des index préservés. L'élagage de la descente ne change QUE le coût, pas la
    sortie : les dossiers exclus/liés ne sont pas parcourus, mais les fichiers retenus sont re-triés.
    """
    root = Path(root)
    skip = DEFAULT_SKIP_DIRS | set(extra_exclude)
    include = include or []

    kept: list[tuple[Path, str]] = []
    # followlinks=False : os.walk ne descend pas dans un dossier lié (anti-boucle). On élague en plus les
    # dossiers liés de `dirnames` pour ne pas les lister comme candidats, et on saute les FICHIERS liés.
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        # Coupe la descente : mutation in-place de dirnames (contrat os.walk) → node_modules/.git jamais
        # ouverts. Un dossier lié est aussi élagué (double garde avec followlinks pour l'anti-boucle).
        base = Path(dirpath)
        dirnames[:] = [d for d in dirnames
                       if d not in skip and not (base / d).is_symlink()]
        for name in filenames:
            p = base / name
            if suffixes and p.suffix not in suffixes:
                continue
            if p.is_symlink():  # fichier lié : ni suivi ni indexé (déterminisme + pas de hors-arbre)
                continue
            rel = p.relative_to(root).as_posix()
            if include and not any(fnmatch(rel, g) for g in include):
                continue
            kept.append((p, rel))

    # Re-tri par Path : reproduit exactement l'ordre de `sorted(root.rglob("*"))` restreint aux fichiers
    # gardés (l'ancien code triait TOUS les chemins puis filtrait ; trier le sous-ensemble gardé donne le
    # même ordre relatif). Coût O(k log k) sur k fichiers pertinents, pas sur les ~19 k de l'arbre.
    kept.sort(key=lambda pr: pr[0])
    yield from kept
