"""symbols — index de symboles + requête lexicale (neutre en langage).

Port de vault `lib/symindex.py` (BUILD / LOAD / LIST / QUERY / TOKENIZE — l'extraction Python part dans
`engines/python_ast.py`, correctif #1). Cette couche est **agnostique du langage** : elle orchestre les
`Extractor` d'`engines/`, écrit un SEUL `symbols.jsonl` (D1) via une **boucle de build incrémentale unique**
(D2, dé-duplique symindex.build ≡ tsindex.build), et sert `load` / `list` / `query`.

Déterminisme (R4) : le manifest ne stocke PAS de chemin absolu (`project_root`) — `symbols.jsonl` (chemins
POSIX relatifs) est byte-identique cross-OS, c'est LUI le critère. R2 : le manifest porte une signature
`engines`+`available` ; si la dispo d'un moteur change entre deux builds, la réutilisation par hash est
invalidée (re-parse forcé) — sinon un `.ts` hashé à 0 symbole (tree-sitter absent) resterait vide une fois
tree-sitter installé.

`query` : ranking lexical BORNÉ [0,1] (couverture + bonus nom exact). `tokenize` : accents repliés (NFKD),
camel/snake éclatés, mots-outils FR+EN retirés, dédup. Pas d'IDF (hygiène lexicale).
"""
from __future__ import annotations

import json
import re
import unicodedata
from collections.abc import Iterator
from pathlib import Path
from typing import Any, cast

from codemap import SCHEMA_VERSION
from codemap.core.hashing import sha_text
from codemap.core.jsonl import read_jsonl, write_jsonl
from codemap.core.walk import iter_files
from codemap.engines import registry, resolve_engines

# Une ligne de `symbols.jsonl` (dict à l'exécution ; le schéma figé est `engines.base.Symbol`).
Row = dict[str, Any]

# Colonnes stables renvoyées par list/query (contrat d'affichage).
COLUMNS = ("name", "kind", "signature", "file", "line", "scope", "lead")

_SPLIT = re.compile(r"[^a-z0-9]+")

# Mots-outils FR+EN sans valeur de recherche (hygiène, PAS de l'IDF).
STOPWORDS = {
    "le", "la", "les", "un", "une", "des", "de", "du", "d", "l", "et", "ou", "à", "a",
    "au", "aux", "en", "dans", "pour", "par", "sur", "avec", "ce", "cet", "cette", "ces",
    "que", "qui", "se", "son", "sa", "ses", "the", "of",
    "an", "and", "or", "to", "in", "on", "for", "by", "with", "this", "that", "is", "be",
    "as", "at", "from", "into",
}


def _fold(text: str) -> str:
    """Replie les accents (résoudre → resoudre) — NFKD + drop des marques combinantes."""
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


def tokenize(text: str) -> list[str]:
    """Tokens lexicaux : accents repliés, minuscules, camel/snake éclatés, mots-outils retirés, dédup."""
    text = _fold(text)
    text = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", text)  # éclate camelCase
    seen: set[str] = set()
    out: list[str] = []
    for tok in _SPLIT.split(text.lower()):
        if tok and tok not in seen and tok not in STOPWORDS:
            seen.add(tok)
            out.append(tok)
    return out


# ---------- build (incrémental, agnostique du moteur) ----------

def _resolve_keys(root: Path, engines: list[str]) -> list[str]:
    """Aplati les sélecteurs ('auto'/'both'/'python'/'ts') en clés concrètes, ordre stable, dédup."""
    keys: list[str] = []
    for sel in engines:
        for k in resolve_engines(root, sel):
            if k not in keys:
                keys.append(k)
    return keys


def resolve_extractors(root: Path, engines: list[str]) -> tuple[list[str], dict[str, Any], dict[str, bool]]:
    """(clés de moteurs, extracteur par suffixe, dispo) — la résolution partagée `build`/`check`."""
    reg = registry()
    keys = _resolve_keys(root, engines)
    extractors = {k: reg[k] for k in keys}
    suffix_to_ext = {suf: ext for ext in extractors.values() for suf in ext.suffixes}
    available = {k: extractors[k].available() for k in keys}
    return keys, suffix_to_ext, available


