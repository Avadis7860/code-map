"""rollup — vue d'altitude par sous-système → `code-map.jsonl`. Moteur `code-map-v1`.

Port de vault `gen_code_map.py`, généralisé (correctifs #4/#7/#8). Join `symbols.jsonl` × `scripts.jsonl`
→ 1 record par sous-système : fichiers, comptes, `depends_on`/`depended_on_by`, orphelins, symboles
partagés. **Référence** les niveaux bas, ne recopie jamais leurs lignes. Skip idempotent par hash des
sources (`code-map.manifest.json`).

Deux généralisations vs vault : `subsystem_of` vient de `codemap.layout` (config-driven, #4) ; consomme
`symbols.jsonl` quel que soit le langage (py+ts déjà unifiés, #8). Contrairement au legacy `ensure_symbols`,
`generate` **lit** les index (ne rebâtit pas) — le `codemap build` a séquencé la construction (couches
découplées). `dup_names` est inliné (dedup_report n'est pas porté).
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

from codemap import SCHEMA_VERSION
from codemap.config import Config
from codemap.core.hashing import sha_text
from codemap.core.jsonl import read_jsonl, write_jsonl
from codemap.layout import subsystem_of

ENGINE = "code-map-v1"


def _dup_names(symbols: list[dict]) -> dict[str, list[str]]:
    """Noms de fonctions/méthodes présents dans ≥2 fichiers (candidats dédup réels)."""
    by_name: dict[str, set[str]] = {}
    for s in symbols:
        if s.get("kind") in ("function", "method"):
            by_name.setdefault(s["name"], set()).add(s["file"])
    return {k: sorted(v) for k, v in by_name.items() if len(v) >= 2}


def build_map(symbols: list[dict], scripts: list[dict], config: Config) -> list[dict]:
    """Join pur symboles × graphe → records par sous-système (schéma figé code-map-v1)."""
    syms_by_sub: dict[str, list[dict]] = {}
    for s in symbols:
        syms_by_sub.setdefault(subsystem_of(s["file"], config), []).append(s)
    rows_by_sub: dict[str, list[dict]] = {}
    for r in scripts:
        rows_by_sub.setdefault(subsystem_of(r["path"], config), []).append(r)

    shared = _dup_names(symbols)

    out: list[dict] = []
    for sub in sorted(rows_by_sub):
        rows = rows_by_sub[sub]
        files = sorted(r["path"] for r in rows)
        file_set = set(files)
        syms = syms_by_sub.get(sub, [])

        depends_on: set[str] = set()
        depended_on_by: set[str] = set()
        internal_edges = external_edges = 0
        for r in rows:
            for imp in r["imports"]:
                t = subsystem_of(imp, config)
                if t == sub:
                    internal_edges += 1
                else:
                    external_edges += 1
                    depends_on.add(t)
            for src in r["imported_by"]:
                if subsystem_of(src, config) != sub:
                    depended_on_by.add(subsystem_of(src, config))

        export_count = sum(
            1 for s in syms
            if s["scope"] == "module" and s["kind"] in ("function", "class")
            and not s["name"].startswith("_"))
        sub_shared = sorted(n for n, fs in shared.items() if any(f in file_set for f in fs))

        out.append({
            "subsystem": sub,
            "files": files,
            "file_count": len(files),
            "symbol_count": len(syms),
            "export_count": export_count,
            "kinds": dict(sorted(Counter(r["kind"] for r in rows).items())),
            "status_roll": dict(sorted(Counter(r["status"] for r in rows).items())),
            "depends_on": sorted(depends_on - {sub}),
            "depended_on_by": sorted(depended_on_by),
            "internal_edges": internal_edges,
            "external_edges": external_edges,
            "orphans": sorted(r["path"] for r in rows if r["is_orphan"]),
            "shared_symbols": sub_shared,
            "engine": ENGINE,
        })
    return out


def generate(root: Path, index_dir: Path, config: Config, *, force: bool = False) -> dict:
    """Écrit `code-map.jsonl` (+ manifest) depuis les index ; skip si sources inchangées. `root` inutilisé
    (rollup lit l'index déjà construit) mais conservé pour la signature d'appel du CLI."""
    index_dir = Path(index_dir)
    sym_path = index_dir / "symbols.jsonl"
    scr_path = index_dir / "scripts.jsonl"
    map_path = index_dir / "code-map.jsonl"
    man_path = index_dir / "code-map.manifest.json"

    symbols = read_jsonl(sym_path)
    scripts = read_jsonl(scr_path)
    sources_sha = {
        "symbols.jsonl": sha_text(sym_path.read_text(encoding="utf-8")) if sym_path.is_file() else "",
        "scripts.jsonl": sha_text(scr_path.read_text(encoding="utf-8")) if scr_path.is_file() else "",
    }
    if not force and map_path.is_file() and man_path.is_file():
        prev = json.loads(man_path.read_text(encoding="utf-8")).get("sources", {})
        if prev == sources_sha:
            return {"skipped": True, "subsystem_count": len(read_jsonl(map_path))}

    rows = build_map(symbols, scripts, config)
    write_jsonl(map_path, rows)
    manifest: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "engine": ENGINE,
        "sources": sources_sha,
        "subsystem_count": len(rows),
        "symbol_count": len(symbols),
        "file_count": sum(r["file_count"] for r in rows),
    }
    man_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False, sort_keys=True),
                        encoding="utf-8")
    return {"skipped": False, "subsystem_count": len(rows), "symbol_count": len(symbols)}
