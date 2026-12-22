"""Source collectors: gather raw files from different origins."""

from __future__ import annotations

import os
import subprocess
from collections.abc import Iterator
from pathlib import Path

from pathspec import PathSpec

from ctxeng.ignore import (
    is_ctxengignored,
    load_scoped_ignore_spec,
)

# File extensions that are likely source code / config (not binary)
TEXT_EXTENSIONS: set[str] = {
    ".py", ".js", ".ts", ".jsx", ".tsx", ".go", ".rs", ".java", ".kt",
    ".swift", ".c", ".cc", ".cpp", ".cxx", ".h", ".hpp", ".hxx", ".cs", ".rb", ".php", ".sh",
    ".bash", ".zsh", ".fish", ".sql", ".html", ".css", ".scss", ".less",
    ".yaml", ".yml", ".json", ".toml", ".ini", ".cfg", ".conf", ".env",
    ".md", ".mdx", ".rst", ".txt", ".tf", ".hcl", ".dockerfile",
    ".makefile", ".r", ".scala", ".ex", ".exs", ".erl", ".clj", ".hs",
    ".ml", ".mli", ".lua", ".vim", ".el",
}

# Directories to always skip
SKIP_DIRS: set[str] = {
    ".git", ".hg", ".svn", "node_modules", "__pycache__", ".mypy_cache",
    ".pytest_cache", ".ruff_cache", "venv", ".venv", "env", ".env",
    "dist", "build", "target", ".next", ".nuxt", "out", "coverage",
    ".tox", "htmlcov", "eggs", ".eggs", "*.egg-info",
    ".idea", ".vscode", ".DS_Store",
    ".ctxeng_cache",
}


def _is_text_file(path: Path) -> bool:
    """Return True if the path looks like a readable text/source file."""
    name = path.name.lower()
    if name in {"dockerfile", "makefile", "procfile", "gemfile", "pipfile"}:
        return True
    if name.startswith(".env"):
        return True
    return path.suffix.lower() in TEXT_EXTENSIONS


def _should_skip_dir(dir_path: Path) -> bool:
    name = dir_path.name
    return name in SKIP_DIRS or name.endswith(".egg-info")


def _read_text(path: Path, max_bytes: int) -> str | None:
    """Read bounded UTF-8 text and reject binary-looking files."""
    try:
        with path.open("rb") as stream:
            data = stream.read(max_bytes + 1)
    except OSError:
        return None
    if len(data) > max_bytes or b"\x00" in data:
        return None
    return data.decode("utf-8", errors="replace")


def _parse_git_name_status(output: str) -> list[tuple[str, tuple[str, ...]]]:
    """Parse `git diff --name-status -z`, with plain name-only fallback for older callers."""
    if "\0" not in output:
        parsed = []
        for line in output.splitlines():
            if not line:
                continue
            if "\t" in line:
                status, path = line.split("\t", 1)
                parsed.append((status[:1], (path,)))
            else:
                parsed.append(("M", (line,)))
        return parsed

    fields = output.split("\0")
    parsed: list[tuple[str, tuple[str, ...]]] = []
    index = 0
    while index < len(fields):
        status = fields[index].strip()
        index += 1
        if not status:
            continue
        kind = status[:1]
        path_count = 2 if kind in {"R", "C"} else 1
        paths = tuple(fields[index : index + path_count])
        index += path_count
        paths = tuple(path for path in paths if path)
        if paths:
            parsed.append((kind, paths))
    return parsed


