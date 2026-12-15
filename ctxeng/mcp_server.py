"""Optional local MCP server exposing ctxeng build, review, and explain tools."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ctxeng import ContextEngine
from ctxeng.models import TokenBudget
from ctxeng.project_config import load_project_config


def create_server(root: str | Path = ".") -> Any:
    """Create an MCP server scoped to one repository root."""
    try:
        from mcp.server import MCPServer

        server = MCPServer("ctxeng")
    except ImportError:
        try:
            from mcp.server.fastmcp import FastMCP
        except ImportError as error:
            raise RuntimeError(
                "MCP support is optional. Install it with `pip install 'ctxeng[mcp]'`."
            ) from error
        server = FastMCP("ctxeng")

    repo = Path(root).resolve()
    if not repo.is_dir():
        raise NotADirectoryError(f"MCP repository root is not a directory: {repo}")
    config = load_project_config(repo)

    def engine() -> ContextEngine:
        budget = config.get("budget")
        return ContextEngine(
            root=repo,
            model=config.get("model", "claude-sonnet-4"),
            budget=TokenBudget(total=budget) if budget else None,
            max_file_size_kb=config.get("max_file_size_kb", 500),
            include_patterns=config.get("include") or None,
            exclude_patterns=config.get("exclude") or None,
            respect_gitignore=config.get("gitignore", True),
            allow_paths=config.get("allow") or None,
            deny_paths=config.get("deny") or None,
            use_import_graph=config.get("import_graph", True),
            import_graph_depth=config.get("import_graph_depth", 1),
            redact=config.get("redact", True),
            include_guidance=config.get("guidance", True),
        )

    def build(query: str, fmt: str = "markdown") -> str:
        context = engine().build(query, fmt=fmt, explain=True)
        return context.to_string("json") if fmt == "json" else context.to_string(fmt)

    @server.tool()
    def build_context(query: str, fmt: str = "markdown") -> str:
        """Build a redacted, budget-aware context bundle for a repository task."""
        return build(query, fmt)

    @server.tool()
    def review_changes(query: str = "", base: str = "HEAD") -> str:
        """Build context from current staged, unstaged, untracked, and renamed Git changes."""
        task = query or "Review current changes for bugs, regressions, and missing tests."
        context = engine().build(
            task,
            git_diff=True,
            git_base=base,
            fmt="json",
            explain=True,
        )
        return context.to_string("json")

    @server.tool()
    def explain_context(query: str) -> str:
        """Explain file ranking, budget decisions, and recorded exclusions as JSON."""
        context = engine().build(query, fmt="json", explain=True)
        return context.to_string("json")

    return server


def main(root: str | Path = ".") -> None:
    """Run the local stdio MCP server; protocol messages own stdout."""
    try:
        server = create_server(root)
    except (ImportError, RuntimeError, OSError) as error:
        raise SystemExit(f"Error: {error}") from error
    server.run()
