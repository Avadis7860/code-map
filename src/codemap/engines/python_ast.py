"""python_ast — extracteur de symboles Python. Moteur `ast-py-v1` (stdlib-pur).

Port de vault `lib/symindex.py`, puis **rendu récursif** (schema 1.1) : descend dans TOUTES les portées
(fonctions/classes imbriquées, closures), capture les **champs de classe** annotés (`kind:"field"` — les
dataclasses cessent d'être des coquilles vides), les **décorateurs**, les **type aliases** Python
(`kind:"type"`), le marqueur **async**, et les définitions **conditionnelles** (`if/try` module/classe).
La descente récursive débloque en aval la résolution des appels de closures (`graph/calls`), jusqu'ici omis
faute de symbole. Parse via `core.pyast.parse_cached` (une fois par contenu). Best-effort : `[]` si le
parse échoue.
"""
from __future__ import annotations

import ast

from codemap.core.hashing import sha_text
from codemap.core.pyast import parse_cached
from codemap.engines.base import Symbol

ENGINE = "ast-py-v1"
SUFFIXES = (".py",)
KINDS = frozenset({"function", "method", "class", "type", "const", "field", "module"})

# Blocs de contrôle dont on descend le corps (définitions conditionnelles : `if TYPE_CHECKING`, `try`, …).
_CONTROL = (ast.If, ast.Try, ast.With, ast.AsyncWith, ast.For, ast.AsyncFor, ast.While)
# PEP 695 (`type X = ...`) n'existe qu'à partir de 3.12 ; référence sûre pour un `isinstance` en 3.11.
_TYPE_ALIAS = getattr(ast, "TypeAlias", ())


def _decorators(node: ast.AST) -> list[str]:
    return [ast.unparse(d) for d in getattr(node, "decorator_list", [])]


def _sig(fn: ast.FunctionDef | ast.AsyncFunctionDef, *, is_async: bool) -> str:
    args = ast.unparse(fn.args)
    ret = f" -> {ast.unparse(fn.returns)}" if fn.returns else ""
    prefix = "async " if is_async else ""
    return f"{prefix}{fn.name}({args}){ret}"


def _lead(node: ast.AST) -> str:
    d = ast.get_docstring(node)  # type: ignore[arg-type]  # module/class/func acceptés
    return (d.splitlines()[0].strip() if d else "")[:80]


def _is_type_alias_ann(node: ast.AnnAssign) -> bool:
    """`X: TypeAlias = ...` (annotation nommée `TypeAlias`, éventuellement qualifiée `typing.TypeAlias`)."""
    ann = node.annotation
    if isinstance(ann, ast.Name):
        return ann.id == "TypeAlias"
    if isinstance(ann, ast.Attribute):
        return ann.attr == "TypeAlias"
    return False


def _control_bodies(node: ast.AST) -> list[list[ast.stmt]]:
    """Listes de statements des branches d'un bloc de contrôle (corps/else/finally + corps des handlers)."""
    bodies: list[list[ast.stmt]] = []
    for field in ("body", "orelse", "finalbody"):
        b = getattr(node, field, None)
        if b:
            bodies.append(b)
    for handler in getattr(node, "handlers", []):  # Try → ExceptHandler.body
        bodies.append(handler.body)
    return bodies


class PythonAstExtractor:
    """Implémente `engines.base.Extractor` pour Python via `ast` (récursif, schema 1.1)."""

    engine: str = ENGINE
    suffixes: tuple[str, ...] = SUFFIXES
    skip_suffixes: tuple[str, ...] = ()

    def available(self) -> bool:
        return True  # stdlib, toujours dispo

    def extract_file(self, src: str, rel: str) -> list[Symbol]:
        """Symboles d'un fichier Python (récursif). `[]` si le parse échoue (jamais d'exception)."""
        tree = parse_cached(src)
        if tree is None:
            return []

        def span_hash(node: ast.AST) -> str:
            try:
                return sha_text(ast.get_source_segment(src, node) or "")
            except Exception:  # noqa: BLE001 — best-effort, hash vide plutôt qu'échec
                return ""

        def emit(name: str, kind: str, sig: str, line: int, scope: str,
                 lead: str, node: ast.AST, decos: list[str]) -> None:
            row: Symbol = {"name": name, "kind": kind, "signature": sig, "file": rel,
                           "line": line, "scope": scope, "lang": "python",
                           "lead": lead, "hash": span_hash(node)}
            if decos:
                row["decorators"] = decos
            syms.append(row)

        def child_scope(scope: str, name: str) -> str:
            return name if scope == "module" else f"{scope}.{name}"

        syms: list[Symbol] = []

        def visit(body: list[ast.stmt], scope: str, container: str) -> None:
            """Parcourt un corps. `container` ∈ {module, class, function} → gouverne le `kind` et ce qui
            est émis (consts/champs/type-aliases hors corps de fonction : on veut les closures, pas les
            variables locales)."""
            for node in body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    is_async = isinstance(node, ast.AsyncFunctionDef)
                    kind = "method" if container == "class" else "function"
                    emit(node.name, kind, _sig(node, is_async=is_async), node.lineno, scope,
                         _lead(node), node, _decorators(node))
                    visit(node.body, child_scope(scope, node.name), "function")
                elif isinstance(node, ast.ClassDef):
                    emit(node.name, "class", node.name, node.lineno, scope, _lead(node), node,
                         _decorators(node))
                    visit(node.body, child_scope(scope, node.name), "class")
                elif isinstance(node, ast.AnnAssign):
                    tgt = node.target
                    if not isinstance(tgt, ast.Name):
                        continue
                    if container == "class":            # champ de classe (dataclass, attrs annotés)
                        emit(tgt.id, "field", f"{tgt.id}: {ast.unparse(node.annotation)}",
                             node.lineno, scope, "", node, [])
                    elif container == "module" and _is_type_alias_ann(node):
                        emit(tgt.id, "type", tgt.id, node.lineno, scope, "", node, [])
                    elif container in ("module", "class") and tgt.id.isupper():
                        emit(tgt.id, "const", tgt.id, node.lineno, scope, "", node, [])
                elif isinstance(node, ast.Assign):
                    if container in ("module", "class"):
                        for t in node.targets:
                            if isinstance(t, ast.Name) and t.id.isupper():
                                emit(t.id, "const", t.id, node.lineno, scope, "", node, [])
                elif _TYPE_ALIAS and isinstance(node, _TYPE_ALIAS):   # PEP 695 `type X = ...` (3.12+)
                    nm = node.name.id if isinstance(node.name, ast.Name) else ast.unparse(node.name)
                    emit(nm, "type", nm, node.lineno, scope, "", node, [])
                elif isinstance(node, _CONTROL):        # définitions conditionnelles : même portée
                    for sub in _control_bodies(node):
                        visit(sub, scope, container)

        visit(tree.body, "module", "module")
        return syms
