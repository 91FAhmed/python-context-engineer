"""Relevance scoring for source files relative to a query."""

from __future__ import annotations

import ast
import os
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

from ctxeng.multilang_ast import extract_symbols
from ctxeng.scoring_config import ScoringWeights
from ctxeng.semantic import compute_semantic_scores


def score_file(
    path: Path,
    content: str,
    query: str,
    root: Path,
    *,
    semantic_score: float | None = None,
    weights: ScoringWeights | None = None,
    use_git: bool = True,
    git_score: float | None = None,
) -> float:
    """
    Score how relevant a file is to the given query (0.0 – 1.0).

    Combines multiple signals:
        - Keyword overlap with query
        - AST symbol extraction (Python)
        - File path proximity / naming
        - Git recency (recently changed files score higher)
        (Import graph expansion runs separately in :class:`~ctxeng.core.ContextEngine`.)
        - Semantic similarity (optional; requires `sentence-transformers`)

    Returns a float in [0, 1].
    """
    return min(
        1.0,
        sum(
            score_file_details(
                path,
                content,
                query,
                root,
                semantic_score=semantic_score,
                weights=weights,
                use_git=use_git,
                git_score=git_score,
            ).values()
        ),
    )


def score_file_details(
    path: Path,
    content: str,
    query: str,
    root: Path,
    *,
    semantic_score: float | None = None,
    weights: ScoringWeights | None = None,
    use_git: bool = True,
    git_score: float | None = None,
) -> dict[str, float]:
    """Return each scoring signal's weighted contribution to a file's score."""
    w = (weights or ScoringWeights()).normalized_base()
    signals: list[tuple[str, float, float]] = [
        ("keyword", _keyword_score(content, query), w.keyword),
        ("path", _path_score(path, query), w.path),
    ]

    if path.suffix == ".py":
        signals.append(("ast", _ast_score(content, query), w.ast))
    else:
        lang = path.suffix.lower()
        if lang in {".js", ".jsx"}:
            signals.append(("ast", _ast_score_multilang(content, query, language="javascript"), w.ast))
        elif lang in {".ts", ".tsx"}:
            signals.append(("ast", _ast_score_multilang(content, query, language="typescript"), w.ast))
        elif lang == ".go":
            signals.append(("ast", _ast_score_multilang(content, query, language="go"), w.ast))
        elif lang == ".java":
            signals.append(("ast", _ast_score_multilang(content, query, language="java"), w.ast))
        elif lang == ".rs":
            signals.append(("ast", _ast_score_multilang(content, query, language="rust"), w.ast))
        elif lang == ".c":
            signals.append(("ast", _ast_score_multilang(content, query, language="c"), w.ast))
        elif lang in {".cpp", ".hpp", ".cc", ".cxx", ".hxx"}:
            signals.append(("ast", _ast_score_multilang(content, query, language="cpp"), w.ast))
        elif lang == ".h":
            signals.append(("ast", _ast_score_multilang(content, query, language="c"), w.ast))

    if use_git:
        if git_score is None:
            git_score = _git_recency_score(path, root)
        if git_score is not None:
            signals.append(("git", git_score, w.git))

    total_weight = sum(weight for _, _, weight in signals) or 1.0
    contributions = {
        name: score * weight / total_weight
        for name, score, weight in signals
    }
    if semantic_score is not None:
        semantic_weight = min(1.0, max(0.0, float(w.semantic)))
        contributions = {
            name: value * (1.0 - semantic_weight)
            for name, value in contributions.items()
        }
        contributions["semantic"] = semantic_score * semantic_weight
    return contributions


def _keyword_score(content: str, query: str) -> float:
    """Fraction of query keywords that appear in the file content."""
    if not query:
        return 0.5
    # Extract meaningful tokens from query (ignore stopwords)
    stopwords = {"the", "a", "an", "in", "on", "at", "to", "for", "of",
                 "and", "or", "is", "it", "my", "me", "how", "what", "why",
                 "can", "do", "i", "with", "from", "this", "that"}
    tokens = [
        t.lower() for t in re.findall(r'\b\w{3,}\b', query)
        if t.lower() not in stopwords
    ]
    if not tokens:
        return 0.5
    content_lower = content.lower()
    hits = sum(1 for t in tokens if t in content_lower)
    # Boost for multiple occurrences
    freq_bonus = min(0.3, sum(content_lower.count(t) for t in tokens) / (len(tokens) * 20))
    return min(1.0, hits / len(tokens) + freq_bonus)


def _path_score(path: Path, query: str) -> float:
    """Score based on filename and directory names matching query terms."""
    if not query:
        return 0.3
    path_str = str(path).lower().replace("_", " ").replace("-", " ")
    tokens = [t.lower() for t in re.findall(r'\b\w{3,}\b', query)]
    if not tokens:
        return 0.3
    hits = sum(1 for t in tokens if t in path_str)
    return min(1.0, hits / len(tokens))


