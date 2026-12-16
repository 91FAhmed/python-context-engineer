# Installation and first build

## Install

Python 3.10 or newer is required.

```bash
python -m pip install ctxeng
```

The `ctx` command is the short CLI entry point. `ctxeng` is also available if you prefer the full name.

## Initialize a repository

From the repository you want to work with:

```bash
cd path/to/your-project
ctx init
```

This creates `.ctxengignore` and `.ctxeng.yaml` when they do not already exist. Existing files are preserved. Review these files and add generated directories, large assets, or sensitive paths that should not enter context.

## Build your first context bundle

```bash
ctx f "Fix the expired login session refresh bug" -o context.md
```

Use a task description that names the behavior, subsystem, and constraints. Open `context.md` before sharing it with an assistant. The file is a reviewable selection of repository content; `ctxeng` does not send it anywhere.

## Explain the selection

```bash
ctx why "Fix the expired login session refresh bug"
```

This shows the ranking signals and matching terms, along with files skipped by ignore rules, size limits, filters, or the token budget when those decisions are available.

## Try a safe demo

```bash
ctx demo
```

The demo runs against a temporary sample repository and makes no network or model calls. It does not modify the current project.

## Optional extras

Install extras only for features you plan to use:

| Capability | Install |
| --- | --- |
| More accurate token counts | `python -m pip install 'ctxeng[tiktoken]'` |
| Semantic ranking | `python -m pip install 'ctxeng[semantic]'` |
| Extra language AST symbols | `python -m pip install 'ctxeng[ast]'` |
| File watching | `python -m pip install 'ctxeng[watch]'` |
| MCP tools | `python -m pip install 'ctxeng[mcp]'` |

See the [CLI reference](cli.md) for command options and [configuration](configuration.md) for repository settings.
