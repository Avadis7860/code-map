# engines — runbook (extraction de symboles générique-par-langage)

`src/codemap/engines/` — là où front-map varie par convention, code-map varie par **langage**. Un
`Extractor` par langage émet des `Symbol` au **schéma figé** ; rien d'autre ne change pour ajouter un
langage. Registre + résolution dans `engines/__init__.py`.

## Symbol / Extractor — le contrat figé

`src/codemap/engines/base.py:12` (Symbol), `:32` (Extractor).
`Symbol` (TypedDict, schéma `symbols.jsonl`) : `name, kind, signature, file, line, scope, lang, lead,
hash` + `decorators` (additif 1.1). `kind` ∈ function|method|class|type|const|field|module ; `scope` peut
être un qualname pointé. `Extractor` (Protocol) : `engine`/`suffixes`/`skip_suffixes` + `available()` +
`extract_file(src, rel)` — **best-effort** : `[]` si parse KO ou dépendance absente, JAMAIS d'exception
(la carte ne casse pas un dispatch). Point de couplage figé entre langages et couches du dessus.

## PythonAstExtractor — moteur `ast-py-v1` (stdlib-pur, récursif)

`src/codemap/engines/python_ast.py:67` (classe) ; cœur `extract_file` `:77`.
`available()` toujours True (stdlib). `extract_file` parse via `pyast.parse_cached` (une fois par
contenu) et **descend récursivement** dans toutes les portées (`visit(body, scope, container)`) :
fonctions/méthodes (async marqué), classes, **champs de classe** annotés (`kind:field` → les dataclasses
ne sont plus des coquilles), **type aliases** (`X: TypeAlias` et PEP 695 `type X`), consts UPPER,
**décorateurs** (unparse'd), et les définitions **conditionnelles** (`if/try/with…` → même portée). La
descente récursive débloque en aval la résolution des appels de closures dans `graph/calls`.

## TypeScriptExtractor — moteur `tree-sitter-ts-v1` (best-effort)

`src/codemap/engines/typescript_ts.py:157` (classe) ; docstring module `:1`.
Même schéma `Symbol` figé que Python (jumeau). tree-sitter chargé en **lazy**, dégradation gracieuse
(`available()` False → `extract_file` renvoie `[]`). Extrait classes, méthodes, fonctions (dont arrow
assignées), types/interfaces/enums, consts « données » (`_CONST_VALUE_TYPES` : objet/array/template, pas
un résultat d'appel). Le parser est choisi par suffixe (`_LANG_OF`, `.tsx`→tsx). `.d.ts` sauté (bruit).
Dépendance optionnelle `pip install 'code-map[ts]'`.

## Zones non détaillées

- Le registre/résolution (`engines/__init__.py` : `registry`, `resolve_engines`) et les dizaines de
  helpers tree-sitter privés (`_signature`, `_lead`, `_body_of`, `_enum_member_name`…) : mécanique
  d'extraction interne. Le schéma `Symbol` en détail : `docs/schema-contract.md`.
