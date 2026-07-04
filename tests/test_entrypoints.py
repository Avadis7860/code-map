"""Tests de la découverte d'entry points élargie (P2) : argparse, click/typer, routes fonctionnelles,
`__main__` — en plus des décorateurs de route et tables de dispatch déjà couverts."""
from __future__ import annotations

import ast
from pathlib import Path

from codemap.config import Config
from codemap.graph.calls import (
    _argparse_verbs,
    _functional_routes,
    _in_product_scope,
    _main_entry,
    find_entrypoints,
)


def _tree(src: str) -> ast.Module:
    return ast.parse(src)


def test_argparse_add_parser_set_defaults_local_binding():
    # le pattern de code-map : liaison locale `b = sub.add_parser("build")` puis `b.set_defaults(func=…)`
    src = (
        "def build_parser(ap):\n"
        "    sub = ap.add_subparsers()\n"
        "    b = sub.add_parser('build', help='x')\n"
        "    b.set_defaults(func=_cmd_build)\n"
        "    w = sub.add_parser('where')\n"
        "    w.set_defaults(func=_cmd_where, needs_index=True)\n"
    )
    eps = _argparse_verbs(_tree(src), "cli.py")
    ops = {e["operation"]: e["entry"] for e in eps}
    assert ops["cli:build"] == "cli.py::_cmd_build"
    assert ops["cli:where"] == "cli.py::_cmd_where"


def test_argparse_chained_form():
    src = "sub.add_parser('run').set_defaults(func=_h_run)\n"
    eps = _argparse_verbs(_tree(src), "m.py")
    assert eps == [{"operation": "cli:run", "entry": "m.py::_h_run", "kind": "cli"}]


def test_click_typer_command_decorator():
    src = (
        "@app.command()\n"
        "def deploy():\n    pass\n\n"
        "@cli.command('serve')\n"
        "def _serve_impl():\n    pass\n"
    )
    eps = find_entrypoints_from_src(src, "tool.py")
    ops = {e["operation"]: e["entry"] for e in eps}
    assert ops["cli:deploy"] == "tool.py::deploy"        # nom = fonction (défaut)
    assert ops["cli:serve"] == "tool.py::_serve_impl"    # nom explicite en argument


def test_functional_route_registration():
    src = (
        "app.add_api_route('/users', list_users)\n"
        "app.add_url_rule('/ping', view_func=ping)\n"
    )
    eps = _functional_routes(_tree(src), "api.py")
    ops = {e["operation"]: e["entry"] for e in eps}
    assert ops["ROUTE /users"] == "api.py::list_users"
    assert ops["ROUTE /ping"] == "api.py::ping"
    assert all(e["kind"] == "route" for e in eps)


def test_main_guard_entry():
    src = (
        "def main():\n    return 0\n\n"
        "if __name__ == '__main__':\n"
        "    import sys\n"
        "    sys.exit(main())\n"
    )
    assert _main_entry(_tree(src), "run.py") == [
        {"operation": "cli:main", "entry": "run.py::main", "kind": "cli"}]


def test_main_guard_ignores_non_module_calls():
    # un __main__ qui n'appelle aucune fonction du module → pas d'entrée fabriquée
    src = "if __name__ == '__main__':\n    print('hi')\n"
    assert _main_entry(_tree(src), "run.py") == []


def test_find_entrypoints_dedups_and_sorts(tmp_path: Path):
    (tmp_path / "app.py").write_text(
        "HANDLERS = {'run': _h_run}\n\n"
        "def _h_run():\n    return 1\n\n"
        "def build_parser(ap):\n"
        "    p = ap.add_parser('run')\n"       # même verbe 'run' via argparse → dédupliqué s'il pointe pareil
        "    p.set_defaults(func=_h_run)\n",
        encoding="utf-8",
    )
    eps = find_entrypoints(tmp_path, Config.load(tmp_path))
    runs = [e for e in eps if e["operation"] == "cli:run" and e["entry"] == "app.py::_h_run"]
    assert len(runs) == 1                        # dispatch + argparse pointant la même racine → 1 seule
    assert eps == sorted(eps, key=lambda e: (e["kind"], e["operation"], e["entry"]))


# -- scoping produit (v1.5.0) : tooling & tests ne sont PAS des opérations, le produit oui ----------------

def test_in_product_scope_excludes_tooling_and_tests():
    # dot-dossiers (tooling) et scope de test → hors surface produit
    assert not _in_product_scope(".claude/hooks/post-edit-check.py")
    assert not _in_product_scope(".github/scripts/gen.py")
    assert not _in_product_scope("tests/test_flow.py")
    assert not _in_product_scope("tests/fixtures/calls_sample/app.py")
    assert not _in_product_scope("src/pkg/foo_test.py")
    assert not _in_product_scope("conftest.py")
    # produit → gardé
    assert _in_product_scope("src/pkg/cli.py")
    assert _in_product_scope("app/main.py")
    assert _in_product_scope("web/tools/build.py")     # ni dotdir ni test : reste (géré côté conso/config)


def test_find_entrypoints_scopes_out_tooling_and_tests(tmp_path: Path):
    """Un hook `.claude/…::main` et un `def main` en `tests/` ne remontent PAS ; le vrai `src/…::main` oui.
    C'est le trou live : le hook masquait le vrai `cli:main` (même label, tri alpha → hook 1er)."""
    hook = tmp_path / ".claude" / "hooks"
    hook.mkdir(parents=True)
    (hook / "post-edit-check.py").write_text(
        "def main():\n    return 1\n\nif __name__ == '__main__':\n    main()\n", encoding="utf-8")
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_thing.py").write_text(
        "def main():\n    return 1\n\nif __name__ == '__main__':\n    main()\n", encoding="utf-8")
    src = tmp_path / "src" / "pkg"
    src.mkdir(parents=True)
    (src / "cli.py").write_text(
        "def main():\n    return 1\n\nif __name__ == '__main__':\n    main()\n", encoding="utf-8")

    eps = find_entrypoints(tmp_path, Config.load(tmp_path))
    mains = [e["entry"] for e in eps if e["operation"] == "cli:main"]
    assert mains == ["src/pkg/cli.py::main"]              # un seul, le produit — plus de collision/masquage


# Helper : découverte via un fichier temporaire (pour les décorateurs, qui passent par _caller_bodies).
def find_entrypoints_from_src(src: str, rel: str):
    import tempfile

    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        (root / rel).write_text(src, encoding="utf-8")
        return find_entrypoints(root, Config.load(root))
