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
| `graph/build.py` | `gen_scripts_index.py` | #3/#4/#5/#6/#7 | ⬜ |
| `graph/typescript_imports.py` | (nouveau) | #9 | ⏸ (valider sur repo TS cobaye) |
| `rollup.py` | `gen_code_map.py` | #4/#7/#8 | ⬜ |
| `query.py` | `code_map.py` | #6 | ⬜ |
| `render.py` | `lib/repomap.py` (rendu) | — | ⬜ |
| `cli.py` | (nouveau, unifié) | — | ✅ (câblage), handlers dépendent des couches |

## Vérification finale (Definition of Done du repo)

- [ ] `pip install -e '.[ts]'` sur un **repo cobaye hors dépôt** → `codemap build/map/where/callers/imports` corrects.
- [ ] Déterminisme : deux builds → `symbols.jsonl` **byte-identique** (skill `quality-gate`).
- [ ] Sans l'extra `[ts]` : repo TS → carte Python seule, **aucun crash** (dégradation gracieuse).
- [ ] Déterminisme cross-OS : mêmes hashes de manifest sur WSL **et** Debian.
