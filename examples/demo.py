"""Run ctxeng's daily workflow against a small, disposable Python repository."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

REPOSITORY = Path(__file__).resolve().parents[1]
QUERY = "session"
FIXTURE = {
    "src/auth/session.py": """def refresh_session(session, token_store):
    if session.expired:
        return token_store.rotate(session.refresh_token)
    return session.access_token
""",
    "src/auth/token_store.py": """class TokenStore:
    def rotate(self, refresh_token):
        return exchange_refresh_token(refresh_token)
""",
    "tests/test_session_refresh.py": """def test_expired_session_uses_rotated_refresh_token():
    assert refresh_session(expired_session, token_store) == new_access_token
""",
    "src/billing/invoices.py": """def refresh_invoice_totals(invoice):
    return sum(line.amount for line in invoice.lines)
""",
    "README.md": "A sample app with authentication and billing modules.\n",
}


def run(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    old_pythonpath = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = str(REPOSITORY) + (os.pathsep + old_pythonpath if old_pythonpath else "")
    return subprocess.run(
        [sys.executable, "-m", "ctxeng", *args],
        cwd=root,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=True,
    )


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="ctxeng-demo-") as temporary:
        demo_dir = Path(temporary)
        root = demo_dir / "repo"
        root.mkdir()
        for relative, content in FIXTURE.items():
            path = root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")

        print("DEMO 1 / BUILD CONTEXT")
        print(f"$ ctx f \"{QUERY}\" --output ../context.md")
        context_path = demo_dir / "context.md"
        built = run(root, "f", QUERY, "--output", "../context.md")
        print(built.stderr.strip())
        context = context_path.read_text(encoding="utf-8")
        print("\n".join(context.splitlines()[:24]))

        print("\nDEMO 2 / EXPLAIN SELECTION")
        print(f"$ ctx why \"{QUERY}\"")
        why = run(root, "why", QUERY)
        print("\n".join(why.stdout.splitlines()[:32]))

        print("\nDEMO 3 / PROFILE THE BUILD")
        print(f"$ ctx p \"{QUERY}\"")
        profile = run(root, "p", QUERY)
        print(profile.stdout.strip())


if __name__ == "__main__":
    main()
