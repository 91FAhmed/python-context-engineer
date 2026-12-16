# CLI reference

`ctx` is the short command name. `ctxeng` invokes the same CLI. Get exact defaults and option details for the installed version with `ctx --help` or `ctx f --help`.

## Commands

| Command | Purpose |
| --- | --- |
| `ctx f QUERY` | Build context for a task (`build` alias). |
| `ctx r [QUERY]` | Build context from Git changes (`review` alias). |
| `ctx why QUERY` | Explain ranking and selection decisions. |
| `ctx p QUERY` | Profile build stages. |
| `ctx info` | Show repository information and file statistics. |
| `ctx init` | Create starter settings and ignore rules without overwriting existing files. |
| `ctx demo` | Run a sample workflow in a temporary project. |
| `ctx diff BEFORE AFTER` | Compare saved snapshots. |
| `ctx watch QUERY` | Rebuild context when files change; requires `ctxeng[watch]`. |
| `ctx mcp` | Serve local tools to an MCP client; requires `ctxeng[mcp]`. |
| `ctxeng ci QUERY` | Build context non-interactively in CI; requires `--output`. |

## Build and review options

| Option | Purpose |
| --- | --- |
| `-m, --model MODEL` | Select a model and its default context budget. |
| `-f, --fmt FORMAT` | Select `markdown`, `xml`, `plain`, or `json` output. |
| `-o, --output PATH` | Write the bundle to a file. |
| `--budget N` | Set an explicit total token budget. |
| `--only PATTERN...` | Include matching glob patterns. |
| `--exclude PATTERN...` | Exclude matching glob patterns. |
| `--files PATH...` | Use explicit file paths. |
| `--git-diff` | Use changed Git paths. |
| `--git-base REF` | Compare changes against a base ref. |
| `--allow PATH...` | Restrict files to allowed path prefixes. |
| `--deny PATH...` | Exclude path prefixes. |
| `--max-size KB` | Set the file size limit. |
| `--no-git` | Disable Git activity ranking. |
| `--no-import-graph` | Disable local import expansion. |
| `--guidance`, `--no-guidance` | Enable or disable repository guidance files. |
| `--redact`, `--no-redact` | Enable or disable pattern-based redaction. Redaction is on by default. |
| `--semantic` | Enable semantic scoring; requires `ctxeng[semantic]`. |
| `--rag` | Retrieve relevant chunks rather than relying only on whole files. |
| `--skeleton` | Emit Python AST outlines instead of function bodies. |
| `--fewshot` | Add examples from `.ctxeng/examples`. |
| `--trace` | Save a local JSONL trace. |
| `--snapshot` | Save a versioned context snapshot. |

## Examples

```bash
ctx f "Fix expired login sessions" -o context.md
ctx f "Review API changes" --git-diff --fmt json -o review.json
ctx r --git-base main
ctx f "Find token validation" --rag --rag-max-chunks 12
ctx p "Trace login refresh"
ctx why "Trace login refresh"
```

For repo-wide defaults, see [configuration](configuration.md). For complete installed-version help, run `ctx --help`, `ctx f --help`, or `ctx r --help`.
