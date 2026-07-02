# CLAUDE.md — code-map (carte de code déterministe multi-langage)

> Lu au début de **chaque** session opérant dans ce repo. Persona `tool-builder` active. Cadre
> **verrouillé** ci-dessous — ne pas re-débattre ; livrer. Outil du framework *cockpit* (repos frères :
> `cockpit`, `mcp-catalogs`).

## 1. Mission

Un **CLI déterministe** qui transforme un repo (Python + TypeScript/TSX) en index interrogeables —
symboles, graphe d'imports, rollup par sous-système — pour répondre à « où est X », « qui appelle Y »,
« de quoi dépend Z », « à quoi ressemble ce repo » **sans grep à l'aveugle**. Injecté dans chaque projet
géré par le cockpit : un worker interroge la carte du code **réel** avant d'écrire.

**Succès (binaire)** : `pip install -e '.[ts]'` sur un repo cobaye hors de ce dépôt → `codemap
build/map/where/callers/imports` corrects, et deux builds produisent un `symbols.jsonl` **byte-identique**
(déterminisme prouvé).

## 2. Framework VERROUILLÉ (ne pas re-choisir)

- **Python ≥ 3.11, cœur stdlib-pur** (`ast`, `argparse`, `tomllib`, `pathlib`, `hashlib`) — **zéro
  dépendance obligatoire**. TypeScript = **extra optionnel** `[ts]` (tree-sitter, roues pré-compilées) à
  **dégradation gracieuse** (absent → carte TS vide, jamais une erreur).
- **Package installable** (src-layout, `pyproject.toml` hatchling), **un CLI unifié** `codemap`.
- **Pas de serveur, pas de MCP, pas de dispatcher** : un outil local déterministe. Fichiers JSONL + CLI.
- **Générique par configuration** (`.codemap.toml`), **aucun chemin en dur**.
- **Multi-OS** (WSL / Debian / macOS) : chemins POSIX, `eol=lf`, hash newline-universel → index déterministe.

## 3. Comment travailler ici

- **Les docs sont la spec** : lis `docs/architecture.md`, `docs/schema-contract.md`, `docs/weak-points.md`,
  `docs/multi-os.md` **avant** de coder. Les **3 schémas JSONL** (`symbols` / `scripts` / `code-map`) sont
  un **contrat FIGÉ** inter-repos — on change un *moteur*, pas un *schéma* (sinon : bump + changelog).
- **Extraction outil par outil** : chaque couche non portée lève `NotImplementedError("port: <fichier
  vault> — #N")`. Porter = appliquer le correctif de point faible correspondant (`docs/weak-points.md`).
- **Anti-archéologie** : quand `codemap` est fonctionnel, interroge-le (`where/callers/imports`) au lieu de
  grep ; d'ici là, la table `weak-points.md` et les docstrings de port sont la carte.
- **Anti-boucle** : avant une API non triviale, la stdlib (`ast`/`tomllib`/`pathlib`) et le code source
  sont la référence — n'invente pas de signature. MCP `vault-catalogs` best-effort **s'il est branché**.
- **Qualité = gate** : `ruff` + `mypy` + `pytest` **verts** avant tout commit. Le déterminisme se **teste**
  (deux builds → sortie identique). Fixtures minuscules, **noms fictifs** (jamais un vrai basename du projet).
- **Git** : branche `feature/<sujet>`, jamais de commit direct sur `main`/`dev`.

## 4. Anti-patterns (à ne jamais faire)

- ❌ Ajouter une **dépendance obligatoire** au cœur (il reste stdlib-pur ; toute lib = extra optionnel).
- ❌ Changer un **schéma JSONL** sans bump de version + entrée changelog (c'est un contrat inter-repos).
- ❌ Inventer une signature d'API « de mémoire » au lieu de lire la stdlib / le code / la doc.
- ❌ **Cap silencieux** : toute troncature/borne/skip se **signale** (un partiel qui se dit complet = bug).
- ❌ Juger la fraîcheur au **mtime** — toujours **par hash de contenu**.
- ❌ Re-câbler du **spécifique projet en dur** au lieu de le déclarer dans `.codemap.toml`.
