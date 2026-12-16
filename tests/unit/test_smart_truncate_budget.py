"""Unit tests for tight-budget truncation in optimizer and ContextEngine."""

from __future__ import annotations

from pathlib import Path

import pytest


def test_smart_truncate_trims_head_lines_to_fit_max_tokens() -> None:
    from ctxeng.models import ContextFile
    from ctxeng.optimizer import _smart_truncate, count_tokens

    content = "\n".join(f"def fn_{i}(): return {i}" for i in range(1000))
    cf = ContextFile(path=Path("big.py"), content=content, relevance_score=1.0)

    result = _smart_truncate(cf, max_tokens=700, model="gpt-4o")

    assert result.is_truncated is True
    assert result.token_count <= 700
    assert count_tokens(result.content, "gpt-4o") == result.token_count
    assert "def fn_0()" in result.content
    assert "# ... [ctxeng: truncated for token budget] ..." in result.content
    assert "def fn_999()" not in result.content


def test_smart_truncate_keeps_head_and_tail_when_head_fits() -> None:
    from ctxeng.models import ContextFile
    from ctxeng.optimizer import _smart_truncate, count_tokens

    lines = [f"def fn_{i}(): return {i}" for i in range(100)]
    content = "\n".join(lines)
    cf = ContextFile(path=Path("medium.py"), content=content, relevance_score=1.0)
    separator = "\n\n# ... [ctxeng: truncated for token budget] ...\n\n"
    budget = count_tokens("\n".join(lines[:40]) + separator + "\n".join(lines[-5:]), "gpt-4o")

    assert budget < count_tokens(content, "gpt-4o")
    result = _smart_truncate(cf, max_tokens=budget, model="gpt-4o")

    assert result.is_truncated is True
    assert result.token_count <= budget
    assert "def fn_0()" in result.content
    assert "def fn_99()" in result.content
    assert "def fn_50()" not in result.content


def test_smart_truncate_handles_dense_tiktoken_tokenizer(monkeypatch: pytest.MonkeyPatch) -> None:
    import re
    import sys
    import types

    from ctxeng.models import ContextFile
    from ctxeng.optimizer import _smart_truncate, count_tokens

    class _DenseEncoding:
        def encode(self, text: str) -> list[str]:
            # Approximate BPE subword density (~9 tokens per short Python line).
            return re.findall(r"[A-Za-z]+|\d+|\S", text)

    fake_tiktoken = types.SimpleNamespace(
        encoding_for_model=lambda _model: _DenseEncoding(),
        get_encoding=lambda _name: _DenseEncoding(),
    )
    monkeypatch.setitem(sys.modules, "tiktoken", fake_tiktoken)

    lines = [f"def fn_{i}(): return {i}" for i in range(100)]
    cf = ContextFile(path=Path("medium.py"), content="\n".join(lines), relevance_score=1.0)
    separator = "\n\n# ... [ctxeng: truncated for token budget] ...\n\n"

    assert count_tokens("\n".join(lines[:40]) + separator, "gpt-4o") > 360

    # Under dense tokenization, 40 head lines + separator exceeds 360 tokens so head is trimmed.
    trimmed_head = _smart_truncate(cf, max_tokens=360, model="gpt-4o")
    assert trimmed_head.is_truncated is True
    assert trimmed_head.token_count <= 360
    assert "def fn_0()" in trimmed_head.content
    assert "def fn_99()" not in trimmed_head.content

    # When the budget covers head + separator + tail lines, both ends are preserved.
    budget = count_tokens("\n".join(lines[:40]) + separator + "\n".join(lines[-5:]), "gpt-4o")
    kept_both = _smart_truncate(cf, max_tokens=budget, model="gpt-4o")
    assert kept_both.is_truncated is True
    assert kept_both.token_count <= budget
    assert "def fn_0()" in kept_both.content
    assert "def fn_99()" in kept_both.content


def test_smart_truncate_handles_head_fit_with_zero_tail_room() -> None:
    from ctxeng.models import ContextFile
    from ctxeng.optimizer import _smart_truncate, count_tokens

    lines = [f"def fn_{i}(): return {i}" for i in range(25)]
    cf = ContextFile(path=Path("medium.py"), content="\n".join(lines), relevance_score=1.0)
    head_plus_sep = "\n".join(lines[:10]) + "\n\n# ... [ctxeng: truncated for token budget] ...\n\n"
    exact_budget = count_tokens(head_plus_sep, "gpt-4o")

    result = _smart_truncate(cf, max_tokens=exact_budget, model="gpt-4o")

    assert result.is_truncated is True
    assert result.token_count <= exact_budget
    assert "def fn_0()" in result.content
    assert "def fn_24()" not in result.content


