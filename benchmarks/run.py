"""Reproducible context-selection benchmark; no model API or optional ML deps required."""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPOSITORY_ROOT))

from ctxeng import ContextEngine, TokenBudget  # noqa: E402, I001


SCENARIOS = [
    {
        "name": "auth-session-refresh",
        "query": "refresh an expired login session token safely",
        "expected": [
            "src/auth/session.py",
            "tests/test_session_refresh.py",
            "src/auth/token_store.py",
        ],
        "files": {
            "src/auth/session.py": """def refresh_session(session, token_store):
    if session.expired:
        return token_store.rotate(session.refresh_token)
    return session.access_token
""",
            "tests/test_session_refresh.py": """def test_expired_session_uses_rotated_refresh_token():
    assert refresh_session(expired_session, token_store) == new_access_token
""",
            "src/auth/token_store.py": """class TokenStore:
    def rotate(self, refresh_token):
        return exchange_refresh_token(refresh_token)
""",
            "src/billing/invoices.py": """def refresh_invoice_totals(invoice):
    return sum(line.amount for line in invoice.lines)
""",
            "docs/authentication.md": "Login creates a session and stores an access token.",
            "src/auth/passwords.py": """def verify_password(candidate, password_hash):
    return compare_hash(candidate, password_hash)
""",
            "tests/test_passwords.py": "def test_password_hash_verification(): ...\n",
        },
    },
    {
        "name": "feature-flag-defaults",
        "query": "use safe defaults when feature flag config is missing",
        "expected": [
            "src/config/flags.py",
            "tests/test_flags.py",
            "src/config/loader.py",
        ],
        "files": {
            "src/config/flags.py": """def flag_enabled(config, name, default=False):
    return config.get(name, default)
""",
            "tests/test_flags.py": """def test_missing_feature_flag_uses_safe_default():
    assert flag_enabled({}, 'new_checkout') is False
""",
            "src/config/loader.py": """def load_config(path):
    if not path.exists():
        return {}
    return parse_config(path.read_text())
""",
            "docs/feature-flags.md": "Feature flags control gradual feature rollouts.",
            "src/config/database.py": """def database_url(config):
    return config.get('database_url')
""",
            "tests/test_database.py": "def test_database_url_is_loaded(): ...\n",
            "src/ui/checkout.py": "def checkout(): return render_checkout()\n",
        },
    },
    {
        "name": "plain-format-metadata",
        "query": "plain context output should include metadata and few-shot examples",
        "expected": ["ctxeng/models.py", "tests/test_output_format.py"],
        "files": {
            "ctxeng/models.py": """class Context:
    def to_string(self, fmt='xml'):
        if fmt == 'plain':
            return self._render_plain()

    def _render_plain(self):
        parts = [self.metadata, self.query, self.fewshot_examples]
        return '\\n'.join(parts)
""",
            "tests/test_output_format.py": """def test_plain_output_contains_examples_and_metadata():
    assert 'EXAMPLE' in context.to_string('plain')
""",
            "ctxeng/cli.py": """def write_context(context, output):
    output.write_text(context.to_string('markdown'))
""",
            "docs/api.md": "The API can render context as XML, Markdown, or plain text.",
            "tests/test_cli.py": "def test_cli_writes_output_file(): ...\n",
            "ctxeng/scorer.py": "def rank_files(files, query): return files\n",
            "README.md": "Build and render context bundles for different tasks.",
        },
    },
]


def run_scenario(scenario: dict, top_k: int) -> dict:
    with tempfile.TemporaryDirectory(prefix="ctxeng-benchmark-") as temp_dir:
        root = Path(temp_dir)
        for relative, content in scenario["files"].items():
            target = root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")

        engine = ContextEngine(
            root=root,
            model="gpt-4o",
            budget=TokenBudget(total=32_000, reserved_output=256, reserved_system=128),
            use_git=False,
            use_import_graph=False,
            respect_gitignore=False,
        )
        started = time.perf_counter()
        context = engine.build(scenario["query"], fmt="plain")
        elapsed = time.perf_counter() - started

        top_paths = [item.path.as_posix() for item in context.files[:top_k]]
        expected = set(scenario["expected"])
        found = expected.intersection(top_paths)
        relevant_ranks = [top_paths.index(path) + 1 for path in found]
        return {
            "scenario": scenario["name"],
            "top_k": top_k,
            "precision_at_k": round(len(found) / top_k, 3),
            "recall_at_k": round(len(found) / max(1, len(expected)), 3),
            "reciprocal_rank": round(1 / min(relevant_ranks), 3) if relevant_ranks else 0.0,
            "expected_files": sorted(expected),
            "selected_files": top_paths,
            "tokens": context.total_tokens,
            "seconds": round(elapsed, 3),
            "stage_ms": {name: round(value, 2) for name, value in context.timings_ms.items()},
        }


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark ctxeng file selection on fixed sample tasks.")
    parser.add_argument("--top-k", type=int, default=5, help="Evaluate the first K ranked files (default: 5)")
    parser.add_argument("--json", action="store_true", help="Print machine-readable JSON")
    args = parser.parse_args()
    if args.top_k <= 0:
        parser.error("--top-k must be positive")

    results = [run_scenario(scenario, args.top_k) for scenario in SCENARIOS]
    aggregate = {
        "precision_at_k": round(sum(item["precision_at_k"] for item in results) / len(results), 3),
        "recall_at_k": round(sum(item["recall_at_k"] for item in results) / len(results), 3),
        "mrr": round(sum(item["reciprocal_rank"] for item in results) / len(results), 3),
    }
    if args.json:
        print(json.dumps({"aggregate": aggregate, "scenarios": results}, indent=2))
        return
    for result in results:
        print(
            f"{result['scenario']}: recall@{args.top_k}={result['recall_at_k']:.3f}, "
            f"precision@{args.top_k}={result['precision_at_k']:.3f}, "
            f"RR={result['reciprocal_rank']:.3f}, {result['seconds']:.3f}s, {result['tokens']} tokens"
        )
        print("  selected: " + ", ".join(result["selected_files"]))
    print(
        f"macro precision@{args.top_k}={aggregate['precision_at_k']:.3f}, "
        f"recall@{args.top_k}={aggregate['recall_at_k']:.3f}, MRR={aggregate['mrr']:.3f}"
    )


if __name__ == "__main__":
    main()