def iter_sources(root: Path, suffix_to_ext: dict[str, Any], *,
                 include: list[str], exclude: list[str]) -> Iterator[tuple[Path, str, Any]]:
    """Les fichiers que l'index COUVRE, dans l'ordre du walk (chemin, rel POSIX, extracteur).

    SOURCE UNIQUE de `build` et de `check` : si `check` réénumérait le périmètre de son côté, il rendrait un
    verdict sur un jeu de fichiers qui n'est pas celui de l'index — un faux vert par construction. Un test
    l'exige (`test_check.py::test_check_couvre_exactement_le_perimetre_de_build`)."""
    for p, rel in iter_files(root, suffixes=tuple(suffix_to_ext), include=include,
                             extra_exclude=set(exclude)):
        ext = suffix_to_ext.get(p.suffix)
        if ext is None or any(rel.endswith(s) for s in ext.skip_suffixes):
            continue
        yield p, rel, ext


def source_state(root: Path, *, engines: list[str], include: list[str] | None = None,
                 exclude: list[str] | None = None) -> tuple[list[str], dict[str, bool], dict[str, str]]:
    """L'état COURANT des sources : (moteurs, dispo, {rel: sha}) — ce que `check` compare au manifest."""
    keys, suffix_to_ext, available = resolve_extractors(Path(root), engines)
    hashes = {rel: sha_text(p.read_text(encoding="utf-8", errors="replace"))
              for p, rel, _ in iter_sources(Path(root), suffix_to_ext,
                                            include=include or [], exclude=exclude or [])}
    return keys, available, hashes


def build(root: Path, out_dir: Path, *, engines: list[str], include: list[str] | None = None,
          exclude: list[str] | None = None) -> dict:
    """Construit `symbols.jsonl` via le(s) moteur(s), incrémental par hash. Renvoie le manifest.

    `exclude` : segments de répertoire exclus EN PLUS des défauts (P5). DOIT refléter `config.exclude`,
    sinon un dossier exclu de `scripts.jsonl` (graphe d'imports) garderait ses symboles dans
    `symbols.jsonl` → périmètres désynchronisés et rollup (`code-map.jsonl`) faussé (symboles orphelins
    d'un fichier absent du graphe). Le graphe (`graph/build._py_pairs`) applique déjà `config.exclude` ;
    ici on ferme la symétrie."""
    root, out_dir = Path(root), Path(out_dir)
    include = include or []
    exclude = exclude or []
    keys, suffix_to_ext, available = resolve_extractors(root, engines)

    out_dir.mkdir(parents=True, exist_ok=True)
    sym_path = out_dir / "symbols.jsonl"
    man_path = out_dir / "symbols.manifest.json"

    prev_hashes: dict[str, str] = {}
    prev_by_file: dict[str, list[Row]] = {}
    prev_sig: object = None
    if man_path.exists():
        try:
            m = json.loads(man_path.read_text(encoding="utf-8"))
            prev_hashes = m.get("file_hashes", {})
            prev_sig = (m.get("schema_version"), m.get("engines"), m.get("available"))
        except Exception:  # noqa: BLE001 — manifest illisible → on rebuild proprement
            prev_hashes = {}
    for s in read_jsonl(sym_path):
        prev_by_file.setdefault(s["file"], []).append(s)

    # R2 : réutilisation par hash permise seulement si dispo moteurs ET version de schéma inchangées.
    # `schema_version` est décisif : une évolution d'extraction (P1 récursif, P3…) bumpe le schéma sans
    # forcément changer le NOM d'engine → sans lui, un fichier au contenu inchangé garderait ses symboles
    # PÉRIMÉS (superficiels) après upgrade de code-map. L'inclure force la ré-extraction complète au bump.
    reuse_ok = prev_sig == (SCHEMA_VERSION, keys, available)

    all_syms: list[Row] = []
    file_hashes: dict[str, str] = {}
    langs_seen: set[str] = set()
    reused = parsed = 0
    for p, rel, ext in iter_sources(root, suffix_to_ext, include=include, exclude=exclude):
        src = p.read_text(encoding="utf-8", errors="replace")
        fh = sha_text(src)
        file_hashes[rel] = fh
        if reuse_ok and prev_hashes.get(rel) == fh and rel in prev_by_file:
            syms = prev_by_file[rel]
            reused += 1
        else:
            syms = cast("list[Row]", ext.extract_file(src, rel))  # Symbol (TypedDict) → Row à l'agrégation
            parsed += 1
        all_syms.extend(syms)
        langs_seen.update(s["lang"] for s in syms)

    write_jsonl(sym_path, all_syms)
    manifest = {
        "schema_version": SCHEMA_VERSION,
        "engines": keys,
        "available": available,
        "langs": sorted(langs_seen),
        "file_count": len(file_hashes),
        "symbol_count": len(all_syms),
        "file_hashes": file_hashes,
    }
    man_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True),
                        encoding="utf-8")
    return {**manifest, "_reused_files": reused, "_parsed_files": parsed}


