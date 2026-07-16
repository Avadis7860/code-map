# cli — runbook (la porte d'entrée `codemap`)

`src/codemap/cli.py` — une commande, des sous-commandes, un `--root`, un `--out`, un `.codemap.toml`.
Le câblage argparse est **complet et figé** ici ; chaque handler délègue à sa couche. `INDEX_DIRNAME =
".codemap"`. Sortie JSON sous **enveloppe uniforme** (`ok` + `schema_version`).

## main() — entrée + garde index-absent

`src/codemap/cli.py:226`.
Construit le parser, parse, délègue à `a.func(a)`. **Garde** : pour tout verbe marqué `needs_index=True`
(les lectures), si `symbols.jsonl` manque, renvoie un `{ok:false, reason:"index absent — lance codemap
build"}` (exit 0) au lieu d'un traceback ou d'un vide trompeur. `symbols.jsonl` = marqueur « build a
tourné ».

## build_parser() — le contrat de verbes (figé)

`src/codemap/cli.py:153`.
`prog="codemap"` + `--version` + `--schema-version`. Parent commun : `--root` ET `--out` (partagés par
TOUTES les sous-commandes). Sous-parsers : `build` (`--include`/`--force`), `map` (`--max-files`/
`--max-per-file`/`--max-tokens`), `where` (`--kind`/`--top-k`/`--offset`), `callers` (`--transitive`/
`--depth`), `paths`, `imports`, `flow` (`--list`/`--depth`/`--format`), `subsystems`, `subsystem`
(`--symbols`). Les verbes de lecture portent `needs_index=True`. **Toute évolution de surface CLI se
lit/modifie ici.**

## _cmd_build() — la séquence de construction

`src/codemap/cli.py:66`.
L'ordre de build est **load-bearing** : `clear_cache()` (borne le cache d'AST au build) → `symbols.build`
(les callees) → `graph_build.generate` (le périmètre d'imports) → `graph_calls.generate` (arêtes
d'exécution, APRÈS symbols+graph) → `rollup.generate` (vue d'altitude). Chaque couche lit ce que la
précédente a écrit (couches découplées).

## _resolve() — (racine, dossier d'index, config)

`src/codemap/cli.py:42`.
Résout la racine (`roots.project_root`), l'index (`--out` ou `<root>/.codemap`), `Config.load`. `--out`
permet de bâtir/lire un index **hors** du repo (source read-only, cache dédié) — partagé par build ET les
lectures (sinon elles pointeraient le défaut).

## _emit() / _SchemaVersionAction — enveloppe et négociation

`src/codemap/cli.py:54` (_emit), `:29` (_SchemaVersionAction).
`_emit` enveloppe tout payload : `{ok:true, ...data, schema_version}` — un `ok:false` déjà posé l'emporte ;
**rc toujours 0** pour les verbes JSON (le succès logique se lit dans `ok`). `_SchemaVersionAction`
(`--schema-version`) imprime la version du contrat **sans index** — un consommateur (cockpit) l'interroge
pour câbler sa clé de cache avant tout build.

## _cmd_* — les dispatchers

`src/codemap/cli.py:85` (map) … `:147` (subsystem).
Chaque dispatcher `_resolve` + import paresseux de la couche + appel + `_emit`. Cas notables : `_cmd_flow`
sérialise en mermaid si `--format mermaid` (rc 1 si `ok:false`) ; `_cmd_callers` bascule sur
`flow.transitive_callers` si `--transitive` (maille symbole vs graphe d'imports).

## Zones non détaillées

- Le *pourquoi* de l'enveloppe uniforme et du rc-0 : `docs/schema-contract.md`. Chaque couche appelée a
  son propre runbook (`symbols`/`query`/`flow`/`graph`/`callgraph`/`render`).
