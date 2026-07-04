# Contrat de schéma (figé)

Ces schémas sont un **contrat inter-repos** : le `cockpit` (et tout autre consommateur) lit ces JSONL.
On peut faire évoluer un **moteur** d'extraction (`engine`) sans changer le schéma ; changer un schéma
est un **breaking change** (bump de version + entrée CHANGELOG). Chaque record porte son `engine` pour
que le consommateur sache quel extracteur l'a produit.

## Enveloppe de sortie, codes de retour & négociation de version (P6)

Chaque **verbe de lecture** (`where`, `callers`, `imports`, `flow`, `paths`, `subsystems`, `subsystem`,
`map`) émet un objet JSON sous **enveloppe uniforme** :

```json
{ "ok": true, "schema_version": "1.4.0", "engine": "...", "...": "charge utile du verbe" }
```

- **`ok`** (bool) : `true` = succès ; `false` = échec **logique** (entrée introuvable/ambiguë, index absent,
  sous-système inconnu, aucun chemin) — accompagné de **`reason`** (message lisible). Un consommateur teste
  `ok`, jamais une clé d'erreur ad-hoc.
- **`schema_version`** : la version du contrat qui a produit ce payload (négociation — cf. ci-dessous).
- **Code de retour** : les verbes JSON sortent **rc 0**, y compris sur `ok:false`. Le succès **logique** se
  lit dans le corps (`ok`), pas dans `rc` — un `ok:false` n'est pas un crash. (Seul `flow --format mermaid`,
  qui n'émet pas de JSON, propage `ok` dans son rc.) Un `rc ≠ 0` signale une **panne** (traceback, argv
  invalide), pas un résultat vide. Le consommateur cockpit applique déjà cette règle : il parse le stdout
  JSON quel que soit rc, et ne lève que sur un stdout **illisible**.

**Négociation de version.** `codemap --schema-version` imprime la version du contrat (ici `1.4.0`) et sort,
**sans index bâti** — un consommateur l'interroge avant tout `build` pour (a) inclure `schema_version` dans
sa **clé de cache** d'index (un bump ⇒ rebuild, jamais un index périmé servi), et (b) vérifier la
compatibilité majeure. La même valeur figure dans chaque manifest (`schema_version`) et dans l'enveloppe de
chaque verbe. Évolution **additive** : incrément mineur quand on AJOUTE un `kind`/champ/valeur ; un
consommateur d'une version antérieure ignore simplement les nouveautés (jamais de retrait/renommage).

**Verbes de graphe d'appels (maille symbole, `calls.jsonl`).** `callers <sym> --transitive` remonte le
graphe d'exécution (« qui atteint cette fonction », analyse d'impact) ; `paths <A> <B>` rend le chemin
d'appel **le plus court** `A → B`. Tous deux ne traversent que des **arêtes résolues** (une `indirect`, sans
cible, est une feuille signalée : un chemin ne passe pas par un trou d'honnêteté). Sans `--transitive`,
`callers` reste sur le graphe d'**imports** (maille fichier) — les deux mailles sont distinctes et le
payload porte `graph:"calls"` vs les champs `files`/`imported_by` du graphe d'imports.

## `symbols.jsonl` — 1 ligne par symbole (cache local, non versionné)

