"""Unit tests for RAG multi-chunk preservation and skeleton + import-graph interaction."""

from __future__ import annotations

import re
from pathlib import Path

import pytest


def test_expand_with_imports_preserves_distinct_chunks_and_higher_score_duplicate(
    tmp_path: Path,
) -> None:
    from ctxeng.import_graph import expand_with_imports
    from ctxeng.models import ContextFile

    (tmp_path / "helper.py").write_text("def helper_fn():\n    return 42\n", encoding="utf-8")
    chunk1 = ContextFile(
        path=Path("auth.py"),
        content="# [ctxeng:chunk 1-2 method=lexical score=1.0000]\ndef a():\n    return 1\n",
        relevance_score=1.0,
        score_reasons={"chunk_retrieval": 1.0},
    )
    chunk2_low = ContextFile(
        path=Path("./auth.py"),
        content="# [ctxeng:chunk 50-51 method=lexical score=0.4000]\ndef b():\n    return 2\n",
        relevance_score=0.4,
        score_reasons={"chunk_retrieval": 0.4},
    )
    chunk2_high = ContextFile(
        path=Path("auth.py"),
        content=chunk2_low.content,
        relevance_score=0.9,
        score_reasons={"chunk_retrieval": 0.9},
    )

    chunk2_dup_lower = ContextFile(
        path=Path("auth.py"),
        content=chunk2_low.content,
        relevance_score=0.2,
        score_reasons={"chunk_retrieval": 0.2},
    )

    out = expand_with_imports(
        [chunk1, chunk2_low, chunk2_high, chunk2_dup_lower],
        {Path("auth.py"): [Path("helper.py"), Path("auth.py")]},
        tmp_path,
        max_depth=1,
        score_decay=0.7,
    )
    auth_entries = [f for f in out if f.path == Path("auth.py")]
    helper_entries = [f for f in out if f.path == Path("helper.py")]
    assert len(auth_entries) == 2
    assert {f.relevance_score for f in auth_entries} == {1.0, 0.9}
    assert len(helper_entries) == 1
    assert helper_entries[0].relevance_score == pytest.approx(0.7)
    assert helper_entries[0].inclusion_reason == "import_graph"
    assert helper_entries[0].score_reasons == {"import_graph": pytest.approx(0.7)}


def test_expand_with_imports_does_not_overwrite_chunked_import_target(tmp_path: Path) -> None:
    from ctxeng.import_graph import expand_with_imports
    from ctxeng.models import ContextFile

    (tmp_path / "auth.py").write_text(
        "def a():\n    return 1\n\ndef full_only_symbol():\n    return 999\n",
        encoding="utf-8",
    )
    main_cf = ContextFile(
        path=Path("main.py"),
        content="import auth\n",
        relevance_score=1.0,
        score_reasons={"keyword": 1.0},
    )
    auth_chunk_1 = ContextFile(
        path=Path("auth.py"),
        content="# [ctxeng:chunk 1-2 method=lexical score=0.8000]\ndef a():\n    return 1\n",
        relevance_score=0.8,
        score_reasons={"chunk_retrieval": 0.8},
    )
    auth_chunk_2 = ContextFile(
        path=Path("auth.py"),
        content="# [ctxeng:chunk 4-5 method=lexical score=0.6000]\ndef b():\n    return 2\n",
        relevance_score=0.6,
        score_reasons={"chunk_retrieval": 0.6},
    )

    out = expand_with_imports(
        [main_cf, auth_chunk_1, auth_chunk_2],
        {Path("main.py"): [Path("auth.py")]},
        tmp_path,
        max_depth=1,
    )
    auth_entries = [f for f in out if f.path == Path("auth.py")]
    assert len(auth_entries) == 2
    assert all("full_only_symbol" not in f.content for f in auth_entries)


def test_expand_with_imports_keeps_highest_score_when_higher_non_chunk_is_later(
    tmp_path: Path,
) -> None:
    from ctxeng.import_graph import expand_with_imports
    from ctxeng.models import ContextFile

    low = ContextFile(path=Path("./child.py"), content="low", relevance_score=0.2)
    high = ContextFile(path=Path("child.py"), content="high", relevance_score=0.85)

    out = expand_with_imports([low, high], {}, tmp_path, max_depth=1)
    assert len(out) == 1
    assert out[0].relevance_score == 0.85
    assert out[0].content == "high"


def test_engine_rag_preserves_multiple_chunks_with_import_graph(tmp_path: Path) -> None:
    from ctxeng import ContextEngine

    lines = (
        ["def login():\n    return 1\n"]
        + ["x = 0\n"] * 150
        + ["def login_retry():\n    return login()\n"]
    )
    (tmp_path / "auth.py").write_text("".join(lines), encoding="utf-8")
    (tmp_path / "helper.py").write_text("def helper():\n    return True\n", encoding="utf-8")

    engine = ContextEngine(
        root=tmp_path,
        model="gpt-4o",
        rag=True,
        rag_max_chunks=5,
        use_git=False,
        use_import_graph=True,
        trace=False,
    )
    ctx = engine.build("login")
    auth_chunks = [f for f in ctx.files if f.path == Path("auth.py")]
    assert len(auth_chunks) == 2
    assert any("def login():" in f.content for f in auth_chunks)
    assert any("def login_retry():" in f.content for f in auth_chunks)


