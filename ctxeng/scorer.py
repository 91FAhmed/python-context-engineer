"""Relevance scoring for source files relative to a query."""

from __future__ import annotations

import ast
import math
import os
import re
import subprocess
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

from ctxeng.multilang_ast import extract_symbols
from ctxeng.scoring_config import ScoringWeights
from ctxeng.semantic import compute_semantic_scores

_KEYWORD_BM25_BLEND = 0.5
_KEYWORD_BM25_MIN_FILES = 20
_KEYWORD_STOPWORDS = {
    "the", "a", "an", "in", "on", "at", "to", "for", "of", "and", "or", "is", "it",
    "my", "me", "how", "what", "why", "can", "do", "i", "with", "from", "this", "that",
}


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
    keyword_score: float | None = None,
    weights: ScoringWeights | None = None,
    use_git: bool = True,
    git_score: float | None = None,
) -> dict[str, float]:
    """Return each scoring signal's weighted contribution to a file's score."""
    w = (weights or ScoringWeights()).normalized_base()
    signals: list[tuple[str, float, float]] = [
        (
            "keyword",
            keyword_score if keyword_score is not None else _keyword_score(content, query),
            w.keyword,
        ),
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
    tokens = [
        t.lower() for t in re.findall(r'\b\w{3,}\b', query)
        if t.lower() not in _KEYWORD_STOPWORDS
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
    corpus_keyword_scores = _corpus_keyword_scores(files, query)
    keyword_scores: dict[Path, float] = {}
    for path, _content in files:
        bm25_score, coverage_score = corpus_keyword_scores[path]
        keyword_scores[path] = (
            _KEYWORD_BM25_BLEND * bm25_score
            + (1.0 - _KEYWORD_BM25_BLEND) * coverage_score
        )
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
            keyword_score=keyword_scores.get(path, 0.0),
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


def _corpus_keyword_scores(
    files: list[tuple[Path, str]], query: str
) -> dict[Path, tuple[float, float]]:
    """Compute normalized BM25 and exact-token coverage scores for a repository."""
    query_terms = re.findall(r"\b\w{2,}\b", query.casefold())
    if not files:
        return {}
    coverage_terms = [
        term for term in re.findall(r"\b\w{3,}\b", query.casefold())
        if term not in _KEYWORD_STOPWORDS
    ]
    if not coverage_terms or len(files) < _KEYWORD_BM25_MIN_FILES:
        legacy_scores: dict[Path, tuple[float, float]] = {}
        for path, content in files:
            score = _keyword_score(content, query)
            legacy_scores[path] = (score, score)
        return legacy_scores

    document_frequency: dict[str, int] = {}
    term_counts: list[Counter[str]] = []
    document_lengths: list[int] = []
    coverage_scores: list[float] = []
    for path, content in files:
        content_tokens = re.findall(r"\b\w{2,}\b", content.casefold())
        path_tokens = re.findall(r"\b\w{2,}\b", path.as_posix().casefold())
        content_counts = Counter(content_tokens)
        hits = sum(term in content_counts for term in coverage_terms)
        frequency_bonus = min(
            0.3,
            sum(content_counts.get(term, 0) for term in coverage_terms)
            / (len(coverage_terms) * 20),
        )
        coverage_scores.append(min(1.0, hits / len(coverage_terms) + frequency_bonus))
        content_counts.update(path_tokens)
        term_counts.append(content_counts)
        document_lengths.append(len(content_tokens) + len(path_tokens))
        for term in content_counts:
            document_frequency[term] = document_frequency.get(term, 0) + 1
    average_length = sum(document_lengths) / len(document_lengths) or 1.0

    unique_query_terms = set(query_terms)
    idf_scores = {
        term: max(
            0.0,
            math.log1p(
                (len(files) - document_frequency[term] + 0.5)
                / (document_frequency[term] + 0.5)
            ),
        )
        for term in unique_query_terms
        if term in document_frequency
    }
    raw_scores: list[float] = []
    for counts, document_length in zip(term_counts, document_lengths, strict=True):
        score = 0.0
        for term, idf in idf_scores.items():
            frequency = counts.get(term, 0)
            if not frequency:
                continue
            denominator = frequency + 1.2 * (0.25 + 0.75 * document_length / average_length)
            score += idf * frequency * 2.2 / denominator
        raw_scores.append(score)

    maximum = max(raw_scores, default=0.0)
    normalized_scores = [score / maximum if maximum > 0 else 0.0 for score in raw_scores]
    return {
        path: (bm25_score, coverage_score)
        for (path, _content), bm25_score, coverage_score in zip(
            files, normalized_scores, coverage_scores, strict=True
        )
    }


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
