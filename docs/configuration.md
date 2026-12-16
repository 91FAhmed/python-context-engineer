# Configuration and ignore rules

## Starter files

Run `ctx init` in a repository to create `.ctxengignore` and `.ctxeng.yaml`. Existing files are left untouched. Edit them directly or pass `--config path/to/settings.yaml` to load another configuration file.

## `.ctxeng.yaml`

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

The config applies to CLI `build`, `review`, `watch`, and `ci` commands. Explicit CLI options take precedence; configured patterns combine with command-line patterns. Invalid fields and value types produce an error.

## `.ctxengignore`

Use Git-style patterns to keep generated, noisy, or sensitive content out of discovery:

```gitignore
.venv/
node_modules/
dist/
build/
coverage/
**/generated/
config/local/
```

Root and nested `.gitignore` and `.ctxengignore` rules are applied in directory scope. A more local rule can override a parent rule. Use `--no-gitignore` to ignore `.gitignore` rules for one run; `.ctxengignore` remains a separate ctxeng control.

## Path filters

- `--only PATTERN...` narrows discovery to matching glob patterns.
- `--exclude PATTERN...` skips matching glob patterns.
- `--allow PATH...` permits only path prefixes.
- `--deny PATH...` rejects path prefixes.
- `--files PATH...` selects explicit files.

Use `ctx why QUERY` to inspect selected files and reported exclusions.

## Token budget

The model setting selects a default context budget. Override it with `--budget N`; a system prompt supplied with `--system` participates in budget accounting. Token counts are estimates unless the optional tokenizer is installed.

```bash
ctx f "Explain the payment flow" -m gpt-4o
ctx f "Review API changes" --budget 50000 --fmt xml -o context.xml
```

## Project guidance

Relevant `AGENTS.md` and `CLAUDE.md` files, and task-matched `CONTRIBUTING.md` files, can be included by default. Set `guidance: false` in `.ctxeng.yaml` or pass `--no-guidance` to disable guidance files for a run.

For all options, see the [CLI reference](cli.md).
