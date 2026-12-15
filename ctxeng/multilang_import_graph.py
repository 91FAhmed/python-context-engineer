"""Best-effort local import/include edges for common non-Python languages."""

from __future__ import annotations

import re
from pathlib import Path

_JS_IMPORT = re.compile(
    r"(?:\bimport\s+(?:[^;\n]*?\s+from\s+)?|\bexport\s+[^;\n]*?\s+from\s+|"
    r"\brequire\s*\(|\bimport\s*\()\s*['\"]([^'\"]+)['\"]"
)
_JAVA_IMPORT = re.compile(r"^[ \t]*import[ \t]+(?:static[ \t]+)?([\w.]+)[ \t]*;", re.MULTILINE)
_GO_IMPORT_BLOCK = re.compile(r"\bimport\s*(?:\((.*?)\)|\"([^\"]+)\")", re.DOTALL)
_GO_QUOTED = re.compile(r"\"([^\"]+)\"")
_RUST_USE = re.compile(r"^[ \t]*(?:use|mod)[ \t]+([\w:*{} ,]+)[ \t]*;", re.MULTILINE)
_CPP_INCLUDE = re.compile(r"^[ \t]*#[ \t]*include[ \t]+\"([^\"]+)\"", re.MULTILINE)
_GO_MODULE = re.compile(r"^\s*module\s+([^\s]+)", re.MULTILINE)

_JS_EXTENSIONS = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs")
_RUST_EXTENSIONS = (".rs",)


def build_multilang_import_graph(root: Path, files: list[Path]) -> dict[Path, list[Path]]:
    """Resolve local JS/TS, Go, Java, Rust, and C/C++ imports among discovered files."""
    root = root.resolve()
    candidates = {Path(path.as_posix()) for path in files}
    module_name = ""
    go_mod = root / "go.mod"
    if go_mod.is_file():
        try:
            module_match = _GO_MODULE.search(go_mod.read_text(encoding="utf-8", errors="replace"))
            if module_match:
                module_name = module_match.group(1)
        except OSError:
            pass

    graph: dict[Path, list[Path]] = {}

    def add_if_discovered(target: Path, edges: set[Path]) -> None:
        try:
            relative = target.resolve().relative_to(root)
        except (OSError, ValueError):
            return
        if relative in candidates:
            edges.add(relative)

    def js_targets(source: Path, specifier: str, edges: set[Path]) -> None:
        if not specifier.startswith("."):
            return
        base = (root / source).parent / specifier
        for suffix in ("", *_JS_EXTENSIONS):
            add_if_discovered(Path(str(base) + suffix), edges)
        for suffix in _JS_EXTENSIONS:
            add_if_discovered(base / f"index{suffix}", edges)

    def java_targets(specifier: str, edges: set[Path]) -> None:
        package_path = specifier.replace(".", "/")
        suffix = f"/{package_path}.java"
        for path in candidates:
            if path.as_posix().endswith(suffix.lstrip("/")) or path.as_posix().endswith(suffix):
                edges.add(path)

    def go_targets(source: Path, specifier: str, edges: set[Path]) -> None:
        local = specifier.startswith("./") or specifier.startswith("../")
        if module_name and specifier.startswith(module_name + "/"):
            relative_package = specifier[len(module_name) + 1:]
            package_dir = root / relative_package
        elif local:
            package_dir = (root / source).parent / specifier
        else:
            return
        try:
            relative_dir = package_dir.resolve().relative_to(root)
        except (OSError, ValueError):
            return
        for path in candidates:
            if path.parent == relative_dir and path.suffix == ".go":
                edges.add(path)

    def rust_targets(source: Path, module_path: str, edges: set[Path]) -> None:
        parts = [part for part in module_path.replace(" ", "").replace("{", "").replace("}", "").split("::") if part]
        if not parts or parts[0] == "self":
            parts = parts[1:]
        if not parts:
            return
        anchor = (root / source).parent
        if parts[0] == "crate":
            anchor = root / "src"
            parts = parts[1:]
        elif parts[0] == "super":
            anchor = anchor.parent
            parts = parts[1:]
        for length in range(len(parts), 0, -1):
            base = anchor.joinpath(*parts[:length])
            add_if_discovered(base.with_suffix(".rs"), edges)
            add_if_discovered(base / "mod.rs", edges)
            add_if_discovered(base / "lib.rs", edges)

    for source in sorted(candidates, key=lambda item: item.as_posix()):
        extension = source.suffix.casefold()
        if extension not in {
            ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".go", ".java",
            ".rs", ".c", ".cc", ".cpp", ".cxx", ".h", ".hpp", ".hxx",
        }:
            continue
        absolute = root / source
        try:
            content = absolute.read_text(encoding="utf-8", errors="replace")
        except OSError:
            graph[source] = []
            continue
        edges: set[Path] = set()
        if extension in {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"}:
            for match in _JS_IMPORT.finditer(content):
                js_targets(source, match.group(1), edges)
        elif extension == ".java":
            for match in _JAVA_IMPORT.finditer(content):
                java_targets(match.group(1), edges)
        elif extension == ".go":
            for match in _GO_IMPORT_BLOCK.finditer(content):
                block = match.group(1) if match.group(1) is not None else match.group(2)
                if block:
                    for quoted in _GO_QUOTED.findall(block) if match.group(1) is not None else [block]:
                        go_targets(source, quoted, edges)
        elif extension == ".rs":
            for match in _RUST_USE.finditer(content):
                rust_targets(source, match.group(1), edges)
        else:
            for match in _CPP_INCLUDE.finditer(content):
                include = Path(match.group(1))
                add_if_discovered((root / source).parent / include, edges)
                add_if_discovered(root / include, edges)
        graph[source] = sorted(edges, key=lambda item: item.as_posix())
    return graph
