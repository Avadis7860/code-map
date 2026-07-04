# Points faibles hérités & correctifs décidés

Registre de traçabilité : chaque point faible de l'outillage `code-map` **d'origine** (dans le vault) et
le correctif appliqué **à l'extraction**. Sert de spec au port outil-par-outil : porter un fichier =
appliquer le correctif de sa ligne.

| # | Point faible (vault) | Origine | Correctif décidé (repo standalone) | Emplacement cible |
|---|---|---|---|---|
| 1 | **Imports à plat + `sys.path.insert`** : `import symindex`, `from symindex import …` ; couplage extracteur↔requête (tsindex ré-important les helpers de symindex). | `lib/symindex.py`, `lib/tsindex.py`, `lib/repomap.py` | **Vrai package** `codemap` (src-layout), imports relatifs. Extraction dans `engines/`, requête/schéma dans `symbols.py` : séparation nette. | `src/codemap/` |
| 2 | **Racine du vault en dur** : `roots.vault_root()` cherche `CLAUDE.md`+`.claude/`. | `core/roots.py` | `core/roots.project_root()` **générique** : `--root` explicite → repère `.codemap.toml` → `.git/` → cwd. Aucune notion de vault. | `core/roots.py` |
| 3 | **Périmètre câblé en dur** : `PERIMETER = (".claude/scripts", ".claude/hooks")`. | `gen_scripts_index.py` | Périmètre **déclaré** dans `.codemap.toml [perimeter]` (défaut = repo entier), surchargé par `--include`. | `config.py`, `graph/build.py` |
| 4 | **`subsystem_of` spécifique vault** : logique en dur `.claude/scripts`, éclatement `services/`. | `gen_scripts_index.py` | Stratégie **configurable** (`top-segment` / `depth:N` / `split`) dans `.codemap.toml [subsystem]`. | `config.py`, `rollup.py` |
| 5 | **Sources de câblage en dur** : `settings.json`, `skills/**/*.md`, `.git/config`. | `gen_scripts_index.py` | Câblage **déclaré** dans `.codemap.toml [wiring] sources` (globs). Vide = désactivé (défaut générique). | `config.py`, `graph/wiring` (dans `graph/build.py`) |
| 6 | **Couplage au dispatcher du vault** : décorateurs `@contract.command`, dépendance `core/contract.py`. | `gen_*.py`, `code_map.py`, `dedup_report.py` | **Retiré** du standalone : l'outil ne connaît pas le cockpit. Le CLI est la seule porte ; un consommateur wrappe s'il veut. | (supprimé) |
| 7 | **Sortie/chemins d'index en dur** : `INDEX_DIR = HERE/"index"`, `.claude/scripts/index/`. | `gen_code_map.py`, `gen_scripts_index.py` | Emplacement d'index **paramétré** (`--out`, défaut `<root>/.codemap/`). | `config.py`, toutes couches |
| 8 | **Rollup Python-only** : `gen_code_map` n'agrège que des symboles Python ; le graphe d'imports ignore TS. | `gen_code_map.py` | Le rollup consomme `symbols.jsonl` **quel que soit le langage** (py+ts déjà unifiés). Le **graphe** TS reste à écrire → #9. | `rollup.py` |
| 9 | **Pas de graphe TypeScript** : `imports`/`callers` ET le **graphe d'appels/`flow`** ne marchaient que pour Python. | absent | **RÉSOLU (imports 2026-07-02, appels/flow 2026-07-04 P7)** : `graph/typescript_imports.py` (tree-sitter) résout alias tsconfig `@/*` (+ `extends`), relatif, extensions + barrels `index.*`. **P7** : `graph/typescript_calls.py` (moteur `calls-ts-v1`, même schéma que py) + entry points TS (routes tanstack/react-router, bootstrap `createRoot().render`) → `flow` marche sur le TS. Validé sur cobaye réel `cockpit/web` (11 routes, 109 arêtes résolues). | `graph/typescript_imports.py`, `graph/typescript_calls.py`, `graph/calls.py`, `graph/assemble.py` |
| 10 | **`--include` à sémantique ambiguë** : mélange `Path.match(glob)` ET `startswith(prefix)`. | `symindex._iter_py`, `tsindex._iter_ts` | Sémantique **unique** documentée (glob POSIX) via un `walk` partagé dans `core/`. | `core/walk.py` |
| 11 | **Déterminisme cross-OS non garanti** : hash sensible aux CRLF selon `core.autocrlf`. | `core/hashing.py` | Lecture newline-universelle + `.gitattributes eol=lf` → hash stable multi-OS (voir `multi-os.md`). **Verrouillé (T)** : `test_transverse_hardening.py` — index CRLF ≡ LF byte-à-byte, aucun `\r` en sortie. | `core/hashing.py`, `.gitattributes`, `tests/test_transverse_hardening.py` |
| 12 | **Pas de packaging** : invoqué par chemin, pas de version, pas d'entry point. | (tout) | `pyproject.toml` (hatchling, src-layout), `console_scripts = codemap`, extras `[ts]`/`[dev]`, version. | `pyproject.toml` |
| 13 | **Aucun test packagé** : les tests vivaient dispersés dans le vault. | (tout) | Suite `tests/` avec fixtures py+ts minimales, exécutable par `pytest`. **Passe T** : déterminisme CRLF, contrat CLI (balayage de tous les verbes), non-régression de ranking `where`, volume — `test_transverse_hardening.py`. | `tests/`, `tests/test_transverse_hardening.py` |
| 14 | **Graphe d'imports aveugle aux imports package pointés** : `local_imports` prenait le **1er** segment (`import a.b.c` → `a`) — correct pour le layout plat `sys.path` du vault, mais `from codemap.symbols import X` restait non résolu une fois le vrai package en place (conséquence directe de #1). Surfacé au smoke E2E. | `gen_scripts_index.local_imports` | Résolution sur le **dernier** segment du module (`import pkg.sub.mod` → `mod`) ; équivalent au cas plat, correct pour un package. | `graph/build.py` |

