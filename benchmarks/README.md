# Selection benchmarks

Run the fixed, local-only scenarios from the repository root:

```bash
python benchmarks/run.py
python benchmarks/run.py --json
```

The benchmark measures precision@K, recall@K, mean reciprocal rank, build time,
and estimated tokens. It creates temporary repositories, disables Git recency and
semantic embeddings, and makes no model API calls. This keeps file-selection
results repeatable across machines; elapsed time is informational and will vary.

Each scenario lists the task, repository fixture, and expected relevant files in
[`run.py`](run.py). When changing the scorer, keep the scenarios stable so results
remain comparable. Add a scenario only when it represents a distinct task shape
and its expected files can be explained clearly.

The checked-in [baseline](baseline.json) records the current selection metrics;
machine-specific timing is emitted by the runner and is not treated as a stable
baseline. These three synthetic cases are an initial smoke benchmark, not a claim
that selection quality has been validated across real-world repositories.
