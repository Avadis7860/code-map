# flow — runbook (flot d'exécution : BFS sur le graphe d'appels)

`src/codemap/flow.py` — là où `query` répond « où est X / qui appelle X » (ponctuel), `flow` répond
« **comment se déroule** l'opération X » : BFS borné sur `calls.jsonl` depuis un point d'entrée. Doctrine
d'honnêteté : les arêtes `indirect` (callee null) sont des **feuilles signalées** (`via` = suspect), non
traversées mais non cachées ; `indirect_ratio` dit si le flot est partiel by design.

## list_operations() — les points d'entrée découverts

`src/codemap/flow.py:31` · appelé par `cli._cmd_flow --list`.
Renvoie les `entrypoints` du `calls.manifest.json` (routes API / verbes CLI auto-découverts au build).

## flow() — le sous-graphe d'une opération

`src/codemap/flow.py:49` · appelé par `cli._cmd_flow`.
Entrées : `entry, max_depth=6`. Résout `entry` (nom d'opération OU id `file::qualname`, `_resolve_entry`),
puis BFS en largeur sur les arêtes sortantes triées par `order` (ordre source). Sortie `{ok, operation,
entry, nodes, edges, stats}` — `stats.indirect_ratio` = part d'arêtes non résolues. `{ok:false}` si
l'entrée est introuvable/ambiguë. C'est le modèle que le cockpit rend et que `to_mermaid` sérialise.

## transitive_callers() — analyse d'impact « qui atteint cette fonction »

`src/codemap/flow.py:130` · appelé par `cli._cmd_callers --transitive`.
Entrées : `target, max_depth`. Remontée en largeur du graphe **inverse** (`_adjacency` rev) depuis
`target` ; chaque caller porte sa `depth` (distance minimale). Ne remonte que des arêtes **résolues**
(les `indirect` n'ont pas d'id de callee → un trou signalé ne se traverse pas). Sortie `{ok, resolved,
callers:[{id,label,file,depth}], stats}`.

## paths() — chemin d'appel le plus court A→B

`src/codemap/flow.py:163` · appelé par `cli._cmd_paths`.
Entrées : `source, target, max_depth`. BFS avant borné (voisins triés → déterministe) sur les arêtes
résolues. Sortie `{ok, from, to, path:[{id,label,file}], stats.length}` ou `{ok:false}` si aucun chemin
≤ profondeur. Un chemin ne passe jamais par une arête `indirect` (trou signalé).

## to_mermaid() — sérialisation collable

`src/codemap/flow.py:216` · appelé par `cli._cmd_flow --format mermaid`.
Sérialise un résultat `flow()` en `flowchart TD` : arêtes résolues pleines, arêtes `indirect` en
pointillé étiquetées par leur `via` (le trou matérialisé, jamais masqué). Artefact texte collable en
prompt/PR/docs.

## Zones non détaillées

- `_adjacency`, `_resolve_symbols`, `_resolve_entry`, `_node`, `_mid` : mécanique de graphe interne. Le
  schéma de `calls.jsonl` (d'où viennent `resolution`/`via`/`order`/`branch`) : `runbooks/callgraph.md`.
