"""Regression coverage for first-run, workflow, and integration features."""

from __future__ import annotations

import argparse
import json
import runpy
import sys
import types
from pathlib import Path

import pytest

from ctxeng.cli import _apply_project_config, cmd_init, main
from ctxeng.demo import run_demo
from ctxeng.models import Context, ContextFile, TokenBudget
from ctxeng.multilang_import_graph import build_multilang_import_graph
from ctxeng.project_config import load_project_config
from ctxeng.scoring_config import load_default_scoring_config, load_scoring_config
from ctxeng.snapshots import diff_snapshots, write_snapshot


def test_real_repository_benchmark_rejects_missing_labels(tmp_path: Path) -> None:
    checkout = tmp_path / "checkout"
    checkout.mkdir()
    (checkout / "present.py").write_text("def useful(): return 1\n", encoding="utf-8")
    runner = runpy.run_path(str(Path(__file__).parents[2] / "benchmarks" / "run_repositories.py"))

    with pytest.raises(ValueError, match="expected files are missing or ignored"):
        runner["run_case"](
            {
                "name": "invalid-label",
                "repo": str(checkout),
                "query": "find useful",
                "expected_files": ["missing.py"],
            },
            tmp_path,
            5,
        )


def test_project_config_loads_cli_defaults_and_filters(tmp_path: Path) -> None:
    (tmp_path / ".ctxeng.yaml").write_text(
        "model: gpt-4o\nformat: json\nbudget: 40000\ninclude: ['src/**']\n"
        "exclude: ['**/generated/**']\nredact: true\nscoring:\n  keyword: 0.5\n",
        encoding="utf-8",
    )
    config = load_project_config(tmp_path)
    args = argparse.Namespace(
        root=str(tmp_path), config=None, model=None, fmt=None, max_size=None,
        guidance=None, gitignore=None, redact=None, import_graph=None,
        import_graph_depth=None, budget=None, only=["tests/**"], exclude=None,
        allow=None, deny=None, scoring_config=None,
    )

    _apply_project_config(args)

    assert config["model"] == "gpt-4o"
    assert args.model == "gpt-4o"
    assert args.fmt == "json"
    assert args.budget == 40_000
    assert args.only == ["src/**", "tests/**"]
    assert args.exclude == ["**/generated/**"]


def test_project_config_rejects_unknown_keys(tmp_path: Path) -> None:
    (tmp_path / ".ctxeng.yaml").write_text("mystery: true\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Unknown ctxeng config key"):
        load_project_config(tmp_path)


@pytest.mark.parametrize(
    "contents",
    [
        "- not-a-mapping\n",
        "version: 2\n",
        "include: wrong\n",
        "redact: yes-maybe\n",
        "budget: 0\n",
        "model: 42\n",
        "format: csv\n",
        "scoring:\n  keyword: -1\n",
        "scoring:\n  unknown: 0.2\n",
    ],
)
def test_project_config_rejects_invalid_values(tmp_path: Path, contents: str) -> None:
    (tmp_path / ".ctxeng.yaml").write_text(contents, encoding="utf-8")
    with pytest.raises(ValueError):
        load_project_config(tmp_path)


def test_project_config_missing_empty_and_explicit_paths(tmp_path: Path) -> None:
    assert load_project_config(tmp_path) == {}
    empty = tmp_path / "custom.yaml"
    empty.write_text("", encoding="utf-8")
    assert load_project_config(tmp_path, empty) == {}
    with pytest.raises(FileNotFoundError):
        load_project_config(tmp_path, "missing.yaml")


def test_yaml_scoring_config_and_default_config(tmp_path: Path) -> None:
    config_path = tmp_path / ".ctxeng.yaml"
    config_path.write_text("scoring:\n  keyword: 0.7\n  path: 0.1\n", encoding="utf-8")
    configured = load_scoring_config(config_path)
    default = load_default_scoring_config(tmp_path)
    assert configured.keyword == pytest.approx(0.7)
    assert configured.path == pytest.approx(0.1)
    assert default == configured


def test_init_creates_starters_and_preserves_existing_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    args = argparse.Namespace(root=".")
    cmd_init(args)
    config_path = tmp_path / ".ctxeng.yaml"
    original = config_path.read_text(encoding="utf-8")

    cmd_init(args)

    assert (tmp_path / ".ctxengignore").is_file()
    assert config_path.read_text(encoding="utf-8") == original
    assert "Kept existing files" in capsys.readouterr().out


def test_demo_is_local_and_shows_selection(capsys: pytest.CaptureFixture[str]) -> None:
    output = run_demo()
    assert "no model calls" in output
    assert "Selected files:" in output
    assert "src/auth/session.py" in output


