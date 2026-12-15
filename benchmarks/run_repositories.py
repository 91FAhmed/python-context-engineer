"""Evaluate ctxeng against path-order and BM25 baselines on local repositories."""

from __future__ import annotations

import argparse
import json
import math
import platform
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPOSITORY_ROOT))

from ctxeng import ContextEngine, TokenBudget  # noqa: E402, I001
from ctxeng.sources import collect_filesystem  # noqa: E402, I001

TOKEN = re.compile(r"[a-zA-Z_][a-zA-Z0-9_]{1,}")


def _tokens(text: str) -> list[str]:
    return [part.casefold() for part in TOKEN.findall(text)]


def _bm25_rank(files: list[tuple[str, str]], query: str) -> list[str]:
    terms = _tokens(query)
    docs = [(path, _tokens(f"{path}\n{content}")) for path, content in files]
    if not docs:
        return []
    average_length = sum(len(tokens) for _, tokens in docs) / len(docs) or 1.0
    document_frequency: dict[str, int] = {}
    term_counts: list[dict[str, int]] = []
    for _, tokens in docs:
        counts: dict[str, int] = {}
        for token in tokens:
            counts[token] = counts.get(token, 0) + 1
        term_counts.append(counts)
        for term in counts:
            document_frequency[term] = document_frequency.get(term, 0) + 1

    def score(index: int) -> float:
        counts = term_counts[index]
        length = sum(counts.values())
        total = 0.0
        for term in terms:
            frequency = counts.get(term, 0)
            if not frequency:
                continue
            df = document_frequency.get(term, 0)
            inverse = math.log(1 + (len(docs) - df + 0.5) / (df + 0.5))
            denominator = frequency + 1.2 * (0.25 + 0.75 * length / average_length)
            total += inverse * frequency * 2.2 / denominator
        return total

    return [path for _, path in sorted(((-score(i), path) for i, (path, _) in enumerate(docs)))]


def _metrics(ranked: list[str], expected: set[str], top_k: int) -> dict[str, float]:
    selected = ranked[:top_k]
    hits = expected.intersection(selected)
    relevant_ranks = [selected.index(path) + 1 for path in hits]
    return {
        "precision_at_k": round(len(hits) / top_k, 4),
        "recall_at_k": round(len(hits) / max(1, len(expected)), 4),
        "mrr": round(1 / min(relevant_ranks), 4) if relevant_ranks else 0.0,
    }


def run_case(case: dict[str, Any], manifest_dir: Path, top_k: int) -> dict[str, Any]:
    repo = Path(case["repo"])
    if not repo.is_absolute():
        repo = manifest_dir / repo
    repo = repo.resolve()
    if not repo.is_dir():
        raise FileNotFoundError(f"Benchmark repository for {case['name']!r} not found: {repo}")

    revision = case.get("revision")
    if revision:
        current = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True, timeout=5
        )
        if current.returncode != 0 or current.stdout.strip() != revision:
            raise ValueError(
                f"{case['name']}: expected checkout {revision}, got {current.stdout.strip() or 'not a Git repo'}"
            )

    files = [
        (path.as_posix(), content)
        for path, content in collect_filesystem(repo, respect_gitignore=True)
    ]
    if not isinstance(case.get("name"), str) or not case["name"].strip():
        raise ValueError("Each benchmark case must have a non-empty name")
    if not isinstance(case.get("query"), str) or not case["query"].strip():
        raise ValueError(f"{case['name']}: query must be a non-empty string")
    expected_values = case.get("expected_files")
    if not isinstance(expected_values, list) or not expected_values:
        raise ValueError(f"{case['name']}: expected_files must be a non-empty list")
    expected = {Path(path).as_posix() for path in expected_values}
    available = {path for path, _content in files}
    missing = expected - available
    if missing:
        raise ValueError(
            f"{case['name']}: expected files are missing or ignored by the checkout: "
            + ", ".join(sorted(missing))
        )
    started = time.perf_counter()
    context = ContextEngine(
        root=repo,
        model="gpt-4o",
        budget=TokenBudget(total=1_000_000, reserved_output=0, reserved_system=0),
        use_git=False,
        use_import_graph=False,
        use_semantic=False,
        respect_gitignore=True,
    ).build(case["query"], fmt="plain")
    elapsed = time.perf_counter() - started

    ctx_ranked = [item.path.as_posix() for item in context.files]
    path_order = [path for path, _content in sorted(files)]
    bm25_ranked = _bm25_rank(files, case["query"])
    return {
        "name": case["name"],
        "upstream": case.get("upstream"),
        "revision": revision,
        "query": case["query"],
        "expected_files": sorted(expected),
        "ctxeng": _metrics(ctx_ranked, expected, top_k),
        "path_order": _metrics(path_order, expected, top_k),
        "bm25": _metrics(bm25_ranked, expected, top_k),
        "ctxeng_selected": ctx_ranked[:top_k],
        "tokens": context.total_tokens,
        "seconds": round(elapsed, 4),
        "stage_timings_ms": context.timings_ms,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Compare context selection on pinned, locally checked-out repositories."
    )
    parser.add_argument("manifest", type=Path, help="JSON file containing cases, paths, and relevance labels")
    parser.add_argument("--top-k", type=int, default=10, help="Number of files to score (default: 10)")
    parser.add_argument(
        "--output",
        type=Path,
        help="Write the JSON report to this path instead of standard output",
    )
    args = parser.parse_args()
    if args.top_k <= 0:
        parser.error("--top-k must be positive")

    manifest_path = args.manifest.resolve()
    raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    cases = raw.get("cases") if isinstance(raw, dict) else None
    if not isinstance(cases, list) or not cases:
        parser.error("manifest must contain a non-empty `cases` array")

    results = [run_case(case, manifest_path.parent, args.top_k) for case in cases]
    aggregate = {
        baseline: {
            metric: round(sum(item[baseline][metric] for item in results) / len(results), 4)
            for metric in ("precision_at_k", "recall_at_k", "mrr")
        }
        for baseline in ("ctxeng", "path_order", "bm25")
    }
    report = json.dumps(
        {
            "top_k": args.top_k,
            "cases": len(results),
            "environment": {"python": platform.python_version(), "platform": platform.platform()},
            "aggregate": aggregate,
            "results": results,
        },
        indent=2,
    )
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(report + "\n", encoding="utf-8")
    else:
        print(report)


if __name__ == "__main__":
    main()
