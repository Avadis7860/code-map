# callgraph — runbook (arêtes d'appel ordonnées → calls.jsonl)

`src/codemap/graph/calls.py` (Python) + `typescript_calls.py` (TS) + `typescript_imports.py` (résolution
d'imports TS). Le graphe d'EXÉCUTION **ordonné** : 1 ligne par site d'appel, avec `order` (ordre source),
`branch` (pile de gardes), `resolution`/`confidence`. **Doctrine d'honnêteté** : appel stdlib/tiers
**omis** ; appel intra-projet non résolvable → arête **`indirect`** signalée (`via` = suspect), jamais
inventée ni tronquée en silence. `flow.py` consomme py+ts d'un même `calls.jsonl`.

> Discipline load-bearing : ces modules sont massivement privés (résolution AST/tree-sitter 3-tiers). On
> documente ici les **entrées publiques** et la **stratégie** ; la mécanique de résolution est signalée,
> pas détaillée.

## calls.generate() — fusionne les arêtes py+ts + découvre les opérations

`src/codemap/graph/calls.py:658` · appelé par `cli._cmd_build`.
Lit `symbols.jsonl` (résolution des callees), additionne les arêtes Python (`build`) et TS
(`typescript_calls.build`) selon `config.engines`, découvre les **entry points** (`find_entrypoints` py +
ts), les filtre au **scope produit** (`_in_product_scope` — test/tooling restent dans la carte, hors des
opérations), écrit `calls.jsonl` + `calls.manifest.json` (SHA sources + `entrypoints` + `indirect_ratio`).
Reconstruction complète (résolution cross-fichier).

## calls.build() — les arêtes Python (résolution 3-tiers)

`src/codemap/graph/calls.py:626` · appelé par `generate`.
Pour chaque fonction/méthode du périmètre : descend dans le corps, collecte les `ast.Call` **dans l'ordre
source** avec la pile de branches, résout la cible via un résolveur 3-tiers backé par le graphe d'imports
+ `symbols.jsonl` (`_resolve`). Un appel non résolu vers le projet devient une arête `indirect` ; un appel
builtin/`_BUILTIN_METHODS` (ex. `dict.get`, `Path.read_text`) est **omis** (sinon 75 % de bruit sur le
cockpit). Émet `{caller: "file::qualname", callee, resolution, confidence, line, order, branch, lang}`.

## typescript_calls.build() — les arêtes TS (best-effort tree-sitter)

`src/codemap/graph/typescript_calls.py:365` · appelé par `calls.generate`.
Jumeau TS, même contrat de sortie figé. tree-sitter absent → `[]` (dégradation gracieuse). La résolution
s'appuie sur les **liaisons d'import nommées** de TS (plus précises que Python : `import {foo}` lie
exactement `foo`) avec **suivi des barrels** (`export … from`, `_FOLLOW_MAX=4`) pour retrouver la vraie
définition derrière un ré-export. Même doctrine : tiers omis, intra-projet non résolvable → `indirect`.

## typescript_imports.build() / available() — le graphe d'imports TS

`src/codemap/graph/typescript_imports.py:243` (build), `:39` (available) · build appelé par
`graph.build.generate`.
`available()` : tree-sitter présent. `build` extrait `import/export … from`, `import()` dynamique,
`require()`, et **résout les spécifieurs** : alias tsconfig (`@/*`→`src/*`, lus dans le vrai
`tsconfig.json` du repo — la SoT que Vite lit déjà), relatif, extensions `.ts/.tsx/.mts/.cts` puis barrels
`index.*` ; bare packages ignorés. `import type` **compte comme une arête**. Émet le MÊME schéma que le
graphe Python (assemblage commun `graph/assemble`).

## Zones non détaillées (signalées, non faux-complétées)

- `ts_pairs` (typescript_imports) : les paires importeur→importé du côté TS, symétrique de `_py_pairs` —
  consommé par `build.generate` pour composer le graphe d'imports des deux langages.
- Toute la **mécanique de résolution** : `_Lut`, `_resolve`, `_resolve_type`, `_local_ctx`,
  `_import_tables`, `_collect_calls`, `_caller_bodies`, `_argparse_verbs`, `find_entrypoints` (py) ;
  `_reexports`, `_follow`, `_import_bindings`, `_iter_callers` (ts) ; `_load_aliases`, `_resolve`,
  `_read_compiler_options` (ts imports). Indispensable au fonctionnement, mais analyse de flot spécifique
  — se lit au fil du code. Les schémas de sortie : `docs/schema-contract.md`.
