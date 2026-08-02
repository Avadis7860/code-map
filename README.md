# code-map

> Carte de code **déterministe, multi-langage et interrogeable par un agent** (Python + TypeScript/TSX)
> — pour ancrer les réponses sur un index plutôt que sur de la fouille à l'aveugle (*anti-archéologie*).

**Statut : privé · pré-opérationnel (extraction en cours, outil par outil — voir [`CHANGELOG`](./CHANGELOG.md)).**

Outil **autonome**, sans service ni réseau : un CLI déterministe qui lit un repo et écrit des index
JSONL. Conçu pour être **injecté dans chaque projet géré** par le [`cockpit`](../cockpit) — un worker IA
interroge la carte du code **réel** avant d'écrire, et la compare à l'`architecture.md` (l'intention).

## Verbes

| Verbe | Rôle |
|---|---|
| `codemap build [--root R]` | (re)construit les index (symboles + graphe + rollup), incrémental par hash |
| `codemap map [--root R]` | rend la carte markdown portable d'un repo (prête à injecter dans un prompt) |
| `codemap subsystems` | vue d'altitude : sous-systèmes, comptes, dépendances |
| `codemap subsystem <nom> [--symbols]` | détail d'un sous-système |
| `codemap where <intention>` | localiser un symbole par intention (ranking lexical borné) |
| `codemap callers <cible>` | qui appelle / importe une cible |
| `codemap imports <cible>` | ce qu'une cible importe |
| `codemap flow <opération> [--format mermaid] [--depth N]` | **flot d'exécution** d'une opération (BFS borné sur le graphe d'appels) |
| `codemap flow --list` | opérations (entry points : routes API + verbes CLI) auto-découvertes |
| `codemap paths <source> <cible> [--depth N]` | chemin d'appel le plus court A→B (BFS sur le graphe) |
| `codemap check` | cohérence + fraîcheur de l'index (re-hache les sources, signale le périmé) |

## Principes

- **Cœur stdlib-pur** (Python via `ast`) : aucune dépendance obligatoire → installable partout, offline,
  sans compilation. Le **TypeScript** (via `tree-sitter`, roues pré-compilées) est un **extra optionnel** ;
  absent → dégradation gracieuse (carte TS vide, jamais d'erreur).
- **Schéma `symbols.jsonl` unifié** py+ts : un seul contrat, un extracteur par langage (`ast-py-v1`,
  `tree-sitter-ts-v1`), interchangeables sans toucher le reste.
- **Fraîcheur par hash de contenu** (jamais mtime) : index incrémental, skip idempotent si les sources
  n'ont pas bougé. Déterministe cross-OS (newlines normalisées — voir [`docs/multi-os.md`](./docs/multi-os.md)).
- **Index en cascade** : `symbols.jsonl` (par symbole, cache local) → `scripts.jsonl` (par fichier :
  imports, câblage, cycle de vie) → `code-map.jsonl` (par sous-système, **référence** les niveaux bas
  sans recopier). Contrat figé : [`docs/schema-contract.md`](./docs/schema-contract.md).
- **Générique par configuration** : le périmètre, le découpage en sous-systèmes et le câblage non-import
  se déclarent dans un [`.codemap.toml`](./.codemap.toml) à la racine du repo cible (défauts génériques
  si absent). Aucun chemin en dur.

## Installation

```bash
pip install -e .            # cœur Python-only, zéro dépendance
pip install -e '.[ts]'      # + extraction TypeScript/TSX (tree-sitter)
pip install -e '.[dev]'     # + pytest / ruff / mypy
```

Résolution de racine générique : `--root <path>`, sinon remontée depuis le cwd jusqu'au repère
(`.codemap.toml` ou `.git/`). Fonctionne sur n'importe quel repo, pas seulement celui-ci.

## Architecture

Voir [`docs/architecture.md`](./docs/architecture.md) (couches), [`docs/schema-contract.md`](./docs/schema-contract.md)
(schémas figés) et [`docs/weak-points.md`](./docs/weak-points.md) (dette héritée + correctifs décidés).

## Licence

**Apache-2.0** — voir [`LICENSE`](./LICENSE) et [`NOTICE`](./NOTICE).

Installation, exécution, modification et redistribution sont accordées, y compris pour un usage
commercial. La §6 ne concède aucun droit sur le **nom** ; la clause de brevets (§3) accorde les brevets
nécessaires et se retire de plein droit contre qui attaque le projet en contrefaçon.
