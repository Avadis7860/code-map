"""graph — graphe d'imports + cycle de vie des fichiers → `scripts.jsonl`.

`build.py` : graphe d'imports Python (AST), arêtes inverses, câblage non-import configurable, dérivation
kind/status/orphan. `typescript_imports.py` : résolution des imports relatifs TS — **différé** (#9).
"""
