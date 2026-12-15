"""Multi-language AST symbol extraction (optional)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class AstSymbols:
    symbols: set[str]
    language: str


def extract_symbols(code: str, *, language: str) -> AstSymbols:
    """
    Extract a set of identifier-like symbols for a given language using tree-sitter.

    Supported languages (when optional deps are installed):
    - javascript
    - typescript
    - go
    - java
    - rust
    - c
    - cpp

    If tree-sitter isn't available or language unsupported, returns empty set.
    """
    try:
        from tree_sitter_languages import get_parser  # type: ignore
    except Exception:
        return AstSymbols(symbols=set(), language=language)

    lang = language.lower().strip()
    if lang in {"js", "jsx"}:
        lang = "javascript"
    if lang in {"ts", "tsx"}:
        lang = "typescript"
    if lang in {"c++", "cxx", "hpp"}:
        lang = "cpp"
    if lang not in {"javascript", "typescript", "go", "java", "rust", "c", "cpp"}:
        return AstSymbols(symbols=set(), language=language)

    try:
        parser = get_parser(lang)
    except Exception:
        return AstSymbols(symbols=set(), language=language)

    src = code.encode("utf-8", errors="replace")
    tree = parser.parse(src)

    out: set[str] = set()

    def text(node) -> str:
        return src[node.start_byte:node.end_byte].decode("utf-8", errors="replace")

    def add_name(n) -> None:
        if n is None:
            return
        s = text(n).strip()
        if not s:
            return
        out.add(s.lower())

    stack = [tree.root_node]
    while stack:
        node = stack.pop()

        t = node.type
        declarations = {
            "javascript": {
                "function_declaration", "class_declaration", "method_definition",
                "interface_declaration", "type_alias_declaration",
            },
            "typescript": {
                "function_declaration", "class_declaration", "method_definition",
                "interface_declaration", "type_alias_declaration", "enum_declaration",
            },
            "go": {"function_declaration", "method_declaration", "type_spec"},
            "java": {
                "class_declaration", "interface_declaration", "enum_declaration",
                "method_declaration", "constructor_declaration", "record_declaration",
            },
            "rust": {
                "function_item", "struct_item", "enum_item", "trait_item", "type_item", "mod_item",
            },
            "c": {"function_definition", "struct_specifier", "enum_specifier", "type_definition"},
            "cpp": {
                "function_definition", "class_specifier", "struct_specifier", "enum_specifier",
                "alias_declaration", "namespace_definition",
            },
        }
        if t in declarations.get(lang, set()):
            add_name(node.child_by_field_name("name"))

        # generic identifiers (helps when above rules miss)
        if t in {"identifier", "type_identifier", "property_identifier"}:
            add_name(node)

        stack.extend(node.children)

    return AstSymbols(symbols=out, language=lang)