```json
{
  "name": "build_map",
  "kind": "function",          // function | method | class | type | const | field | module
  "signature": "build_map(symbols: list, scripts: list) -> list",
  "file": "src/codemap/rollup.py",  // chemin POSIX relatif à la racine indexée
  "line": 73,
  "scope": "module",           // "module", nom de classe, ou qualname POINTÉ pour un symbole imbriqué (Outer.Inner, factory)
  "lang": "python",            // python | typescript
  "lead": "Join symboles × graphe → 1 record par sous-système.",  // 1re ligne de docstring/JSDoc, ≤80c
  "hash": "sha256 du segment source du symbole",
  "decorators": ["dataclass"]  // OPTIONNEL (présent si non vide) — décorateurs unparse'd · additif schema 1.1
}
```
**Extraction récursive (schema 1.1)** : l'extracteur Python descend dans TOUTES les portées → fonctions/
classes **imbriquées** (closures incluses, `scope` = qualname pointé), **champs de classe** annotés
(`kind:"field"`, ex. dataclass/TypedDict), **décorateurs** (`decorators`), **type aliases** Python
(`kind:"type"`), marqueur **async** (préfixe `async ` dans la signature), définitions **conditionnelles**
(`if TYPE_CHECKING`/`try`). **Enrichissement TS (schema 1.4, P7)** : `const` non-UPPER objet/tableau, membres
d'**enum** (`kind:"field"`, scope = enum), **namespace** + membres (scope = namespace), `export default`
anonyme (`"default"`), **re-exports barrel** (`export {x} from` → `kind:"reexport"`, nom exporté ; ce sont des
pointeurs, exclus de la résolution d'appels). Évolution **additive** : aucun champ retiré/renommé ; un
consommateur 1.0 ignore simplement `decorators` et les nouveaux `kind`.

Accompagné de `symbols.manifest.json` : `{schema_version, engines, available, langs, file_count,
symbol_count, file_hashes: {rel: sha}}`. `schema_version` (**1.4.0**, présent aussi dans les manifests
`scripts`/`calls`/`code-map`) permet à un consommateur de négocier le contrat. `file_hashes` pilote le build **incrémental** (fichier inchangé → symboles
réutilisés). **Pas de `project_root` absolu** (R4) : ce serait le seul champ non déterministe cross-OS ;
le manifest reste byte-identique WSL/Debian/macOS. `schema_version`+`engines`+`available` = signature de
réutilisation : si l'un change entre deux builds (tree-sitter installé entre-temps, **ou upgrade
d'extraction P1/P3 qui bumpe le schéma**), la réutilisation par hash est invalidée (re-parse forcé) — sinon
un `.ts` hashé à 0 symbole resterait vide, **ou un `.py` au contenu inchangé garderait des symboles PÉRIMÉS
(superficiels) après upgrade de code-map**.

## `scripts.jsonl` — 1 ligne par fichier (graphe d'imports + cycle de vie), **multi-langage**

Une seule et même forme de ligne pour Python **et** TypeScript (fusionnés dans un unique fichier) : les
consommateurs (`query`, `rollup`) lisent les champs de façon opaque, sans jamais supposer l'extension.

```json
{
  "path": "src/codemap/rollup.py",
  "kind": "lib",               // py: lib|cli|hook|test|migration|fixture · ts: lib|test
  "imports": ["src/codemap/symbols.py"],       // arêtes directes (résolues au périmètre)
  "imported_by": ["src/codemap/query.py"],     // arêtes inverses
  "wired_in": ["config/pipeline.json"],        // câblage NON-import (basename cité par chaîne de chemin)
  "consumers": 2,
  "subsystems": ["query", "rollup"],           // sous-systèmes qui le consomment
  "status": "indispensable",   // multi-tool | indispensable | orphan | exempt
  "is_orphan": false,
  "test": "tests/test_rollup.py"               // test associé (py: test_<stem> · ts: <stem>.test) ou null
}
```

**Résolution des arêtes par langage** (même schéma de sortie) :
- **Python** (`graph/build.py`) : imports AST résolus par **stem** de module au périmètre.
- **TypeScript** (`graph/typescript_imports.py`, tree-sitter) : `import … from`, `export … from`,
  `import()` dynamique, `require()` ; spécifieur résolu via **alias tsconfig** (`@/*`→`src/*`, lus dans le
  `tsconfig.json` du repo cible), **relatif**, **extensions** `.ts/.tsx/.mts/.cts` puis **barrels**
  `index.*`. Bare packages (`react`, CSS d'un package) ignorés (hors périmètre). `import type` = arête.

Accompagné de `scripts.manifest.json` : `{engines, ts_available, sources: {rel: sha}}` → fraîcheur par hash
(pas de faux-rouge mtime après checkout/merge) ; `engines`+`ts_available` font partie de la signature (un
`.ts` graphé sans arêtes faute de tree-sitter est re-généré après installation de `[ts]`).

## `calls.jsonl` — 1 ligne par SITE D'APPEL (graphe d'exécution ordonné, cache local)

Là où `scripts.jsonl` répond « quel fichier importe quel fichier » (ensemble **non ordonné**),
`calls.jsonl` répond « **comment se déroule** l'opération » : quelle fonction appelle quelle fonction,
**dans l'ordre source**, **sous quelle branche**, et **avec quelle confiance de résolution**. C'est le
niveau qui alimente la requête `codemap flow <opération>` (BFS borné depuis un point d'entrée) et le rendu
visuel du cockpit. Une ligne = un `ast.Call` d'un corps de fonction du périmètre.

```json
{
  "caller": "src/codemap/cli.py::_cmd_build",   // "file::qualname" (qualname = "func" | "Classe.méthode")
  "callee": "src/codemap/symbols.py::build",    // cible résolue "file::qualname", ou null si non résolu
  "callee_name": "build",      // nom appelé BRUT (toujours présent, même pour les arêtes indirectes)
  "line": 46,
  "order": 2,                  // index séquentiel de l'appel DANS le corps de caller (ordre source)
  "branch": ["If:body"],       // pile des gardes englobantes ("If:orelse", "For:body", "Try:handlers"…) ; [] = corps direct
  "resolution": "import",      // direct | import | self | heuristic | indirect
  "confidence": "high",        // high | low
  "kind": "call",              // call | ctor | indirect
  "via": null,                 // arête indirecte : "<mécanisme>:<suspect>" (dispatch-table:_HANDLERS…) ; sinon null
  "candidates": [],            // collision non tranchée : ["fileA::name", "fileB::name"] ; sinon []
  "lang": "python"
}
```

**Taxonomie de résolution** (du certain au signalé — jamais d'arête inventée) :
- **`direct`** — `foo()` résolu vers un symbole module-scope du **même fichier**. `confidence:"high"`.
- **`import`** — `mod.baz()` où `mod` est un module importé **du périmètre** → lié à son fichier via le
  graphe d'imports, `baz` cherché module-scope là. **C'est ce qui tranche les collisions de noms**
  (ex. plusieurs fichiers définissent `build`/`generate` : `mod.` désambiguïse). `confidence:"high"`.
- **`self`** — `self.bar()`/`cls.bar()` résolu vers une méthode de la **classe englobante**. `high`.
- **`local`** (schema 1.2, P3) — résolu par une liaison **LOCALE** au corps appelant, `confidence:"high"` :
  (a) appel d'une **fonction locale/closure** (`def helper(): …` puis `helper()` — désormais un symbole
  grâce à l'extraction récursive P1) → callee = qualname pointé `file::caller.helper` ; (b) **alias de
  fonction** suivi (`fn = g ; fn()` → cible réelle de `g`) ; (c) **méthode via type local inféré**
  (`w = Widget()` ou paramètre annoté `w: Widget`, puis `w.paint()` → `Widget.paint`, sans quitter l'AST).
  Borné : un nom **réaffecté** est *empoisonné* (retombée sur `heuristic`/omis) — jamais d'arête devinée.
- **`heuristic`** — nom nu résolu vers un unique symbole module-scope **ailleurs** dans le projet
  (ré-export/wildcard) : arête proposée en `confidence:"low"`.
- **`indirect`** — non résolvable statiquement : `callee:null`, `via` renseigne le mécanisme et pointe le
  suspect. Motifs détectés : `dispatch-table:<table>` (`d[k]()`), `registry:<reg>` (`.get()` sur un
  `*_registry()`), `dynamic-call`/`getattr` (`getattr(x,n)()`, `f()()`), `instance-method:<attr>` (appel
  de méthode sur variable non typée dont le nom matche une méthode projet), `self-method-unresolved:<attr>`
  (héritée/externe), `ambiguous:<name>`/`ambiguous-module-attr` (plusieurs candidats → `candidates` listés).
  **v1.6.0** : `instance-method:<attr>` n'est émis que pour des noms **non-builtin**. Un appel de méthode au
  nom **builtin** (`get`/`keys`/`resolve`/`split`/…, cf. `_BUILTIN_METHODS`) sur un receveur non typé est
  traité comme **externe → omis** (c'est presque toujours `dict.get`/`Path.resolve`), même si le nom
  collisionne avec une méthode projet — sinon il fabriquait une fausse arête `indirect` (le récepteur **typé**
  reste résolu par inférence de type, en amont).

**Règle d'honnêteté (hérité du canal `signals` de front-map, pas réinventé).** Un appel vers stdlib/tiers
(hors périmètre, builtin, méthode d'objet externe) est **omis** (pas une arête). Un appel intra-projet
**non résolvable** est émis comme arête **`indirect`** (un trou signalé) plutôt qu'omis en silence : le
saut d'indirection *est* l'information (les coutures d'entrée du framework — dispatch CLI, registres — sont
délibérément indirectes). **Jamais** de choix arbitraire sur collision : scope lexical gagne, sinon import
explicite gagne, sinon `heuristic`/`candidates` ou `indirect`.

Accompagné de `calls.manifest.json` : `{engine, sources: {rel: sha}, edges_resolved, edges_indirect,
indirect_ratio, caller_count, entrypoints}` → fraîcheur par hash (comme `scripts.manifest.json`) ;
`indirect_ratio` élevé sur une opération signale au lecteur un flot **partiel *by design***.
`entrypoints` = les **racines de flot** auto-découvertes (`[{operation, entry: "file::qualname", kind}]`,
`kind ∈ route|cli`), dédupliquées + triées. Patterns Python reconnus (schema 1.1, P2) : décorateurs de route
`@router.get/post/websocket(...)` **et** enregistrement fonctionnel (`add_api_route`/`add_url_rule`) →
`route` ; tables de dispatch module-scope (`{"gate": _h_gate}`), **argparse** (`add_parser("verb")`↔
`set_defaults(func=…)`, liaison locale ou chaînée), **click/typer** (`@app.command()`), et bloc
`if __name__ == "__main__"` → `cli`. Patterns **TypeScript** (schema 1.4, P7) : routes **tanstack**/
**react-router** (`createRoute({path, component})`, `{path, element:<C/>}`) → `route <path>` ; **bootstrap**
d'app (`createRoot(el).render(<App/>)`, `ReactDOM.render`) → `app:<Composant>` (kind `cli`) ; le `render(<X/>)`
nu de `@testing-library` est exclu. Le verbe `codemap flow
<opération>` fait un **BFS borné** depuis un entry point → un sous-graphe d'exécution `{operation, entry,
nodes, edges, stats}` (les arêtes `indirect` y figurent comme feuilles signalées, non traversées) ;
`--format mermaid` le sérialise en `flowchart TD` collable (arêtes résolues pleines, `indirect` en pointillé
étiquetées par `via`). Les callers **imbriqués** portent un qualname pointé (`make_router.handler`) et ne
sont que des callers (jamais des cibles résolues). Moteurs : `calls-py-v1` (AST Python) **et** `calls-ts-v1`
(tree-sitter, P7 — MÊME schéma), fusionnés dans un seul `calls.jsonl` ; `engine` du manifest liste les
moteurs actifs (`calls-py-v1`, `calls-ts-v1`, ou `calls-py-v1+calls-ts-v1`). La résolution TS s'appuie sur
les liaisons d'import nommées (avec **suivi de barrel** `export … from`/`export *`). **Cache local** (non
versionné, reconstructible par `codemap build`), comme `symbols.jsonl`.

## `code-map.jsonl` — 1 ligne par sous-système (rollup, versionné)

```json
{
  "subsystem": "engines",
  "files": ["src/codemap/engines/python_ast.py", "..."],
  "file_count": 3,
  "symbol_count": 41,
  "export_count": 12,          // exports publics module-scope (métrique d'altitude)
  "kinds": {"lib": 3},
  "status_roll": {"indispensable": 2, "multi-tool": 1},
  "depends_on": ["core"],
  "depended_on_by": ["symbols", "graph"],
  "internal_edges": 4,
  "external_edges": 3,
  "orphans": [],
  "shared_symbols": ["build", "extract_file"],
  "engine": "code-map-v1"
}
```
Accompagné de `code-map.manifest.json` : `{engine, sources: {symbols.jsonl: sha, scripts.jsonl: sha},
subsystem_count, symbol_count, file_count}` → skip idempotent si les deux sources bas-niveau n'ont pas
changé.

## Versionnage des moteurs

| Couche | `engine` actuel | Évolution prévue |
|---|---|---|
| Symboles Python | `ast-py-v1` | `ctags-multi-v2`, `tree-sitter-py-v3` |
| Symboles TS | `tree-sitter-ts-v1` | — |
| Rollup | `code-map-v1` | — |

Changer un `engine` = même schéma, meilleure extraction → **non-breaking**. Changer un **champ** de
schéma = breaking.

## Quels fichiers sont versionnés

- **Versionné** (reproductible, utile en diff/review) : `code-map.jsonl` + son manifest.
- **Cache local** (jamais commité, dans `.gitignore`) : `symbols.jsonl` + son manifest (reconstructible
  depuis les sources). `scripts.jsonl` peut être versionné par le repo cible s'il veut suivre son propre
  graphe (décision du repo cible, pas de code-map).
