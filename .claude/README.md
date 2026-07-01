# .claude/ — contexte de session (bundle `code-map`)

Ce dossier rend le repo **auto-décrivant** : une session Claude ouverte directement ici (ou quand ce repo
est ajouté à un projet) démarre câblée et orientée, sans configuration manuelle.

| Élément | Rôle |
|---|---|
| [`../CLAUDE.md`](../CLAUDE.md) | Constitution du repo : mission, framework **verrouillé**, comment travailler, anti-patterns. Lu à chaque session. |
| `output-styles/tool-builder.md` | Persona de session : **outil/bibliothèque déterministe** (stdlib d'abord, schéma figé, zéro cap silencieux, adossé aux tests). |
| `settings.json` | Permissions + `outputStyle` par défaut (`Tool Builder`). |

## Origine (bibliothèque de bundles)

Ce contexte est la copie vendorée du bundle **`code-map`** de la bibliothèque du vault
(`bundles/code-map/` — archétype « outil de dev déterministe », stack `python-quality`, persona
`tool-builder`, `code_map: ast-py-v1`). La **source canonique** est le vault ; ici c'est l'instance qui
**voyage avec le repo**. Pour faire évoluer le contexte durablement, modifier le bundle côté vault puis
re-vendorer — ne pas laisser les deux diverger silencieusement.
