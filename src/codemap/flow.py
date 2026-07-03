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
