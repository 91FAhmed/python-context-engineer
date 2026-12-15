"""Small, network-free demo repository for the ``ctx demo`` command."""

from __future__ import annotations

import tempfile
from pathlib import Path

from ctxeng import ContextEngine

QUERY = "Fix the expired login session refresh flow and add safe token rotation"

FILES = {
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
    "README.md": "A small sample app with authentication and billing modules.\n",
}


def run_demo() -> str:
    """Build a representative context in a temporary sample project."""
    with tempfile.TemporaryDirectory(prefix="ctxeng-demo-") as temporary:
        root = Path(temporary)
        for relative, content in FILES.items():
            path = root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")

        engine = ContextEngine(
            root=root,
            use_git=False,
            use_import_graph=True,
            respect_gitignore=False,
        )
        context = engine.build(QUERY, fmt="markdown", explain=True)
        selected = [
            f"  {item.relevance_score:.2f}  {item.path.as_posix()}"
            for item in context.files
        ]
        return "\n".join(
            [
                "ctxeng demo — local sample repository, no model calls",
                f"Task: {QUERY}",
                "",
                context.summary(show_cost=True),
                "",
                "Selected files:",
                *(selected or ["  (none)"]),
                "",
                "Context preview:",
                *context.to_string("markdown").splitlines()[:28],
                "",
                "Run `ctx why \"session refresh\"` in your project to inspect your own selection.",
            ]
        )
