# config — runbook (la config déclarative du repo cible)

`src/codemap/config.py` — charge `.codemap.toml` à la racine du repo indexé. Remplace tout le
vault-specific câblé en dur par une config **déclarative**. Absent → défauts génériques (repo entier,
sous-système = 1er segment, pas de câblage). `tomllib` stdlib → **zéro dépendance**. C'est le patron dont
docs-map/front-map sont les jumeaux.

## Config — le contrat de config résolu

`src/codemap/config.py:16` · consommé par symbols/graph/callgraph/rollup/layout/render.
Dataclass **frozen**. Champs : `include`/`exclude` (globs/segments de périmètre), `engines`
(`auto|python|ts|both`), `subsystem_strategy` (`top-segment|depth:N`), `subsystem_split` (préfixes
éclatés d'un niveau, ex. `services/<svc>`), `wiring_sources` (globs de fichiers scannés pour le câblage
non-import). Défauts = comportement générique. Immuable → pas de dérive en cours de build.

## Config.load() — .codemap.toml → Config (ou défauts)

`src/codemap/config.py:27` · appelé par `cli._resolve`.
Entrées : `root`. Absent → `Config()`. Sinon parse le TOML, lit les tables `[perimeter]`/`[engines]`/
`[subsystem]`/`[wiring]`, surcharge champ par champ. Point d'entrée unique ; les flags CLI (`--include`,
`--root`, `--out`) la complètent en amont.

## Zones non détaillées

- `CONFIG_FILENAME` : constante triviale. Le *pourquoi* de chaque axe (périmètre, engines, subsystem,
  wiring) : `docs/architecture.md`.
