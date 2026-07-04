# code-map — la carte du code, déterministe et interrogeable

## Ce que c'est

Un CLI **autonome, sans service ni réseau** qui lit un dépôt (Python + TypeScript/TSX) et écrit des index
JSONL **en cascade** : symboles → graphe d'appels → rollup par sous-système. Il répond « où est ce symbole »,
« qui appelle / importe quoi », « quel est le flot d'exécution de cette opération ». **Déterministe**
(fraîcheur par hash de contenu, sortie byte-identique cross-OS), **cœur stdlib-pur** (installable partout,
offline, sans compilation ; le TypeScript est un extra optionnel qui dégrade gracieusement). Injecté dans
chaque projet géré par le cockpit — il alimente l'onglet **Flow**.

## Pourquoi l'utiliser avec Claude

Un agent qui ne connaît pas un repo **fouille à l'aveugle** (grep, lecture en masse) → contexte gaspillé,
signatures inventées, ré-dérivation de ce qui existe déjà. code-map **ancre** l'agent sur un index du code
**réel** : avant d'écrire, il interroge la carte (`where`, `callers`, `flow`) au lieu de deviner —
*anti-archéologie*. Il compare le code réel à l'`architecture.md` (l'intention). Son **canal d'honnêteté** ne
résout jamais un appel qu'il ne peut pas prouver (arête `indirect` **signalée**, jamais inventée) : l'agent
sait ce qu'il sait, et ne code pas sur une carte fantasmée.

## En bref

- `codemap build` — (re)construit les index (incrémental par hash de contenu).
- `codemap where <intention>` · `callers <cible>` · `imports <cible>` — localiser un symbole / tracer un lien.
- `codemap flow <opération>` · `flow --list` — flot d'exécution d'une opération / opérations découvertes.
- `codemap map` — carte markdown **portable**, prête à injecter dans un prompt.
