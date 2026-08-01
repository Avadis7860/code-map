# Changelog

Format : [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/) · versionnage [SemVer](https://semver.org/lang/fr/).

## [Non publié]

### Ajouté — verbe `check` : l'auto-diagnostic de l'index local (**aucun bump de schéma**)
- **Le défaut** : `docsmap` et `frontmap` portaient un `check` ; `codemap` non (`invalid choice: 'check'`).
  La seule map sans auto-diagnostic était donc celle dont l'index périme le plus vite — elle indexe le code,
  qui change à chaque commit. Écart mesuré le 2026-08-01 alors que les trois maps se veulent **jumelles**.
- **Le fix** : `query.check(index_dir, root, cfg)`, calqué sur ses deux jumeaux. Re-hache les sources et
  compare à `symbols.manifest.json` → `stale` / `added` / `removed`, chacun **nommé** (dire « pas frais »
  sans dire *quoi* n'est pas un diagnostic). Trois causes distinguées parce qu'elles ne se lisent pas
  pareil : sources bougées · **contrat périmé** (`schema_version`/`engines`/`available` — au bump, les
  symboles réutilisés par hash seraient périmés, sources inchangées ou non) · **rollup en retard** sur
  `symbols.jsonl`/`scripts.jsonl`, cas où `subsystems` mentirait sans le dire.
- **Le périmètre vient de `build`, pas d'une seconde énumération** : `symbols.resolve_extractors` /
  `iter_sources` / `source_state` sont extraits en **source unique** partagée. Un `check` qui réénumérerait
  de son côté rendrait un verdict sur un autre jeu de fichiers que l'index — un faux vert par construction.
  Verrouillé par `test_check_couvre_exactement_le_perimetre_de_build` (`exclude` compris).
- **Aucun emprunt, pas de `needs_index`** — comme chez les deux jumeaux : `check` diagnostique l'index
  **LOCAL**. Emprunter celui du répertoire principal changerait de sujet, « tu n'as pas d'index ici »
  deviendrait un verdict vert sur l'index d'un autre. Testé.
- Code de retour `0` frais / `1` sinon, **même contrat que `docsmap check` et `frontmap check`** : un shell
  peut brancher dessus indifféremment sur les trois. `schema_version` inchangé (1.6.0).

### Changé — un commentaire n'affirme plus une propriété d'un AUTRE repo
- `cli.py` disait « on dégrade proprement, **comme docs-map/front-map** ». C'était **faux à l'écriture**
  (les deux rendaient encore un vide trompeur) et rien ne le vérifiait ; le portage du 2026-07-31 a rendu la
  phrase vraie **par accident de calendrier**. L'assertion est retirée : ce fichier ne parle plus que de ce
  qu'il peut prouver localement. La parité du socle est désormais **mesurée** côté vault
  (`health.py::check_map_toolkit_parity` — verbe de socle absent → rouge).

### Ajouté — emprunt de l'index du répertoire principal depuis une worktree (**aucun bump de schéma**)
- **Le défaut** : les index dérivés ne sont pas versionnés (bon choix — caches reconstructibles, immunisés
  au skew mtime), donc `git worktree add` **ne les emporte pas**. Or le `work-loop` impose de travailler en
  worktree. Dans le seul endroit où l'on code, tout verbe de lecture répondait « index absent — lance
  `codemap build` » et l'appelant retombait sur `grep` : la règle **anti-archéologie** était structurellement
  inapplicable là où elle compte. Friction **par défaut**, à chaque feature, pas un cas limite.
- **Le fix** : `roots.main_worktree_root()` (stdlib pur — gitfile `.git` + `commondir`, **aucun**
  sous-processus `git`, le cœur reste sans dépendance obligatoire) ; `cli._resolve(borrow=True)` sur les
  verbes de **lecture** lit l'index du répertoire de travail principal quand la worktree n'a pas le sien.
- **Les verbes qui ÉCRIVENT n'empruntent JAMAIS** (`borrow=False`) : ils écriraient l'index de la feature
  dans le répertoire principal, corrompant en silence celui de `dev`. Ce sont `build` **et `map`** — le nom
  de `map` ne dit pas qu'il écrit, mais `render.build_repo_map` appelle `symbols.build` ; le critère est
  « écrit-il dans `index_dir` ? ». Gardé par test paramétré sur les deux. `--out` explicite l'emporte et
  n'emprunte pas.
- **Fraîcheur annoncée sur stderr**, pas dans l'enveloppe JSON : l'index du principal ignore le code de la
  worktree (suffisant pour du repérage, pas pour de la revue) et l'invariant maison est « jamais de cap
  silencieux ». Le choix du canal est **délibéré** — l'enveloppe est un contrat figé dont tout ajout de champ
  impose un bump, donc un **rebuild d'index chez tous les consommateurs** : disproportionné pour une
  information d'ergonomie CLI. **`schema_version` inchangé (1.6.0), stdout byte-identique.**
- **Fail-soft intégral** : `.git` répertoire, gitfile mal formé, `commondir` absent, dépôt nu ⇒ aucune racine
  devinée, comportement d'aujourd'hui à l'identique. Rien à emprunter ⇒ le message « index absent » mot pour mot.

### Changé — dé-bruitage des appels `indirect` (schema_version **1.5.0 → 1.6.0**)
- Un appel de méthode au nom **builtin** (`get`/`keys`/`resolve`/`split`/… — `_BUILTIN_METHODS`) sur un
  receveur au **type inconnu** est désormais **omis** (traité comme externe, comme `.read_text`/`.append`
  déjà), au lieu d'être émis en `indirect` juste parce que le nom **collisionne** avec une méthode projet.
- Motif : `get` = `dict.get` (externe, ubiquiste) ET nom de 5 méthodes projet sur cockpit → chaque `dict.get`
  trébuchait sur la porte `attr in method_names` et devenait un faux trou. **Dogfood** : cockpit
  **18.3 % → 2.7 %** d'`indirect` (263 `.get` omis) ; code-map 4.0 % → 3.8 % (pas de sur-omission). Le vrai
  dispatch dynamique (dispatch-table, getattr, méthodes projet non-builtin ambiguës) reste `indirect`.
- **Rien d'inventé** (canal d'honnêteté intact) ; le receveur **typé** reste résolu (inférence de type, en
  amont de l'exclusion). Aucun champ/kind retiré. Bump VOULU : invalide le cache cockpit → flots reconstruits nets.

### Changé — découverte d'entry points scopée au produit (schema_version **1.4.0 → 1.5.0**)
- `find_entrypoints` n'inspecte plus que la **surface produit** : le **tooling** (dot-dossiers `.claude`,
  `.github`, `.vscode`…) et le **scope de test** (`tests/`, `fixtures/`, `test_*.py`, `*_test.py`,
  `conftest.py`) ne remontent plus comme opérations. Ils polluaient le sélecteur Flow de **chaque** projet
  (`.claude/hooks/post-edit-check.py::main`, `cli:.json/.py/.toml`, fixtures `cli:a`/`GET /ping`) et créaient
  de **fausses collisions** `cli:main` où le hook, trié en tête, **masquait** le vrai `src/…/cli.py::main`.
- **N'affecte QUE les opérations** (`find_entrypoints` + le filtre au merge py+ts) — `symbols.jsonl` /
  `calls.jsonl` restent **inchangés** : tests & tooling restent du code réel dans la carte. Filtre appliqué
  aussi au jeu fusionné pour couvrir le TS. Surchargeable par `.codemap.toml [perimeter] exclude`.
- **Bump VOULU** : invalide le cache cockpit (clé `(sha, schema_version)`) → les opérations déjà indexées se
  reconstruisent, nettoyées. Aucun champ retiré (additif). Déterminisme byte-identique conservé.

### Tests (durcissement transverse T — passe dédiée, **contrat-neutre**, aucun bump de schéma)
- **Déterminisme cross-OS verrouillé** (`test_transverse_hardening.py`) : le même projet écrit en `\r\n` ou
  `\n` produit des index **byte-identiques** (les 6 fichiers jsonl + manifests) et **aucun `\r`** ne fuit
  dans la sortie — verrou du correctif multi-OS #11 (lecture newline-universelle neutralise `core.autocrlf`).
- **Contrat CLI balayé sur TOUT verbe de lecture** : `where`/`callers`(+`--transitive`)/`paths`/`imports`/
  `flow --list`/`subsystems`/`subsystem` → chacun rc 0 avec enveloppe `ok` + `schema_version` ; l'échec
  logique reste `ok:false` dans le corps (rc 0) ; sans index bâti, dégradation propre uniforme
  (`ok:false` + raison actionnable, jamais de traceback). C'est le contrat exact que parse le cockpit.
- **Non-régression de ranking `where`** : corpus au score conçu → ordre et tie-break (score ↓, puis fichier,
  puis ligne) épinglés ; corpus zéro-score exclu. Un changement de pondération de `_score` casse le test.
- **Volume** : un `node_modules` de 300 fichiers n'est ni énuméré ni indexé (invariant de comptage
  déterministe) — l'élagage du walk (P4) tient à l'échelle, bout-en-bout jusqu'à `symbols.jsonl`.

