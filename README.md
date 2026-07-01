# code-map

> Carte de code **déterministe et interrogeable par un agent** (Python + TSX) — pour ancrer les réponses sur l'index plutôt que sur de la fouille à l'aveugle.

**Statut : privé · pré-opérationnel (extraction en cours).**

Outil standalone, **injecté dans chaque projet géré** par le [`cockpit`](../cockpit). Réflexe *anti-archéologie* : interroger la carte avant de `grep`/explorer.

## Verbes

| Verbe | Rôle |
|---|---|
| `subsystems` | vue d'altitude : sous-systèmes, comptes, dépendances |
| `subsystem <nom> [--symbols]` | détail d'un sous-système |
| `where <intention>` | localiser un symbole par intention (ranking lexical) |
| `callers <cible>` | qui appelle / importe une cible |
| `imports <cible>` | ce qu'une cible importe |

## Principes

- **Moteur AST stdlib** (Python) + **tree-sitter** (TSX) sous un schéma `symbols.jsonl` unifié.
- **Fraîcheur par hash de contenu** (jamais mtime) : index incrémental, skip idempotent si les sources n'ont pas changé.
- **Index en cascade** : `symbols.jsonl` (par symbole, cache local) → `scripts.jsonl` (par fichier) → `code-map.jsonl` (par sous-système, référence les niveaux bas sans recopier).

## Installation

_À compléter (packaging pip/uv)._ Cible : `pip install` dans un projet arbitraire, résolution de racine générique (`--root` / remontée `.git`).

## Licence

Propriétaire — voir [`LICENSE`](./LICENSE). Tous droits réservés.
_(Candidat à une relicence open-source — Apache-2.0/MIT — le jour où l'outil est stabilisé et qu'on veut de l'adoption.)_
