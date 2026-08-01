# symbols — runbook (l'index de symboles, cœur du pipeline)

`src/codemap/symbols.py` — index de symboles **neutre en langage** : orchestre les `Extractor`
d'`engines/`, écrit UN seul `symbols.jsonl` via une boucle de build incrémentale unique, et sert
load/list/query. Ranking lexical borné `[0,1]` (pas d'IDF).

## build() — extraction incrémentale → symbols.jsonl

`src/codemap/symbols.py:115` · appelé par `cli._cmd_build` et `render.build_repo_map`.
Entrées : `root, out_dir, *, engines, include, exclude`. Résout les clés de moteur (`_resolve_keys`),
énumère les fichiers du périmètre (`core.walk.iter_files`), hache chaque source. **Réutilisation par
hash** permise seulement si `(schema_version, engines, available)` inchangés (`reuse_ok`) — sinon
re-extraction (un `.ts` hashé à 0 symbole faute de tree-sitter doit re-parser une fois `[ts]` installé ;
un bump de schéma périmerait des symboles superficiels). Écrit `symbols.jsonl` + `symbols.manifest.json`
(pas de chemin absolu → byte-identique cross-OS). Sortie : le manifest + `_reused/_parsed_files`.
**Invariant** : `exclude` doit refléter `config.exclude` (sinon périmètres symbols/graphe désynchronisés).

## load_symbols() — relecture de l'index

`src/codemap/symbols.py:186` · appelé par query/rollup/render/flow-adjacents.
Charge `symbols.jsonl`. **Lève** `FileNotFoundError` si l'index n'existe pas (« lance codemap build »).

## list_symbols() — navigation filtrée

`src/codemap/symbols.py:194` · appelé par les couches de navigation.
Symboles filtrés par `scope`/`file`, colonnes stables (`COLUMNS`), borné par `limit` avec `total`.

## query_symbols() — « où est X » (ranking lexical, sans troncature silencieuse)

`src/codemap/symbols.py:219` · appelé par `query.where`.
Entrées : `intent, kind, paths, top_k, offset`. Tokenise, score chaque symbole (`_score`), garde
`score>0`, trie décroissant, applique la fenêtre `[offset, offset+top_k[`. Sortie `{results, total,
offset, engine}` — **`total` + `offset` mettent fin à la troncature silencieuse** : l'appelant sait
combien de matches existent au-delà de la fenêtre et peut paginer.

## tokenize() / _score() — la mécanique lexicale

`src/codemap/symbols.py:55` (tokenize), `:206` (_score).
`tokenize` : accents repliés (NFKD), camel/snake éclatés, mots-outils FR+EN retirés, dédup (hygiène, pas
d'IDF). `_score` : `0.7 × couverture(nom+signature+lead) + 0.3 × bonus-nom`, borné `[0,1]`. C'est la
**source** du même scoring vendorisé dans docs-map/front-map.

## Zones non détaillées

- `_resolve_keys` (aplatissement des sélecteurs de moteur), `_fold`, `COLUMNS` : mécanique. Le schéma
  `Symbol` : voir `runbooks/engines.md` + `docs/schema-contract.md`.
- `resolve_extractors` (moteurs demandés → extracteurs réellement disponibles + table suffixe→extension),
  `iter_sources` (l'énumération du périmètre) et `source_state` (l'état haché de ce périmètre). Ce trio est
  la **définition du périmètre**, et c'est pour ça qu'il est partagé : `build` et `check` s'appuient sur
  `source_state`, faute de quoi le diagnostic porterait sur un autre jeu de fichiers que la construction.