# ---------- load / list / query ----------

def load_symbols(index_dir: Path) -> list[Row]:
    """Charge `symbols.jsonl` (via core.jsonl). Lève si l'index n'existe pas (lancer `build` d'abord)."""
    sym_path = Path(index_dir) / "symbols.jsonl"
    if not sym_path.is_file():
        raise FileNotFoundError(f"index introuvable : {sym_path} (lancer `codemap build` d'abord)")
    return read_jsonl(sym_path)


def list_symbols(index_dir: Path, *, scope: str | None = None,
                 file: str | None = None, limit: int = 30) -> dict:
    """Navigation : symboles filtrés par scope/fichier."""
    syms = load_symbols(index_dir)
    if scope:
        syms = [s for s in syms if s["scope"] == scope]
    if file:
        syms = [s for s in syms if s["file"] == file or s["file"].endswith(file)]
    total = len(syms)
    return {"symbols": [{k: s[k] for k in COLUMNS} for s in syms[:limit]], "total": total}


def _score(intent_tokens: list[str], sym: Row) -> float:
    """Lexical borné [0,1] : couverture des termes (nom pondéré) + bonus nom exact."""
    if not intent_tokens:
        return 0.0
    name_toks = set(tokenize(sym["name"]))
    hay = set(tokenize(sym["name"] + " " + sym["signature"] + " " + sym["lead"]))
    covered = sum(1 for t in intent_tokens if t in hay)
    coverage = covered / len(intent_tokens)
    name_hits = sum(1 for t in intent_tokens if t in name_toks)
    name_bonus = 0.3 * (name_hits / len(intent_tokens))
    return round(min(1.0, 0.7 * coverage + name_bonus), 3)


def query_symbols(index_dir: Path, intent: str, *, kind: str | None = None,
                  paths: list[str] | None = None, top_k: int = 5, offset: int = 0) -> dict:
    """« Où est X » : ranking lexical borné. Renvoie {results, total, offset, engine}.

    `total` (nombre de symboles au score > 0) + `offset` (P6) mettent fin à la **troncature silencieuse** :
    l'appelant sait combien de matches existent au-delà de la fenêtre `[offset, offset+top_k[` et peut
    paginer, au lieu de croire que `top_k` = tout ce qui matche."""
    syms = load_symbols(index_dir)
    if kind:
        syms = [s for s in syms if s["kind"] == kind]
    if paths:
        syms = [s for s in syms if any(s["file"] == p or s["file"].endswith(p) for p in paths)]
    toks = tokenize(intent)
    scored = [(s, _score(toks, s)) for s in syms]
    scored = [(s, sc) for s, sc in scored if sc > 0]
    scored.sort(key=lambda x: (-x[1], x[0]["file"], x[0]["line"]))
    offset = max(0, offset)
    window = scored[offset:offset + top_k]
    results = [{**{k: s[k] for k in COLUMNS}, "score": sc} for s, sc in window]
    return {"results": results, "total": len(scored), "offset": offset, "engine": "ast-py-v1"}
