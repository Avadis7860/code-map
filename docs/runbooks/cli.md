# cli — runbook (la porte d'entrée `codemap`)

`src/codemap/cli.py` — une commande, des sous-commandes, un `--root`, un `--out`, un `.codemap.toml`.
Le câblage argparse est **complet et figé** ici ; chaque handler délègue à sa couche. `INDEX_DIRNAME =
".codemap"`. Sortie JSON sous **enveloppe uniforme** (`ok` + `schema_version`).

## main() — entrée + garde index-absent + signal de péremption

`src/codemap/cli.py:340`.
Construit le parser, parse, délègue à `a.func(a)`. **Deux gardes**, au même point — celui où l'index est
déjà résolu, pour tout verbe marqué `needs_index=True` (les lectures) :

1. **index absent** → `{ok:false, reason:"index absent — lance codemap build"}` (exit 0) au lieu d'un
   traceback ou d'un vide trompeur. `symbols.jsonl` = marqueur « build a tourné ».
2. **index périmé** → `_warn_stale(query.check(...))` sur **stderr**. Un index emprunté au répertoire
   principal se tait (le `⚠ index emprunté` dit déjà la chose, et hacher le code de la worktree contre le
   manifest du principal rendrait tout le diff « périmé »).

Point d'appel **unique** : les 8 verbes de lecture y passent tous, donc une seule émission par invocation
— un câblage verbe par verbe dériverait au prochain verbe ajouté.

## _warn_stale() / _fmt_files() — dire qu'on sert périmé, sans toucher le contrat

`src/codemap/cli.py:63` et `:55`.
Émet sur **stderr** uniquement : l'enveloppe JSON de stdout est un contrat inter-consommateurs (le cockpit
appelle `codemap` en boîte noire) — un champ de plus imposerait un bump et un rebuild d'index partout.
Trois catégories distinguées parce qu'elles ne coûtent pas la même chose au lecteur : `∅` jamais indexé
(le fichier est absent de **toute** réponse — un silence), `≠` modifié depuis le build (les adresses
servies pour lui sont **fausses**), `–` disparu du disque. Les causes non-fichier (contrat de schéma,
rollup en retard) sont reprises du `reason` de `check`. Cap à `_STALE_CAP = 5` chemins nommés par
catégorie, **le reste compté** (`… +N autre(s)`) : jamais de cap silencieux.

Pourquoi aux verbes de LECTURE et pas seulement dans `check` : `check` savait déjà tout, mais personne ne
le tape avant une question. Défaut mesuré le 2026-08-01 — dans `task-map`, `codemap where` rendait 3
lignes fausses sur 16 pour `src/taskmap/graph.py` en répondant `"ok": true`, stderr vide.
**Coût assumé** : +50 ms sur le plus gros repo de la famille (cockpit, 339 fichiers) — 0,17 s → 0,22 s.
C'est le re-hachage des sources, et il ne se réduit pas sans mentir.

## build_parser() — le contrat de verbes (figé)

`src/codemap/cli.py:262`.
`prog="codemap"` + `--version` + `--schema-version`. Parent commun : `--root` ET `--out` (partagés par
TOUTES les sous-commandes). Sous-parsers : `build` (`--include`/`--force`), `map` (`--max-files`/
`--max-per-file`/`--max-tokens`), `where` (`--kind`/`--top-k`/`--offset`), `callers` (`--transitive`/
`--depth`), `paths`, `imports`, `flow` (`--list`/`--depth`/`--format`), `subsystems`, `subsystem`
(`--symbols`), `check`. Les verbes de lecture portent `needs_index=True` — sauf `check`, qui est
précisément le diagnostic de l'index absent ou périmé et doit donc répondre sans lui. **Toute évolution de
surface CLI se lit/modifie ici.** Ce contrat dit la SURFACE, pas l'effet : quels verbes écrivent sur le
disque est tranché dans sa propre section (« Quels verbes ÉCRIVENT… »), et nulle part ailleurs.

## _cmd_build() — la séquence de construction

`src/codemap/cli.py:160`.
L'ordre de build est **load-bearing** : `clear_cache()` (borne le cache d'AST au build) → `symbols.build`
(les callees) → `graph_build.generate` (le périmètre d'imports) → `graph_calls.generate` (arêtes
d'exécution, APRÈS symbols+graph) → `rollup.generate` (vue d'altitude). Chaque couche lit ce que la
précédente a écrit (couches découplées).

