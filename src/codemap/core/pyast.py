"""pyast — parse Python **une seule fois par contenu** (cache par hash).

Avant : chaque couche du pipeline (`symbols`, graphe d'imports, `calls`, découverte d'entry points)
appelait `ast.parse` sur le même fichier → 4-5 re-parses par fichier et par build. Ici un cache
mémoïse l'arbre par **hash de contenu** (`core.hashing.sha_text`) : un même contenu n'est parsé qu'une
fois par process. Best-effort : `None` sur `SyntaxError` (jamais d'exception — la carte ne casse pas un
dispatch). Clé par contenu ⇒ jamais de résultat périmé (deux fichiers identiques partagent l'arbre).
"""
from __future__ import annotations

import ast

from codemap.core.hashing import sha_text

_CACHE: dict[str, ast.Module | None] = {}


def parse_cached(src: str) -> ast.Module | None:
    """Arbre AST de `src`, mémoïsé par hash de contenu. `None` si `SyntaxError` (best-effort).

    Toutes les couches Python passent par ici → un fichier n'est `ast.parse`é qu'une fois par build,
    quel que soit le nombre de couches qui le consultent."""
    key = sha_text(src)
    cached = _CACHE.get(key, _MISS)
    if cached is not _MISS:
        return cached  # type: ignore[return-value]  # _MISS écarté → ast.Module | None
    try:
        tree: ast.Module | None = ast.parse(src)
    except SyntaxError:
        tree = None
    _CACHE[key] = tree
    return tree


def clear_cache() -> None:
    """Vide le cache (borne la mémoire — appelé en tête d'un `codemap build`, utile aussi en test)."""
    _CACHE.clear()


_MISS = object()  # sentinelle : distingue « absent » d'un `None` mémoïsé (fichier à SyntaxError)
