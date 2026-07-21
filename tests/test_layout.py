"""Tests unitaires de `subsystem_of` — la classification chemin → sous-système, config-driven. Jusqu'ici
couverte SEULEMENT en intégration (via `test_rollup.py`) ; ce module teste la fonction en isolation, dont la
non-régression du `split` mono-segment et le nouveau `split` multi-segment (src-layout)."""
from __future__ import annotations

import pytest

from codemap.config import Config
from codemap.layout import subsystem_of


@pytest.mark.parametrize(
    ("rel", "config", "expected"),
    [
        # -- top-segment (défaut générique) --------------------------------------------------------------
        ("dead.py", Config(), "."),                              # fichier racine → "."
        ("src/cockpit/cli.py", Config(), "src"),                 # tout s'effondre sous le 1er segment
        ("tests/test_x.py", Config(), "tests"),
        # -- depth:N --------------------------------------------------------------------------------------
        ("src/cockpit/dispatch/x.py", Config(subsystem_strategy="depth:2"), "src/cockpit"),
        ("src/cockpit/dispatch/x.py", Config(subsystem_strategy="depth:3"), "src/cockpit/dispatch"),
        ("a.py", Config(subsystem_strategy="depth:3"), "."),     # racine reste "." quelle que soit la strat
        # -- split mono-segment (NON-RÉGRESSION : comportement historique inchangé) ------------------------
        ("services/api/x.py", Config(subsystem_split=["services"]), "services/api"),
        ("services/foo.py", Config(subsystem_split=["services"]), "services"),   # fichier direct → préfixe
        ("lib/util.py", Config(subsystem_split=["services"]), "lib"),            # hors préfixe → top-segment
        # -- split multi-segment (NOUVEAU : src-layout) ---------------------------------------------------
        ("src/cockpit/dispatch/handlers.py", Config(subsystem_split=["src/cockpit"]), "src/cockpit/dispatch"),
        ("src/cockpit/daemon/loop.py", Config(subsystem_split=["src/cockpit"]), "src/cockpit/daemon"),
        ("src/cockpit/cli.py", Config(subsystem_split=["src/cockpit"]), "src/cockpit"),   # module top-level
        ("tests/test_runtime.py", Config(subsystem_split=["src/cockpit"]), "tests"),      # plat → non pollué
        ("pyproject.toml", Config(subsystem_split=["src/cockpit"]), "."),                 # racine → "."
    ],
)
def test_subsystem_of(rel: str, config: Config, expected: str) -> None:
    assert subsystem_of(rel, config) == expected


def test_split_first_prefix_wins() -> None:
    """Plusieurs préfixes déclarés : le premier qui matche l'emporte (ordre de déclaration)."""
    cfg = Config(subsystem_split=["src/cockpit", "src"])
    assert subsystem_of("src/cockpit/gate/run.py", cfg) == "src/cockpit/gate"
    assert subsystem_of("src/other/mod.py", cfg) == "src/other"      # 2e préfixe (`src`) attrape le reste
