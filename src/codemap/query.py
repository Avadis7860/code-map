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

from pathlib import Path
from typing import Any

from codemap.core.jsonl import read_jsonl
from codemap.rollup import ENGINE
from codemap.symbols import load_symbols, query_symbols

_SYM_COLS = ("name", "kind", "signature", "file", "line", "scope")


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