### Ajouté (durcissement P7 — parité TypeScript)
- **Moteur `calls-ts-v1`** (`graph/typescript_calls.py`) : graphe d'appels TypeScript par tree-sitter, au
  **même schéma figé** que `calls-py-v1` — 1 ligne/site d'appel, `resolution`/`confidence`, arête `indirect`
  signalée, `branch`/`order`. Fusionné dans le **même `calls.jsonl`** que Python (`calls.generate` est
  multi-langage) → `flow`/`paths`/`callers --transitive` (agnostiques au langage) marchent sur le TS **sans
  modification**. Résolution appuyée sur les **liaisons d'import nommées** de TS (plus précises que Python) :
  `import` (avec **suivi de barrel** `export … from` / `export *` jusqu'à la vraie définition), `direct`
  (même fichier), `self` (`this.method()`), `local` (closure du corps), `heuristic` (méthode d'instance à
  propriétaire unique), `indirect` (dispatch dynamique — signalé, jamais inventé).
- **Entry points TypeScript** : routes **tanstack**/**react-router** (`createRoute({path, component})`,
  `{path, element:<C/>}`) → opération `route <path>` ; **bootstrap** d'app (`createRoot(el).render(<App/>)`,
  `ReactDOM.render`) → `app:<Composant>`. Le composant est résolu en son id `file::Composant` via les imports
  (composant hors périmètre → pas d'entrée fantôme). Le `render(<X/>)` nu de `@testing-library` est **exclu**
  (un rendu de test n'est pas une opération produit).
- **Symboles TS enrichis** (`engines/typescript_ts.py`) : `const` **non-UPPER** objet/tableau, membres
  d'**enum** (`kind:"field"`, scope = enum), **namespace** + ses membres (scope = namespace), `export default`
  **anonyme** (nommé `"default"`), **re-exports barrel** (`export {x} from` / `export {a as b} from` →
  `kind:"reexport"`, nom exporté). Les `reexport` sont **exclus** du LUT de résolution d'appels (pointeurs,
  pas définitions → pas de fausse ambiguïté).
- **`tsconfig extends`** suivi dans `_load_aliases` (chaîne bornée, enfant gagnant) : les alias `paths` d'une
  base partagée arrivent enfin — cas très courant (un `tsconfig.json` de repo étend une base). `baseUrl` d'un
  autre dossier (rare, aucun corpus) différé.
- **Contrat `schema_version` → 1.4.0** (additif) : nouveau moteur + nouveaux `kind` TS. Bump **voulu** — il
  invalide le cache d'index cockpit (clé `(sha, schema)`) → les projets TS déjà indexés se **reconstruisent
  avec leurs flots TS** (dogfood exact du mécanisme du trou porté #1, P6).

### Écarté (durcissement P7 — sur mesure)
- **Inférence de type locale TS** (`const w = new Widget(); w.paint()` lié au ctor, façon P3 Python) : le
  corpus réel (`cockpit/web`) est **fonctionnel** (peu de classes appelées sur instance) — `indirect_ratio`
  déjà **0.0** sur 109 arêtes sans elle. Point d'extension noté, pas de machinerie spéculative.
- **Callers imbriqués** (handlers `const onX = () => …` comme *callers* séparés) : les appels utiles du corps
  d'un composant sont **top-level** dans l'arrow → déjà captés ; l'imbrication ajouterait du bruit sans gain
  mesuré.
- **`tsconfig` project-references / monorepo** : aucun corpus ne l'utilise → différé (pas de forward-eng).

### Ajouté (durcissement P6 — surface de requête & contrat inter-repos)
- **Enveloppe de sortie uniforme** : tout verbe JSON porte désormais `ok` (bool) + `schema_version`
  (centralisé dans `cli._emit`). Le succès est `ok:true` ; un échec **logique** (entrée introuvable, index
  absent, sous-système inconnu) est `ok:false`+`reason` — plus de clés d'erreur ad-hoc (`error` de
  `subsystem` remplacé par `ok:false`/`reason`). **Convention de code de retour** : les verbes JSON sortent
  **rc 0** ; le succès logique se lit dans `ok` (documenté dans `schema-contract.md`). C'est déjà le contrat
  de fait du consommateur cockpit (il parse le JSON quel que soit rc).
- **Flag `--schema-version`** : `codemap --schema-version` imprime la version du contrat et sort, **sans
  index** — un consommateur l'interroge avant tout `build` pour câbler sa clé de cache / vérifier la compat.
- **`callers --transitive`** : callers **transitifs au niveau symbole** (graphe d'appels `calls.jsonl`) au
  lieu du graphe d'imports fichier — analyse d'impact « qui atteint cette fonction » (remontée BFS bornée,
  ne traverse que les arêtes résolues : une `indirect` sans cible n'ouvre pas de remontée).
- **Verbe `paths A B`** : chemin d'appel **le plus court** `A → B` sur le graphe d'exécution (BFS borné,
  voisins triés → déterministe). `ok:false` explicite si aucun chemin (ou symbole introuvable).
- **`where` : `total` + `--offset`** (pagination) → fin de la **troncature silencieuse** : l'appelant sait
  combien de symboles matchent au-delà de la fenêtre `top_k` et peut paginer.
- **`map --max-tokens N`** : budget de tokens (~chars/4) — la carte est injectée dans un prompt worker
  (contexte fini) → borne **honnête** en tokens plutôt que par le seul proxy `--max-files` ; troncature
  signalée (`budget N tokens`), jamais silencieuse.
- **Consommateur cockpit mis à jour** (`cockpit/src/cockpit/codemap/`) : clé de cache d'index enrichie de
  `schema_version` (bump de schéma → rebuild auto, plus de vidage manuel) et **découplage du nom de fichier
  interne** de code-map (marqueur de cache propre au cockpit, plus de peek sur `.codemap/calls.manifest.json`).

### Écarté (durcissement P6 — sobriété, sur mesure)
- **Enrichissement de `where` (IDF, fuzzy, haystack corps/docstring complète) : différé.** Sonde de rappel
  sur le corpus réel (8 reformulations multi-mots) → **aucune ne tombe à zéro** (min 2 hits, la plupart 5/5) :
  le scoring couverture+bonus-nom absorbe déjà les reformulations. Pas de douleur de rappel mesurée → pas
  d'IDF/fuzzy spéculatif ni d'indexation de corps (bloat d'index + risque de non-déterminisme non justifiés).
  `total`+pagination (le vrai trou : troncature muette) livrés à la place. Reste un item futur si un corpus
  fait apparaître un rappel-zéro réel.
- **Verbe `surface <file>` : écarté** — `map --include <file>` rend déjà la surface publique d'un fichier ;
  une variante JSON dédiée serait redondante.

### Corrigé (durcissement P5 — hygiène config & correctness)
- **`config.exclude` désormais appliqué à `symbols.build`** (`symbols.py`). Avant : le graphe d'imports
  (`graph/build`) excluait un dossier via `config.exclude`, mais `symbols.build` l'**ignorait** → les
  symboles du dossier exclu restaient dans `symbols.jsonl` alors que leur fichier était absent de
  `scripts.jsonl` → **périmètres désynchronisés** et **rollup faussé** (symboles orphelins d'un fichier
  hors-graphe). `symbols.build` prend un paramètre `exclude` (câblé sur `cfg.exclude` par la CLI) → symétrie
  fermée. Verrou : `test_symbols_scripts_perimeter_symmetry` (mêmes fichiers des deux côtés).

### Ajouté (durcissement P5)
- **Flag `--out DIR`** (partagé par toutes les sous-commandes) : redirige l'emplacement de l'index (défaut
  `<root>/.codemap`). `build --out X` écrit dans X ; `where/flow/... --out X` y lisent. Honore une promesse
  documentée (`.codemap.toml`, `weak-points #7`) jusqu'ici absente de `cli.py`. Cas d'usage : indexer une
  source read-only, un cache d'index dédié hors du repo. Verrou : `test_out_flag_redirects_index`.

### Retiré (durcissement P5 — promesse morte)
- **Champ de config `[git] last_commit` / `Config.git_last_commit`** supprimé (`config.py`, `.codemap.toml`,
  `architecture.md`, `multi-os.md`). C'était une **promesse non tenue** : documenté comme enrichissement
  git opt-in, mais **jamais implémenté** (aucun lecteur, aucun consommateur) → l'activer (`= true`) ne
  faisait **rien**, silencieusement. Plutôt qu'un demi-shell-out git pour zéro besoin réel, on retire la
  promesse : code-map n'appelle **jamais** git (fraîcheur par hash de contenu) — story multi-OS renforcée.
- **`.gitignore` respecté : écarté sur la mesure.** Comptage sur les 3 corpus réels (code-map/cockpit/
  front-map) : **0** fichier source git-ignoré actuellement indexé à tort (les répertoires par défaut —
  `node_modules`/`dist`/`build`/caches — couvrent déjà les coupables). Pas de bug, pas de douleur
  consommateur → pas de parseur `.gitignore` spéculatif (reste un item futur si un corpus le justifie).

### Performance (durcissement P4 — élagage de la descente)
- **`core/walk.py` coupe la descente au lieu de matérialiser tout l'arbre.** Avant : `sorted(root.rglob("*"))`
  énumérait (et `stat`ait) **tous** les chemins du dépôt avant de filtrer — sur le cockpit, ~19 k chemins
  (dont ~10,5 k dans `node_modules`, ~1,2 k dans `.git`) stat'és pour indexer **85** `.py`, et ce **×7 passes
  par build** (symbols + scripts + calls + manifests + entry points). Désormais `os.walk` élague `dirnames`
  in-place → `node_modules`/`.git`/`.venv`/caches **jamais ouverts**. Sortie **byte-identique** : les fichiers
  retenus sont re-triés par leur `Path` (même clé que l'ancien `sorted(rglob)`) → l'ordre des lignes de
  `symbols.jsonl` et les rollups committés ne bougent pas (aucun bump de schéma : P4 est **neutre au
  contrat**).
- **Mesuré (build `--force`)** : code-map 2.26→**0.30 s** (7,5×), cockpit 8.62→**0.71 s** (**12×**), front-map
  2.23→**0.17 s** (13×). Rebuild à vide (rien de changé) sur cockpit : 8.17→**0.70 s**.
- **Garde symlink** : `os.walk(followlinks=False)` + élagage des dossiers liés + saut des fichiers liés →
  anti-boucle et pas d'indexation hors arbre. Verrouillé par `tests/test_walk.py` (équivalence à la référence
  `sorted(rglob)`, élagage sans ouverture, symlinks fichier/dossier).
- **Scope délibérément resserré** (grounding sur la mesure) : l'incrémental **par fichier** de `scripts.jsonl`
  et `calls.jsonl` a été **écarté** — leurs records sont **cross-fichier** (`imported_by`, résolution des
  callees dépendent d'AUTRES fichiers), donc une réutilisation par hash de fichier serait un **bug de
  correction**, pas une optimisation ; et le parallélisme opt-in a été écarté car le coût dominant était
  l'**énumération**, pas le parsing (déjà parse-once en P1) — builds désormais sub-seconde. Voir le
  post-mortem de la mission pour la trace de décision.

### Ajouté (durcissement P3 — profondeur de résolution d'appels)
- **`resolution:"local"`** dans `calls.jsonl` (schema **1.2.0**, confiance haute) — trois liaisons locales,
  bornées et honnêtes, résolvent ce qui l'était statiquement sans quitter l'AST : **fonction locale/closure**
  (`def helper(): …` puis `helper()` — jusqu'ici **omise en silence**, désormais une arête vers le qualname
  pointé), **alias de fonction** suivi (`fn = g ; fn()`), et **méthode via type local inféré** (`w = Widget()`
  ou paramètre annoté `w: Widget`, puis `w.paint()` → `Widget.paint`, lève l'homonymie). Un nom **réaffecté**
  est *empoisonné* → retombée sur `heuristic`/omis : **jamais d'arête devinée** (le canal d'honnêteté tient).
- **Dogfood mesuré** (avant→après) : `indirect_ratio` code-map 0.047→**0.033** (−30 %), cockpit 0.231→**0.186**
  (−19 %), front-map 0.074→**0.057** (−23 %) ; +66/+152/+11 arêtes `local`, **0 fantôme** (chaque callee est
  un vrai symbole/caller du périmètre).

### Corrigé (P3 — cache de symboles périmé après upgrade d'extraction)
- **`symbols.build` invalide la réutilisation par hash au bump de `schema_version`** (`symbols.py`). Avant :
  la signature de réutilisation était `(engines, available)` seulement → une évolution d'extraction (P1
  récursif) qui bumpe le schéma **sans** changer le nom d'engine (`ast-py-v1`) laissait chaque fichier au
  contenu inchangé garder ses **symboles superficiels PÉRIMÉS** (closures manquantes) → index silencieusement
  incomplet après upgrade. Signature désormais `(schema_version, engines, available)`. Découvert au dogfood
  P3 (une closure `_unwrap_export` traçable côté appels mais absente de `symbols.jsonl`). Régression
  verrouillée (`test_schema_bump_invalidates_hash_reuse`).

### Ajouté (durcissement P2 — découverte d'entry points élargie)
- **`find_entrypoints`** (`graph/calls.py`) reconnaît désormais, au-delà des décorateurs de route et des
  tables de dispatch : **argparse** (`add_parser("verb")`↔`set_defaults(func=…)`, liaison locale ou
  chaînée — code-map découvre enfin SES propres verbes), **click/typer** (`@app.command()`),
  **enregistrement fonctionnel de route** (`add_api_route`/`add_url_rule`), et le bloc `__main__`. Résultat
  dédupliqué + trié. Un CLI argparse (le cas Python le plus courant) expose enfin ses flots.

### Ajouté (durcissement P1 — extraction récursive & parse-once)
- **Extraction Python récursive** (`engines/python_ast.py`, schema **1.1.0**) : descente dans toutes les
  portées → fonctions/classes **imbriquées** (closures, `scope` = qualname pointé), **champs de classe**
  annotés (`kind:"field"` — les dataclasses/TypedDict cessent d'être des coquilles vides), **décorateurs**
  (champ `decorators`), **type aliases** Python (`kind:"type"`), marqueur **async**, définitions
  **conditionnelles** (`if TYPE_CHECKING`/`try`). Additif : aucun champ figé retiré.
- **`schema_version`** dans chaque manifest (`symbols`/`scripts`/`calls`/`code-map`) — socle de négociation
  de contrat inter-repos.

### Performance (P1)
- **Parse-once** (`core/pyast.py`) : un fichier n'est `ast.parse`é qu'**une seule fois par build**, partagé
  par symboles + graphe d'imports + calls + découverte d'entry points (fin des 4-5× re-parse). Cache par
  hash de contenu → jamais de résultat périmé ; vidé en tête de `codemap build`.

### Corrigé
- **Dégradation gracieuse sur index absent** : un verbe de lecture (`where`/`callers`/`imports`/
  `subsystems`/`subsystem`) lancé sans `.codemap/` bâti rend désormais un message actionnable
  (`{"ok": false, "reason": "index absent — lance \`codemap build\`"}`, exit 0) au lieu d'un traceback
  (`where`) ou d'une réponse faussement vide (`subsystems`/`callers`/`imports`). Parité avec docs-map/
  front-map. Garde `needs_index` déclarée sur les sous-parsers de lecture, appliquée dans `cli.main()`.

### Ajouté
- **Graphe d'appels ordonné `calls.jsonl`** (`graph/calls.py`, moteur `calls-py-v1`) — nouveau niveau de
  cascade branché dans `codemap build` (après symboles, avant rollup). Là où `scripts.jsonl` donne les
  imports (non ordonnés), `calls.jsonl` donne le **flot d'exécution** : 1 ligne par site d'appel, dans
  l'**ordre source**, avec la **pile de branches** englobantes (`If:body`, `For:body`, `Try:handlers`…).
  Résolveur 3-tiers backé par le graphe d'imports + `symbols.jsonl` : `direct` (même fichier), `import`
  (`mod.attr`, **tranche les collisions de noms** — ex. 8 fichiers définissant `cli_dispatch`), `self`
  (méthode de la classe englobante), `heuristic` (nom nu ou méthode d'instance à propriétaire unique,
  confiance basse). **Canal d'honnêteté** (hérité de `signals` de front-map) : appels stdlib/tiers **omis** ;
  appels intra-projet non résolvables émis comme arêtes **`indirect`** signalées (`via` pointe le suspect :
  `dispatch-table:<table>` — y compris en deux temps `h = T[k]; h()` —, `instance-method:<m>` avec candidats,
  `getattr`, `registry`) ; **jamais d'arête inventée sur collision**. `calls.manifest.json` porte
  `indirect_ratio` (fraction partielle *by design*). Contrat figé : `docs/schema-contract.md`.
- **Verbe `codemap flow <opération>`** (`flow.py`) — flot d'exécution d'une opération : BFS **borné**
  (`--depth`) depuis un entry point sur `calls.jsonl` → sous-graphe `{operation, entry, nodes, edges,
  stats}`. **Entry points auto-découverts** (`calls.manifest.json` → `entrypoints`) : routes API
  (`@router.get/post/websocket`, handlers **imbriqués** en factory `make_router()` inclus) + verbes CLI
  (tables de dispatch `{"gate": _h_gate}`). `codemap flow --list` énumère les opérations ; `--format
  mermaid` sérialise un `flowchart TD` collable (résolues pleines, `indirect` en pointillé + `via`). Les
  arêtes indirectes figurent comme **feuilles signalées** (jamais masquées). Prouvé cockpit : 46 opérations
  (31 routes + 15 verbes), `GET /api/onboarding` → flot lisible (indirect_ratio 0.27).
- Squelette de repo autonome (package `src/codemap/`, `pyproject.toml`, CLI unifié `codemap`).
- Documentation d'architecture : couches moteur → graphe → rollup → requête (`docs/architecture.md`).
- Contrat de schéma figé inter-repos (`docs/schema-contract.md`).
- Politique multi-OS (WSL / VM Debian / macOS) et déterminisme de l'index (`docs/multi-os.md`).
- Registre des points faibles hérités + le correctif décidé pour chacun (`docs/weak-points.md`).
- Configuration par repo cible `.codemap.toml` (périmètre, sous-systèmes, câblage) remplaçant le
  vault-specific câblé en dur.

### En cours (extraction depuis le vault, outil par outil)
- Moteurs d'extraction : `ast-py-v1` (Python), `tree-sitter-ts-v1` (TypeScript).
- Index de symboles + requête lexicale bornée.
- Graphe d'imports Python + cycle de vie (kind/status/orphan).
- Rollup par sous-système + requêtes `where/callers/imports/subsystems`.
- Rendu markdown de carte portable (injection prompt).

### Différé
- Graphe d'imports **TypeScript** (résolution des imports relatifs via tree-sitter) — module
  scaffoldé (`graph/typescript_imports.py`), implémentation à valider sur un repo TS cobaye.
