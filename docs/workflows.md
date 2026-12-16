# Everyday workflows

The commands below use the short `ctx` entry point. The equivalent full command is `ctxeng`; aliases and options are listed in the [CLI reference](cli.md).

## Build context for a task

```bash
ctx f "Trace login refresh and fix expired sessions without changing the public API" -o context.md
```

Be specific about the behavior, area of the code, and constraints. Choose `--fmt xml` or `--fmt plain` if the consuming tool works better with another format.

## Review a pull request

```bash
ctx r -o review-context.md
```

`ctx r` uses the current Git changes, including staged, unstaged, untracked, and renamed paths. To compare against a base branch or commit:

```bash
ctx r --git-base main -o review-context.md
```

Deleted paths can be reported, but their current contents are unavailable to include. Inspect the generated bundle before sharing it.

## Explain a selection

```bash
ctx why "Trace the login session refresh flow"
```

Use the explanation to spot irrelevant matches, missing terms, or files excluded by filters. Refine the task or set path controls in the command or [`.ctxeng.yaml`](configuration.md).

## Profile a run

```bash
ctx p "Trace how login sessions are refreshed"
```

The profile reports measured stages such as scanning, ranking, retrieval, import expansion, redaction, token counting, and budget selection. Compare repeated runs on the same repository and machine.

## Focus on paths

```bash
ctx f "Update payment retry handling" --only "src/payment/**" "tests/payment/**"
ctx f "Review authentication" --exclude "**/generated/**"
ctx f "Trace login" --files src/auth.py tests/test_auth.py
```

`--only` and `--exclude` accept glob patterns. `--files` selects explicit paths. See the [CLI reference](cli.md#build-and-review-options) for related filters.

## Use RAG for large files or repositories

```bash
ctx f "Find where API keys are validated" --rag --rag-max-chunks 12 -o api-key-context.md
```

RAG retrieves task-matched chunks instead of adding every selected file in full. Lexical retrieval is available in the base install; optional embeddings are available with `ctxeng[semantic]`. Read the [RAG guide](rag.md) before tuning chunk settings.

## Save and compare snapshots

```bash
ctx f "Trace login refresh" --snapshot --snapshot-id before
# Make a code change, then build again:
ctx f "Trace login refresh" --snapshot --snapshot-id after
ctx diff before after
```

Snapshots are written beneath `.ctxeng/snapshots/`. They may contain source excerpts, so review them before sharing or committing. Use `ctx diff before after --fmt json` for automation.

## Capture a trace

```bash
ctx f "Fix account creation validation" --trace
```

Traces are written beneath `.ctxeng/traces/` by default. They help explain collection, ranking, redaction, and budget decisions, and can contain paths and derived repository metadata.
