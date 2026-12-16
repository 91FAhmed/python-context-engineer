# ctxeng

**Build focused, reviewable context from a codebase for any LLM.**

`ctxeng` is a local-first Python library and CLI. Give it a development task and it scans your repository, ranks relevant files, explains what it selected, and formats a bundle to fit a token budget. Use it for debugging, implementation, code review, and understanding unfamiliar projects.

Start with the [searchable ctxeng documentation site](https://sayeem3051.github.io/python-context-engineer/) for setup guides, workflows, CLI commands, and the Python API.

<p align="center">
  <a href="https://pypi.org/project/ctxeng/"><img src="https://img.shields.io/pypi/v/ctxeng?label=PyPI" alt="PyPI version"></a>
  <a href="https://github.com/sayeem3051/python-context-engineer/actions/workflows/ci.yml"><img src="https://github.com/sayeem3051/python-context-engineer/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://codecov.io/gh/Sayeem3051/python-context-engineer"><img src="https://codecov.io/gh/Sayeem3051/python-context-engineer/branch/main/graph/badge.svg" alt="Codecov coverage"></a>
  <a href="https://img.shields.io/pypi/pyversions/ctxeng"><img src="https://img.shields.io/pypi/pyversions/ctxeng" alt="Python versions"></a>
  <a href="https://github.com/sayeem3051/python-context-engineer/blob/main/LICENSE"><img src="https://img.shields.io/github/license/sayeem3051/python-context-engineer" alt="MIT license"></a>
</p>

## See it in action

<p align="center">
  <img src="assets/ctxeng-demo.gif" alt="ctxeng demo" width="700" />
</p>

### Short terminal demos

See the selection explanation, Git review workflow, and per-stage performance profile:

<table>
  <tr>
    <td align="center"><strong>Explain selection</strong><br><img src="assets/ctxeng-why.gif" alt="ctx why explains selected files and ranking signals" width="320"></td>
    <td align="center"><strong>Review Git changes</strong><br><img src="assets/ctxeng-review.gif" alt="ctx r builds context from changed files" width="320"></td>
    <td align="center"><strong>Profile a build</strong><br><img src="assets/ctxeng-profile.gif" alt="ctx p shows retrieval and token counting timings" width="320"></td>
  </tr>
</table>

### Full narrated walkthrough

Here is a narrated walkthrough of `ctxeng` in action, including the task workflow, why files are selected, Git review context, profiling, and the benchmark scope. [Watch or download the video](assets/ctxeng-walkthrough.mp4).


<p align="center">
  <video controls width="100%" src="https://github.com/sayeem3051/python-context-engineer/raw/refs/heads/main/assets/ctxeng-walkthrough-v2.mp4">
    <a href="assets/ctxeng-walkthrough-v2.mp4">Watch or download the ctxeng walkthrough (MP4)</a>
  </video>
</p>

## Get started

Install the CLI and generate context for a task:

```bash
python -m pip install ctxeng
ctx init
ctx f "Fix the expired login session refresh bug" -o context.md
```

Open `context.md`, review its contents, and paste it into your preferred LLM. `ctxeng` builds the context locally and does not send your repository to an LLM service.

Run `ctx init` once to create `.ctxengignore` and `.ctxeng.yaml`. Existing files are left untouched. The default ignore file excludes common generated context output names. Run `ctx demo` to see a complete example using a temporary sample repository; it makes no model or network calls and leaves your working tree unchanged.

### The short commands

```bash
ctx f "Fix the expired login session refresh bug"  # Build task context
ctx r                                             # Build context for Git changes
ctx why "Trace the login session refresh flow"    # Explain file selection
ctx p "Trace the login session refresh flow"      # Profile build stages
ctx info                                          # Show repository information
ctx init                                          # Create starter project configuration
ctx demo                                          # Try ctxeng on a temporary sample repo
```

`ctx` is a short entry point for `ctxeng`. You can also use the full form, for example `ctxeng build "Fix the login bug"`. Run `ctx --help` or `ctx f --help` for command options.

## A typical development workflow

```mermaid
flowchart LR
    T[Describe a task] --> S[Scan and rank repository files]
    S --> E[Explain matches and exclusions]
    E --> B[Build a redacted, budget-aware bundle]
    B --> R[Review context.md]
    R --> L[Share with your chosen LLM]
```

### 1. Build context for a task

Be specific about the behavior, area of the code, and constraints. The task text is used as a selection query as well as the instruction included in the context.

```bash
ctx f "Trace login refresh and fix expired sessions without changing the public API" -o context.md
```

The default output is Markdown. Choose another format with `--fmt xml` or `--fmt plain`.

### 2. Inspect why files were selected

```bash
ctx why "Trace login refresh and fix expired sessions"
```

The explanation includes the ranking signals and matched terms available for the build, along with recorded exclusions such as ignore rules, file-size limits, and token-budget decisions. Use it to refine the query or add filters if the context needs adjustment.

### 3. Review current Git changes

```bash
ctx r -o review-context.md
```

This uses the current Git change set and reports staged, unstaged, untracked, and renamed paths. Deleted paths are reported as diagnostics because their current file contents are unavailable. You can set a comparison point with `--git-base main`.

### 4. Profile a slow or large repository

```bash
ctx p "Trace how login sessions are refreshed"
```

The profile separates stages such as scanning, ranking, retrieval, import expansion, redaction, token counting, and budget checks. Timings depend on the repository, machine, and enabled features; compare repeated runs in the same environment.

## What ctxeng does

- **Finds relevant files** using task terms, paths, Python symbols, Git activity, and local import relationships.
- **Makes selection inspectable** with score explanations and exclusion details.
- **Builds Git review context** from changed paths, including staged, unstaged, untracked, and renamed files.
- **Respects project guidance** by including relevant `AGENTS.md` and `CLAUDE.md`, and task-matched `CONTRIBUTING.md` files by default. Disable this with `--no-guidance`.
- **Fits a context budget** and emits Markdown, XML, or plain text. `tiktoken` is optional for more accurate token estimates.
- **Redacts common secret and personal-information patterns** before output by default.
- **Supports larger codebases** with optional chunk retrieval, semantic ranking, tracing, snapshots, and CI workflows.

`ctxeng` ranks files with heuristics; relevance scores are not calibrated probabilities. Always review the bundle. Pattern-based redaction is a helpful filter, not a guarantee that every sensitive value is removed.

## Install options

The core package requires Python 3.10 or newer. Install optional dependencies only for features you use.

| Feature | Install command |
| --- | --- |
| More accurate token counting | `pip install "ctxeng[tiktoken]"` |
| File watching | `pip install "ctxeng[watch]"` |
| Semantic similarity ranking | `pip install "ctxeng[semantic]"` |
| Additional tree-sitter symbols | `pip install "ctxeng[ast]"` |
| MCP server for coding agents | `pip install "ctxeng[mcp]"` |
| Anthropic integration | `pip install "ctxeng[anthropic]"` |
| OpenAI integration | `pip install "ctxeng[openai]"` |
| LangChain integration | `pip install "ctxeng[langchain]"` |
| All optional features | `pip install "ctxeng[all]"` |

The default build does not call a model. Optional semantic ranking runs with local embeddings; the first use may require the selected model to be available locally. LLM client integrations are invoked only when you explicitly call them.

## Selection and context preparation

The build follows four stages:

1. **Discover files.** Walk the repository and apply built-in exclusions, `.gitignore` and `.ctxengignore` rules, include/exclude patterns, allow/deny path filters, and the maximum file-size limit.
2. **Rank candidates.** Score task and path matches, language symbols, and recent Git activity. Python symbols are built in; JS/TS, Go, Java, Rust, and C/C++ symbols use the optional tree-sitter extra. Semantic similarity is optional. `--no-git` disables the Git-recency signal.
3. **Add related context.** Follow local imports for Python, JS/TS, Go, Java, Rust, and C/C++ where paths can be resolved. Optional RAG retrieves relevant file chunks; guidance files can also be included when relevant.
4. **Prepare the bundle.** Apply redaction, estimate token use, fit files to the budget, and render the chosen output format.

### Ignore rules

`ctxeng` respects root and nested `.gitignore` and `.ctxengignore` files. Add `.ctxengignore` for paths that should be excluded from context generation:

```gitignore
.venv/
node_modules/
dist/
build/
**/generated/
```

Patterns use Git-style matching, including `*`, `?`, `**`, and `!` negation. Use `--no-gitignore` to ignore `.gitignore` rules. `ctx why` can help explain why files were excluded.

### Budget and output format

The default model is `claude-sonnet-4`; its model setting selects a default token budget. Set another model with `-m MODEL`, or supply an explicit total with `--budget N`. A system prompt passed with `--system` is included in budget accounting.

```bash
ctx f "Explain the payment flow" -m gpt-4o -f markdown -o payment-context.md
ctx f "Review the API changes" --budget 50000 --fmt xml -o context.xml
```

Available formats are `markdown`, `xml`, and `plain`. Token counts are estimates unless the optional tokenizer is available for the selected model. Input cost summaries are estimates for models with known pricing metadata.

## Common workflows

### Focus context on selected paths

```bash
ctx f "Update payment retry handling" --only "src/payment/**" "tests/payment/**"
ctx f "Review authentication" --exclude "**/generated/**" --deny secrets config/local
```

`--only` and `--exclude` accept glob patterns. `--allow` and `--deny` restrict included path prefixes. Use `--files path/to/a.py path/to/test_a.py` to provide an explicit file list.

### Use chunk retrieval for large repositories

```bash
ctx f "Find where API keys are validated" --rag --rag-max-chunks 12 -o api-key-context.md
```

RAG retrieves relevant chunks from candidate files rather than including entire files. Configure chunk size, overlap, surrounding context, and the optional embedding model with the `--rag-*` options. Without embeddings, lexical retrieval is available.

### Get a structural outline of Python files

```bash
ctx f "Explain the main service architecture" --skeleton
```

Skeleton mode emits Python structure such as imports, classes, and definitions instead of full function bodies.

### Add examples, traces, and snapshots

```bash
ctx f "Add validation to account creation" --fewshot --trace --snapshot -o context.md
```

Few-shot examples are read from `.ctxeng/examples` by default. Traces are written beneath `.ctxeng/traces/`; snapshots are saved under `.ctxeng/snapshots/`. These local files can contain portions of repository context—review them before sharing or committing.

Compare two saved context snapshots to see added/removed files, changed file content, and token-count changes:

```bash
ctx f "Trace login refresh" --snapshot --snapshot-id before
# Make a code change, then build again:
ctx f "Trace login refresh" --snapshot --snapshot-id after
ctx diff before after
```

Snapshots include the Git commit SHA when the repository is available. Use `ctx diff before after --fmt json` for automation.

### Watch files or run in CI

```bash
pip install "ctxeng[watch]"
ctxeng watch "Fix the login flow" -o context.md

ctxeng ci "Review changed files" --git-diff --output context.md --fmt markdown
```

`watch` rebuilds context as files change. `ci` is non-interactive and requires an output path. Run `ctxeng watch --help` or `ctxeng ci --help` for all options.

### Use the GitHub Action

The repository provides a composite action that installs `ctxeng`, builds a bundle, and exposes its path as `context-file`. Check out the repository and set up Python before using it:

```yaml
steps:
  - uses: actions/checkout@v4
    with:
      fetch-depth: 0
  - uses: actions/setup-python@v5
    with:
      python-version: "3.12"
  - uses: Sayeem3051/python-context-engineer@main
    id: context
    with:
      query: "Review changed code for regressions and missing tests"
      git-diff: "true"
      git-base: ${{ github.event.pull_request.base.sha }}
      output: ctxeng-context.md
  - uses: actions/upload-artifact@v4
    with:
      name: ctxeng-context
      path: ${{ steps.context.outputs.context-file }}
```

Use a release tag containing the action once one is published. The action creates a context artifact; it does not send repository content to an LLM.

### Use with pre-commit

After installing `ctxeng` and `pre-commit`, register the included opt-in hook:

```yaml
repos:
  - repo: https://github.com/sayeem3051/python-context-engineer
    rev: main # Pin this to a release tag once the hook is included in a tagged release.
    hooks:
      - id: ctxeng-review-context
```

Run `pre-commit run ctxeng-review-context --hook-stage manual` to create `.ctxeng/review-context.md` for the current Git changes. This is an explicit context-generation step, not a commit gate.

### Connect an MCP client

Install the MCP extra, then configure your coding agent to launch ctxeng over local stdio. The server is scoped to the project root passed on the command line and exposes `build_context`, `review_changes`, and `explain_context`. It uses `.ctxeng.yaml` settings, redacts by default, and does not call an LLM.

Example MCP server entry (the exact config file varies by client):

```json
{
  "mcpServers": {
    "ctxeng": {
      "command": "/absolute/path/to/ctxeng",
      "args": ["--root", "/absolute/path/to/project", "mcp"]
    }
  }
}
```

Use this same stdio server with MCP-compatible clients such as Cursor, Claude Code, Copilot, and Claude Desktop. Each client has its own MCP configuration location and restart steps. `ctxeng[mcp]` installs the official MCP SDK; it is optional and is not required for the CLI or Python API.

## Python library

### ContextEngine

```python
from ctxeng import ContextEngine

engine = ContextEngine(
    root=".",
    model="gpt-4o",
    use_import_graph=True,
    respect_gitignore=True,
)
context = engine.build(
    "Fix expired login session refresh",
    fmt="markdown",
)

print(context.summary())
print(context.to_string("markdown"))
```

`ContextEngine.build()` accepts a query and can also take explicit files, a Git diff base, a system prompt, an output format, and an explain flag. See [the architecture guide](docs/ARCHITECTURE.md) for the full API.

### Fluent builder

```python
from ctxeng import ContextBuilder

context = (
    ContextBuilder(root=".")
    .for_model("gpt-4o")
    .with_budget(total=50_000, reserved_output=4_096)
    .only("src/**/*.py", "tests/**/*.py")
    .exclude("**/generated/**")
    .from_git_diff(base="main")
    .with_system("Review for correctness and missing tests.")
    .use_import_graph(depth=1)
    .build("Review the login session changes", fmt="markdown")
)

print(context.summary())
```

`ContextBuilder` also supports explicit files, allow/deny filters, semantic scoring, RAG, skeleton mode, redaction controls, few-shot examples, guidance, tracing, and scoring configuration.

### Context objects

The returned `Context` provides:

- `context.files` — selected `ContextFile` objects, ranked by relevance.
- `context.skipped_files` — candidates that were not included.
- `context.total_tokens` and `context.budget` — token estimate and budget.
- `context.summary()` — readable inclusion and cost summary.
- `context.to_string("markdown")` — a serialized context bundle.

`TokenBudget.for_model("gpt-4o")` creates a model-based budget. `TokenBudget(total=50_000, reserved_output=4_096)` sets an explicit one.

## CLI reference

The primary commands are:

| Command | Purpose |
| --- | --- |
| `ctx f QUERY` | Build context for a task. Alias for `build`. |
| `ctx r [QUERY]` | Build context from Git changes. Alias for `review`. |
| `ctx why QUERY` | Explain ranking and selection decisions. |
| `ctx p QUERY` | Profile build stages. |
| `ctx info` | Show repository information and file statistics. |
| `ctx init` | Create `.ctxengignore` and starter project settings without overwriting existing files. |
| `ctx demo` | Try a complete example in a temporary project; no network or model calls. |
| `ctx mcp` | Serve build, review, and explanation tools to MCP-compatible agents. |
| `ctx diff BEFORE AFTER` | Compare selected files, content, and token totals from two saved snapshots. |
| `ctx watch QUERY` | Rebuild context when files change. Requires the `watch` extra. |
| `ctxeng ci QUERY` | Write context for a pipeline. Requires `--output`. |

Useful build options:

| Option | Purpose |
| --- | --- |
| `-m, --model MODEL` | Select a model and its default context budget. |
| `-f, --fmt FORMAT` | Choose `markdown`, `xml`, `plain`, or `json`. |
| `-o, --output PATH` | Write the bundle to a file. |
| `--budget N` | Override the total token budget. |
| `--only PATTERN...`, `--exclude PATTERN...` | Include or exclude glob patterns. |
| `--files PATH...` | Use explicit files. |
| `--git-diff`, `--git-base REF` | Build from Git changes, with an optional base ref. |
| `--allow PATH...`, `--deny PATH...` | Restrict or reject path prefixes. |
| `--max-size KB` | Skip files larger than the size limit. |
| `--no-git`, `--no-import-graph` | Disable optional ranking/enrichment signals. |
| `--guidance`, `--no-guidance` | Include or omit relevant repository guidance. |
| `--redact`, `--no-redact` | Enable or disable pattern-based redaction. Redaction is on by default. |
| `--semantic` | Enable semantic scoring; requires `ctxeng[semantic]`. |
| `--rag` | Use chunk retrieval rather than whole-file context. |
| `--skeleton` | Use Python AST outlines. |
| `--fewshot` | Add examples from `.ctxeng/examples`. |
| `--trace`, `--snapshot` | Save local diagnostics or a versioned context snapshot. |
| `--fmt json` | Emit a machine-readable context bundle for CI and integrations. |

The CLI also supports detailed RAG chunk controls, trace paths and IDs, scoring configuration, and cost-summary controls. Use `ctx f --help` for exact defaults and the complete list.

### Shared project configuration

`ctx init` creates `.ctxeng.yaml` with safe, reviewable defaults. The config applies to CLI `build`, `review`, `watch`, and `ci` commands. Explicit CLI values take precedence; configured include/exclude and allow/deny patterns are combined with command-line patterns.

```yaml
version: 1
model: claude-sonnet-4
format: markdown
budget: null
max_file_size_kb: 500
include: []
exclude:
  - "**/generated/**"
allow: []
deny:
  - config/production
guidance: true
gitignore: true
redact: true
import_graph: true
import_graph_depth: 1
scoring:
  keyword: 0.4
  path: 0.2
  ast: 0.25
  git: 0.15
  semantic: 0.2
```

Use `--config path/to/settings.yaml` to load a different file. Invalid fields and types produce an error rather than being silently ignored. The library API continues to accept explicit settings through `ContextEngine` and `ContextBuilder`.

## Proof and benchmark

Run the selection benchmark from a source checkout:

```bash
python benchmarks/run.py
python benchmarks/run.py --json
```

The current baseline uses three small, synthetic, hand-labeled tasks:

| Metric | Result | Meaning in these fixtures |
| --- | ---: | --- |
| Precision@5 | 0.533 | About 2.7 of the first 5 files are labeled relevant on average. |
| Recall@5 | 1.000 | All labeled relevant files appeared in the first 5. |
| Mean reciprocal rank | 1.000 | A relevant file ranked first in each scenario. |

The runner makes no model or network calls. These results are a repeatable regression check for the fixtures, not a prediction for arbitrary repositories; they do not measure whether an LLM answer improves. See [the benchmark setup and limitations](docs/PROOF.md).

From a checkout, `python examples/demo.py` runs the real CLI on a temporary repository and removes the sample fixture when it exits.

## Security and privacy

- Repository scanning, ranking, redaction, and output generation happen locally by default.
- `ctxeng` does not call an LLM unless you explicitly use an optional integration.
- Secret and personal-information redaction is pattern-based. Review generated context, traces, snapshots, and output files before sharing them.
- Ignore rules, explicit path filters, and file-size limits help narrow the input, but do not replace review.
- Embedding packages may access model files when needed; use the core package if you want to avoid semantic model dependencies.

## Documentation

- **[Search the ctxeng documentation](https://sayeem3051.github.io/python-context-engineer/)** — getting started, guides, CLI and API reference.
- [Proof, daily workflow, and benchmark details](docs/PROOF.md)
- [Architecture and Python API](docs/ARCHITECTURE.md)
- [Performance and profiling](docs/PERFORMANCE.md)
- [Frequently asked questions](docs/FAQ.md)
- [Benchmark fixtures and runner](benchmarks/README.md)
- [Changelog](CHANGELOG.md)
- [Contributing](CONTRIBUTING.md)

## Development

```bash
git clone https://github.com/sayeem3051/python-context-engineer.git
cd python-context-engineer
python -m venv .venv
```

Activate the virtual environment, then install the package and development tools:

```bash
pip install -e ".[dev]"
pytest
```

For changes to selection behavior, add a small reproducible fixture or benchmark scenario where practical. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

`ctxeng` is released under the [MIT License](LICENSE).