def test_cli_build_and_explain_emit_machine_readable_json(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    source = tmp_path / "src" / "auth.py"
    source.parent.mkdir()
    source.write_text("def refresh_session(token):\n    return token\n", encoding="utf-8")
    output = tmp_path / "context.json"

    monkeypatch.setattr(
        sys,
        "argv",
        ["ctx", "--root", str(tmp_path), "f", "refresh session", "--fmt", "json", "-o", str(output)],
    )
    main()
    built = json.loads(output.read_text(encoding="utf-8"))
    assert built["query"] == "refresh session"
    assert built["files"][0]["path"] == "src/auth.py"
    output.unlink()

    monkeypatch.setattr(
        sys, "argv", ["ctx", "--root", str(tmp_path), "why", "refresh session", "--fmt", "json"]
    )
    main()
    explanation = json.loads(capsys.readouterr().out)
    assert explanation["selected_files"][0]["path"] == "src/auth.py"


@pytest.mark.parametrize("graph_args", [[], ["--no-import-graph"], ["--import-graph-depth", "2"]])
def test_ci_command_builds_context_with_import_graph_options(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, graph_args: list[str]
) -> None:
    source = tmp_path / "src" / "main.py"
    source.parent.mkdir()
    source.write_text("def run():\n    return True\n", encoding="utf-8")
    output = tmp_path / "ci-context.json"

    monkeypatch.setattr(
        sys,
        "argv",
        [
            "ctx",
            "--root",
            str(tmp_path),
            "ci",
            "Build CI context",
            "--output",
            str(output),
            "--fmt",
            "json",
            "--budget",
            "5000",
            *graph_args,
        ],
    )
    main()

    result = json.loads(output.read_text(encoding="utf-8"))
    assert result["query"] == "Build CI context"
    assert result["files"][0]["path"] == "src/main.py"


def test_context_json_includes_files_budget_and_exclusions() -> None:
    context = Context(
        query="fix auth",
        files=[ContextFile(path=Path("src/auth.py"), content="pass", relevance_score=0.8)],
        budget=TokenBudget(total=1000, reserved_output=100, reserved_system=50),
        exclusion_reasons={"secrets.env": "ignored"},
    )

    data = json.loads(context.to_string("json"))

    assert data["schema_version"] == 1
    assert data["files"][0]["path"] == "src/auth.py"
    assert data["budget"]["available"] == 850
    assert data["exclusion_reasons"]["secrets.env"] == "ignored"


def test_snapshot_diff_reports_added_removed_and_modified_files(tmp_path: Path) -> None:
    before = Context(
        query="task",
        files=[
            ContextFile(path=Path("src/keep.py"), content="old", relevance_score=0.4),
            ContextFile(path=Path("src/remove.py"), content="remove"),
        ],
        total_tokens=40,
        budget=TokenBudget(total=100),
        metadata={"model": "gpt-4o", "git_commit": "before-sha"},
    )
    after = Context(
        query="task",
        files=[
            ContextFile(path=Path("src/keep.py"), content="new", relevance_score=0.7),
            ContextFile(path=Path("src/add.py"), content="add"),
        ],
        total_tokens=55,
        budget=TokenBudget(total=100),
        metadata={"model": "gpt-4o", "git_commit": "after-sha"},
    )
    write_snapshot(tmp_path, before, fmt="markdown", snapshot_id="before")
    write_snapshot(tmp_path, after, fmt="markdown", snapshot_id="after")

    result = diff_snapshots(tmp_path, "before", "after")

    assert result["added"] == ["src/add.py"]
    assert result["removed"] == ["src/remove.py"]
    assert result["modified"][0]["path"] == "src/keep.py"
    assert result["token_delta"] == 15
    assert result["before"]["metadata"]["git_commit"] == "before-sha"


def test_multilang_import_graph_resolves_local_typescript_and_java(tmp_path: Path) -> None:
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "main.ts").write_text(
        'import { refresh } from "./session";\n', encoding="utf-8"
    )
    (tmp_path / "src" / "session.ts").write_text("export function refresh() {}\n", encoding="utf-8")
    java_dir = tmp_path / "src" / "main" / "java" / "com" / "example"
    java_dir.mkdir(parents=True)
    (tmp_path / "src" / "main" / "java" / "com" / "example" / "App.java").write_text(
        "import com.example.AuthService;\nclass App {}\n", encoding="utf-8"
    )
    (java_dir / "AuthService.java").write_text("class AuthService {}\n", encoding="utf-8")
    paths = [
        Path("src/main.ts"), Path("src/session.ts"),
        Path("src/main/java/com/example/App.java"),
        Path("src/main/java/com/example/AuthService.java"),
    ]

    graph = build_multilang_import_graph(tmp_path, paths)

    assert graph[Path("src/main.ts")] == [Path("src/session.ts")]
    assert graph[Path("src/main/java/com/example/App.java")] == [
        Path("src/main/java/com/example/AuthService.java")
    ]