## Non-changements délibérés (ce qui était déjà bon)

- **Fraîcheur par hash de contenu, jamais mtime** — doctrine correcte, conservée.
- **Build incrémental par hash de fichier** — conservé tel quel (juste rendu déterministe cross-OS, #11).
- **Dégradation gracieuse tree-sitter** — conservée (best-effort, jamais d'exception remontée).
- **Rendu borné avec troncatures signalées** (jamais de cap silencieux) — conservé.
- **Schémas `symbols.jsonl` / `scripts.jsonl` / `code-map.jsonl`** — figés ; évolution **additive** only
  (voir ci-dessous, schema 1.1).

## Durcissement post-port (roadmap `codemap-hardening`)

Passe d'amélioration de fond au-delà de la dette de port (étude 2026-07-04). **P1 livré** :
- **Extraction Python récursive** (schema 1.1) : closures/classes imbriquées, champs de classe
  (`kind:"field"`), décorateurs, type aliases, async — l'extracteur ne s'arrêtait qu'à `tree.body` + 1
  niveau de classe (`FunctionDef` seuls), ce qui rendait les dataclasses vides et **omettait en silence les
  appels de closures** dans le call-graph.
- **Parse-once** (`core/pyast.py`) : un même fichier était `ast.parse`é 4-5× par build (symboles, imports,
  littéraux, calls, entry points) — désormais une fois, cache par hash de contenu.
- **`schema_version`** dans les manifests (négociation de contrat).

**P2 livré** : découverte d'entry points élargie (argparse `add_parser`↔`set_defaults`, click/typer
`@command`, routes fonctionnelles, `__main__`) — un CLI argparse expose enfin ses flots.

**P3 livré** : profondeur de résolution (`resolution:"local"`, schema 1.2) — fonction locale/closure
(débloquée par P1), alias de fonction suivi, méthode via type local inféré (ctor/annotation), avec
empoisonnement sur réaffectation (jamais d'arête devinée). Dogfood : `indirect_ratio` −19 à −30 % sur
code-map/cockpit/front-map, 0 arête fantôme. **Bug de fond corrigé au passage** : `symbols.build` réutilisait
les symboles par hash de fichier sans tenir compte de `schema_version` → après un upgrade d'extraction (même
nom d'engine), les fichiers inchangés gardaient des **symboles périmés superficiels**. La signature de
réutilisation inclut désormais `schema_version` (régression verrouillée).

**P4 livré** : élagage de la descente (`core/walk.py`) — `os.walk` coupe `node_modules`/`.git`/`.venv`
in-place au lieu de `sorted(rglob("*"))`+filtre (le cockpit stat'ait ~19 k chemins ×7 passes pour indexer 85
`.py`). Build `--force` : cockpit **8.62→0.71 s** (12×), code-map 2.26→0.30 s, front-map 2.23→0.17 s ; rebuild
à vide 8.17→0.70 s. Sortie **byte-identique** (re-tri par `Path`) → **neutre au contrat** (pas de bump de
schéma). Garde symlink (anti-boucle, pas d'indexation hors arbre). **Scope resserré sur la mesure** :
l'incrémental **par fichier** de `scripts.jsonl`/`calls.jsonl` est écarté — records **cross-fichier**
(`imported_by`, résolution des callees ← d'autres fichiers) ⇒ réutilisation par hash de fichier = bug de
**correction**, pas d'optim ; parallélisme écarté (coût dominant = énumération, pas parsing — déjà parse-once
P1 ; builds sub-seconde). Verrou : `tests/test_walk.py`.

**P5 livré** : hygiène config & correctness. (1) **`config.exclude` sur `symbols.build`** — corrige une
désync réelle : le graphe excluait un dossier que les symboles gardaient → `symbols.jsonl` et `scripts.jsonl`
désynchronisés, rollup faussé (symboles orphelins d'un fichier hors-graphe). (2) **`--out DIR`** implémenté
(build écrit / lectures lisent un index déporté) — honore la promesse `.codemap.toml`/#7. (3) **`[git]
last_commit` retiré** — promesse morte (documentée, jamais implémentée, aucun consommateur → l'activer ne
faisait rien) ; code-map n'appelle jamais git. (4) **`.gitignore` écarté sur la mesure** : 0 fichier source
ignoré indexé à tort sur les 3 corpus (les skip-dirs par défaut suffisent) → pas de parseur spéculatif.
Verrous : `test_config_hygiene.py`.

**P6 livré** : surface de requête & contrat inter-repos. (1) **Enveloppe uniforme** (`ok`+`schema_version`
sur tout verbe, centralisée dans `_emit`) + **convention rc** (JSON → rc 0, `ok` dans le corps) + flag
**`--schema-version`** (négociation sans index). (2) **`callers --transitive`** (maille symbole, `calls.jsonl`)
et **`paths A B`** (chemin d'appel le plus court) — ne traversent que les arêtes résolues (canal d'honnêteté).
(3) **`where` `total`+`--offset`** (fin de la troncature muette). (4) **`map --max-tokens`** (budget prompt,
troncature signalée). (5) **Consommateur cockpit** : `schema_version` dans la clé de cache (bump → rebuild
auto) + **découplage du nom de fichier interne** de code-map. **Écarté sur mesure** : IDF/fuzzy/haystack-corps
de `where` (sonde de rappel → 0 reformulation à zéro sur le corpus) ; verbe `surface` (redondant avec
`map --include`). Verrous : `test_p6_query_contract.py` (code-map) + `test_codemap.py` (cockpit).

**P7 livré** : parité TypeScript. **Moteur `calls-ts-v1`** (`graph/typescript_calls.py`, tree-sitter, même
schéma figé que `calls-py-v1`, fusionné dans un seul `calls.jsonl` — `flow`/`paths`/`callers --transitive`
agnostiques au langage marchent sur le TS sans modif) : résolution `import` (avec **suivi de barrel**
`export … from`/`export *`), `direct`, `self` (`this.method`), `local` (closure), `heuristic` (méthode
d'instance à propriétaire unique), `indirect` (dispatch signalé). **Entry points TS** : routes tanstack/
react-router → `route <path>`, bootstrap `createRoot().render(<App/>)` → `app:<Composant>` (rendu de test
`@testing-library` exclu). **Symboles TS enrichis** : `const` non-UPPER, membres d'enum, namespace, `export
default` anonyme, re-exports barrel (`kind:"reexport"`, exclus du LUT de résolution). **`tsconfig extends`**
suivi. Schema **1.4.0** (bump additif voulu → invalide le cache cockpit, les projets TS se reconstruisent
avec leurs flots). Dogfood `cockpit/web` : 11 routes, 109 arêtes résolues (`indirect_ratio` 0.0). Écarté sur
mesure : inférence de type locale TS (corpus fonctionnel, 0.0 sans elle), callers imbriqués, project-refs/
monorepo (aucun corpus). Verrous : `test_typescript_calls.py`, `test_typescript_ts.py::test_symbol_enrichers_p7`.

**Transverse T livré** : passe de durcissement dédiée, **contrat-neutre** (aucun changement de comportement,
aucun bump de schéma) — elle verrouille des invariants tissés dans P1-P7 qui n'avaient pas de fixture propre.
(1) **Déterminisme cross-OS** : le même projet en CRLF ou LF → index byte-identiques (jsonl + manifests),
aucun `\r` en sortie (verrou #11). (2) **Contrat CLI** : balayage de TOUS les verbes de lecture (`where`,
`callers`(+`--transitive`), `paths`, `imports`, `flow --list`, `subsystems`, `subsystem`) → rc 0 + enveloppe
`ok`/`schema_version` uniforme ; échec logique en `ok:false` (rc 0) ; sans index, dégradation propre — le
contrat exact que parse le cockpit. (3) **Non-régression de ranking `where`** : ordre et tie-break (score ↓,
fichier, ligne) épinglés sur un corpus au score conçu. (4) **Volume** : `node_modules` de 300 fichiers ni
énuméré ni indexé (l'élagage P4 tient à l'échelle). Verrou unique : `test_transverse_hardening.py` (23 tests).

## Découverte d'entry points scopée au produit (v1.5.0)

Trouvé à la vérif live du cockpit (onglet Flow) : `find_entrypoints` ratissait **tout le repo** →
remontait comme « opérations » le **tooling** (`.claude/hooks/…::main`, `cli:.json/.py/.toml`) et les
**fixtures de test** (`tests/fixtures/…` : `cli:a`, `GET /ping`). Conséquence en aval : deux opérations de
même label (`cli:main`) où le hook, trié en tête, **masquait** le vrai `src/…/cli.py::main` côté consommateur
(le front adressait par label). Corrigé : `_in_product_scope(rel)` écarte dot-dossiers + scope de test de la
**découverte seule** — la carte `symbols`/`calls` reste complète (tests & tooling = code réel gardé), seule
la liste d'opérations se nettoie. Filtre ré-appliqué au jeu fusionné py+ts. `schema_version` bumpé 1.4.0 →
1.5.0 (invalide le cache cockpit). Dogfood : `code-map flow --list` sur code-map passe de 16 à 10 opérations,
zéro bruit, zéro collision de label.

## Dé-bruitage des appels `indirect` : collision de nom builtin↔projet (v1.6.0)

Trouvé en explorant le graphe Flow du cockpit : **énormément** d'arêtes `indirect` (18.3 %), dont **75 %
= `.get()`** (263). Cause : code-map omet déjà les méthodes d'objet externe (`.read_text`…), MAIS émet une
arête `indirect` pour un appel de méthode sur receveur non typé **si le nom matche une méthode projet**
(`attr in method_names`). Or `get` est à la fois `dict.get` (externe) ET le nom de 5 méthodes projet → chaque
`dict.get()` devenait un faux trou. Fix : `_BUILTIN_METHODS` (littéral explicite, jamais `dir()` — skew
Python 3.11 prod / 3.12 dev) ; un nom builtin sur receveur non typé est traité comme externe → **omis**. Le
receveur **typé** reste résolu (inférence de type, en amont). Dogfood : cockpit 18.3 % → 2.7 %, code-map
4.0 % → 3.8 % (pas de sur-omission ; dispatch-table/getattr conservés). Pattern transférable : une collision
de nom builtin↔projet transforme des appels externes en faux trous — l'omission cohérente dé-bruite sans rien
inventer.
