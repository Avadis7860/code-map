"""python_ast — extracteur de symboles Python. Moteur `ast-py-v1` (stdlib-pur).

Port de vault `lib/symindex.py` (EXTRACTION uniquement — la requête/le schéma vivent dans `symbols.py`,
correctif #1). Extrait via `ast` : fonctions, méthodes, classes, consts (UPPER), signatures, 1re ligne de
docstring, hash du segment source. Skip silencieux si `SyntaxError` (best-effort). Utilise
`core.hashing.sha_text` (source unique du hash), plus aucun `_sha` local.
"""
from __future__ import annotations

import ast

from codemap.core.hashing import sha_text
from codemap.engines.base import Symbol

ENGINE = "ast-py-v1"
SUFFIXES = (".py",)
KINDS = frozenset({"function", "method", "class", "type", "const", "module"})


def _sig(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    args = ast.unparse(fn.args)
    ret = f" -> {ast.unparse(fn.returns)}" if fn.returns else ""
    return f"{fn.name}({args}){ret}"


def _lead(node: ast.AST) -> str:
    d = ast.get_docstring(node)  # type: ignore[arg-type]  # module/class/func acceptés
    return (d.splitlines()[0].strip() if d else "")[:80]


class PythonAstExtractor:
    """Implémente `engines.base.Extractor` pour Python via `ast`."""

    engine: str = ENGINE
    suffixes: tuple[str, ...] = SUFFIXES
    skip_suffixes: tuple[str, ...] = ()

    def available(self) -> bool:
        return True  # stdlib, toujours dispo

    def extract_file(self, src: str, rel: str) -> list[Symbol]:
        """Symboles d'un fichier Python. `[]` si le parse échoue (jamais d'exception remontée)."""
        try:
            tree = ast.parse(src)
        except SyntaxError:
            return []

        def span_hash(node: ast.AST) -> str:
            try:
                return sha_text(ast.get_source_segment(src, node) or "")
            except Exception:  # noqa: BLE001 — best-effort, hash vide plutôt qu'échec
                return ""

        def row(name: str, kind: str, sig: str, line: int, scope: str,
                lead: str, node: ast.AST) -> Symbol:
            return {"name": name, "kind": kind, "signature": sig, "file": rel,
                    "line": line, "scope": scope, "lang": "python",
                    "lead": lead, "hash": span_hash(node)}

        syms: list[Symbol] = []
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                syms.append(row(node.name, "function", _sig(node), node.lineno,
                                "module", _lead(node), node))
            elif isinstance(node, ast.ClassDef):
                syms.append(row(node.name, "class", node.name, node.lineno,
                                "module", _lead(node), node))
                for sub in node.body:
                    if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        syms.append(row(sub.name, "method", _sig(sub), sub.lineno,
                                        node.name, _lead(sub), sub))
            elif isinstance(node, ast.Assign):
                for t in node.targets:
                    if isinstance(t, ast.Name) and t.id.isupper():
                        syms.append(row(t.id, "const", t.id, node.lineno,
                                        "module", "", node))
            elif isinstance(node, ast.AnnAssign):
                t2 = node.target
                if isinstance(t2, ast.Name) and t2.id.isupper():
                    syms.append(row(t2.id, "const", t2.id, node.lineno, "module", "", node))
        return syms