def collect_filesystem(
    root: Path,
    max_file_size_kb: int = 500,
    include_patterns: list[str] | None = None,
    exclude_patterns: list[str] | None = None,
    *,
    respect_gitignore: bool = True,
    allow_paths: list[str | Path] | None = None,
    deny_paths: list[str | Path] | None = None,
    diagnostics: dict[str, str] | None = None,
) -> Iterator[tuple[Path, str]]:
    """
    Walk the filesystem from `root` and yield (path, content) for source files.

    Args:
        root:               Root directory to walk.
        max_file_size_kb:   Skip files larger than this (default 500 KB).
        include_patterns:   If set, only include files matching these glob patterns.
        exclude_patterns:   Skip files matching these glob patterns.

    Yields:
        (relative_path, file_content) tuples.
    """
    max_bytes = max_file_size_kb * 1024
    root_abs = root.resolve()
    ignore_spec = load_scoped_ignore_spec(root, respect_gitignore=respect_gitignore)

    allow_abs = [_to_abs(root, p) for p in (allow_paths or [])]
    deny_abs = [_to_abs(root, p) for p in (deny_paths or [])]
    generated_ctxeng_dirs = {
        Path(".ctxeng/traces"),
        Path(".ctxeng/snapshots"),
        Path(".ctxeng/examples"),
    }
    generated_ctxeng_files = {Path(".ctxeng/review-context.md")}
    include_spec = PathSpec.from_lines("gitignore", include_patterns or [])
    exclude_spec = PathSpec.from_lines("gitignore", exclude_patterns or [])

    for directory, dirnames, filenames in os.walk(root):
        # Prune generated and VCS directories before walking their contents.
        directory_path = Path(directory)
        try:
            directory_rel = directory_path.relative_to(root)
        except ValueError:
            directory_rel = Path()
        kept_dirs = []
        for name in sorted(dirnames):
            rel_dir = directory_rel / name
            if _should_skip_dir(Path(name)):
                if diagnostics is not None:
                    diagnostics[rel_dir.as_posix()] = "built-in generated/dependency directory"
                continue
            if rel_dir in generated_ctxeng_dirs:
                if diagnostics is not None:
                    diagnostics[rel_dir.as_posix()] = "ctxeng-generated directory"
                continue
            if is_ctxengignored(rel_dir, ignore_spec, is_directory=True):
                if diagnostics is not None:
                    diagnostics[rel_dir.as_posix()] = "ignored by .gitignore or .ctxengignore"
                continue
            kept_dirs.append(name)
        dirnames[:] = kept_dirs
        for filename in sorted(filenames):
            path = directory_path / filename
            try:
                relative_path = path.relative_to(root)
            except ValueError:
                relative_path = path
            if relative_path in generated_ctxeng_files:
                if diagnostics is not None:
                    diagnostics[relative_path.as_posix()] = "ctxeng-generated review context"
                continue
            if not _is_text_file(path):
                if diagnostics is not None:
                    diagnostics[path.relative_to(root).as_posix()] = "unsupported file type"
                continue
            try:
                if not _is_relative_to(path.resolve(), root_abs):
                    if diagnostics is not None:
                        diagnostics[path.relative_to(root).as_posix()] = "symlink target is outside the project"
                    continue
                if path.stat().st_size > max_bytes:
                    if diagnostics is not None:
                        diagnostics[path.relative_to(root).as_posix()] = f"larger than {max_file_size_kb} KB limit"
                    continue
                rel = path.relative_to(root)
            except (OSError, ValueError):
                continue
            if is_ctxengignored(rel, ignore_spec):
                if diagnostics is not None:
                    diagnostics[rel.as_posix()] = "ignored by .gitignore or .ctxengignore"
                continue
            if not _is_allowed(path, root, allow_abs=allow_abs, deny_abs=deny_abs):
                if diagnostics is not None:
                    diagnostics[rel.as_posix()] = "excluded by allow/deny path rules"
                continue
            relative_path_text = rel.as_posix()
            if include_patterns and not include_spec.match_file(relative_path_text):
                if diagnostics is not None:
                    diagnostics[rel.as_posix()] = "does not match include patterns"
                continue
            if exclude_patterns and exclude_spec.match_file(relative_path_text):
                if diagnostics is not None:
                    diagnostics[rel.as_posix()] = "matches an exclude pattern"
                continue
            content = _read_text(path, max_bytes)
            if content is None:
                if diagnostics is not None:
                    diagnostics[rel.as_posix()] = "binary, unreadable, or changed during collection"
                continue
            if content.strip():
                yield rel, content


