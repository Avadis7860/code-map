"""render — carte markdown PORTABLE d'un repo (prête à injecter dans un prompt worker).

Port de vault `lib/repomap.py` (RENDU + orchestration). Markdown BORNÉ, groupé répertoire → fichier →
surface publique (classes+méthodes repliées, fonctions, types, consts), **troncatures signalées** (jamais
de cap silencieux). Best-effort : 0 symbole → `rendered=None` (l'appelant n'ajoute pas de section vide).

`build_repo_map` construit l'index (via `symbols.build`) puis le relit (`load_symbols`) — `symbols.build`
renvoie le manifest, pas les symboles (mismatch legacy #2, résolu par le `symbols.jsonl` unique, D1).
"""
from __future__ import annotations

from collections import defaultdict
from pathlib import Path

from codemap import symbols
from codemap.engines import resolve_engines

_SIG_MAX = 60
_CHARS_PER_TOKEN = 4  # heuristique portable (pas de tokenizer embarqué) : ~4 chars ≈ 1 token pour du code


def _short_sig(sym: dict) -> str:
    sig = sym.get("signature") or sym["name"]
    sig = " ".join(sig.split())
    return sig if len(sig) <= _SIG_MAX else sig[:_SIG_MAX - 1] + "…"


def render_map(symbols_rows: list[dict], *, engine_label: str = "",
               max_files: int = 60, max_per_file: int = 14, max_tokens: int | None = None) -> str:
    """Carte markdown bornée depuis une liste de symboles. Surface publique = noms sans `_` initial ;
    méthodes repliées sous leur classe (`Cls{m1, m2}`). Troncatures signalées.

    `max_tokens` (P6) : la carte est injectée dans un prompt worker (contexte fini) → borne HONNÊTE en
    tokens (~chars/4) plutôt que par le seul proxy `max_files`. Quand le budget mord avant `max_files`, on
    arrête d'ajouter des fichiers et on signale la troncature (jamais de coupe silencieuse)."""
    char_budget = max_tokens * _CHARS_PER_TOKEN if max_tokens else None
    public = [s for s in symbols_rows if not s["name"].startswith("_")]
    by_file: dict[str, list[dict]] = defaultdict(list)
    for s in public:
        by_file[s["file"]].append(s)

    total_files = len(by_file)
    total_syms = len(public)
    header = (f"### Carte du code réel"
              f"{f' ({engine_label})' if engine_label else ''} — "
              f"{total_files} fichiers · {total_syms} symboles publics")
    if total_syms == 0:
        return header + "\n_(aucun symbole indexé — repo vide, langage non couvert, ou extracteur absent)_"

    by_dir: dict[str, list[str]] = defaultdict(list)
    for f in by_file:
        by_dir[str(Path(f).parent)].append(f)

    lines: list[str] = [header]
    rendered_files = 0
    truncated_files = 0
    used_chars = len(header)
    for d in sorted(by_dir):
        dir_label = "(racine)" if d == "." else f"{d}/"
        header_idx = len(lines)
        lines.append(f"\n**{dir_label}**")
        rendered_here = 0
        for f in sorted(by_dir[d]):
            if rendered_files >= max_files or (char_budget is not None and used_chars >= char_budget):
                truncated_files += 1
                continue
            syms = by_file[f]
            classes: dict[str, list[str]] = defaultdict(list)
            others: list[str] = []
            for s in syms:
                if s["kind"] == "method":
                    classes[s["scope"]].append(s["name"])
                elif s["scope"] == "module":
                    if s["kind"] == "class":
                        classes.setdefault(s["name"], classes.get(s["name"], []))
                    elif s["kind"] == "function":
                        others.append(_short_sig(s))
                    elif s["kind"] == "type":
                        others.append(f"type {s['name']}")
                    elif s["kind"] == "const":
                        others.append(s["name"])
            parts: list[str] = []
            for cls in sorted(classes):
                meths = sorted(set(classes[cls]))
                parts.append(f"{cls}{{{', '.join(meths)}}}" if meths else cls)
            parts.extend(others)
            shown, extra = parts[:max_per_file], max(0, len(parts) - max_per_file)
            suffix = f" … +{extra}" if extra else ""
            name = Path(f).name
            line = f"- `{name}` — {' · '.join(shown)}{suffix}" if shown else f"- `{name}`"
            lines.append(line)
            used_chars += len(line) + (len(lines[header_idx]) if rendered_here == 0 else 0)
            rendered_files += 1
            rendered_here += 1
        if rendered_here == 0:
            lines.pop(header_idx)  # répertoire entièrement tronqué → pas d'en-tête vide
    if truncated_files:
        bound = (f"budget {max_tokens} tokens"
                 if char_budget is not None and used_chars >= char_budget else f"{max_files} fichiers")
        lines.append(f"\n_(+{truncated_files} fichiers non listés — carte tronquée à {bound})_")
    return "\n".join(lines)


def build_repo_map(root: Path, *, index_dir: Path | None = None, engine: str = "auto",
                   include: list[str] | None = None, max_files: int = 60,
                   max_per_file: int = 14, max_tokens: int | None = None) -> dict:
    """Construit + rend la carte d'un repo. `index_dir` défaut = `<root>/.codemap`.
    `rendered=None` si 0 symbole (rien à injecter)."""
    root = Path(root).resolve()
    index_dir = Path(index_dir) if index_dir else (root / ".codemap")
    engines = resolve_engines(root, engine)
    symbols.build(root, index_dir, engines=[engine], include=include)
    rows = symbols.load_symbols(index_dir)
    files = {s["file"] for s in rows}
    rendered = (render_map(rows, engine_label="+".join(engines),
                           max_files=max_files, max_per_file=max_per_file, max_tokens=max_tokens)
                if rows else None)
    return {"engines": engines, "symbol_count": len(rows),
            "file_count": len(files), "rendered": rendered}
