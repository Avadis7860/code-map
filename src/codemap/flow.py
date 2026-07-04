"""flow — requête de FLOT D'EXÉCUTION : BFS borné depuis un point d'entrée sur `calls.jsonl`.

Là où `query.py` répond « où est X / qui appelle X » (ponctuel), `flow` répond « **comment se déroule**
l'opération X » : à partir d'un entry point (route API ou verbe CLI auto-découvert dans
`calls.manifest.json`), on parcourt le graphe d'appels en largeur, borné en profondeur, et on renvoie un
**sous-graphe d'opération** (nœuds + arêtes ordonnées) — le modèle que le cockpit rend et que `--format
mermaid` sérialise en diagramme collable (prompt/PR/docs).

Honnêteté : les arêtes `indirect` (callee null) sont **incluses comme feuilles signalées** (`via` pointe le
suspect) — on ne les traverse pas (cible inconnue) mais on ne les cache pas. `indirect_ratio` du sous-graphe
dit au lecteur si le flot montré est partiel *by design*.
"""
from __future__ import annotations

import json
from collections import defaultdict, deque
from pathlib import Path

from codemap.core.jsonl import read_jsonl

MAX_DEPTH_DEFAULT = 6


def _load(index_dir: Path) -> tuple[list[dict], dict]:
    edges = read_jsonl(Path(index_dir) / "calls.jsonl")
    man_path = Path(index_dir) / "calls.manifest.json"
    manifest = json.loads(man_path.read_text(encoding="utf-8")) if man_path.is_file() else {}
    return edges, manifest


def list_operations(index_dir: Path) -> dict:
    """Opérations disponibles (entry points auto-découverts au build)."""
    _edges, manifest = _load(index_dir)
    return {"operations": manifest.get("entrypoints", []), "engine": manifest.get("engine")}


def _resolve_entry(entry: str, manifest: dict, callers: set[str]) -> str | None:
    """Résout `entry` (nom d'opération OU id `file::qualname`) en un id de caller concret."""
    for ep in manifest.get("entrypoints", []):
        if entry in (ep["operation"], ep["entry"]):
            return ep["entry"]
    if entry in callers:  # id complet passé directement
        return entry
    # tolérance : suffixe d'id (`cli.py::_h_gate` sans le préfixe src/…)
    matches = [c for c in callers if c.endswith(entry) or c.endswith(f"::{entry}")]
    return matches[0] if len(matches) == 1 else None


def flow(index_dir: Path, entry: str, *, max_depth: int = MAX_DEPTH_DEFAULT) -> dict:
    """Sous-graphe d'exécution depuis `entry`, borné à `max_depth`. Renvoie {operation, entry, nodes,
    edges, stats} ou {ok: False, ...} si l'entrée est introuvable/ambiguë."""
    edges, manifest = _load(index_dir)
    if not edges:
        return {"ok": False, "reason": "index d'appels absent — lance `codemap build`"}

    out_edges: dict[str, list[dict]] = defaultdict(list)
    for e in edges:
        out_edges[e["caller"]].append(e)
    callers = set(out_edges)

    root = _resolve_entry(entry, manifest, callers)
    if root is None:
        return {"ok": False, "reason": f"entrée introuvable ou ambiguë : {entry!r} "
                "(voir `codemap flow --list`)"}

    operation = next((ep["operation"] for ep in manifest.get("entrypoints", [])
                      if ep["entry"] == root), root)

    seen: set[str] = {root}
    sub_edges: list[dict] = []
    queue: deque[tuple[str, int]] = deque([(root, 0)])
    while queue:
        node, depth = queue.popleft()
        for e in sorted(out_edges.get(node, []), key=lambda x: x["order"]):
            sub_edges.append({"from": node, "to": e["callee"], "callee_name": e["callee_name"],
                              "resolution": e["resolution"], "kind": e["kind"], "via": e["via"],
                              "order": e["order"], "branch": e["branch"]})
            callee = e["callee"]
            if callee and depth < max_depth and callee not in seen:
                seen.add(callee)
                queue.append((callee, depth + 1))

    nodes = sorted({root, *(e["to"] for e in sub_edges if e["to"])})
    indirect = sum(1 for e in sub_edges if e["resolution"] == "indirect")
    return {
        "ok": True, "operation": operation, "entry": root,
        "nodes": [{"id": n, "label": n.split("::", 1)[-1], "file": n.split("::", 1)[0]} for n in nodes],
        "edges": sub_edges,
        "stats": {"nodes": len(nodes), "edges": len(sub_edges), "edges_indirect": indirect,
                  "indirect_ratio": round(indirect / len(sub_edges), 3) if sub_edges else 0.0,
                  "max_depth": max_depth},
    }


