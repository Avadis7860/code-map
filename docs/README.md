# docs/ — documentation de `code-map`

| Fichier | Contenu |
|---|---|
| [`architecture.md`](./architecture.md) | Les couches (moteur → symboles → graphe → rollup → requête → rendu) et pourquoi elles sont séparées. |
| [`schema-contract.md`](./schema-contract.md) | Les schémas **figés** inter-repos : `symbols.jsonl`, `scripts.jsonl`, `code-map.jsonl` + manifests. |
| [`multi-os.md`](./multi-os.md) | Portabilité WSL / VM Debian / macOS ; déterminisme de l'index (newlines, chemins, tree-sitter). |
| [`weak-points.md`](./weak-points.md) | Points faibles de l'outillage d'origine (vault) + le correctif décidé pour chacun (traçabilité). |

> Ces documents sont la **spec** de l'extraction : chaque outil est porté dans son emplacement de
> package (`src/codemap/…`) en appliquant le correctif de point faible correspondant.
