"""Tests de graph/typescript_calls (moteur `calls-ts-v1`, #P7) — graphe d'appels TS de bout en bout.

Vérifie la **parité TypeScript** du flow : sur une fixture TS/TSX réaliste (barrel, alias tsconfig via
`extends`, routes tanstack, classe), un `codemap build` produit un `calls.jsonl` fusionné py+ts, et chaque
tier de la taxonomie de résolution (`import`/`direct`/`self`/`local`/`heuristic`/`indirect`) tombe sur la
bonne arête — canal d'honnêteté inclus (dispatch → `indirect` signalé, jamais inventé).

Politique de skip EXPLICITE : ces tests exigent l'extra `[ts]` (tree-sitter). En son absence (env sans
`pip install 'code-map[ts]'`) le module entier est skippé — `calls-ts-v1` est best-effort (dégradation
gracieuse : sans parser, `build()` renvoie `[]`), on ne teste la RÉSOLUTION que si le parser est là."""
from __future__ import annotations

import importlib.util
import shutil
from pathlib import Path

import pytest

from codemap import flow, symbols
from codemap.config import Config
from codemap.graph import calls as graph_calls

pytestmark = pytest.mark.skipif(
    importlib.util.find_spec("tree_sitter_typescript") is None,
    reason="extra [ts] absent — `pip install 'code-map[ts]'` (tree-sitter)",
)

FIXTURES = Path(__file__).parent / "fixtures"


def _index(tmp_path: Path) -> Path:
    """Copie la fixture ts_calls_sample, bâtit symbols + calls, renvoie le dossier d'index."""
    dst = tmp_path / "proj"
    shutil.copytree(FIXTURES / "ts_calls_sample", dst)
    cfg = Config.load(dst)
    idx = dst / ".codemap"
    symbols.build(dst, idx, engines=[cfg.engines], include=cfg.include, exclude=cfg.exclude)
    graph_calls.generate(dst, idx, cfg)
    return idx


def _home_edges(idx: Path) -> dict[str, dict]:
    """Arêtes du corps de `Home` indexées par `callee_name` (un appel par nom dans la fixture)."""
    import json
    out: dict[str, dict] = {}
    for line in (idx / "calls.jsonl").read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        if r["caller"].endswith("::Home"):
            out[r["callee_name"]] = r
    return out


def test_import_edge_follows_named_barrel(tmp_path: Path):
    """`import {reticulate} from '@/lib'` (barrel nommé) → résolu à la VRAIE définition (src/lib/util.ts),
    pas au barrel. Prouve à la fois l'alias tsconfig (via `extends`) ET le suivi de barrel."""
    e = _home_edges(_index(tmp_path))["reticulate"]
    assert e["resolution"] == "import"
    assert e["callee"] == "src/lib/util.ts::reticulate"  # suivi jusqu'à util.ts, pas index.ts


def test_import_edge_follows_star_barrel(tmp_path: Path):
    """`warp` importé du barrel via `export * from './util'` → suivi jusqu'à sa définition."""
    e = _home_edges(_index(tmp_path))["warp"]
    assert e["resolution"] == "import" and e["callee"] == "src/lib/util.ts::warp"


def test_direct_edge_same_file(tmp_path: Path):
    """`helper()` défini module-scope dans le même fichier → arête `direct`."""
    e = _home_edges(_index(tmp_path))["helper"]
    assert e["resolution"] == "direct" and e["callee"].endswith("Home.tsx::helper")


def test_local_closure_edge(tmp_path: Path):
    """`const local = () => …; local()` → arête `local` (closure du corps), débloquée comme en Python."""
    e = _home_edges(_index(tmp_path))["local"]
    assert e["resolution"] == "local" and e["callee"].endswith("::Home.local")


def test_heuristic_instance_method_unique_owner(tmp_path: Path):
    """`e.start()` sur une instance non typée (AST-only), `start` à propriétaire UNIQUE → `heuristic`/low."""
    e = _home_edges(_index(tmp_path))["start"]
    assert e["resolution"] == "heuristic" and e["callee"] == "src/svc.ts::Engine.start"
    assert e["confidence"] == "low"


def test_indirect_dispatch_is_signalled_not_invented(tmp_path: Path):
    """`HANDLERS['x']()` (dispatch dynamique) → arête `indirect` (callee null, `via` pointe la table) —
    trou SIGNALÉ, jamais une cible inventée (canal d'honnêteté)."""
    e = _home_edges(_index(tmp_path))["HANDLERS"]
    assert e["resolution"] == "indirect" and e["callee"] is None
    assert e["via"] == "dispatch-table:HANDLERS"


def test_self_edge_this_method(tmp_path: Path):
    """`this.spin()` dans `Engine.start` → arête `self` vers la méthode de la même classe."""
    import json
    idx = _index(tmp_path)
    edges = [json.loads(x) for x in (idx / "calls.jsonl").read_text(encoding="utf-8").splitlines()]
    start = next(e for e in edges if e["caller"].endswith("Engine.start"))
    assert start["resolution"] == "self" and start["callee"] == "src/svc.ts::Engine.spin"


def test_entrypoints_route_and_bootstrap(tmp_path: Path):
    """`createRoute({path, component})` → opération `route /home` ; `createRoot().render(<App/>)` →
    bootstrap `app:App`. Les composants sont résolus en leur id `file::Composant` via les imports."""
    ops = {o["operation"]: o for o in flow.list_operations(_index(tmp_path))["operations"]}
    assert ops["route /home"]["entry"] == "src/pages/Home.tsx::Home"
    assert ops["route /home"]["kind"] == "route"
    assert ops["app:App"]["entry"] == "src/App.tsx::App"


def test_flow_renders_ts_subgraph(tmp_path: Path):
    """Le flot d'une opération TS se rend : `route /home` → Home appelle ses cibles résolues (BFS borné).
    Prouve que `flow.py` (agnostique au langage) marche sur `calls-ts-v1` sans modification."""
    idx = _index(tmp_path)
    res = flow.flow(idx, "route /home")
    assert res["ok"] is True and res["operation"] == "route /home"
    tos = {e["to"] for e in res["edges"] if e["to"]}
    assert "src/lib/util.ts::reticulate" in tos  # l'arête import-suivie apparaît dans le sous-graphe
    assert res["stats"]["nodes"] >= 2


def test_manifest_engine_reports_ts(tmp_path: Path):
    """Un projet TS-only → l'engine du manifest annonce `calls-ts-v1` (négociation/affichage)."""
    import json
    man = json.loads((_index(tmp_path) / "calls.manifest.json").read_text(encoding="utf-8"))
    assert "calls-ts-v1" in man["engine"]
    assert man["entrypoints"]  # au moins la route + le bootstrap
