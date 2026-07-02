# Contrat de schéma (figé)

Ces schémas sont un **contrat inter-repos** : le `cockpit` (et tout autre consommateur) lit ces JSONL.
On peut faire évoluer un **moteur** d'extraction (`engine`) sans changer le schéma ; changer un schéma
est un **breaking change** (bump de version + entrée CHANGELOG). Chaque record porte son `engine` pour
que le consommateur sache quel extracteur l'a produit.

## `symbols.jsonl` — 1 ligne par symbole (cache local, non versionné)

```json
{
  "name": "build_map",
  "kind": "function",          // function | method | class | type | const | module
  "signature": "build_map(symbols: list, scripts: list) -> list",
  "file": "src/codemap/rollup.py",  // chemin POSIX relatif à la racine indexée
  "line": 73,
  "scope": "module",           // "module" ou nom de la classe conteneuse
  "lang": "python",            // python | typescript
  "lead": "Join symboles × graphe → 1 record par sous-système.",  // 1re ligne de docstring/JSDoc, ≤80c
  "hash": "sha256 du segment source du symbole"
}
```
Accompagné de `symbols.manifest.json` : `{engines, available, langs, file_count, symbol_count,
file_hashes: {rel: sha}}`. `file_hashes` pilote le build **incrémental** (fichier inchangé → symboles
réutilisés). **Pas de `project_root` absolu** (R4) : ce serait le seul champ non déterministe cross-OS ;
le manifest reste byte-identique WSL/Debian/macOS. `engines`+`available` = signature de dispo des moteurs :
si elle change entre deux builds (ex. tree-sitter installé entre-temps), la réutilisation par hash est
invalidée (re-parse forcé) — sinon un `.ts` hashé à 0 symbole resterait vide.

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