def test_engine_rag_with_guidance_and_import_graph_preserves_both(tmp_path: Path) -> None:
    from ctxeng import ContextEngine

    (tmp_path / "AGENTS.md").write_text("Follow repository guidelines.\n", encoding="utf-8")
    lines = (
        ["def login():\n    return 1\n"]
        + ["x = 0\n"] * 150
        + ["def login_audit():\n    return login()\n"]
    )
    (tmp_path / "auth.py").write_text("".join(lines), encoding="utf-8")

    engine = ContextEngine(
        root=tmp_path,
        model="gpt-4o",
        rag=True,
        rag_max_chunks=5,
        use_git=False,
        use_import_graph=True,
        include_guidance=True,
        trace=False,
    )
    ctx = engine.build("login")
    guidance_files = [f for f in ctx.files if f.path == Path("AGENTS.md")]
    auth_chunks = [f for f in ctx.files if f.path == Path("auth.py")]
    assert len(guidance_files) == 1
    assert guidance_files[0].inclusion_reason == "project guidance"
    assert len(auth_chunks) == 2


def test_engine_rag_skeleton_and_import_graph_work_together(tmp_path: Path) -> None:
    from ctxeng import ContextEngine

    (tmp_path / "main.py").write_text(
        "import helper\n\n"
        "def login():\n"
        "    API_KEY = 'supersecretvalue123'\n"
        "    return helper.verify(API_KEY)\n",
        encoding="utf-8",
    )
    (tmp_path / "helper.py").write_text(
        "def verify(key):\n    secret_impl = 'hidden_body'\n    return bool(key)\n",
        encoding="utf-8",
    )

    engine = ContextEngine(
        root=tmp_path,
        model="gpt-4o",
        rag=True,
        rag_max_chunks=5,
        use_git=False,
        use_import_graph=True,
        skeleton=True,
        redact=True,
        trace=False,
    )
    ctx = engine.build("login")
    by_path = {f.path: f for f in ctx.files}
    assert Path("main.py") in by_path
    assert Path("helper.py") in by_path
    assert "# [ctxeng:skeleton]" in by_path[Path("main.py")].content
    assert "# [ctxeng:skeleton]" in by_path[Path("helper.py")].content
    assert "hidden_body" not in by_path[Path("helper.py")].content
    assert not re.search(r"supersecretvalue123", ctx.to_string("plain"))


def test_engine_skeleton_applies_to_multihop_import_graph_files(tmp_path: Path) -> None:
    from ctxeng import ContextEngine

    (tmp_path / "main.py").write_text(
        "import mid\n\ndef run_login():\n    main_body = 'hide_main'\n    return mid.step()\n",
        encoding="utf-8",
    )
    (tmp_path / "mid.py").write_text(
        "import leaf\n\ndef step():\n    mid_body = 'hide_mid'\n    return leaf.finish()\n",
        encoding="utf-8",
    )
    (tmp_path / "leaf.py").write_text(
        "def finish():\n    leaf_body = 'hide_leaf'\n    return True\n",
        encoding="utf-8",
    )
    (tmp_path / "README.md").write_text("Login helper documentation\n", encoding="utf-8")

    engine = ContextEngine(
        root=tmp_path,
        model="gpt-4o",
        use_git=False,
        use_import_graph=True,
        import_graph_depth=2,
        skeleton=True,
        trace=False,
    )
    ctx = engine.build("run_login")
    by_path = {f.path: f for f in ctx.files}

    for py_path, hidden_token, sig in [
        (Path("main.py"), "hide_main", "def run_login(): ..."),
        (Path("mid.py"), "hide_mid", "def step(): ..."),
        (Path("leaf.py"), "hide_leaf", "def finish(): ..."),
    ]:
        assert py_path in by_path
        assert "# [ctxeng:skeleton]" in by_path[py_path].content
        assert sig in by_path[py_path].content
        assert hidden_token not in by_path[py_path].content

    assert by_path[Path("README.md")].content == "Login helper documentation\n"


def test_engine_skeleton_preserves_multilang_imported_files(tmp_path: Path) -> None:
    from ctxeng import ContextEngine

    (tmp_path / "app.ts").write_text(
        'import { verifyToken } from "./utils";\nexport function runAuth() { return verifyToken(); }\n',
        encoding="utf-8",
    )
    (tmp_path / "utils.ts").write_text(
        "export function verifyToken() { return true; }\n",
        encoding="utf-8",
    )

    engine = ContextEngine(
        root=tmp_path,
        model="gpt-4o",
        use_git=False,
        use_import_graph=True,
        skeleton=True,
        trace=False,
    )
    ctx = engine.build("runAuth")
    by_path = {f.path: f for f in ctx.files}
    assert Path("app.ts") in by_path
    assert Path("utils.ts") in by_path
    assert "# [ctxeng:skeleton]" not in by_path[Path("utils.ts")].content
    assert "export function verifyToken()" in by_path[Path("utils.ts")].content
