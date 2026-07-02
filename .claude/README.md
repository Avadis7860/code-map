# .claude/ — contexte & starter pack de session (bundle `code-map`)

Rend le repo **auto-décrivant et outillé** : une session Claude ouverte ici (ou quand le repo est ajouté
à un projet) démarre câblée, orientée, et gated — sans configuration manuelle.

| Élément | Rôle |
|---|---|
| [`../CLAUDE.md`](../CLAUDE.md) | Constitution : mission, framework **verrouillé**, comment travailler, anti-patterns. |
| [`../PORTING.md`](../PORTING.md) | Journal d'extraction *outil par outil* (état vivant : quel module porté/testé). |
| `output-styles/tool-builder.md` | Persona : outil déterministe (stdlib d'abord, schéma figé, zéro cap silencieux, adossé aux tests). |
| `skills/quality-gate/` | Gate ruff + mypy + pytest + déterminisme — **avant chaque commit**. |
| `skills/port-tool/` | Le workflow récurrent : porter un stub (source → correctif `#N` → module + test → gate). |
| `hooks/post-edit-check.py` | `PostToolUse` (Write\|Edit) : `py_compile` + ruff léger sur le `.py` touché, non bloquant. |
| `templates/module.py.tmpl` · `templates/test_module.py.tmpl` | Scaffolds d'un module porté + test fixture/déterminisme. |
| `settings.json` | Câble le hook + `outputStyle` + permissions. |

## Origine (bibliothèque de bundles)

Copie vendorée du bundle **`code-map`** de la bibliothèque du vault (`bundles/code-map/` — archétype
« outil de dev déterministe », stack `python-quality`, persona `tool-builder`). La **source canonique** est
le vault ; ici c'est l'instance qui **voyage avec le repo**. Faire évoluer le contexte durablement =
modifier le bundle côté vault **puis** re-vendorer — ne pas laisser diverger.
