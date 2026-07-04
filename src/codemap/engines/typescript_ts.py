"""typescript_ts — extracteur de symboles TypeScript/TSX. Moteur `tree-sitter-ts-v1`.

Port de vault `lib/tsindex.py` (correctifs #1, D4). Même schéma `Symbol` FIGÉ que le moteur Python
(jumeau) : classes, méthodes, fonctions (dont arrow assignées), types/interfaces/enums, consts. tree-sitter
est chargé en LAZY et la dégradation est GRACIEUSE : lib absente → `available()` False, `extract_file`
renvoie `[]` (enrichissement best-effort, jamais un point de casse).

D4 : `extract_file(src, rel)` choisit le parser depuis le suffixe de `rel` (`.tsx`→tsx, sinon typescript)
— plus de paramètre `lang` (respect du Protocol figé). Dépendance optionnelle :
`pip install 'code-map[ts]'` (roues pré-compilées, pas de compilation native).
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from codemap.core.hashing import sha_text
from codemap.engines.base import Symbol

ENGINE = "tree-sitter-ts-v1"
SUFFIXES = (".ts", ".tsx", ".mts", ".cts")
SKIP_SUFFIX = ".d.ts"  # déclarations pures = bruit pour une carte du code réel

# suffixe → nom de langage tree-sitter (D4)
_LANG_OF = {".tsx": "tsx", ".ts": "typescript", ".mts": "typescript", ".cts": "typescript"}

# Types de nœuds tree-sitter → `kind` du schéma figé.
_NODE_KIND = {
    "function_declaration": "function",
    "generator_function_declaration": "function",
    "class_declaration": "class",
    "abstract_class_declaration": "class",
    "class": "class",  # classe anonyme (`export default class {}`)
    "interface_declaration": "type",
    "type_alias_declaration": "type",
    "enum_declaration": "type",
    "internal_module": "type",  # `namespace X {}` / `module X {}` (conteneur → descend dans ses membres)
    "method_definition": "method",
}

_QUOTES = ("'", '"', "`")
# Valeurs `const` non-UPPER retenues comme symboles (données de module : objet/tableau/littéral typé). Un
# `const x = foo()` (résultat d'appel) N'est PAS un symbole (comme une affectation module-scope en Python).
_CONST_VALUE_TYPES = frozenset({"object", "array", "as_expression", "satisfies_expression",
                                "template_string"})
# Nœuds anonymes d'un `export default` (sans nom → symbole nommé "default").
_DEFAULT_ANON = frozenset({"function_expression", "arrow_function", "class", "object"})

# Cache de parsers lang→Parser. `Any` (pas `object`) pour que mypy accepte `.parse()` sur la dép
# optionnelle non typée (R1). `None` tant que non initialisé ; `{}` si tree-sitter indisponible.
_PARSERS: dict[str, Any] | None = None


def _parsers() -> dict[str, Any] | None:
    """Map lang→Parser, construite une fois. None si tree-sitter indisponible (best-effort)."""
    global _PARSERS
    if _PARSERS is not None:
        return _PARSERS or None
    try:
        import tree_sitter_typescript as tsts
        from tree_sitter import Language, Parser
    except Exception:  # noqa: BLE001 — lib absente → carte vide, jamais d'exception remontée
        _PARSERS = {}
        return None
    _PARSERS = {
        "typescript": Parser(Language(tsts.language_typescript())),
        "tsx": Parser(Language(tsts.language_tsx())),
    }
    return _PARSERS


def _text(src: bytes, node: Any) -> str:
    return src[node.start_byte:node.end_byte].decode("utf-8", "replace")


def _name_of(src: bytes, node: Any) -> str:
    n = node.child_by_field_name("name")
    return _text(src, n) if n is not None else ""


def _signature(src: bytes, node: Any) -> str:
    """`name(params): ret` reconstruit depuis les champs tree-sitter (sans le corps)."""
    name = _name_of(src, node)
    params = node.child_by_field_name("parameters")
    ret = node.child_by_field_name("return_type")
    sig = name + (_text(src, params) if params is not None else "")
    if ret is not None:
        sig += " " + _text(src, ret).strip()
    return " ".join(sig.split())


def _lead(src: bytes, node: Any) -> str:
    """1re ligne utile du commentaire JSDoc/// précédant la déclaration (best-effort)."""
    prev = node.prev_sibling
    if prev is None or prev.type != "comment":
        return ""
    raw = _text(src, prev)
    for line in raw.splitlines():
        s = line.strip().lstrip("/").strip().lstrip("*").strip()
        if s.endswith("*/"):
            s = s[:-2].strip()
        if s and not s.startswith("@"):
            return s[:80]
    return ""


def _arrow_or_func(value_node: Any) -> bool:
    return value_node is not None and value_node.type in ("arrow_function", "function_expression")


def _string_value(src: bytes, node: Any) -> str:
    """Contenu d'un nœud `string` tree-sitter, quotes retirées (spécifieur de module d'un re-export)."""
    raw = _text(src, node)
    return raw[1:-1] if len(raw) >= 2 and raw[0] in _QUOTES else raw


def _body_of(node: Any) -> Any:
    """Corps d'une déclaration (champ `body`, avec repli sur le 1er enfant conteneur) — robuste aux
    variantes de nommage de champ entre versions de grammaire tree-sitter."""
    body = node.child_by_field_name("body")
    if body is not None:
        return body
    for c in node.named_children:
        if c.type in ("enum_body", "statement_block", "class_body"):
            return c
    return None


def _enum_member_name(src: bytes, m: Any) -> str:
    """Nom d'un membre d'enum : `Red` (property_identifier) ou `Green = 2` (enum_assignment)."""
    if m.type == "property_identifier":
        return _text(src, m)
    if m.type == "enum_assignment":
        n = m.child_by_field_name("name")
        return _text(src, n) if n is not None else ""
    return ""