## _resolve() — (racine, dossier d'index, config) + emprunt en worktree

`src/codemap/cli.py:117` · `_warn_borrow` `:37`.
Résout la racine (`roots.project_root`), l'index (`--out` ou `<root>/.codemap`), `Config.load`. `--out`
permet de bâtir/lire un index **hors** du repo (source read-only, cache dédié) — partagé par build ET les
lectures (sinon elles pointeraient le défaut).

**Emprunt (`borrow=True`, verbes de LECTURE seulement).** Les index dérivés ne sont pas versionnés : `git
worktree add` ne les emporte pas, et une worktree fraîche n'en a donc AUCUN — or c'est là que tout le
travail se fait. Si `<root>/.codemap/symbols.jsonl` (`INDEX_SENTINEL`) manque et que `root` est une
worktree liée (`roots.main_worktree_root`), on lit l'index du répertoire de travail **principal**.

Trois garde-fous, chacun load-bearing :
- **les verbes qui ÉCRIVENT n'empruntent jamais** (`borrow=False`, le défaut) — ils écriraient l'index de la
  feature dans le répertoire principal, corrompant en silence celui de `dev`. **Lesquels écrivent : voir la
  section suivante** (c'est là, et là seulement, que la liste est tenue) ;
- **`--out` explicite l'emporte** et n'emprunte pas (le plus spécifique gagne) ;
- **la fraîcheur s'annonce** — `_warn_borrow` écrit sur **stderr** (jamais dans l'enveloppe JSON, qui est un
  contrat figé : un champ de plus = un bump = un rebuild d'index chez tous les consommateurs). L'index du
  principal ignore le code de la worktree : suffisant pour du **repérage**, pas pour de la **revue**. Une
  seule émission par invocation (`main()` re-résout pour sa garde `needs_index`).

## Quels verbes ÉCRIVENT un index sur le disque — `build` et `map` — et lesquels ne font que LIRE (effet de bord des sous-commandes CLI)

**Deux verbes écrivent dans `index_dir` : `build` et `map`.** Tous les autres (`where`, `callers`,
`imports`, `paths`, `flow`, `subsystems`, `subsystem`, `check`) sont des **lectures** pures.

`map` écrit **malgré son nom** : il rend une carte markdown sur stdout, mais `render.build_repo_map`
appelle `symbols.build` en chemin, donc il produit un index au passage. C'est le piège de ce contrat, et il
a un coût réel — un `codemap map` lancé depuis une worktree, s'il empruntait, écrirait l'index de la
feature dans le répertoire principal et **corromprait en silence l'index de `dev`**.

Le critère n'est donc **jamais le nom du verbe** mais la question « ce verbe écrit-il dans `index_dir` ? ».
C'est elle qui pilote `borrow` dans `_resolve` (ci-dessus) : les writers ont `borrow=False`, le défaut ; les
lectures peuvent emprunter l'index du répertoire principal quand la worktree n'en a pas. Un verbe neuf qui
écrit doit être ajouté ici **et** partir avec `borrow=False` — la liste ci-dessus est le seul endroit du
repo qui la tient.

## _emit() / _SchemaVersionAction — enveloppe et négociation

`src/codemap/cli.py:148` (_emit), `:104` (_SchemaVersionAction).
`_emit` enveloppe tout payload : `{ok:true, ...data, schema_version}` — un `ok:false` déjà posé l'emporte ;
**rc toujours 0** pour les verbes JSON (le succès logique se lit dans `ok`). `_SchemaVersionAction`
(`--schema-version`) imprime la version du contrat **sans index** — un consommateur (cockpit) l'interroge
pour câbler sa clé de cache avant tout build.

## _cmd_* — les dispatchers

`src/codemap/cli.py:191` (map) … `:256` (subsystem).
Chaque dispatcher `_resolve` + import paresseux de la couche + appel + `_emit`. Cas notables : `_cmd_flow`
sérialise en mermaid si `--format mermaid` (rc 1 si `ok:false`) ; `_cmd_callers` bascule sur
`flow.transitive_callers` si `--transitive` (maille symbole vs graphe d'imports).

## Zones non détaillées

- Le *pourquoi* de l'enveloppe uniforme et du rc-0 : `docs/schema-contract.md`. Chaque couche appelée a
  son propre runbook (`symbols`/`query`/`flow`/`graph`/`callgraph`/`render`).
