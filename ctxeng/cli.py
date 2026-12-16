"""
ctxeng CLI — build and inspect context from the command line.

Usage:
    ctxeng build "Fix the auth bug"
    ctxeng build "Refactor payment module" --model gpt-4o --fmt markdown
    ctxeng build "Review my changes" --git-diff
    ctxeng build "Explain this file" --files src/core.py src/models.py
    ctxeng info
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from ctxeng import __version__


def _apply_project_config(args: argparse.Namespace) -> None:
    """Apply repository defaults while preserving explicitly supplied CLI flags."""
    if getattr(args, "_project_config_applied", False):
        return
    from ctxeng.project_config import load_project_config

    try:
        config = load_project_config(args.root, getattr(args, "config", None))
    except (OSError, RuntimeError, ValueError) as error:
        raise SystemExit(f"Error: {error}") from error

    defaults = {
        "model": "claude-sonnet-4",
        "fmt": "markdown",
        "max_size": 500,
        "guidance": True,
        "gitignore": True,
        "redact": True,
        "import_graph": True,
        "import_graph_depth": 1,
        "budget": None,
    }
    config_keys = {
        "model": "model", "fmt": "format", "max_size": "max_file_size_kb",
        "guidance": "guidance", "gitignore": "gitignore", "redact": "redact",
        "import_graph": "import_graph", "import_graph_depth": "import_graph_depth",
        "budget": "budget",
    }
    for attr, config_key in config_keys.items():
        if not hasattr(args, attr):
            continue
        current = getattr(args, attr)
        if current is None:
            setattr(args, attr, config.get(config_key, defaults[attr]))

    args.only = list(config.get("include", [])) + list(getattr(args, "only", None) or [])
    args.exclude = list(config.get("exclude", [])) + list(getattr(args, "exclude", None) or [])
    args.allow = list(config.get("allow", [])) + list(getattr(args, "allow", None) or [])
    args.deny = list(config.get("deny", [])) + list(getattr(args, "deny", None) or [])
    if (
        config.get("scoring")
        and getattr(args, "config", None)
        and not getattr(args, "scoring_config", None)
    ):
        args.scoring_config = args.config
    args._project_config_applied = True


def _cmd_ci(args: argparse.Namespace) -> None:
    """
    CI-friendly wrapper around `build` that always writes to a file and exits
    non-interactively.
    """
    _apply_project_config(args)
    from ctxeng import ContextBuilder
    from ctxeng.snapshots import write_snapshot

    builder = (
        ContextBuilder(root=args.root)
        .for_model(args.model)
        .max_file_size(args.max_size)
        .include_guidance(args.guidance)
    )
    if args.only:
        builder = builder.only(*args.only)
    if args.exclude:
        builder = builder.exclude(*args.exclude)
    if args.allow:
        builder = builder.allow(*args.allow)
    if args.deny:
        builder = builder.deny(*args.deny)
    if not args.gitignore:
        builder = builder.no_gitignore()
    if args.trace:
        builder = builder.trace(True, trace_dir=args.trace_dir, trace_id=args.trace_id)
    if not args.redact:
        builder = builder.redact(False)
    if args.rag:
        builder = builder.rag(
            True,
            max_chunks=args.rag_max_chunks,
            chunk_max_lines=args.rag_chunk_max_lines,
            chunk_overlap=args.rag_chunk_overlap,
            chunk_context_lines=args.rag_chunk_context_lines,
            embedding_model=args.rag_embedding_model,
        )
    if args.skeleton:
        builder = builder.skeleton(True)
    if args.fewshot:
        builder = builder.fewshot(True, examples_dir=args.fewshot_dir, max_files=args.fewshot_max_files)
    if args.scoring_config:
        builder = builder.scoring_config(args.scoring_config)
    if args.budget:
        builder = builder.with_budget(args.budget)
    if not args.import_graph:
        builder = builder.no_import_graph()
    else:
        builder = builder.use_import_graph(depth=args.import_graph_depth)
    if args.git_diff:
        builder = builder.from_git_diff(args.git_base)

    query = " ".join(args.query) if args.query else ""
    try:
        ctx = builder.build(query, fmt=args.fmt)
    except Exception as e:
        if args.debug:
            raise
        print(f"Error: {e}", file=sys.stderr)
        raise SystemExit(1) from e
    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(ctx.to_string(args.fmt), encoding="utf-8")
    print(ctx.summary(show_cost=True), file=sys.stderr)
    print(f"Written to: {out_path}", file=sys.stderr)
    if args.snapshot:
        snap_dir = write_snapshot(Path(args.root), ctx, fmt=args.fmt, snapshot_id=args.snapshot_id)
        print(f"Snapshot saved: {snap_dir}", file=sys.stderr)


def cmd_build(args: argparse.Namespace) -> None:
    _apply_project_config(args)
    from ctxeng import ContextBuilder
    from ctxeng.snapshots import write_snapshot

    query = " ".join(args.query) if args.query else ""
    if args.command in {"review", "r"}:
        args.git_diff = True
        if not query:
            query = "Review the current changes for bugs, regressions, and missing tests."
    if args.command in {"explain", "why"} and not query:
        raise SystemExit("Give ctx why a task, for example: ctx why 'trace login flow'")

    builder = (
        ContextBuilder(root=args.root)
        .for_model(args.model)
        .max_file_size(args.max_size)
        .include_guidance(args.guidance)
    )

    if args.only:
        builder = builder.only(*args.only)
    if args.exclude:
        builder = builder.exclude(*args.exclude)
    if args.files:
        builder = builder.include_files(*args.files)
    if args.git_diff:
        builder = builder.from_git_diff(args.git_base)
    if args.system:
        builder = builder.with_system(args.system)
    if args.no_git:
        builder = builder.no_git()
    if not args.gitignore:
        builder = builder.no_gitignore()
    if args.allow:
        builder = builder.allow(*args.allow)
    if args.deny:
        builder = builder.deny(*args.deny)
    if args.trace:
        builder = builder.trace(True, trace_dir=args.trace_dir, trace_id=args.trace_id)
    if not args.redact:
        builder = builder.redact(False)
    if args.rag:
        builder = builder.rag(
            True,
            max_chunks=args.rag_max_chunks,
            chunk_max_lines=args.rag_chunk_max_lines,
            chunk_overlap=args.rag_chunk_overlap,
            chunk_context_lines=args.rag_chunk_context_lines,
            embedding_model=args.rag_embedding_model,
        )
    if args.skeleton:
        builder = builder.skeleton(True)
    if args.fewshot:
        builder = builder.fewshot(True, examples_dir=args.fewshot_dir, max_files=args.fewshot_max_files)
    if args.scoring_config:
        builder = builder.scoring_config(args.scoring_config)
    if not args.import_graph:
        builder = builder.no_import_graph()
    else:
        builder = builder.use_import_graph(depth=args.import_graph_depth)
    if args.semantic:
        builder = builder.use_semantic(model=args.semantic_model)
    if args.budget:
        builder = builder.with_budget(args.budget)

    print(f"Building context for: {query!r}", file=sys.stderr)
    print(f"Root: {Path(args.root).resolve()}", file=sys.stderr)
    print(f"Model: {args.model}", file=sys.stderr)
    print("", file=sys.stderr)

    try:
        ctx = builder.build(
            query,
            fmt=args.fmt,
            explain=args.command in {"explain", "why"},
        )
    except Exception as e:
        if args.debug:
            raise
        print(f"Error: {e}", file=sys.stderr)
        raise SystemExit(1) from e

    if args.command in {"review", "r"} and not ctx.files and not ctx.skipped_files:
        raise SystemExit("No eligible changed files found. Check your Git diff and ignore rules.")

    if args.command in {"review", "r"} and ctx.git_changes:
        print("Git change states:", file=sys.stderr)
        for path, statuses in sorted(ctx.git_changes.items()):
            print(f"  {', '.join(statuses):<24} {path}", file=sys.stderr)

    if args.command in {"profile", "p"}:
        print(f"Profile for: {query or '(no task query)'}")
        print(f"Selected files: {len(ctx.files)}; token estimate: {ctx.total_tokens:,}")
        for stage, elapsed in sorted(ctx.timings_ms.items(), key=lambda item: item[1], reverse=True):
            print(f"  {stage:<24} {elapsed:9.2f} ms")
        return

    if args.command in {"explain", "why"}:
        lines = [ctx.summary(show_cost=args.show_cost), "", "Selected files:"]
        if ctx.files:
            for f in ctx.files:
                lines.append(f"  {f.relevance_score:.2f}  ~{f.token_count:>6,} tokens  {f.path}")
                if f.inclusion_reason:
                    lines.append(f"    included as: {f.inclusion_reason}")
                if f.path.as_posix() in ctx.git_changes:
                    lines.append("    git status: " + ", ".join(ctx.git_changes[f.path.as_posix()]))
                if f.score_reasons:
                    factors = ", ".join(
                        f"{name} {value:.2f}"
                        for name, value in sorted(
                            f.score_reasons.items(), key=lambda item: item[1], reverse=True
                        )
                    )
                    lines.append(f"    score contributions: {factors}")
                terms = [
                    term for term in dict.fromkeys(re.findall(r"\b\w{3,}\b", query.casefold()))
                    if term in f.content.casefold() or term in f.path.as_posix().casefold()
                ]
                if terms:
                    lines.append("    matched query terms: " + ", ".join(terms))
        else:
            lines.append("  (none)")
        lines.extend(["", "Skipped by token budget:"])
        if ctx.skipped_files:
            for f in ctx.skipped_files:
                lines.append(f"  {f.relevance_score:.2f}  ~{f.token_count:>6,} tokens  {f.path}")
                if f.score_reasons:
                    factors = ", ".join(
                        f"{name} {value:.2f}"
                        for name, value in sorted(
                            f.score_reasons.items(), key=lambda item: item[1], reverse=True
                        )
                    )
                    lines.append(f"    score contributions: {factors}")
        else:
            lines.append("  (none)")
        lines.extend(["", "Excluded before ranking:"])
        if ctx.exclusion_reasons:
            lines.extend(
                f"  {path} — {reason}"
                for path, reason in sorted(ctx.exclusion_reasons.items())
            )
        else:
            lines.append("  (none recorded)")
        if ctx.git_changes:
            lines.extend(["", "Git change status:"])
            lines.extend(
                f"  {path}: {', '.join(statuses)}"
                for path, statuses in sorted(ctx.git_changes.items())
            )
        if args.fmt == "json":
            explanation = json.dumps(
                {
                    "schema_version": 1,
                    "query": query,
                    "summary": ctx.summary(show_cost=args.show_cost),
                    "selected_files": [
                        {
                            "path": item.path.as_posix(),
                            "score": item.relevance_score,
                            "tokens": item.token_count,
                            "included_as": item.inclusion_reason,
                            "score_contributions": item.score_reasons,
                            "git_status": ctx.git_changes.get(item.path.as_posix(), []),
                        }
                        for item in ctx.files
                    ],
                    "skipped_by_budget": [
                        {
                            "path": item.path.as_posix(),
                            "score": item.relevance_score,
                            "tokens": item.token_count,
                            "score_contributions": item.score_reasons,
                        }
                        for item in ctx.skipped_files
                    ],
                    "excluded_before_ranking": ctx.exclusion_reasons,
                    "git_changes": ctx.git_changes,
                },
                ensure_ascii=False,
                indent=2,
            )
        else:
            explanation = "\n".join(lines)
        if args.output:
            Path(args.output).write_text(explanation, encoding="utf-8")
            print(f"Explanation written to: {args.output}", file=sys.stderr)
        else:
            try:
                print(explanation)
            except UnicodeEncodeError:
                print(explanation.encode("ascii", errors="replace").decode("ascii"))
        if args.snapshot:
            snap_dir = write_snapshot(
                Path(args.root), ctx, fmt=args.fmt, snapshot_id=args.snapshot_id
            )
            print(f"Snapshot saved: {snap_dir}", file=sys.stderr)
        return

    print(ctx.summary(show_cost=args.show_cost), file=sys.stderr)
    print("", file=sys.stderr)
    print("─" * 60, file=sys.stderr)
    print("Context output:", file=sys.stderr)
    print("─" * 60, file=sys.stderr)

    if args.output:
        out_path = Path(args.output)
        out_path.write_text(ctx.to_string(args.fmt), encoding="utf-8")
        print(f"Written to: {out_path}", file=sys.stderr)
        if args.snapshot:
            snap_dir = write_snapshot(Path(args.root), ctx, fmt=args.fmt, snapshot_id=args.snapshot_id)
            print(f"Snapshot saved: {snap_dir}", file=sys.stderr)
    else:
        # Handle Unicode encoding for Windows console
        try:
            print(ctx.to_string(args.fmt))
        except UnicodeEncodeError:
            # Fallback: encode with error handling for Windows console
            output = ctx.to_string(args.fmt)
            # Replace problematic Unicode characters with ASCII equivalents
            output = output.replace('🔐', '[KEY]').replace('📁', '[FOLDER]').replace('📄', '[FILE]')
            output = output.replace('✅', '[OK]').replace('❌', '[ERROR]').replace('⚠️', '[WARN]')
            output = output.replace('💡', '[TIP]').replace('🔧', '[TOOL]').replace('📊', '[STATS]')
            # Remove other Unicode characters that might cause issues
            output = output.encode('ascii', errors='replace').decode('ascii')
            print(output)
        except Exception as e:
            # Last resort: output without special characters
            print(f"Context generated successfully but output encoding failed: {e}", file=sys.stderr)
            print("Context contains Unicode characters that cannot be displayed in this console.", file=sys.stderr)
            print("Try using --output flag to save to a file instead.", file=sys.stderr)
        finally:
            if args.snapshot:
                snap_dir = write_snapshot(Path(args.root), ctx, fmt=args.fmt, snapshot_id=args.snapshot_id)
                print(f"Snapshot saved: {snap_dir}", file=sys.stderr)


def cmd_info(args: argparse.Namespace) -> None:
    import subprocess

    from ctxeng.import_graph import build_import_graph
    from ctxeng.optimizer import count_tokens, detect_language
    from ctxeng.sources import collect_filesystem

    root = Path(args.root).resolve()
    fmt = getattr(args, "fmt", "plain")
    print(f"Project: {root}")

    # Git info
    try:
        r = subprocess.run(["git", "rev-parse", "--abbrev-ref", "HEAD"],
                           cwd=root, capture_output=True, text=True, timeout=2)
        if r.returncode == 0:
            print(f"Branch:  {r.stdout.strip()}")
        r2 = subprocess.run(["git", "log", "-1", "--format=%h %s"],
                             cwd=root, capture_output=True, text=True, timeout=2)
        if r2.returncode == 0:
            print(f"Commit:  {r2.stdout.strip()}")
    except Exception:
        print("Git:     not available")

    print()
    files = list(collect_filesystem(root))
    lang_counts: dict[str, int] = {}
    total_tokens = 0
    sizes: list[tuple[Path, int]] = []
    for rel_path, content in files:
        lang = detect_language(rel_path) or "other"
        lang_counts[lang] = lang_counts.get(lang, 0) + 1
        total_tokens += count_tokens(content)
        try:
            sizes.append((rel_path, (root / rel_path).stat().st_size))
        except OSError:
            sizes.append((rel_path, len(content.encode("utf-8", errors="replace"))))

    print(f"Files found: {len(files)}")
    print(f"Estimated total tokens: {total_tokens:,}")

    # Language breakdown
    print()
    if fmt == "markdown":
        print("## Language breakdown")
        print("```mermaid")
        print("pie showData")
        for lang, count in sorted(lang_counts.items(), key=lambda x: -x[1])[:15]:
            print(f'  "{lang}" : {count}')
        print("```")
    else:
        print("By language:")
        for lang, count in sorted(lang_counts.items(), key=lambda x: -x[1])[:10]:
            bar = "█" * min(20, count)
            print(f"  {lang:<15} {bar}  {count}")

    # Largest files
    sizes.sort(key=lambda x: x[1], reverse=True)
    print()
    print("Top 10 largest files:")
    for p, sz in sizes[:10]:
        kb = sz / 1024
        print(f"  {kb:8.1f} KB  {p.as_posix()}")

    # Import graph stats (Python)
    py_paths = [p for p, _c in files if p.suffix.lower() == ".py"]
    if py_paths:
        graph = build_import_graph(root, py_paths)
        nodes = len(graph)
        edges = sum(len(v) for v in graph.values())
        density = edges / (nodes * (nodes - 1)) if nodes > 1 else 0.0

        indeg: dict[str, int] = {k.as_posix(): 0 for k in graph}
        outdeg: dict[str, int] = {k.as_posix(): len(v) for k, v in graph.items()}
        for _src, targets in graph.items():
            for t in targets:
                indeg[t.as_posix()] = indeg.get(t.as_posix(), 0) + 1

        coupled = sorted(
            ((p, indeg.get(p, 0) + outdeg.get(p, 0), indeg.get(p, 0), outdeg.get(p, 0)) for p in outdeg),
            key=lambda x: x[1],
            reverse=True,
        )

        print()
        print("Python import graph:")
        print(f"  Nodes:   {nodes}")
        print(f"  Edges:   {edges}")
        print(f"  Density: {density:.4f}")
        print()
        print("Highly coupled modules (top 10 by in+out degree):")
        for p, total, i, o in coupled[:10]:
            print(f"  {total:4d}  (in {i:3d}, out {o:3d})  {p}")


def cmd_init(args: argparse.Namespace) -> None:
    """Create safe starter files without overwriting project configuration."""
    root = Path(args.root).resolve()
    if not root.is_dir():
        raise SystemExit(f"Project directory does not exist: {root}")

    starters = {
        ".ctxengignore": (
            "# Common generated files and local environments\n"
            ".venv/\nvenv/\nnode_modules/\ndist/\nbuild/\n"
            "coverage/\nhtmlcov/\n**/__pycache__/\n"
            "\n# Common ctxeng output files\n"
            "context.md\ncontext.json\ncontext.txt\nctxeng-context.md\n"
            ".ctxeng/review-context.md\n"
            "\n# Add project-specific paths below.\n"
        ),
        ".ctxeng.yaml": (
            "# Shared defaults for ctx build, review, watch, and ci.\n"
            "version: 1\n"
            "model: claude-sonnet-4\n"
            "format: markdown\n"
            "budget: null # Set a positive token limit, or leave null for model defaults.\n"
            "max_file_size_kb: 500\n"
            "include: []\n"
            "exclude:\n"
            "  - '**/generated/**'\n"
            "allow: []\n"
            "deny: []\n"
            "guidance: true\n"
            "gitignore: true\n"
            "redact: true\n"
            "import_graph: true\n"
            "import_graph_depth: 1\n"
            "scoring:\n"
            "  keyword: 0.4\n"
            "  path: 0.2\n"
            "  ast: 0.25\n"
            "  git: 0.15\n"
            "  semantic: 0.2\n"
        ),
    }
    created = []
    skipped = []
    for relative, content in starters.items():
        target = root / relative
        if target.exists():
            skipped.append(relative)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        created.append(relative)

    if created:
        print("Created:")
        for item in created:
            print(f"  {item}")
    if skipped:
        print("Kept existing files:")
        for item in skipped:
            print(f"  {item}")
    print("\nTry: ctx f \"Explain the main request flow\"")


def cmd_demo(_args: argparse.Namespace) -> None:
    """Run an isolated, network-free example without touching the project."""
    from ctxeng.demo import run_demo

    print(run_demo())


def cmd_mcp(args: argparse.Namespace) -> None:
    """Launch the optional local MCP server for the selected repository."""
    from ctxeng.mcp_server import main as run_mcp_server

    run_mcp_server(args.root)


def cmd_diff(args: argparse.Namespace) -> None:
    """Compare the selected files and content in two saved snapshots."""
    from ctxeng.snapshots import diff_snapshots

    try:
        result = diff_snapshots(Path(args.root), args.before, args.after)
    except (OSError, ValueError, KeyError) as error:
        raise SystemExit(f"Error: {error}") from error
    if args.fmt == "json":
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return

    old = result["before"]
    new = result["after"]
    print(f"Context diff: {old.get('snapshot_id')} -> {new.get('snapshot_id')}")
    print(f"Task: {new.get('query', '')}")
    print(f"Tokens: {old.get('total_tokens', 0):,} -> {new.get('total_tokens', 0):,} ({result['token_delta']:+,})")
    print("\nAdded:")
    print("\n".join(f"  + {path}" for path in result["added"]) or "  (none)")
    print("\nRemoved:")
    print("\n".join(f"  - {path}" for path in result["removed"]) or "  (none)")
    print("\nContent changed:")
    print("\n".join(f"  * {item['path']}" for item in result["modified"]) or "  (none or old snapshot format)")


def cmd_watch(args: argparse.Namespace) -> None:
    _apply_project_config(args)
    from ctxeng import ContextBuilder
    from ctxeng.watcher import ContextWatcher, WatchConfig

    builder = (
        ContextBuilder(root=args.root)
        .for_model(args.model)
        .max_file_size(args.max_size)
        .include_guidance(args.guidance)
    )

    if args.only:
        builder = builder.only(*args.only)
    if args.exclude:
        builder = builder.exclude(*args.exclude)
    if args.files:
        builder = builder.include_files(*args.files)
    if args.system:
        builder = builder.with_system(args.system)
    if args.no_git:
        builder = builder.no_git()
    if not args.gitignore:
        builder = builder.no_gitignore()
    if args.allow:
        builder = builder.allow(*args.allow)
    if args.deny:
        builder = builder.deny(*args.deny)
    if args.trace:
        builder = builder.trace(True, trace_dir=args.trace_dir, trace_id=args.trace_id)
    if args.rag:
        builder = builder.rag(
            True,
            max_chunks=args.rag_max_chunks,
            chunk_max_lines=args.rag_chunk_max_lines,
            chunk_overlap=args.rag_chunk_overlap,
            chunk_context_lines=args.rag_chunk_context_lines,
            embedding_model=args.rag_embedding_model,
        )
    if args.skeleton:
        builder = builder.skeleton(True)
    if not args.import_graph:
        builder = builder.no_import_graph()
    else:
        builder = builder.use_import_graph(depth=args.import_graph_depth)
    if args.semantic:
        builder = builder.use_semantic(model=args.semantic_model)
    if args.budget:
        builder = builder.with_budget(args.budget)
    if not args.redact:
        builder = builder.redact(False)
    if args.scoring_config:
        builder = builder.scoring_config(args.scoring_config)

    query = " ".join(args.query) if args.query else ""

    try:
        engine = builder._build_engine()
    except Exception as e:
        if args.debug:
            raise
        print(f"Error: {e}", file=sys.stderr)
        raise SystemExit(1) from e
    watcher = ContextWatcher(
        query,
        engine=engine,
        output_file=args.output,
        fmt=args.fmt,
        config=WatchConfig(interval_seconds=args.interval),
    )
    watcher.run()


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="ctxeng",
        description="Build focused, budget-aware context from your codebase.",
        epilog='Quick start: ctx demo | ctx init | ctx f "Fix the login bug" | ctx r | ctx why "login flow" | ctx p',
    )
    parser.add_argument("--root", default=".", help="Project root (default: cwd)")
    parser.add_argument("--version", action="version", version=f"ctxeng {__version__}")

    sub = parser.add_subparsers(dest="command", required=True)

    # --- build ---
    build_p = sub.add_parser(
        "build", aliases=["f", "fix", "r", "review", "why", "explain", "p", "profile"],
        help="Build context (shortcuts: f, r, why, p)",
    )
    build_p.add_argument("--config", help="Project config path (default: <root>/.ctxeng.yaml)")
    build_p.add_argument("query", nargs="*", help="What you want the LLM to do")
    build_p.add_argument("--model", "-m", default=None,
                         help="Target model (default: claude-sonnet-4)")
    build_p.add_argument("--fmt", "-f", default=None,
                         choices=["xml", "markdown", "plain", "json"],
                         help="Output format (default: markdown)")
    build_p.add_argument("--output", "-o", help="Write output to file instead of stdout")
    build_p.add_argument(
        "--snapshot",
        action="store_true",
        help="Save a versioned context snapshot under <root>/.ctxeng/snapshots/",
    )
    build_p.add_argument(
        "--snapshot-id",
        help="Optional snapshot id (default: random uuid)",
    )
    build_p.add_argument("--only", nargs="+", metavar="PATTERN",
                         help='Include only matching globs, e.g. "**/*.py"')
    build_p.add_argument("--exclude", nargs="+", metavar="PATTERN",
                         help="Exclude matching globs")
    build_p.add_argument("--files", nargs="+", metavar="FILE",
                         help="Explicit list of files to include")
    build_p.add_argument("--git-diff", action="store_true",
                         help="Only include git-changed files")
    build_p.add_argument("--git-base", default="HEAD",
                         help="Git base ref for diff (default: HEAD)")
    build_p.add_argument("--system", help="System prompt text")
    build_p.add_argument("--no-git", action="store_true",
                         help="Disable git recency scoring")
    build_p.add_argument(
        "--gitignore",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Respect .gitignore in addition to .ctxengignore (default: on)",
    )
    build_p.add_argument(
        "--allow",
        nargs="+",
        metavar="PATH",
        help="Allowlist path prefixes; only these paths may be included",
    )
    build_p.add_argument(
        "--deny",
        nargs="+",
        metavar="PATH",
        help="Denylist path prefixes; these paths will never be included",
    )
    build_p.add_argument(
        "--trace",
        action="store_true",
        help="Write a JSONL trace of selection/budget decisions to .ctxeng/traces/",
    )
    build_p.add_argument(
        "--trace-dir",
        help="Override trace output directory (default: <root>/.ctxeng/traces/)",
    )
    build_p.add_argument(
        "--trace-id",
        help="Provide a custom trace id (default: random)",
    )
    build_p.add_argument(
        "--redact",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Redact secrets and PII before output (default: on)",
    )
    build_p.add_argument(
        "--rag",
        action="store_true",
        help="Enable chunk-level retrieval (RAG) instead of whole-file inclusion",
    )
    build_p.add_argument(
        "--rag-max-chunks",
        type=int,
        default=20,
        help="Max chunks to retrieve when --rag is enabled (default: 20)",
    )
    build_p.add_argument(
        "--rag-chunk-max-lines",
        type=int,
        default=120,
        help="Chunk size in lines for --rag (default: 120)",
    )
    build_p.add_argument(
        "--rag-chunk-overlap",
        type=int,
        default=20,
        help="Chunk overlap in lines for --rag (default: 20)",
    )
    build_p.add_argument(
        "--rag-chunk-context-lines",
        type=int,
        default=3,
        help="Lines of surrounding context included around each chunk (default: 3)",
    )
    build_p.add_argument(
        "--rag-embedding-model",
        default="all-MiniLM-L6-v2",
        help="Sentence-transformers model name for --rag embeddings (default: all-MiniLM-L6-v2)",
    )
    build_p.add_argument(
        "--skeleton",
        action="store_true",
        help="Use AST skeletons for Python files (signatures/outline instead of full bodies)",
    )
    build_p.add_argument(
        "--fewshot",
        action="store_true",
        help="Inject few-shot examples from .ctxeng/examples into the context",
    )
    build_p.add_argument(
        "--fewshot-dir",
        default=".ctxeng/examples",
        help="Few-shot examples directory (default: .ctxeng/examples)",
    )
    build_p.add_argument(
        "--fewshot-max-files",
        type=int,
        default=5,
        help="Max few-shot example files to include (default: 5)",
    )
    build_p.add_argument("--budget", type=int,
                         help="Override token budget total")
    build_p.add_argument("--max-size", type=int, default=None,
                         help="Max file size in KB (default: 500)")
    build_p.add_argument(
        "--guidance",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Include relevant project guidance files (default: on)",
    )
    build_p.add_argument(
        "--import-graph",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Expand context using local Python import graph (default: on)",
    )
    build_p.add_argument(
        "--import-graph-depth",
        type=int,
        default=None,
        metavar="N",
        help="Import hops when --import-graph is on (default: 1)",
    )
    build_p.add_argument(
        "--show-cost",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Show estimated API cost in stderr summary (default: on)",
    )
    build_p.add_argument(
        "--semantic",
        action="store_true",
        help="Enable semantic similarity scoring (requires sentence-transformers)",
    )
    build_p.add_argument(
        "--semantic-model",
        default="all-mpnet-base-v2",
        help="Sentence-transformers model name (default: all-mpnet-base-v2)",
    )
    build_p.add_argument(
        "--debug",
        action="store_true",
        help="Print full error context (tracebacks) on failures",
    )
    build_p.add_argument(
        "--scoring-config",
        help="Path to scoring weights config JSON (default: <root>/.ctxeng/config.json if present)",
    )
    build_p.set_defaults(func=cmd_build)

    # --- info ---
    info_p = sub.add_parser("info", help="Show project info and file stats")
    info_p.add_argument(
        "--fmt",
        "-f",
        default="plain",
        choices=["plain", "markdown"],
        help="Output format (default: plain)",
    )
    info_p.set_defaults(func=cmd_info)

    # --- init / demo ---
    init_p = sub.add_parser("init", aliases=["i"], help="Create starter ignore and project config files")
    init_p.set_defaults(func=cmd_init)
    demo_p = sub.add_parser("demo", aliases=["d"], help="Run a network-free demo on a temporary sample repo")
    demo_p.set_defaults(func=cmd_demo)
    mcp_p = sub.add_parser("mcp", help="Serve build, review, and explain tools over MCP stdio")
    mcp_p.set_defaults(func=cmd_mcp)
    diff_p = sub.add_parser("diff", aliases=["delta"], help="Compare two saved context snapshots")
    diff_p.add_argument("before", help="Earlier snapshot ID or directory")
    diff_p.add_argument("after", help="Later snapshot ID or directory")
    diff_p.add_argument("--fmt", choices=["markdown", "json"], default="markdown")
    diff_p.set_defaults(func=cmd_diff)

    # --- watch ---
    watch_p = sub.add_parser("watch", help="Watch files and auto-rebuild context")
    watch_p.add_argument("--config", help="Project config path (default: <root>/.ctxeng.yaml)")
    watch_p.add_argument("query", nargs="*", help="What you want the LLM to do")
    watch_p.add_argument("--model", "-m", default=None,
                         help="Target model (default: claude-sonnet-4)")
    watch_p.add_argument("--fmt", "-f", default=None,
                         choices=["xml", "markdown", "plain", "json"],
                         help="Output format (default: markdown)")
    watch_p.add_argument("--output", "-o", help="Write output to file after each rebuild")
    watch_p.add_argument("--only", nargs="+", metavar="PATTERN",
                         help='Include only matching globs, e.g. "**/*.py"')
    watch_p.add_argument("--exclude", nargs="+", metavar="PATTERN",
                         help="Exclude matching globs")
    watch_p.add_argument("--files", nargs="+", metavar="FILE",
                         help="Explicit list of files to include")
    watch_p.add_argument("--system", help="System prompt text")
    watch_p.add_argument("--no-git", action="store_true",
                         help="Disable git recency scoring")
    watch_p.add_argument(
        "--gitignore",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Respect .gitignore in addition to .ctxengignore (default: on)",
    )
    watch_p.add_argument(
        "--allow",
        nargs="+",
        metavar="PATH",
        help="Allowlist path prefixes; only these paths may be included",
    )
    watch_p.add_argument(
        "--deny",
        nargs="+",
        metavar="PATH",
        help="Denylist path prefixes; these paths will never be included",
    )
    watch_p.add_argument(
        "--trace",
        action="store_true",
        help="Write a JSONL trace of selection/budget decisions to .ctxeng/traces/",
    )
    watch_p.add_argument(
        "--trace-dir",
        help="Override trace output directory (default: <root>/.ctxeng/traces/)",
    )
    watch_p.add_argument(
        "--trace-id",
        help="Provide a custom trace id (default: random)",
    )
    watch_p.add_argument(
        "--redact",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Redact secrets and PII before output (default: on)",
    )
    watch_p.add_argument(
        "--rag",
        action="store_true",
        help="Enable chunk-level retrieval (RAG) instead of whole-file inclusion",
    )
    watch_p.add_argument(
        "--rag-max-chunks",
        type=int,
        default=20,
        help="Max chunks to retrieve when --rag is enabled (default: 20)",
    )
    watch_p.add_argument(
        "--rag-chunk-max-lines",
        type=int,
        default=120,
        help="Chunk size in lines for --rag (default: 120)",
    )
    watch_p.add_argument(
        "--rag-chunk-overlap",
        type=int,
        default=20,
        help="Chunk overlap in lines for --rag (default: 20)",
    )
    watch_p.add_argument(
        "--rag-chunk-context-lines",
        type=int,
        default=3,
        help="Lines of surrounding context included around each chunk (default: 3)",
    )
    watch_p.add_argument(
        "--rag-embedding-model",
        default="all-MiniLM-L6-v2",
        help="Sentence-transformers model name for --rag embeddings (default: all-MiniLM-L6-v2)",
    )
    watch_p.add_argument(
        "--skeleton",
        action="store_true",
        help="Use AST skeletons for Python files (signatures/outline instead of full bodies)",
    )
    watch_p.add_argument(
        "--fewshot",
        action="store_true",
        help="Inject few-shot examples from .ctxeng/examples into the context",
    )
    watch_p.add_argument(
        "--fewshot-dir",
        default=".ctxeng/examples",
        help="Few-shot examples directory (default: .ctxeng/examples)",
    )
    watch_p.add_argument(
        "--fewshot-max-files",
        type=int,
        default=5,
        help="Max few-shot example files to include (default: 5)",
    )
    watch_p.add_argument("--budget", type=int,
                         help="Override token budget total")
    watch_p.add_argument("--max-size", type=int, default=None,
                         help="Max file size in KB (default: 500)")
    watch_p.add_argument(
        "--guidance",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Include relevant project guidance files (default: on)",
    )
    watch_p.add_argument(
        "--import-graph",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Expand context using local Python import graph (default: on)",
    )
    watch_p.add_argument(
        "--import-graph-depth",
        type=int,
        default=None,
        metavar="N",
        help="Import hops when --import-graph is on (default: 1)",
    )
    watch_p.add_argument(
        "--interval",
        type=float,
        default=1.0,
        metavar="S",
        help="Polling interval in seconds (default: 1.0)",
    )
    watch_p.add_argument(
        "--semantic",
        action="store_true",
        help="Enable semantic similarity scoring (requires sentence-transformers)",
    )
    watch_p.add_argument(
        "--semantic-model",
        default="all-mpnet-base-v2",
        help="Sentence-transformers model name (default: all-mpnet-base-v2)",
    )
    watch_p.add_argument(
        "--debug",
        action="store_true",
        help="Print full error context (tracebacks) on failures",
    )
    watch_p.add_argument(
        "--scoring-config",
        help="Path to scoring weights config JSON (default: <root>/.ctxeng/config.json if present)",
    )
    watch_p.set_defaults(func=cmd_watch)

    # --- ci ---
    ci_p = sub.add_parser("ci", help="CI-friendly context generation")
    ci_p.add_argument("--config", help="Project config path (default: <root>/.ctxeng.yaml)")
    ci_p.add_argument("query", nargs="*", help="What you want the LLM to do")
    ci_p.add_argument("--model", "-m", default=None,
                      help="Target model (default: claude-sonnet-4)")
    ci_p.add_argument("--fmt", "-f", default=None,
                      choices=["xml", "markdown", "plain", "json"],
                      help="Output format (default: markdown)")
    ci_p.add_argument("--output", "-o", required=True, help="Write context output to this file")
    ci_p.add_argument("--budget", type=int, help="Override token budget total")
    ci_p.add_argument("--max-size", type=int, default=None, help="Max file size in KB (default: 500)")
    ci_p.add_argument(
        "--guidance",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Include relevant project guidance files (default: on)",
    )
    ci_p.add_argument("--git-diff", action="store_true", help="Only include git-changed files")
    ci_p.add_argument("--git-base", default="HEAD", help="Git base ref for diff (default: HEAD)")
    ci_p.add_argument("--gitignore", action=argparse.BooleanOptionalAction, default=None,
                      help="Respect .gitignore in addition to .ctxengignore (default: on)")
    ci_p.add_argument(
        "--import-graph",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Expand context with locally imported files (default: on)",
    )
    ci_p.add_argument(
        "--import-graph-depth",
        type=int,
        default=None,
        help="Maximum local import hops (default: 1)",
    )
    ci_p.add_argument("--allow", nargs="+", metavar="PATH", help="Allowlist path prefixes")
    ci_p.add_argument("--deny", nargs="+", metavar="PATH", help="Denylist path prefixes")
    ci_p.add_argument("--trace", action="store_true", help="Write JSONL trace under .ctxeng/traces/")
    ci_p.add_argument("--trace-dir", help="Override trace output directory")
    ci_p.add_argument("--trace-id", help="Provide a custom trace id")
    ci_p.add_argument(
        "--redact",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Redact secrets and PII before output (default: on)",
    )
    ci_p.add_argument("--rag", action="store_true", help="Enable chunk-level retrieval (RAG)")
    ci_p.add_argument("--rag-max-chunks", type=int, default=20)
    ci_p.add_argument("--rag-chunk-max-lines", type=int, default=120)
    ci_p.add_argument("--rag-chunk-overlap", type=int, default=20)
    ci_p.add_argument("--rag-chunk-context-lines", type=int, default=3)
    ci_p.add_argument("--rag-embedding-model", default="all-mpnet-base-v2")
    ci_p.add_argument("--skeleton", action="store_true", help="Use AST skeletons for Python files")
    ci_p.add_argument("--fewshot", action="store_true", help="Inject few-shot examples from disk")
    ci_p.add_argument("--fewshot-dir", default=".ctxeng/examples")
    ci_p.add_argument("--fewshot-max-files", type=int, default=5)
    ci_p.add_argument("--snapshot", action="store_true", help="Save snapshot under .ctxeng/snapshots/")
    ci_p.add_argument("--snapshot-id", help="Optional snapshot id")
    ci_p.add_argument("--debug", action="store_true", help="Print full error context (tracebacks) on failures")
    ci_p.add_argument("--scoring-config", help="Path to scoring weights config JSON")
    ci_p.set_defaults(func=_cmd_ci)

    args = parser.parse_args()
    if args.command in {
        "build", "f", "fix", "r", "review", "why", "explain", "p", "profile", "ci", "watch",
    }:
        _apply_project_config(args)
    args.func(args)


if __name__ == "__main__":
    main()
