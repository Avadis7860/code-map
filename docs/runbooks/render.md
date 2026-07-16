# render — runbook (carte markdown + rollup + routage sous-système)

Trois modules producteurs de vues : `render.py` (carte markdown portable pour un prompt), `rollup.py`
(vue d'altitude par sous-système → `code-map.jsonl`), `layout.py` (classification chemin→sous-système,
partagée graph↔rollup).

## render.build_repo_map() — construit + rend la carte

`src/codemap/render.py:104` · appelé par `cli._cmd_map`.
Entrées : `root, index_dir, engine, include, max_files, max_per_file, max_tokens`. Construit l'index
(`symbols.build`) puis le relit (`load_symbols`) et rend (`render_map`). `rendered=None` si 0 symbole
(l'appelant n'ajoute pas de section vide). Sortie `{engines, symbol_count, file_count, rendered}`.

## render.render_map() — le markdown borné (troncature signalée)

`src/codemap/render.py:28` · appelé par `build_repo_map`.
Carte groupée répertoire → fichier → surface publique (noms sans `_` initial ; méthodes repliées sous
leur classe `Cls{m1, m2}`). Bornée par `max_files`/`max_per_file` ET un **budget de tokens** (`max_tokens`
× ~4 chars) pour l'injection prompt. **Jamais de cap silencieux** : toute troncature est signalée
(`+N fichiers non listés`). L'artefact injecté dans un worker.

## rollup.generate() — la vue d'altitude → code-map.jsonl

`src/codemap/rollup.py:96` · appelé par `cli._cmd_build`.
Join `symbols.jsonl` × `scripts.jsonl` → 1 record/sous-système. Skip idempotent par hash des deux sources
(`code-map.manifest.json`). **Lit** les index (ne rebâtit pas — le build a séquencé). `root` conservé pour
la signature d'appel mais inutilisé.

## rollup.build_map() — le join pur

`src/codemap/rollup.py:38` · appelé par `generate`.
Par sous-système (`subsystem_of`) : fichiers, comptes, `export_count`, `kinds`/`status_roll`,
`depends_on`/`depended_on_by` (arêtes cross-sous-système), orphelins, `shared_symbols` (noms dupliqués
≥2 fichiers, `_dup_names`). **Référence** les niveaux bas, ne recopie jamais leurs lignes. Schéma figé
`code-map-v1`.

## layout.subsystem_of() — chemin → étiquette de sous-système

`src/codemap/layout.py:18` · appelé par `graph/build`, `assemble`, `rollup`.
Stratégie config-driven (`config.subsystem_strategy`) : `top-segment` (défaut, 1er segment) | `depth:N`
(N premiers segments). `config.subsystem_split` éclate certains préfixes d'un niveau (ex.
`services/<svc>`). Hébergé dans ce module neutre car DEUX couches en dépendent (éviter `graph → rollup`).

## Zones non détaillées

- `_short_sig`, `_dup_names` : mécanique d'affichage. Les schémas `code-map.jsonl`/`scripts.jsonl` :
  `docs/schema-contract.md`.
