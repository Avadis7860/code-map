# PORTING.md — journal d'extraction (outil par outil)

État vivant de l'extraction du legacy vault vers le package `codemap`. Une ligne par module ; on la coche
quand il est **porté + testé + gate vert**. Workflow : skill `port-tool`. Correctifs : `docs/weak-points.md`.

Légende statut : ⬜ stub · 🟡 porté (test partiel) · ✅ porté + testé + gate vert · ⏸ différé

## Socle (fait)

| Module | Source vault | Correctif | Statut |
|---|---|---|---|
| `core/roots.py` | `lib/core/roots.py` | #2 (root générique) | ✅ |
| `core/hashing.py` | `lib/core/hashing.py` | #11 (déterminisme newline) | ✅ |
| `core/jsonl.py` | `lib/core/jsonl.py` | (+ writer) | ✅ |
| `core/walk.py` | `_iter_py`/`_iter_ts` | #10 (glob unique) | ✅ |
| `config.py` | (nouveau) | #3/#4/#5/#7 (config-driven) | ✅ |

## Moteurs & couches (à porter)

| Module | Source vault | Correctif | Statut |
|---|---|---|---|
| `engines/base.py` | (contrat figé) | #1 | ✅ (+ `skip_suffixes`) |
| `engines/python_ast.py` | `lib/symindex.py` (extraction) | #1 | ✅ |
| `engines/typescript_ts.py` | `lib/tsindex.py` | #1, D4 | ✅ |
| `engines/__init__.py` | `repomap.detect_engines` | #1 | ✅ |
| `symbols.py` | `lib/symindex.py` (build/query) | #1/#8, D1/D2/D3/R2/R4 | ✅ |
| `graph/build.py` | `gen_scripts_index.py` | #3/#4/#5/#6/#7, **#14** | ✅ (+ `generate()` coordinateur py+ts) |
| `graph/assemble.py` | (nouveau) | (partage py↔ts) | ✅ (câblage/orphelinage/sous-systèmes communs) |
| `layout.py` (subsystem_of) | `gen_scripts_index.subsystem_of` | #4, D5 | ✅ (module neutre partagé graph↔rollup) |
| `graph/typescript_imports.py` | (nouveau) | #9 | ✅ (validé sur cobaye réel `cockpit/web`) |
| `rollup.py` | `gen_code_map.py` | #4/#7/#8 | ✅ |
| `query.py` | `code_map.py` | #6, D7 | ✅ |
| `render.py` | `lib/repomap.py` (rendu) | — | ✅ |
| `cli.py` | (nouveau, unifié) | `--root` sur chaque sous-commande | ✅ (E2E vert) |

## Vérification finale (Definition of Done du repo)

- [x] `pip install -e '.[ts]'` sur un **repo cobaye hors dépôt** → `codemap build/map/where/callers/imports/subsystems` corrects (vérifié sur `src/` du package + un cobaye mixte py+ts).
- [x] Déterminisme : deux builds → `symbols.jsonl` **et** manifest **byte-identiques** (WSL).
- [x] Sans l'extra `[ts]` : repo TS → dégradation gracieuse (couvert par `test_typescript_ts::test_graceful_when_unavailable` ; E2E-uninstall non rejoué).
- [x] Déterminisme cross-OS : `scripts.jsonl` (fixture `ts_graph_sample`, `engines=both`) **byte-identique
  WSL ↔ Debian 12** — CT éphémère provisionné (bundle `code-map`, `pip install -e '.[ts,dev]'`), même
  build → `2024 bytes, sha256 58dd815b…4486c` **exact** des deux côtés ; `pytest` 50/50 vert sur Debian.
  Validé 2026-07-02.

## #9 — graphe d'imports TypeScript (livré 2026-07-02)

`imports`/`callers`/`imported_by` marchent désormais **multi-langage** : `graph/typescript_imports.py`
réutilise le parser tree-sitter de `engines/typescript_ts` (`_parsers()`) pour walker `import … from`,
`export … from`, `import()` dynamique et `require()`, puis résout les spécifieurs — **alias tsconfig**
(`@/*`→`src/*`, lus dans le vrai `tsconfig.json` du repo cible, JSONC-tolérant), **relatif**, **extensions**
`.ts/.tsx/.mts/.cts` + **barrels** `index.*`. Bare packages ignorés (hors périmètre). `import type` = arête.
`graph/build.py:generate()` devient **coordinateur** : fusionne les lignes py + ts en **un** `scripts.jsonl`
selon `config.engines`, et trace `ts_available` au manifest (rebuild à l'install de `[ts]`, R2). Le
câblage/orphelinage/sous-systèmes est **partagé** (`graph/assemble.py`) — un `.py` et un `.ts` jugés par la
même règle. **Vérif** : 50 tests (7 nouveaux : dégradation gracieuse + alias/relatif/barrel/`import type`/
`import()`/orphelin/pairing + fusion py+ts), ruff+mypy clean. **Cobaye réel `cockpit/web`** (49 fichiers TS
graphés) : `callers src/lib/ws.ts` → `useDispatchStream` + `TerminalPane` + `ws.test.ts` ; `imports
src/pages/TerminalTab.tsx` → résout l'`import()` lazy vers `TerminalPane.tsx` + le barrel `@/components/ui`
vers `index.ts` ; `scripts.jsonl` **byte-identique** sur deux builds. Déterminisme byte-identique **Debian**
prouvé le 2026-07-02 (CT éphémère, même sha256 `58dd815b…4486c` que WSL — voir la DoD ci-dessus).
