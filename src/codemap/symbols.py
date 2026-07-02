"""symbols — index de symboles + requête lexicale (neutre en langage).

Port de vault `lib/symindex.py` (parties BUILD / LOAD / LIST / QUERY / TOKENIZE — l'extraction Python
part dans `engines/python_ast.py`, correctif #1). Cette couche est **agnostique du langage** : elle
orchestre les `Extractor` d'`engines/`, écrit `symbols.jsonl` (build incrémental par hash de fichier via
`core.hashing`), et sert `load` / `list` / `query`.

`query` : ranking lexical BORNÉ [0,1] (couverture des termes + bonus nom exact). `tokenize` : accents
repliés (NFKD), camel/snake éclatés, mots-outils FR+EN retirés, dédup. Pas d'IDF (hygiène lexicale, pas
de pondération globale — décision reprise du vault).

À COMPLÉTER : porter build/load/list/query/tokenize ; le build appelle les `Extractor` du registre au
lieu du `symindex.extract_file` en dur.
"""
from __future__ import annotations

from pathlib import Path

from codemap.engines.base import Symbol

# Colonnes stables renvoyées par list/query (contrat d'affichage).
COLUMNS = ("name", "kind", "signature", "file", "line", "scope", "lead")


def tokenize(text: str) -> list[str]:
    """Tokens lexicaux : accents repliés, minuscules, camel/snake éclatés, mots-outils retirés, dédup."""
    raise NotImplementedError("port: symindex.tokenize + _fold + STOPWORDS")


def build(root: Path, out_dir: Path, *, engines: list[str], include: list[str] | None = None) -> dict:
    """Construit `symbols.jsonl` pour `root` via le(s) moteur(s), incrémental par hash. Renvoie le manifest."""
    raise NotImplementedError("port: symindex.build, généralisé multi-moteur (cf. repomap.build_symbols)")


def load_symbols(index_dir: Path) -> list[Symbol]:
    """Charge `symbols.jsonl` (via core.jsonl.read_jsonl)."""
    raise NotImplementedError("port: symindex.load_symbols → core.jsonl")


def list_symbols(index_dir: Path, *, scope=None, file=None, limit=30) -> dict:
    """Navigation : symboles filtrés par scope/fichier."""
    raise NotImplementedError("port: symindex.list_symbols")


def query_symbols(index_dir: Path, intent: str, *, kind=None, paths=None, top_k=5) -> dict:
    """« Où est X » : ranking lexical borné. Renvoie {results, engine}."""
    raise NotImplementedError("port: symindex.query_symbols + _score")
