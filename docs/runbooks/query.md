# query — runbook (les verbes de navigation ponctuelle)

`src/codemap/query.py` — lecture seule, consomme les index (ne rebâtit JAMAIS, contrairement au legacy
`ensure_symbols`). « Où est X / qui appelle X / qui importe X ». Chaque verbe renvoie un dict + `engine`.
Le graphe de FLOT (« comment se déroule X ») vit dans `runbooks/flow.md`.

## subsystems() — vue d'altitude

`src/codemap/query.py:106` · appelé par `cli._cmd_subsystems`.
Lit `code-map.jsonl` (rollup) → liste `{subsystem, file_count, symbol_count, depends_on}`. La carte
d'ensemble d'un repo.

## subsystem() — détail d'un sous-système

`src/codemap/query.py:114` · appelé par `cli._cmd_subsystem`.
Entrées : `name, with_symbols`. Renvoie le record complet du sous-système ou `{ok:false, available}`.
Avec `--symbols`, joint les symboles des fichiers du sous-système (via `load_symbols`).

## where() — localiser un symbole

`src/codemap/query.py:128` · appelé par `cli._cmd_where`.
Fin wrapper de `symbols.query_symbols` (ranking lexical, pagination `offset`/`total`). Le verbe
anti-archéologie « où est la fonction qui fait X ».

## callers() — qui appelle/importe (graphe d'imports)

`src/codemap/query.py:144` · appelé par `cli._cmd_callers` (sans `--transitive`).
Résout `target` en fichier(s) (`_resolve_files`), lit `scripts.jsonl` → consommateurs via `imported_by`
(import) et `wired_in` (câblage non-import). La maille FICHIER (le `--transitive` bascule sur la maille
SYMBOLE de `flow.transitive_callers`).

## imports() — ce qu'une cible importe

`src/codemap/query.py:158` · appelé par `cli._cmd_imports`.
Résout `target` → `scripts.jsonl` → champ `imports` de chaque fichier. L'inverse de `callers`.

## _resolve_files() — cible → fichier(s)

`src/codemap/query.py:133` · appelé par `callers`/`imports`.
`target` = chemin exact/suffixe d'un `.py`, ou nom de symbole (→ fichier via `symbols.jsonl`). La
tolérance de suffixe partagée avec `flow._resolve_symbols`.

## Zones non détaillées

- `_load_map`/`_load_scripts` : lecture JSONL triviale. Le schéma de `scripts.jsonl`/`code-map.jsonl` :
  `runbooks/graph.md` + `runbooks/render.md` (rollup) + `docs/schema-contract.md`.
