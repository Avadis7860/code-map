# Changelog

Format : [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/) · versionnage [SemVer](https://semver.org/lang/fr/).

## [Non publié]

### Corrigé
- **Dégradation gracieuse sur index absent** : un verbe de lecture (`where`/`callers`/`imports`/
  `subsystems`/`subsystem`) lancé sans `.codemap/` bâti rend désormais un message actionnable
  (`{"ok": false, "reason": "index absent — lance \`codemap build\`"}`, exit 0) au lieu d'un traceback
  (`where`) ou d'une réponse faussement vide (`subsystems`/`callers`/`imports`). Parité avec docs-map/
  front-map. Garde `needs_index` déclarée sur les sous-parsers de lecture, appliquée dans `cli.main()`.

### Ajouté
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
