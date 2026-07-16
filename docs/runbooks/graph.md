# graph — runbook (graphe d'imports fichier → scripts.jsonl)

`src/codemap/graph/build.py` + `assemble.py` — le graphe d'IMPORTS **non ordonné** (1 ligne par fichier) :
qui importe qui, qui câble qui, qui est orphelin. Les arêtes d'EXÉCUTION (ordonnées, par site d'appel)
vivent dans `runbooks/callgraph.md`. L'assemblage commun (câblage, orphelinage, sous-systèmes) est
partagé py+ts dans `assemble.py`.

## build.generate() — fusionne Python + TS → scripts.jsonl

`src/codemap/graph/build.py:139` · appelé par `cli._cmd_build`.
Selon `config.engines`, additionne les lignes Python (`build`) et TypeScript
(`typescript_imports.build`) en UN `scripts.jsonl` + `scripts.manifest.json`. Le manifest hache la MÊME
énumération que build (ensemble hashé == indexé → fraîcheur fiable) et trace `ts_available` (R2 : un `.ts`
graphé sans arêtes faute de `[ts]` est re-généré après installation).

## build.build() — les lignes Python

`src/codemap/graph/build.py:94` · appelé par `generate`.
Pour le périmètre `.py` : calcule les imports locaux (`local_imports`) et leur inversion
(`imported_by`), collecte les sources de câblage (`config.wiring_sources` + littéraux de chaîne
intra-périmètre pour subprocess), le `kind` (`infer_kind`) et le test apparié, puis délègue à
`assemble_rows`. Mécanique pure : détecte l'orphelinage, jamais la suppression.

## build.infer_kind() — le cycle de vie d'un fichier

`src/codemap/graph/build.py:36` · appelé par `build`.
Classe un chemin : `hook` / `test` / `migration` / `fixture` / `cli` (a un `if __name__=="__main__"`) /
`lib`. Alimente la classification d'orphelinage.

## build.local_imports() — les arêtes d'import intra-périmètre

`src/codemap/graph/build.py:52` · appelé par `build`.
Parse (via `parse_cached`, parse-once partagé) et retient les stems importés qui résolvent vers un
fichier du périmètre. **Prend le DERNIER segment** d'un module (`from codemap.symbols import X` → `mod`),
correct pour un vrai package (le legacy prenait le 1er, faux hors layout plat).

## assemble.assemble_rows() — la ligne scripts.jsonl (schéma figé, py+ts)

`src/codemap/graph/assemble.py:42` · appelé par les deux builders de langage.
Construit 1 ligne/fichier depuis les arêtes déjà résolues + le câblage : `imports`, `imported_by`,
`wired_in`, `consumers`, `subsystems`, `status`, `is_orphan`, `test`. Le câblage par citation de basename
est désactivé pour les basenames génériques (`GENERIC_BASENAMES` : `__init__.py`, barrels `index.*`).
**Un seul endroit de vérité** → un `.py` et un `.ts` sont jugés par la MÊME règle.

## assemble.classify() — orphelin / indispensable / multi-tool

`src/codemap/graph/assemble.py:31` · appelé par `assemble_rows`.
`(is_orphan, status)` depuis kind + nb de consommateurs + nb de sous-systèmes. `EXEMPT_KINDS`
(test/migration/fixture) jamais orphelins ; 0 consommateur → orphan ; ≥2 sous-systèmes → multi-tool.

## Zones non détaillées

- `_str_literals`, `_py_pairs`, `_summary`, `Wiring` : mécanique interne. La résolution d'imports TS
  (alias tsconfig) et les arêtes d'appel : `runbooks/callgraph.md`. Le routage de sous-système :
  `runbooks/render.md` (`layout.subsystem_of`).
