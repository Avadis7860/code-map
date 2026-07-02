# CLAUDE.md — code-map (carte de code déterministe multi-langage)

> Lu au début de **chaque** session dans ce repo. Persona `tool-builder`.
> Ce fichier = **règles + index + outils**, PAS la spec. Le détail (mission, cadre verrouillé,
> schémas, points faibles) vit dans `docs/` — lis-les, ne les recopie pas ici.

## Règles (non négociables)

- **Boucle de travail** : tout changement passe par le skill **`work-loop`** — worktree `feature/<sujet>`
  créée **depuis `dev`**, gate vert, puis `dev` en ff-only. **`main` ne se travaille jamais** : il n'avance
  que promu depuis un `dev` vert. Jamais de commit direct sur `main`/`dev`.
- **Gate avant merge** : `ruff` + `mypy` + `pytest` + déterminisme byte-identique **verts** (skill
  `quality-gate`). Un acte irréversible (merge/destroy) = **feu vert humain, fail-closed**.
- **Anti-boucle** : pas de signature d'API inventée « de mémoire » — lis la stdlib / le code / la doc.
  MCP `vault-catalogs` best-effort s'il est branché.
- **Anti-archéologie** : quand `codemap` est fonctionnel, interroge-le (`where`/`callers`/`imports`) au
  lieu de grep à l'aveugle.
- **Invariants du cœur** (détail + correctif `#N` dans `docs/weak-points.md`) : cœur **stdlib-pur** (aucune
  dép obligatoire ; TS = extra `[ts]` à dégradation gracieuse) · **schéma JSONL = contrat figé** inter-repos
  (on change un *moteur*, pas un *schéma* → sinon bump + changelog) · **fraîcheur par hash** (jamais mtime) ·
  **jamais de cap silencieux** (toute borne se signale) · **rien de spécifique-projet en dur** (`.codemap.toml`).
- Fixtures minuscules, **noms fictifs** (jamais un vrai basename de projet).

## Index (la spec — lis-la avant de coder)

- `docs/architecture.md` — intention, les couches, **frontières délibérées** (ce que ce repo n'est PAS),
  CLI unifié.
- `docs/schema-contract.md` — les 3 schémas JSONL (`symbols` / `scripts` / `code-map`), **figés** inter-repos.
- `docs/weak-points.md` — points faibles hérités + le correctif `#N` de chacun (carte du portage).
- `docs/multi-os.md` — déterminisme WSL / Debian / macOS (`eol=lf`, hash newline-universel).
- `PORTING.md` — journal d'extraction *outil par outil* (état vivant).

## Outils à disposition (embarqués dans ce repo)

- **Skills** (`.claude/skills/`) : `work-loop` (boucle de travail sûre, lightweight, sans cockpit) ·
  `quality-gate` (ruff + mypy + pytest + déterminisme) · `port-tool` (extraction outil-par-outil).
- **Hook** (`.claude/hooks/post-edit-check.py`) : `py_compile` + `ruff` sur le `.py` touché à chaque édition.
- **Persona** (`.claude/output-styles/tool-builder.md`) : posture outilleur déterministe.
- **Auto-carte** : `codemap where/callers/imports/subsystems` sur ce repo même (l'outil s'auto-interroge).
- **Doc tierce** : MCP `vault-catalogs` (`query_catalog` scopé, `read_doc`) s'il est branché.

## Rapport au cockpit (auto-travaillable seul)

Ce repo est **auto-travaillable en autonomie légère** : un clone GitHub suffit pour qu'un worker — IA
`claude` **ou** humain — le fasse évoluer en sûreté via `work-loop`, **sans aucun centre de contrôle**. Le
**cockpit** (forge : dispatch multi-projet, DB, gate, web) **automatise** exactement cette boucle par-dessus ;
il est **optionnel**, jamais requis. Les invariants sont les **mêmes des deux côtés** : travail sur worktree
`feature` depuis `dev`, gate vert avant merge, `main` protégé, **GO humain sur tout acte irréversible**.
