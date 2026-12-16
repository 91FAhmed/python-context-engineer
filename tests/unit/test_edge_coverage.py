"""Edge-case coverage for context helpers and collectors."""

from __future__ import annotations

import json
import sys
import types
from pathlib import Path

import pytest


def test_python_skeleton_formats_signatures_and_skips_invalid_source() -> None:
    from ctxeng.ast_skeleton import python_skeleton

    source = """import os as operating_system
from .helpers import thing as useful

def positional_only(first, /, second, *items, named, **options):
    return None

async def fetch(session):
    return None

class Service(Base, module.Parent, factory()):
    def run(self, value):
        return value
    async def close(self):
        return None

class Empty:
    pass
"""
    result = python_skeleton(source)
    assert "import os" in result.text
    assert "from .helpers import thing" in result.text
    assert "def positional_only(first, /, second, *items, named, **options)" in result.text
    assert "async def fetch(session)" in result.text
    assert "class Service(Base, Parent, ...)" in result.text
    assert "async def close(self)" in result.text
    assert "class Empty:\n  ..." in result.text
    assert result.symbol_count >= 8

    invalid = python_skeleton("def broken(:\n")
    assert invalid.symbol_count == 0
    assert "invalid python" in invalid.text


def test_chunking_falls_back_for_invalid_and_unstructured_python() -> None:
    from ctxeng.chunking import chunk_file, chunk_text

    assert chunk_file(Path("empty.py"), "") == []
    fallback = chunk_file(
        Path("broken.py"), "def broken(:\n  x\n", max_lines=1, overlap=0, context_lines=0
    )
    assert [chunk.text for chunk in fallback] == ["def broken(:", "  x"]
    overlapping = chunk_text(Path("a.txt"), "a\nb\nc\n", max_lines=1, overlap=20)
    assert [chunk.text for chunk in overlapping] == ["a", "b", "c"]
    no_symbols = chunk_file(Path("values.py"), "answer = 42\n", max_lines=2)
    assert len(no_symbols) == 1
    with pytest.raises(ValueError, match="max_lines"):
        chunk_text(Path("a.txt"), "line", max_lines=0)
    with pytest.raises(ValueError, match="overlap"):
        chunk_text(Path("a.txt"), "line", overlap=-1)


def test_lexical_retrieval_handles_empty_and_unmatched_documents() -> None:
    from ctxeng.retrieval import retrieve_chunks_lexical

    assert retrieve_chunks_lexical([], "find a function") == []
    assert retrieve_chunks_lexical([(Path("empty.py"), "")], "find a function") == []
    assert retrieve_chunks_lexical(
        [(Path("a.py"), "def login():\n    return True\n")], "unrelated database"
    ) == []
    assert retrieve_chunks_lexical(
        [(Path("a.py"), "def login():\n    return True\n")], "login", max_chunks=0
    ) == []
    assert retrieve_chunks_lexical([(Path("a.py"), "123 --- !!!")], "login") == []
    assert retrieve_chunks_lexical([(Path("a.py"), "some text")], "!?123") == []


