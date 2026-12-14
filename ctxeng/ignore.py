"""Ignore matching for ctxeng (gitignore-style patterns)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from pathspec.gitignore import GitIgnoreSpec
from pathspec.pathspec import PathSpec


@dataclass
class ScopedIgnoreSpec:
    """Apply root and nested ignore files using their own directory scopes."""

    root: Path
    respect_gitignore: bool = True
    _cache: dict[tuple[Path, str], PathSpec | None] = field(default_factory=dict)

    def is_ignored(self, rel_path: Path, *, is_directory: bool = False) -> bool:
        rel_path = Path(rel_path)
        scopes = [Path()]
        scopes.extend(Path(*rel_path.parts[:i]) for i in range(1, len(rel_path.parts)))
        for index, scope in enumerate(scopes):
            if scope.parts and self._matches(scope, scopes[:index], is_directory=True):
                return True
        return self._matches(rel_path, scopes, is_directory=is_directory)

    def _matches(
        self,
        rel_path: Path,
        scopes: list[Path],
        *,
        is_directory: bool = False,
    ) -> bool:
        ignored = False
        for scope in scopes:
            scoped_path = rel_path.relative_to(scope) if scope.parts else rel_path
            target = scoped_path.as_posix() + ("/" if is_directory else "")
            for filename in ((".gitignore", ".ctxengignore") if self.respect_gitignore else (".ctxengignore",)):
                spec = self._load_scope(scope, filename)
                if spec is None:
                    continue
                result = spec.check_file(target)
                if result.include is not None:
                    ignored = result.include
        return ignored

    def _load_scope(self, scope: Path, filename: str) -> PathSpec | None:
        key = (scope, filename)
        if key not in self._cache:
            file_path = self.root / scope / filename
            try:
                patterns = file_path.read_text(encoding="utf-8", errors="replace").splitlines()
            except OSError:
                patterns = []
            self._cache[key] = GitIgnoreSpec.from_lines(patterns) if patterns else None
        return self._cache[key]


def load_scoped_ignore_spec(root: Path, *, respect_gitignore: bool = True) -> ScopedIgnoreSpec:
    """Create a lazy matcher for root and nested ignore files."""
    return ScopedIgnoreSpec(root=root.resolve(), respect_gitignore=respect_gitignore)


def parse_ctxengignore(root: Path) -> list[str]:
    """
    Read ``.ctxengignore`` at the project root and return non-empty pattern lines.

    Uses the same pattern syntax as ``.gitignore`` (via gitwildmatch). If the file
    is missing, returns an empty list. Blank lines and lines starting with ``#``
    are skipped.

    Args:
        root: Project root directory (must be resolved or absolute for consistent
            behavior).

    Returns:
        List of pattern strings suitable for :class:`pathspec.PathSpec`.
    """
    path = root / ".ctxengignore"
    if not path.is_file():
        return []

    patterns: list[str] = []
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []

    for line in text.splitlines():
        line = line.rstrip("\r\n")
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        patterns.append(line.rstrip())

    return patterns


def parse_gitignore(root: Path) -> list[str]:
    """
    Read `.gitignore` at the project root and return non-empty pattern lines.

    This is intentionally conservative (root `.gitignore` only). It is used to
    prevent accidental inclusion of ignored files when ctxeng walks the filesystem.
    If the file is missing or unreadable, returns [].
    """
    path = root / ".gitignore"
    if not path.is_file():
        return []

    patterns: list[str] = []
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []

    for line in text.splitlines():
        line = line.rstrip("\r\n")
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        patterns.append(line.rstrip())

    return patterns


def ctxengignore_pathspec(patterns: list[str]) -> PathSpec | None:
    """
    Build a :class:`~pathspec.PathSpec` for ignore matching, or ``None`` if empty.

    Args:
        patterns: Output of :func:`parse_ctxengignore`.

    Returns:
        A path spec that matches paths that should be excluded, or ``None``.
    """
    if not patterns:
        return None
    return GitIgnoreSpec.from_lines(patterns)


def combined_ignore_spec(
    *,
    ctxeng_patterns: list[str] | None = None,
    gitignore_patterns: list[str] | None = None,
) -> PathSpec | None:
    """
    Build a single PathSpec that merges `.gitignore` and `.ctxengignore` patterns.

    `.ctxengignore` patterns are appended after `.gitignore` patterns so they can
    further exclude (or negate via `!`) with familiar gitignore semantics.
    """
    patterns: list[str] = []
    patterns.extend(gitignore_patterns or [])
    patterns.extend(ctxeng_patterns or [])
    return ctxengignore_pathspec(patterns)


def is_ctxengignored(
    rel_path: Path,
    spec: PathSpec | ScopedIgnoreSpec | None,
    *,
    is_directory: bool = False,
) -> bool:
    """
    Return ``True`` if ``rel_path`` (relative to project root, POSIX separators) is ignored.

    Args:
        rel_path: Path relative to the project root.
        spec: Ignore spec from :func:`ctxengignore_pathspec`, or ``None``.
    """
    if spec is None:
        return False
    if isinstance(spec, ScopedIgnoreSpec):
        return spec.is_ignored(rel_path, is_directory=is_directory)
    rel_posix = rel_path.as_posix()
    return spec.match_file(rel_posix + ("/" if is_directory else ""))