def test_multilang_import_graph_resolves_go_rust_and_cpp(tmp_path: Path) -> None:
    (tmp_path / "go.mod").write_text("module example.com/demo\n", encoding="utf-8")
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "auth.go").write_text("package auth\n", encoding="utf-8")
    (tmp_path / "pkg" / "tokens.go").write_text(
        'package auth\nimport (\n "example.com/demo/pkg/model"\n)\n', encoding="utf-8"
    )
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "main.rs").write_text("mod helper;\nuse crate::model::User;\n", encoding="utf-8")
    (tmp_path / "src" / "helper.rs").write_text("pub fn help() {}\n", encoding="utf-8")
    (tmp_path / "src" / "model.rs").write_text("pub struct User;\n", encoding="utf-8")
    (tmp_path / "native").mkdir()
    (tmp_path / "native" / "app.cpp").write_text('#include "model.hpp"\n', encoding="utf-8")
    (tmp_path / "native" / "model.hpp").write_text("struct User {};\n", encoding="utf-8")
    (tmp_path / "pkg" / "model").mkdir()
    (tmp_path / "pkg" / "model" / "user.go").write_text("package model\n", encoding="utf-8")
    paths = [
        Path("pkg/auth.go"), Path("pkg/tokens.go"), Path("pkg/model/user.go"),
        Path("src/main.rs"), Path("src/helper.rs"), Path("src/model.rs"),
        Path("native/app.cpp"), Path("native/model.hpp"),
    ]

    graph = build_multilang_import_graph(tmp_path, paths)

    assert Path("pkg/model/user.go") in graph[Path("pkg/tokens.go")]
    assert Path("src/helper.rs") in graph[Path("src/main.rs")]
    assert Path("src/model.rs") in graph[Path("src/main.rs")]
    assert graph[Path("native/app.cpp")] == [Path("native/model.hpp")]


def test_multilang_import_graph_handles_missing_source_and_ignores_packages(tmp_path: Path) -> None:
    (tmp_path / "app.js").write_text(
        'const fs = require("node:fs");\nconst x = require("./utils");\n', encoding="utf-8"
    )
    (tmp_path / "utils").mkdir()
    (tmp_path / "utils" / "index.js").write_text("export default 1;\n", encoding="utf-8")
    paths = [Path("app.js"), Path("utils/index.js"), Path("gone.ts")]

    graph = build_multilang_import_graph(tmp_path, paths)

    assert graph[Path("app.js")] == [Path("utils/index.js")]
    assert graph[Path("gone.ts")] == []


def test_mcp_server_tools_build_review_and_explain(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeServer:
        def __init__(self, name: str) -> None:
            self.name = name
            self.tools: dict[str, object] = {}
            self.ran = False

        def tool(self):
            def register(function):
                self.tools[function.__name__] = function
                return function
            return register

        def run(self) -> None:
            self.ran = True

    sdk = types.ModuleType("mcp.server")
    sdk.MCPServer = FakeServer
    parent = types.ModuleType("mcp")
    parent.__path__ = []
    parent.server = sdk
    monkeypatch.setitem(sys.modules, "mcp", parent)
    monkeypatch.setitem(sys.modules, "mcp.server", sdk)
    (tmp_path / "auth.py").write_text("def refresh_session():\n    return True\n", encoding="utf-8")

    from ctxeng.mcp_server import create_server, main

    server = create_server(tmp_path)
    build = server.tools["build_context"]
    review = server.tools["review_changes"]
    explain = server.tools["explain_context"]
    assert "auth.py" in build("refresh session")
    assert json.loads(explain("refresh session"))["query"] == "refresh session"
    assert json.loads(review(base="HEAD"))["query"]

    main(tmp_path)


def test_mcp_server_supports_v1_sdk_fallback(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeFastMCP:
        def __init__(self, name: str) -> None:
            self.name = name

        def tool(self):
            return lambda function: function

    sdk = types.ModuleType("mcp.server")
    sdk.__path__ = []
    v1 = types.ModuleType("mcp.server.fastmcp")
    v1.FastMCP = FakeFastMCP
    parent = types.ModuleType("mcp")
    parent.__path__ = []
    parent.server = sdk
    monkeypatch.setitem(sys.modules, "mcp", parent)
    monkeypatch.setitem(sys.modules, "mcp.server", sdk)
    monkeypatch.setitem(sys.modules, "mcp.server.fastmcp", v1)

    from ctxeng.mcp_server import create_server

    assert create_server(tmp_path).name == "ctxeng"
