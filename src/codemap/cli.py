"""cli — porte d'entrée unifiée `codemap` (remplace le trio repomap/gen_*/code_map du vault).

Une commande, des sous-commandes, un `--root`, un `.codemap.toml`. Le câblage argparse est complet ici
(la STRUCTURE de la CLI est figée) ; chaque handler délègue à sa couche. Les couches non encore portées
lèvent `NotImplementedError` avec un pointeur de port — le squelette s'exécute et `--help` fonctionne.

Sous-commandes :
  build                    (re)construit tous les index (symboles + graphe + rollup), incrémental
  map                      rend la carte markdown portable (stdout)
  where <intention>        localise un symbole par intention
  callers <cible>          qui appelle / importe une cible
  imports <cible>          ce qu'une cible importe
  subsystems               vue d'altitude des sous-systèmes
  subsystem <nom>          détail d'un sous-système
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from codemap import __version__
from codemap.config import Config
from codemap.core import roots

INDEX_DIRNAME = ".codemap"  # emplacement des index sous la racine du repo (correctif #7)


def _resolve(root_opt: str | None, out_opt: str | None = None) -> tuple[Path, Path, Config]:
    """Résout (racine, dossier d'index, config) pour toute sous-commande.

    `out_opt` (`--out`, P5) surcharge l'emplacement de l'index (défaut `<root>/.codemap`) — pour bâtir OU
    lire un index hors du repo (source read-only, cache dédié). Partagé par TOUTES les sous-commandes :
    `build --out X` écrit dans X, et `where/flow/... --out X` y lisent (sinon les lectures pointeraient le
    défaut et ne verraient pas l'index déporté)."""
    root = roots.project_root(root_opt)
    index_dir = Path(out_opt) if out_opt else root / INDEX_DIRNAME
    return root, index_dir, Config.load(root)


def _emit(data: dict) -> int:
    print(json.dumps(data, ensure_ascii=False, indent=2))
    return 0


def _cmd_build(a: argparse.Namespace) -> int:
    from codemap import rollup, symbols
    from codemap.core.pyast import clear_cache
    from codemap.graph import build as graph_build
    from codemap.graph import calls as graph_calls

    root, index_dir, cfg = _resolve(a.root, a.out)
    include = a.include or cfg.include
    clear_cache()  # borne la mémoire du cache d'AST à un build (le parse-once vit le temps du build)
    symbols.build(root, index_dir, engines=[cfg.engines], include=include, exclude=cfg.exclude)
    graph_build.generate(root, index_dir, cfg)
    # calls.jsonl (graphe d'exécution ordonné) : APRÈS symbols (résolution des callees) + graph (périmètre),
    # AVANT rollup. Reconstruction complète (résolution cross-fichier).
    calls_res = graph_calls.generate(root, index_dir, cfg)
    res = rollup.generate(root, index_dir, cfg, force=a.force)
    return _emit({"built": True, "root": str(root), "index": str(index_dir),
                  "calls": calls_res, "rollup": res})


def _cmd_map(a: argparse.Namespace) -> int:
    from codemap import render

    root, index_dir, cfg = _resolve(a.root, a.out)
    res = render.build_repo_map(root, index_dir=index_dir, engine=cfg.engines,
                                include=a.include or cfg.include,
                                max_files=a.max_files, max_per_file=a.max_per_file)
    if res.get("rendered") is None:
        print("(aucun symbole indexé — repo vide, langage non couvert, ou extracteur absent)")
        return 0
    print(res["rendered"])
    return 0


def _cmd_where(a: argparse.Namespace) -> int:
    from codemap import query
    _, index_dir, _ = _resolve(a.root, a.out)
    return _emit(query.where(index_dir, a.intent, kind=a.kind, top_k=a.top_k))


def _cmd_callers(a: argparse.Namespace) -> int:
    from codemap import query
    _, index_dir, _ = _resolve(a.root, a.out)
    return _emit(query.callers(index_dir, a.target))


def _cmd_imports(a: argparse.Namespace) -> int:
    from codemap import query
    _, index_dir, _ = _resolve(a.root, a.out)
    return _emit(query.imports(index_dir, a.target))


def _cmd_flow(a: argparse.Namespace) -> int:
    from codemap import flow
    _, index_dir, _ = _resolve(a.root, a.out)
    if a.list:
        return _emit(flow.list_operations(index_dir))
    if not a.entry:
        return _emit({"ok": False, "reason": "précise une opération, ou `--list` pour les découvrir"})
    res = flow.flow(index_dir, a.entry, max_depth=a.depth)
    if a.format == "mermaid":
        print(flow.to_mermaid(res))
        return 0 if res.get("ok") else 1
    return _emit(res)


def _cmd_subsystems(a: argparse.Namespace) -> int:
    from codemap import query
    _, index_dir, _ = _resolve(a.root, a.out)
    return _emit(query.subsystems(index_dir))


def _cmd_subsystem(a: argparse.Namespace) -> int:
    from codemap import query
    _, index_dir, _ = _resolve(a.root, a.out)
    return _emit(query.subsystem(index_dir, a.name, with_symbols=a.symbols))


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="codemap", description="carte de code déterministe multi-langage")
    ap.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    # `--root` partagé par TOUTES les sous-commandes (parent parser) → `codemap build --root .` marche
    # (forme naturelle), pas seulement `codemap --root . build`.
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--root", help="racine du repo (défaut : repère .codemap.toml/.git depuis le cwd)")
    common.add_argument("--out", help="dossier d'index (défaut : <root>/.codemap) — build y écrit, "
                                      "les lectures y lisent")
    sub = ap.add_subparsers(dest="cmd", required=True)

    b = sub.add_parser("build", parents=[common], help="(re)construit les index")
    b.add_argument("--include", nargs="*", help="globs POSIX d'inclusion (surcharge la config)")
    b.add_argument("--force", action="store_true", help="ignore le skip d'idempotence")
    b.set_defaults(func=_cmd_build)

    m = sub.add_parser("map", parents=[common], help="carte markdown portable (stdout)")
    m.add_argument("--include", nargs="*")
    m.add_argument("--max-files", type=int, default=60)
    m.add_argument("--max-per-file", type=int, default=14)
    m.set_defaults(func=_cmd_map)

    # `needs_index=True` marque les verbes de LECTURE : ils requièrent un index déjà bâti. `main()` les
    # garde (message actionnable si l'index manque) — vs `build`/`map` qui bâtissent ou dégradent seuls.
    w = sub.add_parser("where", parents=[common], help="localise un symbole par intention")
    w.add_argument("intent")
    w.add_argument("--kind")
    w.add_argument("--top-k", type=int, default=5)
    w.set_defaults(func=_cmd_where, needs_index=True)

    c = sub.add_parser("callers", parents=[common], help="qui appelle / importe une cible")
    c.add_argument("target")
    c.set_defaults(func=_cmd_callers, needs_index=True)

    i = sub.add_parser("imports", parents=[common], help="ce qu'une cible importe")
    i.add_argument("target")
    i.set_defaults(func=_cmd_imports, needs_index=True)

    fl = sub.add_parser("flow", parents=[common], help="flot d'exécution d'une opération (BFS borné)")
    fl.add_argument("entry", nargs="?", help="nom d'opération ou id `file::qualname` (voir --list)")
    fl.add_argument("--list", action="store_true", help="liste les opérations (entry points) découvertes")
    fl.add_argument("--depth", type=int, default=6, help="profondeur max du BFS (défaut : 6)")
    fl.add_argument("--format", choices=["json", "mermaid"], default="json")
    fl.set_defaults(func=_cmd_flow, needs_index=True)

    ss = sub.add_parser("subsystems", parents=[common], help="vue d'altitude des sous-systèmes")
    ss.set_defaults(func=_cmd_subsystems, needs_index=True)

    s = sub.add_parser("subsystem", parents=[common], help="détail d'un sous-système")
    s.add_argument("name")
    s.add_argument("--symbols", action="store_true")
    s.set_defaults(func=_cmd_subsystem, needs_index=True)

    return ap


def main(argv=None) -> int:
    ap = build_parser()
    a = ap.parse_args(argv)
    # Garde index-absent pour les verbes de lecture : sans elle, `where` planterait (traceback
    # `load_symbols`) et `subsystems`/`callers`/`imports` renverraient un vide TROMPEUR (read_jsonl
    # rend `[]` sur fichier absent). On dégrade proprement, comme docs-map/front-map : message
    # actionnable, exit 0. `symbols.jsonl` = marqueur « build a tourné » (tout `build` l'écrit).
    if getattr(a, "needs_index", False):
        _, index_dir, _ = _resolve(a.root, a.out)
        if not (index_dir / "symbols.jsonl").is_file():
            from codemap.rollup import ENGINE
            return _emit({"ok": False, "reason": "index absent — lance `codemap build`",
                          "engine": ENGINE})
    return a.func(a)


if __name__ == "__main__":
    raise SystemExit(main())
