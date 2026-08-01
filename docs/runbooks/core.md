# core — runbook (le socle stdlib-pur — code-map en est la SOURCE)

`src/codemap/core/` — primitives sans dépendance. **code-map est la source** ; docs-map et front-map
vendorisent verbatim `hashing`/`jsonl`/`roots` (+ leur propre `text`). En plus ici : le parcours de
fichiers (`walk`) et le cache d'AST (`pyast`).

## walk.iter_files() — parcours élagué, sortie byte-identique

`src/codemap/core/walk.py:32` · appelé par symbols/graph/callgraph.
Entrées : `root, suffixes, include, extra_exclude`. Itère `(abs, rel_posix)`. **Une seule sémantique**
d'inclusion (globs POSIX `fnmatch` sur le rel) + exclusions (`DEFAULT_SKIP_DIRS` + extra). Perf :
`os.walk` élague `dirnames` in-place → `node_modules`/`.git`/`.venv` **jamais énumérés** (~19 k → ~85
fichiers sur le cockpit). **Invariant** : sortie re-triée par `Path` → **byte-identique** à l'ancien
`sorted(rglob("*"))` (les rollups committés ne bougent pas). Ne suit pas les symlinks (anti-boucle).

## pyast.parse_cached() — parse Python une fois par contenu

`src/codemap/core/pyast.py:18` · appelé par symbols/graph/callgraph (toutes les couches Python).
Entrées : `src`. Sortie : `ast.Module | None`. Mémoïse l'arbre par **hash de contenu** (`sha_text`) → un
fichier n'est `ast.parse`é qu'une fois par build quel que soit le nombre de couches (avant : 4-5
re-parses/fichier). `None` sur `SyntaxError` (best-effort). `clear_cache()` (`:35`) borne la mémoire,
appelé en tête de `codemap build`. Sentinelle `_MISS` : distingue « absent » d'un `None` mémoïsé.

## hashing.sha_text() — le hash de fraîcheur (source unique)

`src/codemap/core/hashing.py:16` · appelé partout où l'on hache une source.
sha256 du texte UTF-8 (`errors=replace`). UN seul hash juge tous les dérivés (index + manifests). Lecture
newline-universelle chez les appelants → même hash cross-OS.

## roots.project_root() / rel() — racine et chemin relatif

`src/codemap/core/roots.py` · appelé par `cli._resolve`.
Résout la racine (`--root` → `$CODEMAP_ROOT` → remontée vers `.codemap.toml`/`.git` → cwd, jamais de
`parents[N]` fixe) ; `rel` = chemin POSIX relatif (clé d'identité stable dans les index et manifests →
byte-identité cross-OS).

## roots.main_worktree_root() — la racine du répertoire de travail principal

`src/codemap/core/roots.py` · appelé par `cli._resolve` (emprunt d'index, cf. runbook `cli`).
Rend la racine **principale** si le chemin donné est une worktree git **liée**, sinon `None`. Résolution
**stdlib pure**, aucun sous-processus `git` : le `.git` d'une worktree liée est un **fichier**
(`gitdir: <chemin>`), et `<gitdir>/commondir` désigne le `.git` partagé — la racine principale en est le
parent. Le cœur reste donc sans dépendance obligatoire (l'outil répond là où git n'est pas installé) et les
fixtures de test n'ont besoin d'aucun dépôt réel.
**Fail-soft intégral** : `.git` répertoire (repo normal) · gitfile illisible ou sans préfixe `gitdir:` ·
`commondir` absent · `.git` commun qui ne s'appelle pas `.git` (dépôt nu, `--separate-git-dir` — il n'y a
alors pas de worktree principale) ⇒ `None`. Jamais de racine **devinée** : l'appelant garde son
comportement d'origine.

## jsonl.read_jsonl() / write_jsonl() — I/O JSONL Unicode-safe

`src/codemap/core/jsonl.py` · read/write de tous les index.
Découpe sur `\n` uniquement (jamais `splitlines()`, qui casse sur U+2028/2029/0085), écrit LF forcé,
UTF-8 `ensure_ascii=False`. Un seul point d'I/O → format stable.

## Zones non détaillées

- Constantes `DEFAULT_SKIP_DIRS`, `_MISS` : lisibles inline. Ce socle est celui documenté (partiellement)
  dans docs-map/front-map `runbooks/core.md` — ici la version source, plus `walk`+`pyast`.
