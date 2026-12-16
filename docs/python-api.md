# Python API

Install `ctxeng` with Python 3.10 or newer, then create a `ContextEngine` for the repository you want to inspect.

## ContextEngine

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

`ContextEngine.build()` accepts a task query and options for explicit paths, Git changes, system prompt, output format, and explanations. The resulting object exposes:

- `context.files`: included `ContextFile` objects, ranked by relevance.
- `context.skipped_files`: candidates not included in the output.
- `context.total_tokens` and `context.budget`: token estimate and configured budget.
- `context.summary()`: a readable selection and cost summary.
- `context.to_string("markdown")`: a serialized context bundle.

## Fluent builder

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

## Token budgets

Create a model-based budget or set an explicit total:

```python
from ctxeng import TokenBudget

model_budget = TokenBudget.for_model("gpt-4o")
fixed_budget = TokenBudget(total=50_000, reserved_output=4_096)
```

Token counts are estimates unless the optional tokenizer is installed. See [configuration](configuration.md#token-budget) and [architecture](ARCHITECTURE.md) for more detail.