def collect_git_changed(
    root: Path,
    base: str = "HEAD",
    include_untracked: bool = True,
    *,
    respect_gitignore: bool = True,
    allow_paths: list[str | Path] | None = None,
    deny_paths: list[str | Path] | None = None,
    max_file_size_kb: int = 500,
    diagnostics: dict[str, str] | None = None,
    git_changes: dict[str, list[str]] | None = None,
) -> Iterator[tuple[Path, str]]:
    """
    Yield files that have changed relative to `base` (git diff).

    Great for building focused context around a PR or current working changes.

    Args:
        root:               Repository root.
        base:               Git ref to diff against (default: HEAD).
        include_untracked:  Also yield untracked (new) files.

    Yields:
        (relative_path, content) for each changed file.
    """
    if base.startswith("-"):
        raise ValueError(f"Invalid git base ref {base!r}: must not start with '-'")

    changed: dict[str, set[str]] = {}
    root_abs = root.resolve()
    ignore_spec = load_scoped_ignore_spec(root, respect_gitignore=respect_gitignore)
    allow_abs = [_to_abs(root, p) for p in (allow_paths or [])]
    deny_abs = [_to_abs(root, p) for p in (deny_paths or [])]

    diff_commands = [
        ("staged", ["git", "diff", "--cached", "--name-status", "--find-renames", "-z"]),
        ("unstaged", ["git", "diff", "--name-status", "--find-renames", "-z"]),
    ]
    if base != "HEAD":
        diff_commands.append(
            (
                "committed",
                [
                    "git",
                    "diff",
                    "--name-status",
                    "--find-renames",
                    "-z",
                    "--end-of-options",
                    f"{base}...HEAD",
                    "--",
                ],
            )
        )
    for label, cmd in diff_commands:
        try:
            result = subprocess.run(
                cmd, cwd=root, capture_output=True, text=True, timeout=8
            )
            if result.returncode != 0:
                if diagnostics is not None:
                    diagnostics[f"[git {label}] "] = result.stderr.strip() or "diff command failed"
                continue
            for status, paths in _parse_git_name_status(result.stdout):
                if status == "R" and len(paths) == 2:
                    old_path, new_path = paths
                    changed.setdefault(new_path, set()).add(f"{label}:renamed")
                    if diagnostics is not None:
                        diagnostics[Path(old_path).as_posix()] = f"renamed to {new_path}"
                elif status == "D":
                    if diagnostics is not None:
                        diagnostics[Path(paths[0]).as_posix()] = f"{label}:deleted"
                else:
                    changed.setdefault(paths[-1], set()).add(f"{label}:{status.lower()}")
        except (subprocess.TimeoutExpired, FileNotFoundError):
            if diagnostics is not None:
                diagnostics[f"[git {label}] "] = "Git is unavailable or the diff timed out"

    if include_untracked:
        try:
            args = ["git", "ls-files", "--others", "-z"]
            if respect_gitignore:
                args.append("--exclude-standard")
            result = subprocess.run(
                args,
                cwd=root, capture_output=True, text=True, timeout=5
            )
            for rel_str in result.stdout.split("\0"):
                if rel_str:
                    changed.setdefault(rel_str, set()).add("untracked:added")
        except (subprocess.TimeoutExpired, FileNotFoundError):
            if diagnostics is not None:
                diagnostics["[git untracked] "] = "Git is unavailable or the untracked-file scan timed out"

    if git_changes is not None:
        for rel_str, statuses in changed.items():
            git_changes[Path(rel_str).as_posix()] = sorted(statuses)

    for rel_str in changed:
        path = root / rel_str
        if not path.is_file() or not _is_text_file(path):
            if diagnostics is not None:
                diagnostics[Path(rel_str).as_posix()] = "deleted or unsupported file type"
            continue
        try:
            if not _is_relative_to(path.resolve(), root_abs):
                if diagnostics is not None:
                    diagnostics[Path(rel_str).as_posix()] = "symlink target is outside the project"
                continue
            if path.stat().st_size > max_file_size_kb * 1024:
                if diagnostics is not None:
                    diagnostics[Path(rel_str).as_posix()] = f"larger than {max_file_size_kb} KB limit"
                continue
        except OSError:
            continue
        rel = Path(rel_str)
        if is_ctxengignored(rel, ignore_spec):
            if diagnostics is not None:
                diagnostics[rel.as_posix()] = "ignored by .gitignore or .ctxengignore"
            continue
        if not _is_allowed(path, root, allow_abs=allow_abs, deny_abs=deny_abs):
            if diagnostics is not None:
                diagnostics[rel.as_posix()] = "excluded by allow/deny path rules"
            continue
        content = _read_text(path, max_file_size_kb * 1024)
        if content is None:
            if diagnostics is not None:
                diagnostics[rel.as_posix()] = "binary, unreadable, or changed during collection"
            continue
        yield Path(rel_str), content


