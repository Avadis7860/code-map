# Architecture de `code-map`

## Intention

Un CLI **déterministe** qui transforme un repo en index interrogeables, pour qu'un agent (ou un humain)
réponde à « où est X », « qui appelle Y », « de quoi dépend Z », « à quoi ressemble ce repo » **sans
grep à l'aveugle**. Pas de service, pas de réseau, pas de base : des fichiers JSONL et un CLI.

Origine : distillation de l'outillage `code-map` du vault (`symindex` / `tsindex` / `repomap` /
`gen_scripts_index` / `gen_code_map` / `code_map`), rendu **générique** (aucun chemin en dur) et
**empaqueté** (vrai package Python installable au lieu de scripts câblés par `sys.path`).

## Les couches (de bas en haut)

```
                          codemap.cli  (porte d'entrée unifiée : build / map / where / callers / …)
                                │
        ┌───────────────────────┼───────────────────────────────┐
        ▼                       ▼                                ▼
   render.py               query.py                          rollup.py
   (carte markdown     (where/callers/imports/subsystems)   (code-map.jsonl :
    portable, prompt)         │                              1 record / sous-système)
        │                     │                                ▲
        └──────────┬──────────┴────────────────┬───────────────┘
                   ▼                            ▼
              symbols.py                     graph/  (build.py = imports Python + câblage
        (symbols.jsonl : build              + cycle de vie → scripts.jsonl ;
         incrémental, load, list,            typescript_imports.py = différé)
         query lexical, tokenize)
                   ▼
              engines/  (base.Extractor + python_ast + typescript_ts)
                   ▼
              core/  (roots, hashing, jsonl, walk — socle stdlib partagé)
```

### `core/` — socle stdlib partagé
Une source unique pour ce qui, dans le vault, avait divergé en copies : résolution de racine
(`roots`), hash de fraîcheur (`hashing`), lecture/écriture JSONL Unicode-safe (`jsonl`), parcours de
fichiers avec exclusions (`walk`). Zéro dépendance, importé partout.

### `engines/` — extraction par langage (schéma figé, moteur pluggable)
Un `Extractor` (`base.py`) déclare le contrat : `extract_file(src, rel) -> list[Symbol]`. Deux
implémentations : `python_ast` (`ast-py-v1`, stdlib) et `typescript_ts` (`tree-sitter-ts-v1`, extra
optionnel). Le **schéma de sortie est identique** — c'est ce qui rend les langages interchangeables et
permet d'ajouter un moteur (`ctags`, `tree-sitter-go`…) sans toucher les couches du dessus.
`engines/__init__` porte le registre + `detect_engines(root)` (quels moteurs pour ce repo).

### `symbols.py` — index de symboles + requête (neutre en langage)
Build **incrémental par hash de fichier** → `symbols.jsonl` + `symbols.manifest.json` ; `load` /
`list` / `query` (ranking lexical borné [0,1]) ; `tokenize` (accents repliés, camel/snake éclatés,
mots-outils FR+EN retirés). Neutre : consomme les symboles quel que soit le moteur qui les a produits.
> **Optimisation vs vault** : dans le vault, `tsindex` importait ces helpers depuis `symindex` (couplage
> extracteur↔requête). Ici la requête vit dans `symbols.py`, les extracteurs dans `engines/` : séparation
> nette (cf. [`weak-points.md`](./weak-points.md) #1).

### `graph/` — graphe d'imports + cycle de vie
`build.py` : imports locaux (AST), arêtes inverses (`imported_by`), **câblage non-import** (`wired_in` —
un fichier cité par chaîne de chemin dans un config/manifeste, pas importé), `kind`
(lib/cli/hook/test/…), `status`/`is_orphan`. Sortie → `scripts.jsonl` (1 ligne/fichier).
`typescript_imports.py` : résolution des imports relatifs TS — **différé**, scaffoldé.

### `rollup.py` — vue d'altitude par sous-système
Join `symbols.jsonl` × `scripts.jsonl` → `code-map.jsonl` (1 record / sous-système : fichiers, comptes,
`depends_on` / `depended_on_by`, orphelins, symboles partagés). **Référence** les niveaux bas, ne recopie
jamais leurs lignes.

### `query.py` — les verbes de navigation
`where` (→ `symbols.query`), `callers` / `imports` (→ `scripts.jsonl`), `subsystems` / `subsystem`
(→ `code-map.jsonl`). Lecture seule. Chaque verbe renvoie un dict stable + `engine` (exposition MCP
mécanique ultérieure possible, mais **hors de ce repo** — cf. `mcp-catalogs`).

### `render.py` — carte markdown portable
Rend une carte **bornée** (troncatures signalées, jamais silencieuses) groupée répertoire → fichier →
surface publique. C'est ce que le cockpit injecte dans le prompt d'un worker dev.

## Frontières délibérées (ce que ce repo n'est PAS)

- **Pas de MCP, pas de serveur.** Un aller-retour service pour un fichier local déterministe n'apporte
  rien. Le CLI est la seule interface ; un consommateur (cockpit) l'appelle en subprocess ou importe le
  package. L'exposition MCP éventuelle vit dans `mcp-catalogs`, pas ici.
- **Pas de dispatcher.** Le vault couplait ces outils à son `contract`/`vault <name>` dispatcher. Retiré :
  le standalone n'a pas à connaître le cockpit. Le cockpit wrappe `codemap` s'il veut.
- **Pas de git, jamais.** Aucun shell-out git : l'outil tourne sur un dossier non-versionné, dans un
  conteneur minimal, sur tout OS (fraîcheur par hash de contenu, pas par métadonnée VCS). Un ancien champ
  de config `[git] last_commit` a été **retiré en P5** (jamais implémenté, aucun consommateur — une
  promesse morte plutôt qu'une fonctionnalité).

## CLI unifié (une porte au lieu de trois)

Le vault exposait trois entrées séparées (`repomap.py`, `gen_*.py`, `code_map.py`). Ici, un seul
`codemap` avec des sous-commandes : `build` (écrit les index), `map` (rend la carte), puis les verbes de
requête. Une commande, un `--root`, un `.codemap.toml`.
