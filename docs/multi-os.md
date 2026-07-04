# Portabilité multi-OS

Cible : **WSL (Ubuntu)**, **VM Debian**, et par extension **macOS** / Linux natif. `code-map` est un
outil générique injecté dans des projets variés ; il doit produire le **même index** quelle que soit la
machine qui le construit. C'est une contrainte de *déterminisme*, pas seulement de « ça tourne ».

## Garanties de conception

| Risque cross-OS | Mesure dans `code-map` |
|---|---|
| **Dépendances natives / compilation** | Cœur **stdlib-pur** (Python `ast`), zéro dépendance. TS = extra optionnel via **roues pré-compilées** `tree-sitter` (linux/mac/windows) — pas de toolchain C. |
| **Séparateurs de chemin** (`\` vs `/`) | Toutes les clés d'index sont **POSIX** (`Path.as_posix()`). Jamais de chemin OS brut dans un JSONL. |
| **Fins de ligne** (CRLF vs LF) | Les hash de fraîcheur sont calculés sur du texte lu en **newline-universel** (`read_text()` traduit CRLF→LF). `.gitattributes` force `eol=lf` au checkout. → un fichier donne le **même hash** partout, l'index incrémental ne se recalcule pas juste parce qu'on a changé d'OS. |
| **Casse du système de fichiers** (macOS insensible) | Les chemins sont conservés tels quels ; pas de normalisation de casse (on n'invente pas de collision). Documenté comme limite connue. |
| **Encodage** | Lecture `utf-8, errors="replace"` partout → total sur tout contenu, jamais d'exception d'encodage. |
| **Shell-out git** | **Aucun** : code-map n'appelle jamais `git` (fraîcheur par hash de contenu, pas par métadonnée VCS). Aucun binaire externe requis → tourne dans un conteneur minimal ou un dossier non-versionné. (Un champ `[git] last_commit` jamais implémenté a été retiré en P5.) |
| **tree-sitter absent** | Dégradation gracieuse : moteur TS indisponible → carte TS vide, **jamais** une erreur qui casse un dispatch. |

## Matrice de support

| Plateforme | Cœur Python | Extra `ts` | Notes |
|---|---|---|---|
| WSL (Ubuntu) | ✅ | ✅ | environnement de dev principal |
| VM Debian | ✅ | ✅ | roues linux identiques à WSL |
| Linux natif | ✅ | ✅ | — |
| macOS (arm64/x86) | ✅ | ✅ | roues `tree-sitter` publiées ; casse FS insensible = limite connue |
| Windows natif | ✅ | ✅ | supporté par conception (POSIX keys + eol=lf) ; **non prioritaire**, à valider si besoin |

## Vérification de portabilité (checklist d'extraction)

À la fin de l'extraction, prouver la portabilité **hors du repo d'origine** :
1. `pip install -e '.[ts]'` sur WSL **et** sur la VM Debian.
2. `codemap build --root <repo-cobaye>` sur les deux → `symbols.jsonl` **byte-identiques** (même hash de
   manifest) : preuve du déterminisme cross-OS.
3. `codemap map --root <repo-cobaye>` produit la même carte markdown.
4. Sans l'extra `ts` : un repo TS → carte Python seule, aucun crash (dégradation gracieuse).

> Le déterminisme byte-à-byte cross-machine est le **critère de succès** de la portabilité, pas juste
> « le CLI ne plante pas ».

**Prouvé le 2026-07-02.** CT Debian 12 éphémère (bookworm, Python 3.11.2, `pip install -e '.[ts,dev]'`) :
build de la fixture `ts_graph_sample` (`engines=both`) → `scripts.jsonl` **byte-identique** à WSL
(`2024 bytes, sha256 58dd815b…4486c` des deux côtés), `pytest` 50/50 vert. Roues `tree-sitter` linux
identiques à WSL ; `.gitattributes eol=lf` + hachage newline-universel → aucun écart CRLF.