def _ast_score(content: str, query: str) -> float:
    """
    Parse Python AST and score based on symbol name overlap with query.

    Extracts: class names, function names, variable names, decorators.
    """
    try:
        tree = ast.parse(content)
    except SyntaxError:
        return 0.0

    symbols: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            symbols.append(node.name.lower())
        elif isinstance(node, ast.Name):
            symbols.append(node.id.lower())
        elif isinstance(node, ast.Import):
            for alias in node.names:
                symbols.append(alias.name.split(".")[0].lower())
        elif isinstance(node, ast.ImportFrom) and node.module:
            symbols.append(node.module.split(".")[0].lower())

    if not symbols or not query:
        return 0.3

    query_tokens = set(re.findall(r'\b\w{3,}\b', query.lower()))
    symbol_set = set(symbols)
    overlap = query_tokens & symbol_set
    return min(1.0, len(overlap) / max(1, len(query_tokens)))


def _ast_score_multilang(content: str, query: str, *, language: str) -> float:
    """
    Extract symbols via optional tree-sitter and score overlap with query tokens.

    If the optional dependency isn't installed, returns 0.0 so we fall back to
    other signals (keyword/path/git/semantic).
    """
    if not query:
        return 0.3

    sym = extract_symbols(content, language=language).symbols
    if not sym:
        return 0.0

    query_tokens = set(re.findall(r"\b\w{3,}\b", query.lower()))
    overlap = query_tokens & sym
    return min(1.0, len(overlap) / max(1, len(query_tokens)))


@lru_cache(maxsize=4096)
def _git_recency_score(path: Path, root: Path) -> float | None:
    """Score a single path using the same recent-history signal as bulk ranking."""
    scores = _git_recency_scores([path], root)
    return scores.get(path) if scores is not None else None


def rank_files(
    files: list[tuple[Path, str]],
    query: str,
    root: Path,
    *,
    use_semantic: bool = False,
    semantic_model: str = "all-mpnet-base-v2",
    weights: ScoringWeights | None = None,
    use_git: bool = True,
    score_details: dict[Path, dict[str, float]] | None = None,
) -> list[tuple[Path, str, float]]:
    """
    Score and rank a list of (path, content) tuples.

    Returns sorted list of (path, content, score) descending by score.
    """
    semantic_scores: dict[Path, float] = {}
    if use_semantic and files and query:
        semantic_scores = compute_semantic_scores(files, query, model_name=semantic_model, root=root)
    git_scores = _git_recency_scores([path for path, _ in files], root) if use_git and files else None

    def _score_one(pc: tuple[Path, str]) -> tuple[Path, str, float]:
        path, content = pc
        sem = semantic_scores.get(path) if use_semantic else None
        details = score_file_details(
            path,
            content,
            query,
            root,
            semantic_score=sem,
            weights=weights,
            use_git=use_git and git_scores is not None,
            git_score=git_scores.get(path) if git_scores is not None else None,
        )
        if score_details is not None:
            score_details[path] = details
        return path, content, min(1.0, sum(details.values()))

    # Parallelize scoring for large repos.
    if len(files) >= 256:
        max_workers = min(32, (os.cpu_count() or 4) + 4)
        with ThreadPoolExecutor(max_workers=max_workers) as ex:
            scored = list(ex.map(_score_one, files))
    else:
        scored = [_score_one(pc) for pc in files]
    return sorted(scored, key=lambda x: x[2], reverse=True)


def _git_recency_scores(paths: list[Path], root: Path) -> dict[Path, float] | None:
    """Score file recency with a few Git calls for the whole repository."""
    try:
        history = subprocess.run(
            ["git", "log", "-50", "--format=%x1e%H", "--name-only", "--", "."],
            cwd=root,
            capture_output=True,
            timeout=8,
        )
    except (subprocess.TimeoutExpired, FileNotFoundError):
        return None
    if history.returncode != 0:
        return None

    scores = {path: 0.05 for path in paths}
    normalized = {path.as_posix(): path for path in paths}
    for rank, record in enumerate(history.stdout.split(b"\x1e")[1:]):
        entries = record.strip(b"\r\n").splitlines()
        for raw_path in entries[1:]:
            name = raw_path.decode("utf-8", errors="replace")
            path = normalized.get(Path(name).as_posix())
            if path is not None and scores[path] == 0.05:
                scores[path] = max(0.05, 1.0 - rank / 50)

    try:
        changed = subprocess.run(
            ["git", "diff", "--name-only", "-z", "HEAD"],
            cwd=root,
            capture_output=True,
            timeout=5,
        )
        untracked = subprocess.run(
            ["git", "ls-files", "--others", "--exclude-standard", "-z"],
            cwd=root,
            capture_output=True,
            timeout=5,
        )
    except (subprocess.TimeoutExpired, FileNotFoundError):
        return scores
    for raw_path in changed.stdout.split(b"\0") + untracked.stdout.split(b"\0"):
        name = raw_path.decode("utf-8", errors="replace")
        path = normalized.get(Path(name).as_posix())
        if path is not None:
            scores[path] = 1.0
    return scores
