# Integrations

`ctxeng` produces local context bundles that can be used independently of a specific model vendor. It also provides optional entry points for coding agents, CI, and Python applications.

## MCP server

Install the extra:

```bash
python -m pip install 'ctxeng[mcp]'
```

Configure your MCP-compatible client to launch the local server with the project root. Example configuration (the config file varies by client):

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

The server exposes `build_context`, `review_changes`, and `explain_context`. It is scoped to the configured root and does not call an LLM. Client setup and restart steps vary; follow your client's MCP configuration guide.

## GitHub Action

The repository includes a composite action that builds context and exposes its output as `context-file`. Set up Python and check out the repository first:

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

Pin the action to a release tag when using it in production. The action builds an artifact; it does not submit repository code to an LLM.

## pre-commit

The repository provides an opt-in hook for generating context from current Git changes:

```yaml
repos:
  - repo: https://github.com/Sayeem3051/python-context-engineer
    rev: main
    hooks:
      - id: ctxeng-review-context
```

Run it manually with `pre-commit run ctxeng-review-context --hook-stage manual`. It creates `.ctxeng/review-context.md`; it is not a commit gate.

## Python integrations

Use [`ContextEngine`](python-api.md) or [`ContextBuilder`](python-api.md#fluent-builder) directly in Python. Optional client packages are available for Anthropic, OpenAI, and LangChain. These integrations are opt-in and are not part of the default local build.