def test_embedding_retrieval_handles_missing_dependency_empty_input_and_ranking(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from ctxeng.retrieval import retrieve_chunks_embeddings

    monkeypatch.setitem(sys.modules, "sentence_transformers", None)
    with pytest.raises(ImportError, match=r"ctxeng\[semantic\]"):
        retrieve_chunks_embeddings([], "login")

    class Scores:
        def reshape(self, *_shape: int) -> Scores:
            return self

        def tolist(self) -> list[float]:
            return [0.4, 0.9]

    class Matrix:
        def __init__(self, values: list[list[float]]) -> None:
            self.values = values

        @property
        def T(self) -> Matrix:
            return self

        def __matmul__(self, _other: Matrix) -> Scores:
            return Scores()

    class FakeModel:
        def __init__(self, _name: str) -> None:
            pass

        def encode(self, values: list[str], normalize_embeddings: bool = True) -> Matrix:
            return Matrix([[1.0] for _ in values])

    monkeypatch.setitem(
        sys.modules,
        "sentence_transformers",
        types.SimpleNamespace(SentenceTransformer=FakeModel),
    )
    assert retrieve_chunks_embeddings([(Path("empty.py"), "")], "login") == []
    ranked = retrieve_chunks_embeddings(
        [(Path("a.py"), "def first(): pass\n\ndef second(): pass\n")],
        "login",
        chunk_max_lines=1,
        chunk_overlap=0,
    )
    assert len(ranked) == 2
    assert ranked[0].score == 0.9
    assert ranked[0].method == "embedding"


def test_import_graph_resolves_module_packages_and_relative_imports(tmp_path: Path) -> None:
    from ctxeng.import_graph import build_import_graph

    package = tmp_path / "pkg"
    package.mkdir()
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "app.py").write_text(
        "import pkg.util\n"
        "from pkg import util\n"
        "from . import local\n"
        "from .subpackage import helper\n"
        "from ..shared import common\n"
        "from third_party import unavailable\n"
        "from pkg import *\n",
        encoding="utf-8",
    )
    (package / "util.py").write_text("VALUE = 1\n", encoding="utf-8")
    (package / "local.py").write_text("VALUE = 2\n", encoding="utf-8")
    subpackage = package / "subpackage"
    subpackage.mkdir()
    (subpackage / "__init__.py").write_text("", encoding="utf-8")
    (subpackage / "helper.py").write_text("VALUE = 3\n", encoding="utf-8")
    shared = tmp_path / "shared"
    shared.mkdir()
    (shared / "common.py").write_text("VALUE = 4\n", encoding="utf-8")

    paths = [
        Path("pkg/app.py"),
        Path("pkg/util.py"),
        Path("pkg/local.py"),
        Path("pkg/subpackage/__init__.py"),
        Path("pkg/subpackage/helper.py"),
        Path("shared/common.py"),
        Path("not-collected.py"),
    ]
    graph = build_import_graph(tmp_path, paths)
    targets = {path.as_posix() for path in graph[Path("pkg/app.py")]}
    assert targets == {
        "pkg/util.py",
        "pkg/local.py",
        "pkg/subpackage/helper.py",
        "shared/common.py",
    }
    assert graph[Path("not-collected.py")] == []


def test_import_graph_skips_bad_files_and_normalizes_external_paths(tmp_path: Path) -> None:
    from ctxeng.import_graph import (
        _module_paths_under_root,
        _normalize_path,
        _resolve_under_anchor,
        build_import_graph,
    )

    (tmp_path / "bad.py").write_text("def broken(:\n", encoding="utf-8")
    (tmp_path / "ok.py").write_text("import os\nimport absent_module\n", encoding="utf-8")
    graph = build_import_graph(
        tmp_path,
        [Path("bad.py"), Path("ok.py"), Path("missing.py"), Path("readme.md")],
    )
    assert graph[Path("bad.py")] == []
    assert graph[Path("ok.py")] == []
    assert graph[Path("missing.py")] == []
    assert Path("readme.md") not in graph
    assert _normalize_path(tmp_path, (tmp_path / "ok.py").resolve()) == Path("ok.py")
    assert _normalize_path(tmp_path, Path("../outside.py")) == Path("../outside.py")
    outside = tmp_path.parent / "outside-absolute.py"
    assert _normalize_path(tmp_path, outside) == Path(outside.as_posix().lstrip("/"))
    assert _module_paths_under_root(tmp_path, ()) == []
    assert _resolve_under_anchor(tmp_path, tmp_path, ()) == []


def test_token_budget_rejects_invalid_reservations() -> None:
    from ctxeng.models import TokenBudget

    with pytest.raises(ValueError, match="total must be positive"):
        TokenBudget(total=0)
    with pytest.raises(ValueError, match="Reserved token counts"):
        TokenBudget(total=100, reserved_output=-1)
    assert TokenBudget(total=10, reserved_output=20).available == 0