def test_smart_truncate_handles_giant_single_line_and_edge_budgets() -> None:
    from ctxeng.models import ContextFile
    from ctxeng.optimizer import _smart_truncate, _truncate_text_prefix

    assert _truncate_text_prefix("", 10, "gpt-4o") == ""
    assert _truncate_text_prefix("abc", 0, "gpt-4o") == ""

    short_one_line = ContextFile(path=Path("one.py"), content="x = 1", relevance_score=1.0)
    short_trunc = _smart_truncate(short_one_line, max_tokens=50, model="gpt-4o")
    assert short_trunc.content.count("x = 1") == 1

    one_line = ContextFile(path=Path("minified.js"), content="x " * 1000, relevance_score=1.0)
    shrunk = _smart_truncate(one_line, max_tokens=80, model="gpt-4o")
    assert shrunk.is_truncated is True
    assert shrunk.token_count <= 80
    assert shrunk.content.startswith("x ")
    assert "# ... [ctxeng: truncated for token budget] ..." in shrunk.content

    tiny = _smart_truncate(one_line, max_tokens=4, model="gpt-4o")
    assert tiny.is_truncated is True
    assert tiny.token_count <= 4

    zero = _smart_truncate(one_line, max_tokens=0, model="gpt-4o")
    assert zero.is_truncated is True
    assert zero.content == ""
    assert zero.token_count == 0

    empty = _smart_truncate(ContextFile(path=Path("empty.py"), content=""), max_tokens=100, model="gpt-4o")
    assert empty.is_truncated is True
    assert empty.content == ""


def test_optimize_budget_truncates_single_file_under_200_but_skips_when_others_fit() -> None:
    from ctxeng.models import ContextFile, TokenBudget
    from ctxeng.optimizer import optimize_budget

    big = ContextFile(
        path=Path("big.py"),
        content="\n".join(f"def fn_{i}(): return {i}" for i in range(400)),
        relevance_score=0.5,
    )
    budget = TokenBudget(total=150, reserved_output=0, reserved_system=0)

    included_only_big, skipped_only_big = optimize_budget([big], budget, model="gpt-4o")
    assert len(included_only_big) == 1
    assert included_only_big[0].is_truncated is True
    assert included_only_big[0].token_count <= 150
    assert skipped_only_big == []

    small = ContextFile(
        path=Path("small.py"),
        content="def keep():\n    return 1\n",
        relevance_score=0.9,
    )
    included_pair, skipped_pair = optimize_budget([big, small], budget, model="gpt-4o")
    assert [f.path.name for f in included_pair] == ["small.py"]
    assert [f.path.name for f in skipped_pair] == ["big.py"]


@pytest.mark.parametrize("fmt", ["xml", "markdown", "plain", "json"])
def test_engine_build_keeps_single_huge_file_under_tight_budget(tmp_path: Path, fmt: str) -> None:
    from ctxeng import ContextEngine, TokenBudget

    (tmp_path / "big.py").write_text(
        "\n".join(f"def fn_{i}(): return {i}" for i in range(1000)),
        encoding="utf-8",
    )

    engine = ContextEngine(
        root=tmp_path,
        budget=TokenBudget(total=1000, reserved_output=200, reserved_system=100),
        use_git=False,
    )
    ctx = engine.build("fn_0", fmt=fmt)

    assert len(ctx.files) == 1
    assert ctx.files[0].path == Path("big.py")
    assert ctx.files[0].is_truncated is True
    assert ctx.files[0].content.count("# ... [ctxeng: truncated for token budget] ...") == 1
    assert ctx.skipped_files == []
    assert ctx.total_tokens <= 700


def test_engine_build_retruncates_trailing_file_for_wrapper_overhead(tmp_path: Path) -> None:
    from ctxeng import ContextEngine, TokenBudget

    (tmp_path / "small.py").write_text("def login():\n    return True\n", encoding="utf-8")
    (tmp_path / "big.py").write_text(
        "\n".join(f"def login_helper_{i}(): return {i}" for i in range(800)),
        encoding="utf-8",
    )

    engine = ContextEngine(
        root=tmp_path,
        budget=TokenBudget(total=900, reserved_output=200, reserved_system=100),
        use_git=False,
    )
    ctx = engine.build("login", system_prompt="You are a concise reviewer.", fmt="xml")

    paths = [f.path for f in ctx.files]
    assert Path("small.py") in paths
    assert Path("big.py") in paths
    assert ctx.total_tokens <= 600


def test_engine_build_raises_when_query_and_system_exceed_budget(tmp_path: Path) -> None:
    from ctxeng import ContextEngine, TokenBudget
    from ctxeng.core import _find_original_file
    from ctxeng.models import ContextFile

    (tmp_path / "small.py").write_text("x = 1\n", encoding="utf-8")
    engine = ContextEngine(
        root=tmp_path,
        budget=TokenBudget(total=50, reserved_output=0, reserved_system=0),
        use_git=False,
    )
    with pytest.raises(ValueError, match="exceed the available token budget"):
        engine.build("word " * 100, system_prompt="sys " * 100)

    # Also cover shrinking an untruncated trailing file and popping a too-small trailing file.
    (tmp_path / "first.py").write_text("\n".join(f"a_{i} = {i}" for i in range(60)), encoding="utf-8")
    (tmp_path / "second.py").write_text("\n".join(f"login_{i} = {i}" for i in range(18)), encoding="utf-8")
    tight_engine = ContextEngine(
        root=tmp_path,
        budget=TokenBudget(total=420, reserved_output=0, reserved_system=0),
        use_git=False,
    )
    ctx = tight_engine.build("a_0")
    assert ctx.total_tokens <= 420
    assert ctx.files

    orphan = ContextFile(path=Path("missing.py"), content="abc", is_truncated=True)
    assert _find_original_file(orphan, []) is orphan