def _reexport_name(src: bytes, es: Any) -> str:
    """Nom EXPORTÉ d'un `export_specifier` (`x` → `x` ; `a as b` → `b` : c'est `b` qui est surfacé)."""
    alias = es.child_by_field_name("alias")
    if alias is not None:
        return _text(src, alias)
    name = es.child_by_field_name("name")
    return _text(src, name) if name is not None else _text(src, es)


def _default_anon(node: Any) -> Any:
    """Nœud anonyme d'un `export default <anon>` (fonction/arrow/classe/objet sans nom) — sinon None
    (un `export default foo` nommé passe par le champ `declaration`, résolu normalement)."""
    for c in node.named_children:
        if c.type in _DEFAULT_ANON:
            return c
    return None


class TypeScriptExtractor:
    """Implémente `engines.base.Extractor` pour TS/TSX via tree-sitter (best-effort)."""

    engine: str = ENGINE
    suffixes: tuple[str, ...] = SUFFIXES
    skip_suffixes: tuple[str, ...] = (SKIP_SUFFIX,)

    def available(self) -> bool:
        """True si tree-sitter est installé (l'extraction produira des symboles)."""
        return _parsers() is not None

    def extract_file(self, src: str, rel: str) -> list[Symbol]:
        """Symboles d'un fichier TS/TSX. `[]` si tree-sitter absent ou parse vide (jamais d'exception)."""
        parsers = _parsers()
        if not parsers:
            return []
        lang = _LANG_OF.get(Path(rel).suffix, "typescript")
        parser = parsers.get(lang) or parsers["typescript"]
        data = src.encode("utf-8", "replace")
        try:
            tree = parser.parse(data)
        except Exception:  # noqa: BLE001
            return []

        syms: list[Symbol] = []

        def _unwrap_export(node: Any) -> Any:
            p = node.parent
            return p if p is not None and p.type == "export_statement" else node

        def row(name: str, kind: str, sig: str, node: Any, scope: str) -> None:
            if not name:
                return
            syms.append({
                "name": name, "kind": kind, "signature": sig, "file": rel,
                "line": node.start_point[0] + 1, "scope": scope, "lang": "typescript",
                "lead": _lead(data, _unwrap_export(node)), "hash": sha_text(_text(data, node))})

        def _signature_of_arrow(name: str, val: Any) -> str:
            params = val.child_by_field_name("parameters")
            ret = val.child_by_field_name("return_type")
            sig = name + (_text(data, params) if params is not None else "()")
            if ret is not None:
                sig += " " + _text(data, ret).strip()
            return " ".join(sig.split())

        def handle_decl(node: Any, scope: str = "module") -> None:
            kind = _NODE_KIND.get(node.type)
            if kind == "class":
                cls = _name_of(data, node) or "default"  # classe anonyme (`export default class`)
                row(cls, "class", cls, node, scope)
                body = _body_of(node)
                if body is not None:
                    for m in body.named_children:
                        if m.type == "method_definition":
                            row(_name_of(data, m), "method", _signature(data, m), m, cls)
            elif kind == "function":
                row(_name_of(data, node) or "default", "function", _signature(data, node), node, scope)
            elif kind == "type":
                tname = _name_of(data, node)
                row(tname, "type", tname, node, scope)
                if node.type == "enum_declaration":        # membres d'enum → champs (scope = enum)
                    body = _body_of(node)
                    for m in (body.named_children if body is not None else []):
                        mn = _enum_member_name(data, m)
                        if mn:
                            row(mn, "field", mn, m, tname)
                elif node.type == "internal_module":       # namespace → descend (membres scope = NS)
                    body = _body_of(node)
                    for c in (body.named_children if body is not None else []):
                        inner = c.child_by_field_name("declaration") if c.type == "export_statement" else c
                        if inner is not None:
                            handle_decl(inner, tname)
            elif node.type in ("lexical_declaration", "variable_declaration"):
                for d in node.named_children:
                    if d.type != "variable_declarator":
                        continue
                    nm = d.child_by_field_name("name")
                    val = d.child_by_field_name("value")
                    if nm is None:
                        continue
                    name = _text(data, nm)
                    if _arrow_or_func(val):
                        row(name, "function", _signature_of_arrow(name, val), node, scope)
                    elif name.isupper() or (val is not None and val.type in _CONST_VALUE_TYPES):
                        row(name, "const", name, node, scope)  # UPPER (toute valeur) OU objet/tableau

        for node in tree.root_node.named_children:
            if node.type == "expression_statement":        # namespace NON exporté = wrappé (grammaire TS)
                inner = node.named_children[0] if node.named_children else None
                if inner is not None and inner.type == "internal_module":
                    handle_decl(inner)
                continue
            if node.type != "export_statement":
                handle_decl(node)
                continue
            decl = node.child_by_field_name("declaration")
            if decl is not None:                           # `export <decl>` → déclaration normale
                handle_decl(decl)
                continue
            clause = next((c for c in node.named_children if c.type == "export_clause"), None)
            source = node.child_by_field_name("source")
            if clause is not None and source is not None:  # barrel : `export {x} from './y'` → re-exports
                spec = _string_value(data, source)
                for es in clause.named_children:
                    if es.type == "export_specifier":
                        exp = _reexport_name(data, es)
                        if exp:
                            row(exp, "reexport", f"→ {spec}", es, "module")
                continue
            anon = _default_anon(node)                     # `export default <anon>` → symbole "default"
            if anon is not None:
                row("default", "class" if anon.type == "class" else "function", "default", anon, "module")
        return syms
