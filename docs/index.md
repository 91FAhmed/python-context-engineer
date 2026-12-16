# ctxeng documentation

`ctxeng` turns a development task into a focused, inspectable context bundle from a local repository. Use the bundle with the LLM or coding agent you already prefer.

**New here?** Follow [Installation and first build](getting-started.md). Use the search box to find a command, option, or workflow.

## What you can do

- [Build context for a task](workflows.md#build-context-for-a-task)
- [Review the current Git changes](workflows.md#review-a-pull-request)
- [Understand why files were selected](workflows.md#explain-a-selection)
- [Profile a slow run](workflows.md#profile-a-run)
- [Use chunk retrieval (RAG)](rag.md)
- [Use the Python API](python-api.md)
- [Connect an MCP client or GitHub Actions](integrations.md)

## The basic workflow

```bash
python -m pip install ctxeng
ctx init
ctx f "Fix the expired login session refresh bug" -o context.md
```

Review `context.md`, then provide it to your chosen assistant. Repository discovery, ranking, redaction, and formatting happen locally by default; `ctxeng` does not call an LLM for this workflow.

## Learn how it works

`ctxeng` discovers candidate files, scores them against your task, optionally follows imports or retrieves relevant chunks, applies redaction and a token budget, then formats the result. Read the [architecture guide](ARCHITECTURE.md) for the pipeline, or the [proof and benchmark guide](PROOF.md) for reproducible local checks and their limitations.

## Need help?

Search the [FAQ](FAQ.md), check [security and privacy](security.md), or [open an issue](https://github.com/Sayeem3051/python-context-engineer/issues).
