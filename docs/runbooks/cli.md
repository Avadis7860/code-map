# cli — runbook (la porte d'entrée `codemap`)

`src/codemap/cli.py` — une commande, des sous-commandes, un `--root`, un `--out`, un `.codemap.toml`.
Le câblage argparse est **complet et figé** ici ; chaque handler délègue à sa couche. `INDEX_DIRNAME =
".codemap"`. Sortie JSON sous **enveloppe uniforme** (`ok` + `schema_version`).

## main() — entrée + garde index-absent

`src/codemap/cli.py:263`.
Construit le parser, parse, délègue à `a.func(a)`. **Garde** : pour tout verbe marqué `needs_index=True`
(les lectures), si `symbols.jsonl` manque, renvoie un `{ok:false, reason:"index absent — lance codemap
build"}` (exit 0) au lieu d'un traceback ou d'un vide trompeur. `symbols.jsonl` = marqueur « build a
tourné ».

## build_parser() — le contrat de verbes (figé)

`src/codemap/cli.py:190`.
`prog="codemap"` + `--version` + `--schema-version`. Parent commun : `--root` ET `--out` (partagés par
TOUTES les sous-commandes). Sous-parsers : `build` (`--include`/`--force`), `map` (`--max-files`/
`--max-per-file`/`--max-tokens`), `where` (`--kind`/`--top-k`/`--offset`), `callers` (`--transitive`/
`--depth`), `paths`, `imports`, `flow` (`--list`/`--depth`/`--format`), `subsystems`, `subsystem`
(`--symbols`). Les verbes de lecture portent `needs_index=True`. **Toute évolution de surface CLI se
lit/modifie ici.**

## _cmd_build() — la séquence de construction

`src/codemap/cli.py:103`.
L'ordre de build est **load-bearing** : `clear_cache()` (borne le cache d'AST au build) → `symbols.build`
(les callees) → `graph_build.generate` (le périmètre d'imports) → `graph_calls.generate` (arêtes
d'exécution, APRÈS symbols+graph) → `rollup.generate` (vue d'altitude). Chaque couche lit ce que la
précédente a écrit (couches découplées).

## _resolve() — (racine, dossier d'index, config) + emprunt en worktree

`src/codemap/cli.py:61` · `_warn_borrow` `:33`.
Résout la racine (`roots.project_root`), l'index (`--out` ou `<root>/.codemap`), `Config.load`. `--out`
permet de bâtir/lire un index **hors** du repo (source read-only, cache dédié) — partagé par build ET les
lectures (sinon elles pointeraient le défaut).

**Emprunt (`borrow=True`, verbes de LECTURE seulement).** Les index dérivés ne sont pas versionnés : `git
worktree add` ne les emporte pas, et une worktree fraîche n'en a donc AUCUN — or c'est là que tout le
travail se fait. Si `<root>/.codemap/symbols.jsonl` (`INDEX_SENTINEL`) manque et que `root` est une
worktree liée (`roots.main_worktree_root`), on lit l'index du répertoire de travail **principal**.

Trois garde-fous, chacun load-bearing :
- **les verbes qui ÉCRIVENT n'empruntent jamais** (`borrow=False`, le défaut) — ils écriraient l'index de la
  feature dans le répertoire principal, corrompant en silence celui de `dev`. Ce sont `build` **et `map`** :
  `render.build_repo_map` appelle `symbols.build`, donc `map` écrit malgré son nom. Le critère est « le
  verbe écrit-il dans `index_dir` ? », jamais son nom ;
- **`--out` explicite l'emporte** et n'emprunte pas (le plus spécifique gagne) ;
- **la fraîcheur s'annonce** — `_warn_borrow` écrit sur **stderr** (jamais dans l'enveloppe JSON, qui est un
  contrat figé : un champ de plus = un bump = un rebuild d'index chez tous les consommateurs). L'index du
  principal ignore le code de la worktree : suffisant pour du **repérage**, pas pour de la **revue**. Une
  seule émission par invocation (`main()` re-résout pour sa garde `needs_index`).

## _emit() / _SchemaVersionAction — enveloppe et négociation

`src/codemap/cli.py:91` (_emit), `:48` (_SchemaVersionAction).
`_emit` enveloppe tout payload : `{ok:true, ...data, schema_version}` — un `ok:false` déjà posé l'emporte ;
**rc toujours 0** pour les verbes JSON (le succès logique se lit dans `ok`). `_SchemaVersionAction`
(`--schema-version`) imprime la version du contrat **sans index** — un consommateur (cockpit) l'interroge
pour câbler sa clé de cache avant tout build.

## _cmd_* — les dispatchers

`src/codemap/cli.py:122` (map) … `:184` (subsystem).
Chaque dispatcher `_resolve` + import paresseux de la couche + appel + `_emit`. Cas notables : `_cmd_flow`
sérialise en mermaid si `--format mermaid` (rc 1 si `ok:false`) ; `_cmd_callers` bascule sur
`flow.transitive_callers` si `--transitive` (maille symbole vs graphe d'imports).

## Zones non détaillées

- Le *pourquoi* de l'enveloppe uniforme et du rc-0 : `docs/schema-contract.md`. Chaque couche appelée a
  son propre runbook (`symbols`/`query`/`flow`/`graph`/`callgraph`/`render`).
