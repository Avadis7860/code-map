"""assemble — assemblage PARTAGÉ des lignes `scripts.jsonl` (agnostique au langage).

Les builders par langage (`graph/build.py` pour Python, `graph/typescript_imports.py` pour TS) calculent
chacun leurs arêtes `imports`/`imported_by` (résolution propre à leur langage) puis délèguent ICI le reste,
identique pour tous : câblage non-import, dérivation des sous-systèmes, classification du cycle de vie
(`kind→status/orphan`), et construction de la ligne au schéma figé. Un seul endroit de vérité → un `.py` et
un `.ts` sont jugés orphelins/indispensables par la MÊME règle (findings §3 : les consommateurs de
`scripts.jsonl` lisent les champs de façon opaque, aucun n'assume `.py`).
"""
from __future__ import annotations

from pathlib import Path

from codemap.config import Config
from codemap.layout import subsystem_of

# Kinds exemptés de l'orphelinage : un test/fixture/migration sans consommateur n'est pas « mort ».
EXEMPT_KINDS = frozenset({"test", "migration", "fixture"})

# Basenames trop génériques pour porter un câblage par citation de basename (ambigus : plusieurs fichiers
# les partagent). `__init__.py` (Python) et les barrels `index.*` (TS/JS).
GENERIC_BASENAMES = frozenset({
    "__init__.py", "index.ts", "index.tsx", "index.mts", "index.cts", "index.js", "index.jsx",
})

# Une source de câblage : (id_source, texte, sous-système, littéraux de chaîne | None). `literals=None`
# désactive la citation par littéral (langages sans câblage intra-fichier par basename, ex. TS).
Wiring = tuple[str, str, str, "set[str] | None"]


def classify(kind: str, consumers: int, n_subsystems: int) -> tuple[bool, str]:
    """(is_orphan, status) depuis le kind et le nombre de consommateurs/sous-systèmes. Règle unique py+ts."""
    if kind in EXEMPT_KINDS:
        return False, "exempt"
    if consumers == 0:
        return True, "orphan"
    if n_subsystems >= 2:
        return False, "multi-tool"
    return False, "indispensable"


def assemble_rows(
    rels: list[str],
    imports: dict[str, set[str]],
    importers: dict[str, set[str]],
    wiring: list[Wiring],
    kinds: dict[str, str],
    tests: dict[str, str | None],
    *,
    config: Config,
) -> list[dict]:
    """Construit les lignes `scripts.jsonl` (1/fichier) à partir des arêtes déjà résolues + du câblage.

    `imports`/`importers` : arêtes directes/inverses (chemins rel POSIX du périmètre). `wiring` : sources de
    câblage non-import. `kinds`/`tests` : kind et fichier de test apparié, pré-calculés par le builder de la
    langue. La sortie suit l'ordre de `rels` (déterminisme)."""
    rows: list[dict] = []
    for r in rels:
        name = Path(r).name
        kind = kinds[r]
        consumer_src: dict[str, str] = {imp: subsystem_of(imp, config) for imp in importers[r]}
        needle = "/" + name
        generic = name in GENERIC_BASENAMES  # basename ambigu : pas de câblage par citation
        for sid, text, sub, literals in wiring:
            if sid == r:
                continue
            if not generic and (needle in text or (literals is not None and name in literals)):
                consumer_src.setdefault(sid, sub)
        subsystems = sorted(set(consumer_src.values()))
        consumers = len(consumer_src)
        is_orphan, status = classify(kind, consumers, len(subsystems))
        rows.append({
            "path": r,
            "kind": kind,
            "imports": sorted(imports[r]),
            "imported_by": sorted(importers[r]),
            "wired_in": sorted(s for s in consumer_src if s not in importers[r]),
            "consumers": consumers,
            "subsystems": subsystems,
            "status": status,
            "is_orphan": is_orphan,
            "test": tests[r],
        })
    return rows
