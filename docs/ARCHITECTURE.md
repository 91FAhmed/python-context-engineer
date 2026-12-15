## Architecture

`ctxeng` is a local-first “context compiler”: it **discovers** code, **scores** it against your task, optionally **expands/retrieves** more relevant neighbors, then **budgets + renders** a paste-ready context bundle.

```mermaid
flowchart TD
  Q["Task query"] --> S["Score and rank"]
  R["Repo root"] --> D["Discover files"] --> S --> IG["Import graph optional"] --> RAG["RAG optional"] --> SK["Skeleton optional"] --> RX["Redact optional"] --> B["Fit token budget"] --> RND["Render output"]
  RND --> OUT["Context output"]
```

## Key design goals

- **Deterministic & explainable**: scoring signals are explicit; optional tracing records “what was included and why”.
- **Portable**: output is not tied to any editor or model vendor (works with chat UIs, APIs, CI).
- **Budget-aware**: the rendered bundle is counted and trimmed against a model window (or explicit `--budget`); the default tokenizer is an estimate unless `tiktoken` is installed.
- **Safety by default**: redaction runs before token counting, tracing, and rendering.

## Components (where the logic lives)

- **Discovery / sources**: `ctxeng/sources/__init__.py`
  - `collect_filesystem()`: walks the repo and yields `(path, content)`
  - `collect_git_changed()`: yields changed files (`--git-diff`)
  - `collect_explicit()`: yields exact paths (`--files` / `include_files()`)
- **Ignore rules**: `ctxeng/ignore.py`
  - applies root and nested `.gitignore` + `.ctxengignore` files in directory scope (gitwildmatch via `pathspec`)
- **Scoring / ranking**: `ctxeng/scorer.py`
  - combines signals into a score in \([0, 1]\)
  - supports optional semantic scoring + multi-language AST symbol overlap
  - supports configurable scoring weights (`.ctxeng/config.json` / `--scoring-config`)
- **Import graph expansion**: `ctxeng/import_graph.py`, `ctxeng/multilang_import_graph.py`
  - builds static local import edges for Python, JS/TS, Go, Java, Rust, and C/C++ when paths resolve among discovered files
  - expands context with imported neighbors (with score decay) before budgeting
- **Chunking + retrieval (RAG)**: `ctxeng/chunking.py`, `ctxeng/retrieval.py`
  - splits files into overlapping chunks
  - lexical retrieval is always available; embeddings retrieval requires `ctxeng[semantic]`
- **Skeleton mode (Python)**: `ctxeng/ast_skeleton.py`
  - replaces Python bodies with an AST-derived outline for “overview” requests
- **Redaction**: `ctxeng/redaction.py`
  - masks secrets + PII with stable hashes so traces and output don’t leak sensitive values
- **Budgeting + truncation**: `ctxeng/optimizer.py`
  - estimates token counts (uses `tiktoken` if installed, otherwise heuristic)
  - greedily fills budget by score, smart-truncates large files
- **Tracing (optional)**: `ctxeng/tracing.py`
  - writes JSONL events under `.ctxeng/traces/` (safe payloads)
- **Snapshots (optional)**: `ctxeng/snapshots.py`
  - writes `context.txt`, `context.json`, and `manifest.json` under `.ctxeng/snapshots/<id>/`
  - `ctx diff` compares saved file sets, content changes, and token totals
- **Orchestration**: `ctxeng/core.py`
  - `ContextEngine.build()` coordinates the whole pipeline
- **Fluent API**: `ctxeng/builder.py`
  - `ContextBuilder` provides a chainable configuration layer

## Pipeline, step-by-step

### 1) Discover files

Discovery chooses the candidate set:

- **Filesystem** (default): walk from repo root, apply ignore rules, skip binary-ish files, apply size guard.
- **Git diff** (`--git-diff`): only changed/untracked files (great for PR reviews).
- **Explicit files** (`--files` / `include_files()`): bypass discovery, useful for targeted tasks.

### 2) Score + rank

Each file is scored using a weighted mix of signals, then sorted descending. Signals include:

- **Lexical relevance**: blends exact-token coverage with normalized BM25 at 50% each when at least 20 candidate files are scanned; BM25 accounts for rare terms and document length
- **Path relevance**: filename + directory names matching query tokens
- **AST symbol overlap**:
  - Python (built-in)
  - JS/TS/Go/Java/Rust/C/C++ (optional, tree-sitter)
- **Git recency**: recently changed files get a boost (optional)
- **Semantic similarity**: optional local embeddings (`sentence-transformers`)

Weights can be customized with `--scoring-config` (or `.ctxeng/config.json`).

### 3) Import graph expansion (optional)

If enabled, ctxeng can pull in local modules referenced by Python imports, JS/TS module paths, Go packages, Java imports, Rust modules, and quoted C/C++ includes when those files are in the discovered set. Edges are best-effort static path matches; dynamic imports and complex build aliases may not resolve.

### 4) RAG chunk retrieval (optional)

For large repos, `--rag` switches from whole-file inclusion to chunk-level selection:

- Candidate set: top-ranked files are chunked (keeps runtime bounded).
- Retrieval:
  - embeddings (if installed) or lexical fallback (always available)
- Output:
  - retrieved chunks become the “ranked list” fed into budgeting

### 5) Skeleton mode (optional, Python)

`--skeleton` replaces Python file bodies with an AST-derived outline (imports, defs, methods). This is best for:

- “high-level architecture overview”
- “what are the key modules/classes?”
- tight budgets where full bodies are too expensive

### 6) Redaction (optional, default on)

Redaction runs **before** token counting, tracing, and rendering.

This is intentional: it prevents accidental leakage through:

- output text
- trace logs
- token counting artifacts

### 7) Fit token budget

Budgeting includes:

- counting query/system tokens
- greedily including top-ranked items
- smart truncation (head + tail) when a file is too large

### 8) Render output

Context is rendered as:

- `xml` (default)
- `markdown`
- `plain`

Metadata may include trace/snapshot ids and other build details.

## Practical recipes

### PR review (fast + focused)

```bash
ctxeng build "Review this PR. Focus on security and correctness." --git-diff --fmt markdown --output ctx.md
```

### Large repo explanation (RAG + tracing)

```bash
ctxeng build "Explain the authentication flow end-to-end" --rag --trace --fmt markdown --output ctx.md
```

### High-level overview (skeleton)

```bash
ctxeng build "Give me a high-level architecture overview" --skeleton --fmt markdown --output ctx.md
```

