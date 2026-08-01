"""query — les verbes de navigation (lecture seule). Consomme les index, ne les écrit pas.

Port de vault `code_map.py`, décorateurs `@contract.command` RETIRÉS (#6) et plus AUCUN rebuild avant
requête (le legacy `cmd_where` rebâtissait via `ensure_symbols` ; D7 : `codemap build` d'abord, `query`
lit). Chaque verbe renvoie un dict stable + `engine`.

  where <intention>   → symbols.query_symbols
  callers <cible>     → scripts.jsonl (imported_by + wired_in)
  imports <cible>     → scripts.jsonl (imports)
  subsystems          → code-map.jsonl (vue d'altitude)
  subsystem <nom>     → code-map.jsonl (détail, + symboles optionnels)
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from codemap import SCHEMA_VERSION, symbols
from codemap.config import Config
from codemap.core.hashing import sha_text
from codemap.core.jsonl import read_jsonl
from codemap.rollup import ENGINE
from codemap.symbols import load_symbols, query_symbols

_SYM_COLS = ("name", "kind", "signature", "file", "line", "scope")


def check(index_dir: Path, root: Path, cfg: Config) -> dict:
    """Cohérence + fraîcheur de l'index LOCAL : re-hache les sources et compare au manifest.

    Jumeau de `docsmap.query.check` / `frontmap.query.check` — c'était le seul verbe du socle absent de
    `codemap` (mesuré le 2026-08-01), donc la seule map sans auto-diagnostic, alors que c'est celle dont
    l'index périme le plus vite : elle indexe le code, qui change à chaque commit.

    Le périmètre vient de `symbols.source_state`, la MÊME énumération que `build` — un `check` qui
    réénumérerait de son côté rendrait un verdict sur un autre jeu de fichiers.

    Trois causes de péremption, distinguées parce qu'elles n'ont pas le même remède :
      • `stale`/`removed`/`added` — les sources ont bougé → `codemap build` (incrémental) ;
      • contrat (`schema_version`/`engines`/`available`) — l'outil a changé, les symboles réutilisés par
        hash seraient PÉRIMÉS → rebuild complet, que `build` déclenche déjà seul sur ce signal ;
      • rollup — `code-map.jsonl` en retard sur `symbols.jsonl`/`scripts.jsonl` (verbes d'altitude faux).
    """
    index_dir, root = Path(index_dir), Path(root)
    man_path = index_dir / "symbols.manifest.json"
    if not man_path.is_file():
        return {"ok": False, "reason": "index absent — lance `codemap build`", "engine": ENGINE}
    try:
        prev = json.loads(man_path.read_text(encoding="utf-8"))
    except ValueError:
        return {"ok": False, "reason": "manifest illisible — rebuild", "engine": ENGINE}

    keys, available, cur = symbols.source_state(root, engines=[cfg.engines], include=cfg.include,
                                                exclude=cfg.exclude)
    old = prev.get("file_hashes", {})
    stale = sorted(k for k in cur if k in old and old[k] != cur[k])
    added = sorted(k for k in cur if k not in old)
    removed = sorted(k for k in old if k not in cur)
    contract_ok = (prev.get("schema_version"), prev.get("engines"), prev.get("available")) \
        == (SCHEMA_VERSION, keys, available)
    rollup_fresh = _rollup_fresh(index_dir)

    res: dict = {"ok": not (stale or added or removed) and contract_ok and rollup_fresh,
                 "files": len(cur), "engines": keys, "available": available, "engine": ENGINE}
    if stale:
        res["stale"] = stale
    if added:
        res["added"] = added
    if removed:
        res["removed"] = removed
    if not contract_ok:
        res["reason"] = "contrat d'index périmé (schéma ou moteurs) — rebuild"
    elif not rollup_fresh:
        res["reason"] = "rollup en retard sur les index bas-niveau — relance `codemap build`"
    # Signal, pas erreur : sans tree-sitter l'index est VALIDE mais aveugle au TypeScript. Le taire
    # ferait un vert sur un index amputé — même invariant que `frontmap.check` (jamais de cap silencieux).
    if any(k in ("ts", "typescript") and not v for k, v in available.items()):
        res["signals"] = ["tree-sitter absent → symboles TS non extraits (installer l'extra `[ts]`)"]
    return res


def _rollup_fresh(index_dir: Path) -> bool:
    """`code-map.jsonl` est-il à jour vis-à-vis de ses deux entrées ? Manifest absent → rien à juger."""
    man = index_dir / "code-map.manifest.json"
    if not man.is_file():
        return True
    try:
        prev = json.loads(man.read_text(encoding="utf-8")).get("sources", {})
    except ValueError:
        return False
    cur = {name: sha_text((index_dir / name).read_text(encoding="utf-8"))
           if (index_dir / name).is_file() else ""
           for name in ("symbols.jsonl", "scripts.jsonl")}
    return prev == cur


def _load_map(index_dir: Path) -> list[dict]:
    return read_jsonl(Path(index_dir) / "code-map.jsonl")


def _load_scripts(index_dir: Path) -> list[dict]:
    return read_jsonl(Path(index_dir) / "scripts.jsonl")


def subsystems(index_dir: Path) -> dict:
    rows = _load_map(index_dir)
    return {"subsystems": [
        {"subsystem": r["subsystem"], "file_count": r["file_count"],
         "symbol_count": r["symbol_count"], "depends_on": r["depends_on"]}
        for r in rows], "engine": ENGINE}


def subsystem(index_dir: Path, name: str, *, with_symbols: bool = False) -> dict:
    rows = _load_map(index_dir)
    rec = next((r for r in rows if r["subsystem"] == name), None)
    if rec is None:
        return {"ok": False, "reason": f"sous-système inconnu : {name}",
                "available": sorted(r["subsystem"] for r in rows), "engine": ENGINE}
    out: dict[str, Any] = {"subsystem": rec, "engine": ENGINE}
    if with_symbols:
        files = set(rec["files"])
        syms = [s for s in load_symbols(index_dir) if s["file"] in files]
        out["symbols"] = [{k: s[k] for k in _SYM_COLS} for s in syms]
    return out


def where(index_dir: Path, intent: str, *, kind: str | None = None, top_k: int = 5,
          offset: int = 0) -> dict:
    return query_symbols(index_dir, intent, kind=kind, top_k=top_k, offset=offset)


def _resolve_files(target: str, scripts: list[dict], index_dir: Path) -> list[str]:
    """target = chemin exact/suffixe d'un .py, ou nom de symbole → fichier(s) via symbols.jsonl."""
    paths = {r["path"] for r in scripts}
    if target in paths:
        return [target]
    hits = sorted(p for p in paths if p.endswith(target) or p.endswith("/" + target))
    if hits:
        return hits
    return sorted({s["file"] for s in load_symbols(index_dir) if s["name"] == target})


def callers(index_dir: Path, target: str) -> dict:
    scripts = _load_scripts(index_dir)
    by_path = {r["path"]: r for r in scripts}
    results = []
    for f in _resolve_files(target, scripts, index_dir):
        r = by_path.get(f)
        if not r:
            continue
        cs = ([{"path": p, "via": "import"} for p in r["imported_by"]]
              + [{"path": p, "via": "wired"} for p in r["wired_in"]])
        results.append({"file": f, "callers": cs})
    return {"target": target, "files": results, "engine": ENGINE}


def imports(index_dir: Path, target: str) -> dict:
    scripts = _load_scripts(index_dir)
    by_path = {r["path"]: r for r in scripts}
    files = _resolve_files(target, scripts, index_dir)
    return {"target": target,
            "files": [{"file": f, "imports": by_path[f]["imports"]} for f in files if f in by_path],
            "engine": ENGINE}