def test_import_expansion_adds_imports_skips_empty_and_keeps_best_duplicate_score(
    tmp_path: Path,
) -> None:
    from ctxeng.import_graph import expand_with_imports
    from ctxeng.models import ContextFile

    (tmp_path / "child.py").write_text("CHILD = True\n", encoding="utf-8")
    (tmp_path / "empty.py").write_text("  \n", encoding="utf-8")
    source = ContextFile(path=Path("main.py"), content="import child\n", relevance_score=0.8)
    existing = ContextFile(path=Path("child.py"), content="existing", relevance_score=0.7)
    duplicate_low = ContextFile(path=Path("./child.py"), content="low", relevance_score=0.1)

    result = expand_with_imports(
        [source, existing, duplicate_low],
        {Path("main.py"): [Path("child.py"), Path("empty.py"), Path("missing.py")]},
        tmp_path,
        max_depth=2,
    )
    by_path = {item.path.as_posix(): item for item in result}
    assert by_path["child.py"].relevance_score == 0.7
    assert "empty.py" not in by_path
    assert "missing.py" not in by_path
    assert result[0].path == Path("main.py")


def test_explicit_collection_reports_missing_ignored_size_binary_and_external(
    tmp_path: Path,
) -> None:
    from ctxeng.sources import collect_explicit

    (tmp_path / ".ctxengignore").write_text("private.py\n", encoding="utf-8")
    (tmp_path / "private.py").write_text("private = True\n", encoding="utf-8")
    (tmp_path / "large.py").write_text("x" * 2048, encoding="utf-8")
    (tmp_path / "binary.py").write_bytes(b"a\x00b")
    (tmp_path / "ok.py").write_text("ok = True\n", encoding="utf-8")
    external = tmp_path.parent / "outside-ctxeng.py"
    external.write_text("outside = True\n", encoding="utf-8")
    diagnostics: dict[str, str] = {}

    output = dict(
        collect_explicit(
            [
                Path("missing.py"),
                Path("private.py"),
                Path("large.py"),
                Path("binary.py"),
                Path("ok.py"),
                external,
            ],
            tmp_path,
            max_file_size_kb=1,
            diagnostics=diagnostics,
        )
    )

    assert Path("ok.py") in output
    assert external.resolve() in output
    assert diagnostics["missing.py"] == "file not found"
    assert diagnostics["private.py"] == "ignored by .gitignore or .ctxengignore"
    assert diagnostics["large.py"] == "larger than 1 KB limit"
    assert diagnostics["binary.py"] == "binary, unreadable, or changed during collection"
    external.unlink()


def test_fewshot_loader_filters_extensions_size_and_count(tmp_path: Path) -> None:
    from ctxeng.fewshot import load_fewshot_examples

    examples = tmp_path / "examples"
    examples.mkdir()
    (examples / "a.md").write_text("first", encoding="utf-8")
    (examples / "b.TXT").write_text("second", encoding="utf-8")
    (examples / "c.py").write_text("ignored extension", encoding="utf-8")
    (examples / "d.txt").write_text("x" * 2048, encoding="utf-8")

    assert load_fewshot_examples(tmp_path, examples_dir="examples", max_files=1) == ["first"]
    assert load_fewshot_examples(
        tmp_path, examples_dir="examples", max_files=5, max_file_size_kb=1
    ) == [
        "first",
        "second",
    ]
    assert load_fewshot_examples(tmp_path, examples_dir="missing") == []
    assert load_fewshot_examples(tmp_path, examples_dir="examples", max_files=0) == []


def test_snapshot_diff_supports_legacy_manifests_and_manifest_paths(tmp_path: Path) -> None:
    from ctxeng.snapshots import diff_snapshots

    root = tmp_path / "repo"
    before = root / ".ctxeng" / "snapshots" / "before"
    after = root / ".ctxeng" / "snapshots" / "after"
    before.mkdir(parents=True)
    after.mkdir(parents=True)
    for directory, sid, paths, tokens in (
        (before, "before", ["a.py", "removed.py"], 10),
        (after, "after", ["a.py", "added.py"], 17),
    ):
        (directory / "manifest.json").write_text(
            json.dumps({"snapshot_id": sid, "included_paths": paths, "total_tokens": tokens}),
            encoding="utf-8",
        )

    result = diff_snapshots(root, "before/manifest.json", "after")
    assert result["added"] == ["added.py"]
    assert result["removed"] == ["removed.py"]
    assert result["modified"] == []
    assert result["token_delta"] == 7
    with pytest.raises(FileNotFoundError, match="manifest"):
        diff_snapshots(root, "missing", "after")