# ---------- maille symbole : callers transitifs & chemins A→B (P6) ----------

def _adjacency(edges: list[dict]) -> tuple[set[str], dict[str, set[str]], dict[str, set[str]]]:
    """(univers des symboles, arêtes avant caller→callee, arêtes inverses callee→caller) sur les seules
    arêtes RÉSOLUES (callee non nul) — les arêtes `indirect` (cible inconnue) n'ont pas d'id de callee et
    ne peuvent donc être traversées ni remontées (canal d'honnêteté : on ne devine pas une cible)."""
    universe: set[str] = set()
    fwd: dict[str, set[str]] = defaultdict(set)
    rev: dict[str, set[str]] = defaultdict(set)
    for e in edges:
        universe.add(e["caller"])
        callee = e["callee"]
        if callee:
            universe.add(callee)
            fwd[e["caller"]].add(callee)
            rev[callee].add(e["caller"])
    return universe, fwd, rev


def _resolve_symbols(universe: set[str], target: str) -> list[str]:
    """Résout `target` (id complet `file::qualname`, nom de symbole nu, ou suffixe de fichier) en la liste
    triée des ids présents dans le graphe. Même tolérance de suffixe que `query._resolve_files`."""
    if target in universe:
        return [target]
    by_qual = sorted(s for s in universe if s.endswith(f"::{target}"))
    if by_qual:
        return by_qual
    return sorted(s for s in universe if s.split("::", 1)[0].endswith(target))


def _node(sid: str) -> dict:
    file, _, label = sid.partition("::")
    return {"id": sid, "label": label or file, "file": file}


def transitive_callers(index_dir: Path, target: str, *, max_depth: int = MAX_DEPTH_DEFAULT) -> dict:
    """Callers TRANSITIFS d'un symbole (analyse d'impact « qui atteint cette fonction ») : remontée en
    largeur du graphe d'appels depuis `target`, bornée en profondeur. Renvoie {ok, target, resolved,
    callers:[{id,label,file,depth}], stats}. `depth` = distance minimale au symbole cible."""
    edges, manifest = _load(index_dir)
    engine = manifest.get("engine")
    if not edges:
        return {"ok": False, "reason": "index d'appels absent — lance `codemap build`", "engine": engine}
    universe, _fwd, rev = _adjacency(edges)
    roots = _resolve_symbols(universe, target)
    if not roots:
        return {"ok": False, "reason": f"symbole introuvable dans le graphe d'appels : {target!r} "
                "(voir `codemap where`/`flow --list`)", "engine": engine}
    depth: dict[str, int] = dict.fromkeys(roots, 0)
    queue: deque[tuple[str, int]] = deque((r, 0) for r in roots)
    while queue:
        node, d = queue.popleft()
        if d >= max_depth:
            continue
        for caller in sorted(rev.get(node, ())):
            if caller not in depth:
                depth[caller] = d + 1
                queue.append((caller, d + 1))
    root_set = set(roots)
    callers = sorted(
        ({**_node(s), "depth": dep} for s, dep in depth.items() if s not in root_set),
        key=lambda r: (r["depth"], r["id"]),
    )
    return {"ok": True, "target": target, "resolved": sorted(roots), "graph": "calls",
            "callers": callers, "stats": {"count": len(callers), "max_depth": max_depth},
            "engine": engine}


