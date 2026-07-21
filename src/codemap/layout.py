"""layout — classification d'un chemin en sous-système (config-driven, D5). Partagé graph ↔ rollup.

`subsystem_of` remplace la logique vault en dur (`.claude/scripts` + `services/`) par une stratégie
déclarée dans `.codemap.toml` (correctif #4). Hébergé dans ce module neutre (et non dans `rollup`) car
DEUX couches en dépendent — `graph/build` (champ `subsystems` de `scripts.jsonl`) ET `rollup` (rollup par
sous-système) — ce qui éviterait une dépendance montante `graph → rollup`.

Stratégies (`config.subsystem_strategy`) : `top-segment` (défaut, 1er segment) | `depth:N` (N premiers
segments). `config.subsystem_split` éclate certains **préfixes de chemin** d'un niveau : un préfixe peut être
mono-segment (`services` → `services/<svc>`) OU multi-segment (`src/cockpit` → `src/cockpit/<sous-paquet>`,
requis par un src-layout où le paquet vit sous `src/<pkg>/`). Un fichier directement sous le préfixe (module
top-level du paquet) porte le préfixe lui-même comme étiquette.
"""
from __future__ import annotations

from pathlib import Path

from codemap.config import Config


def subsystem_of(rel: str, config: Config) -> str:
    """Étiquette de sous-système d'un chemin POSIX relatif, selon la stratégie de `config`."""
    parts = Path(rel).parts
    if len(parts) <= 1:
        return "."  # fichier à la racine du repo
    for prefix in config.subsystem_split:
        pp = Path(prefix).parts
        if parts[: len(pp)] == pp:
            # Sous le préfixe : étiquette par le sous-répertoire suivant s'il existe (`P/<sous-rép>`),
            # sinon le préfixe lui-même (fichier directement sous P = module top-level du paquet).
            return "/".join(parts[: len(pp) + 1]) if len(parts) > len(pp) + 1 else "/".join(pp)
    strat = config.subsystem_strategy
    if strat.startswith("depth:"):
        try:
            n = max(1, int(strat.split(":", 1)[1]))
        except ValueError:
            n = 1
        return "/".join(parts[:n])
    return parts[0]  # top-segment (défaut)