def test_scoring_config_loads_json_yaml_defaults_and_bad_legacy_files(tmp_path: Path) -> None:
    from ctxeng.scoring_config import (
        ScoringWeights,
        _parse_weights,
        load_default_scoring_config,
        load_scoring_config,
    )

    json_config = tmp_path / "weights.json"
    json_config.write_text(
        json.dumps({"scoring": {"keyword": "0.8", "path": "bad", "semantic": 0.6}}),
        encoding="utf-8",
    )
    loaded = load_scoring_config(json_config)
    assert loaded.keyword == 0.8
    assert loaded.path == 0.2
    assert loaded.semantic == 0.6
    assert _parse_weights([]) == ScoringWeights()
    assert ScoringWeights(keyword=0, path=0, ast=0, git=0).normalized_base().git == 0

    assert load_default_scoring_config(tmp_path) is None
    (tmp_path / ".ctxeng.yaml").write_text("unknown_setting: true\n", encoding="utf-8")
    assert load_default_scoring_config(tmp_path) is None
    (tmp_path / ".ctxeng.yaml").unlink()
    legacy = tmp_path / ".ctxeng" / "config.json"
    legacy.parent.mkdir()
    legacy.write_text("not json", encoding="utf-8")
    assert load_default_scoring_config(tmp_path) is None
    legacy.write_text('{"scoring":{"git":0.9}}', encoding="utf-8")
    assert load_default_scoring_config(tmp_path).git == 0.9


def test_semantic_scores_handles_missing_dependency_bad_cache_and_zero_vectors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from ctxeng.semantic import _cache_key, _cosine, compute_semantic_scores

    assert _cosine([], [1.0]) == 0.0
    assert _cosine([1.0], [1.0, 2.0]) == 0.0
    assert _cosine([0.0], [1.0]) == 0.0
    monkeypatch.setitem(sys.modules, "sentence_transformers", None)
    with pytest.raises(ImportError, match=r"ctxeng\[semantic\]"):
        compute_semantic_scores([(Path("a.py"), "content")], "query", root=tmp_path)

    class ZeroModel:
        def __init__(self, _name: str) -> None:
            pass

        def encode(self, _values: list[str], normalize_embeddings: bool = False) -> list[list[float]]:
            return [[0.0]]

    monkeypatch.setitem(
        sys.modules,
        "sentence_transformers",
        types.SimpleNamespace(SentenceTransformer=ZeroModel),
    )
    cache_dir = tmp_path / ".ctxeng_cache"
    cache_dir.mkdir()
    key = _cache_key("content", "model")
    (cache_dir / f"{key}.json").write_text("invalid cache", encoding="utf-8")
    scores = compute_semantic_scores(
        [(Path("a.py"), "content")], "query", model_name="model", root=tmp_path
    )
    assert scores == {Path("a.py"): 0.5}
    assert json.loads((cache_dir / f"{key}.json").read_text(encoding="utf-8")) == [0.0]


def test_fewshot_loader_skips_files_that_disappear_during_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from ctxeng.fewshot import load_fewshot_examples

    example = tmp_path / "examples" / "gone.txt"
    example.parent.mkdir()
    example.write_text("example", encoding="utf-8")
    original_read_text = Path.read_text

    def read_text(path: Path, *args: object, **kwargs: object) -> str:
        if path == example:
            raise OSError("file removed during read")
        return original_read_text(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", read_text)
    assert load_fewshot_examples(tmp_path, examples_dir="examples") == []


def test_context_serializers_escape_metadata_and_validate_format() -> None:
    from ctxeng.models import Context, ContextFile

    context = Context(
        query="Fix <login> & refresh",
        metadata={"name<key>": "value & more"},
        fewshot_examples=["example <one>"],
        files=[
            ContextFile(
                path=Path("odd`path.py"),
                content="value = ```\nend",
                language="python",
                is_truncated=True,
                redaction_count=1,
            )
        ],
    )
    xml = context.to_string("xml")
    markdown = context.to_string("markdown")
    assert "name&lt;key&gt;" in xml and "value &amp; more" in xml
    assert "Fix &lt;login&gt; &amp; refresh" in xml
    assert "redactions=1" in xml
    assert "````python" in markdown
    assert "``odd`path.py``" in markdown
    with pytest.raises(ValueError, match="Unsupported context format"):
        context.to_string("csv")
