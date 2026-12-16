# Changelog

## [Unreleased]

## [0.1.12] — 2026-12-16

### Fixed

- Fixed `ctx ci` import-graph option handling so CI context builds run with default and explicit graph settings.
- Matched include and exclude globs with Git-style path semantics, including `backend/**/*.py` for files directly inside `backend/` and nested folders.
- Redacted short values assigned to `PASSWORD`, `PASSWD`, and `PASSPHRASE` fields.
- Prevented line chunking from stalling when overlap is at least as large as the chunk size.

## [0.1.11] — 2026-12-15

### Added

- Added `ctx init` to create starter ignore rules and a shared `.ctxeng.yaml` configuration without overwriting existing files.
- Added `ctx demo`, a network-free demonstration using a temporary sample repository.
- Added YAML project defaults for model, budget, filters, guidance, redaction, imports, and scoring weights.
- Added JSON context output for CI and IDE integrations.
- Added a composite GitHub Action and an opt-in manual pre-commit context hook.
- Added an optional local MCP server with build, review, and explain tools.
- Added snapshot content metadata and `ctx diff` for comparing saved context bundles.
- Expanded optional AST symbol scoring and static local-import expansion to Java, Rust, C/C++, and JS/TS/Go workflows.
- Added a real-repository benchmark runner comparing ctxeng with path-order and BM25 baselines; the example manifest is a template, not published evidence.
- Added an initial ten-task benchmark across five pinned Python repositories, with per-task results and documented limitations.

### Changed

- Blended corpus-aware BM25 with exact-token coverage in lexical ranking for repositories with at least 20 candidate files; smaller sets retain the previous keyword score.

## [0.1.10] — 2026-12-14

### Changed

- Added the short `ctx` executable and `f`, `r`, and `why` command shortcuts (`fix`, `review`, and `explain` remain aliases).
- Added score-signal contributions to `ctx why` so file ranking is easier to inspect.
- Added a local selection benchmark with precision@K, recall@K, MRR, runtime, and token estimates.
- Made Markdown the CLI default output format.
- Counted serialized context overhead and few-shot examples in budget fitting.
- Pruned generated directories during discovery and applied size limits to explicit and Git-changed files.
- Batched Git recency lookup across the candidate set instead of launching one process per file.
- Redacted secrets and PII in loaded few-shot examples and prevented watcher rebuild loops on generated output.
- Made watch mode produce an initial context immediately and ignore generated trace/snapshot/cache files during scans.
- Rejected oversized and binary-looking inputs and avoided following repository symlinks outside the project root.
- Removed the experimental VS Code extension; the supported experience is the Python package and CLI.
- Added scoped nested `.gitignore` and `.ctxengignore` matching.

### Fixed

- Honored the Git recency scoring toggle and associated scoring weights with the correct signals.
- Escaped XML output values and protected Markdown code blocks from embedded fences.

## [0.1.6] — 2026-04-07

### Added

- New `vscode-ctxeng` VS Code extension scaffold with:
  - Sidebar webview panel (`CtxEng AI`) and secure API key storage via `SecretStorage`
  - Multi-provider AI integration (OpenAI, Anthropic, Gemini, Mistral, Groq, Cohere, Together, DeepSeek, Ollama, xAI, OpenRouter)
  - Context build/explain/watch command integration from VS Code
- Advanced extension UX upgrades:
  - Loading states for context building and AI requests
  - Streaming AI response rendering in the webview
  - Clickable selected-file navigation to open/reveal files
  - Diff workflow for AI suggestions via `vscode.diff`
  - Metrics panel for tokens, estimated cost, and selected file count

## [0.1.5] — 2026-04-07

### Added

- Optional semantic similarity scoring (`ctxeng[semantic]`) using local embeddings with caching
- CLI: `--semantic` and `--semantic-model` for `ctxeng build` and `ctxeng watch`

## [0.1.4] — 2026-04-07

### Changed

- Version bump for release.

## [0.1.3] — 2026-04-05

### Added

- `ctxeng.costs`: `COST_PER_1K_INPUT_TOKENS`, `estimate_cost()`, `matched_pricing_model()`
- `Context.cost_estimate` and `Context.summary(show_cost=...)` with **Est. cost** line
- CLI: `--show-cost` / `--no-show-cost` (default: show)
- Optional extra `watch`: `pip install "ctxeng[watch]"` pulls in `watchdog>=3.0` (for watch mode)
- PyPI package keywords refreshed (`import-graph`, `cost-estimation`, etc.)

## [0.1.2] — 2026-04-05

### Added

- `.ctxengignore` file support (gitignore-style patterns via pathspec)
- `pathspec>=0.12` dependency (declared install requirement)
- `parse_ctxengignore()` public API; patterns applied in filesystem collection
- Import graph analysis: `build_import_graph()`, `expand_with_imports()`
- `ContextEngine(use_import_graph=..., import_graph_depth=...)`
- `ContextBuilder.use_import_graph(depth=...)` and `no_import_graph()`
- CLI: `--import-graph` / `--no-import-graph`, `--import-graph-depth N`

### Note

[0.1.1] was tagged in git and recorded below, but **PyPI had no 0.1.1 upload**; the registry went **0.1.0 → 0.1.2**. This entry summarizes everything shipped in **0.1.2** on PyPI.

## [0.1.1] — 2026-04-05

### Added

- `.ctxengignore` file support (gitignore-style patterns via pathspec)
- `parse_ctxengignore()` public API
- Patterns applied automatically in filesystem collection

## [0.1.0] — 2026-04-05

### Added

- Initial release
- ContextEngine and ContextBuilder APIs
- AST-aware relevance scoring
- Git recency signal
- Token budget optimization with smart truncation
- Claude, OpenAI, LangChain integrations
- CLI: ctxeng build / ctxeng info
- Zero required dependencies