def paths(index_dir: Path, source: str, target: str, *, max_depth: int = MAX_DEPTH_DEFAULT) -> dict:
    """Chemin d'appel le plus court `source → target` sur le graphe d'exécution (BFS borné, voisins triés →
    déterministe). Renvoie {ok, from, to, path:[{id,label,file}], stats} ou {ok:false, reason}. Ne traverse
    que des arêtes résolues (les `indirect` sont des feuilles sans cible — un chemin ne peut passer par un
    trou signalé)."""
    edges, manifest = _load(index_dir)
    engine = manifest.get("engine")
    if not edges:
        return {"ok": False, "reason": "index d'appels absent — lance `codemap build`", "engine": engine}
    universe, fwd, _rev = _adjacency(edges)
    srcs, dsts = _resolve_symbols(universe, source), _resolve_symbols(universe, target)
    if not srcs or not dsts:
        missing = source if not srcs else target
        return {"ok": False, "reason": f"symbole introuvable dans le graphe d'appels : {missing!r}",
                "engine": engine}
    dstset = set(dsts)
    parent: dict[str, str | None] = {s: None for s in sorted(srcs)}
    goal = next((s for s in sorted(srcs) if s in dstset), None)  # source déjà une cible → chemin trivial
    queue: deque[tuple[str, int]] = deque((s, 0) for s in sorted(srcs))
    while queue and goal is None:
        node, d = queue.popleft()
        if d >= max_depth:
            continue
        for nb in sorted(fwd.get(node, ())):
            if nb not in parent:
                parent[nb] = node
                if nb in dstset:
                    goal = nb
                    break
                queue.append((nb, d + 1))
        if goal is not None:
            break
    if goal is None:
        return {"ok": False, "reason": f"aucun chemin d'appel {source!r} → {target!r} (≤ {max_depth} sauts)",
                "from": sorted(srcs), "to": sorted(dsts), "engine": engine}
    chain: list[str] = []
    node2: str | None = goal
    while node2 is not None:
        chain.append(node2)
        node2 = parent[node2]
    chain.reverse()
    return {"ok": True, "from": chain[0], "to": goal, "graph": "calls",
            "path": [_node(s) for s in chain],
            "stats": {"length": len(chain) - 1, "max_depth": max_depth}, "engine": engine}


# ---------- rendu Mermaid (artefact texte collable) ----------

def _mid(node_id: str, ids: dict[str, str]) -> str:
    """Id Mermaid court et stable (n0, n1…) — un id de nœud contient `/` `:` interdits en Mermaid."""
    return ids.setdefault(node_id, f"n{len(ids)}")


def to_mermaid(result: dict) -> str:
    """Sérialise un sous-graphe `flow()` en `flowchart TD` : arêtes résolues pleines, arêtes `indirect`
    en pointillé étiquetées par leur `via` (le trou signalé)."""
    if not result.get("ok"):
        return f"%% {result.get('reason', 'flot indisponible')}"
    ids: dict[str, str] = {}
    lines = ["flowchart TD", f"  %% opération : {result['operation']}  "
             f"(indirect_ratio={result['stats']['indirect_ratio']})"]
    for n in result["nodes"]:
        lines.append(f'  {_mid(n["id"], ids)}["{n["label"]}"]')
    for e in result["edges"]:
        src = _mid(e["from"], ids)
        if e["to"]:
            lines.append(f'  {src} --> {_mid(e["to"], ids)}')
        else:  # arête indirecte : cible inconnue, on matérialise le saut vers un nœud-suspect
            suspect = f'{src}_ind{e["order"]}'
            lines.append(f'  {suspect}(["{e["via"]}"]):::indirect')
            lines.append(f'  {src} -.->|{e["resolution"]}| {suspect}')
    lines.append("  classDef indirect stroke-dasharray:4,fill:#fff0f0;")
    return "\n".join(lines)