def collect_explicit(
    paths: list[Path],
    root: Path,
    *,
    respect_gitignore: bool = True,
    allow_paths: list[str | Path] | None = None,
    deny_paths: list[str | Path] | None = None,
    max_file_size_kb: int = 500,
    diagnostics: dict[str, str] | None = None,
) -> Iterator[tuple[Path, str]]:
    """Yield content for explicitly specified files."""
    ignore_spec = load_scoped_ignore_spec(root, respect_gitignore=respect_gitignore)
    allow_abs = [_to_abs(root, p) for p in (allow_paths or [])]
    deny_abs = [_to_abs(root, p) for p in (deny_paths or [])]
    for path in paths:
        abs_path = path if path.is_absolute() else root / path
        if not abs_path.is_file():
            if diagnostics is not None:
                diagnostics[str(path)] = "file not found"
            continue
        try:
            if abs_path.stat().st_size > max_file_size_kb * 1024:
                if diagnostics is not None:
                    diagnostics[str(path)] = f"larger than {max_file_size_kb} KB limit"
                continue
        except OSError:
            continue
        try:
            rel = abs_path.relative_to(root)
        except ValueError:
            rel = None
        if rel is not None and is_ctxengignored(rel, ignore_spec):
            if diagnostics is not None:
                diagnostics[rel.as_posix()] = "ignored by .gitignore or .ctxengignore"
            continue
        if not _is_allowed(abs_path, root, allow_abs=allow_abs, deny_abs=deny_abs):
            if diagnostics is not None:
                diagnostics[str(path)] = "excluded by allow/deny path rules"
            continue
        content = _read_text(abs_path, max_file_size_kb * 1024)
        if content is None:
            if diagnostics is not None:
                diagnostics[str(path)] = "binary, unreadable, or changed during collection"
            continue
        out_path = abs_path.relative_to(root) if abs_path.is_relative_to(root) else abs_path
        yield out_path, content


def _to_abs(root: Path, p: str | Path) -> Path:
    path = Path(p)
    return path if path.is_absolute() else (root / path).resolve()


def _is_allowed(
    abs_path: Path,
    root: Path,
    *,
    allow_abs: list[Path],
    deny_abs: list[Path],
) -> bool:
    """
    Enforce allow/deny filters. If allow list is non-empty, path must fall under
    at least one allow prefix. If deny list is non-empty, path must not fall
    under any deny prefix.
    """
    try:
        resolved = abs_path.resolve()
    except OSError:
        return False

    # If path is outside root, still apply allow/deny as absolute prefixes.
    if allow_abs and not any(_is_relative_to(resolved, a) for a in allow_abs):
        return False
    return not (deny_abs and any(_is_relative_to(resolved, d) for d in deny_abs))


def _is_relative_to(path: Path, other: Path) -> bool:
    try:
        path.relative_to(other)
        return True
    except ValueError:
        return False
