# How ctxeng works and what the evidence shows

`ctxeng` builds a small, task-specific bundle from a local repository so you can
give an LLM the relevant code without manually finding and pasting files. It
does not call an LLM when it scans, ranks, explains, or formats context.

See the [narrated, captioned walkthrough](https://github.com/Sayeem3051/python-context-engineer/raw/refs/heads/main/assets/ctxeng-walkthrough-v2.mp4) for the end-to-end
workflow and the benchmark scope note.

## Try the workflow

Install the package and use the short command:

```bash
pip install ctxeng
ctx f "Fix the expired login session refresh bug" -o context.md
```

The output file is Markdown that you can inspect, paste into your preferred LLM,
or pass to a tool that accepts a context document. The query is a task prompt;
including the subsystem, behavior, and constraints gives the selector more useful
terms to match.

Use these short commands during regular development:

```bash
ctx f "Fix the expired login session refresh bug"  # task-focused context
ctx why "Fix the expired login session refresh bug" # selection and exclusions
ctx p "Fix the expired login session refresh bug"   # timing by build stage
ctx r                                              # current Git changes
```

For a safe sample run that does not touch your repository, execute
`python examples/demo.py` from a checkout. It creates a disposable fixture, runs
the real CLI through those workflows, prints actual outputs, then deletes the
fixture. It uses the checkout's Python package directly, so it also works before
installation.

The library can be used without a shell:

```python
from ctxeng import ContextEngine

context = ContextEngine(root=".").build(
    "Fix the expired login session refresh bug",
    fmt="markdown",
)
print(context.summary())
print(context.to_string("markdown"))
```

## How the selection works

1. **Scan:** discover supported text and source files while applying built-in
   generated-file exclusions, size limits, allow/deny filters, and root or
   nested `.gitignore` / `.ctxengignore` rules.
2. **Rank:** compare the task with file contents and paths, AST symbols, recent
   Git activity, and optionally local semantic embeddings. The `why` command
   displays weighted signal contributions and matched query terms.
3. **Enrich:** optionally retrieve relevant chunks, include nearby Python
   imports, and add applicable `AGENTS.md`, `CLAUDE.md`, or task-relevant
   `CONTRIBUTING.md` guidance.
4. **Prepare safely:** redact common secret/PII patterns by default, estimate
   tokens, fit the output to the configured budget, and serialize a Markdown,
   XML, or plain-text bundle.

For `ctx r`, Git supplies the changed set. The output summarizes staged,
unstaged, untracked, and renamed statuses. Deleted paths are reported as
diagnostics because there is no current file body to include.

## Reproduce the selection benchmark

From the repository root:

```bash
python benchmarks/run.py
python benchmarks/run.py --json
```

The runner creates three temporary sample repositories, disables Git recency,
semantic embeddings, and import expansion, and makes no network or model calls.
Each scenario declares its task and expected relevant paths in
[`benchmarks/run.py`](https://github.com/Sayeem3051/python-context-engineer/blob/main/benchmarks/run.py). The JSON output includes selected
paths, token estimates, runtime, and stage timings. The stable selection-only
summary is recorded in [`benchmarks/baseline.json`](https://github.com/Sayeem3051/python-context-engineer/blob/main/benchmarks/baseline.json).

### Current baseline

| Metric | Result | Meaning |
| --- | ---: | --- |
| Precision@5 | 0.533 | On average, about 2.7 of the first 5 selected files are labeled relevant. |
| Recall@5 | 1.000 | All files labeled relevant in these fixtures appeared in the first 5. |
| Mean reciprocal rank | 1.000 | A relevant file ranked first in each fixture. |

The three scenarios cover session refresh, safe feature-flag defaults, and plain
format output. This gives contributors a repeatable regression check for those
cases and makes changes to selection visible. It does **not** show that every
repository or task will achieve these scores: the fixtures are synthetic and
small, relevance labels are hand-written, and the benchmark does not measure
whether an LLM produces a better answer. Runtime is machine-dependent, so it is
reported per run rather than fixed in the baseline.

### Initial real-repository study

The first checked-in real-repository study covers ten manually reviewed tasks
across five pinned Python projects: Flask, Requests, HTTPX, Rich, and Typer. It
compares ctxeng with path-order and BM25 at K=10. In this small dataset, ctxeng
beats path order, while BM25 is slightly ahead of ctxeng on MRR. A follow-up
ranker experiment blends normalized corpus BM25 with exact-token coverage; on
the same ten cases, ctxeng's precision@10 increased from 0.14 to 0.16, recall@10
from 0.65 to 0.725, and MRR from 0.2148 to 0.2754. BM25 still has the highest
MRR at 0.3367. The files and labels, reproduction commands, and per-task output
are published in the [benchmark guide](https://github.com/Sayeem3051/python-context-engineer/blob/main/benchmarks/README.md),
[manifest](https://github.com/Sayeem3051/python-context-engineer/blob/main/benchmarks/real_cases.json), [original results](https://github.com/Sayeem3051/python-context-engineer/blob/main/benchmarks/results/real_cases_initial.json),
and [ranker experiment](https://github.com/Sayeem3051/python-context-engineer/blob/main/benchmarks/results/real_cases_keyword-hybrid.json).

Treat these numbers as an early diagnostic, not a general quality claim. The
tasks and labels were manually written by the project maintainer, the dataset is
small and Python-only, and the study does not evaluate generated LLM answers.
Expand the repository and task mix and seek independent label review before
using the scores as comparative evidence.

To add stronger evidence, contributors should add reviewed scenarios from
different project types, keep expected-file labels explainable, and compare
before/after metrics on the same fixtures. Real repositories should be used
only with permission and after removing secrets and private data.

## Measure large-repository cost

Run a task against a repository you want to profile:

```bash
ctx p "Trace how login sessions are refreshed"
```

The command measures scanning, ranking, retrieval when enabled, import graph
expansion, redaction, token counting, and rendered-budget checks. Profiling is
local and does not send source files to a service. Timings are diagnostic, not
performance promises; compare repeated runs on the same machine and repository.
Semantic scoring is opt-in with `--semantic`; use `--no-git` and
`--no-import-graph` to compare runs without those optional stages.

## Understand the safety and quality boundaries

- Output is generated locally and remains under your control. Review it before
  sharing it with any external LLM.
- Secret and PII redaction uses pattern matching. Treat it as a helpful filter,
  not a guarantee that every sensitive value is removed.
- `.gitignore`, `.ctxengignore`, file size limits, and `--deny` rules help keep
  irrelevant or sensitive files out; `ctx why` can show recorded exclusions.
- Token counts are estimates unless the optional `tiktoken` package can load an
  encoding for the selected model. The fallback is intentionally approximate.
- Score contributions help explain ranking, but scores are relevance heuristics
  rather than calibrated probabilities.
