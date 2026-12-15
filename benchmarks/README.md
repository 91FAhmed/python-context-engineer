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

## Real repository suite

`run_repositories.py` compares ctxeng with a simple path-order baseline and BM25
on locally checked-out repositories. This runner makes no network or model calls.
Use the [example manifest](real_cases.example.json) as a starting point:

```bash
python benchmarks/run_repositories.py benchmarks/real_cases.json --top-k 10
```

For reproducibility, pin each checkout to a full commit SHA in the manifest and
record a concrete task plus manually reviewed relevant-file labels. The script
checks the pinned revision and emits per-task and macro precision@K, recall@K,
and MRR. Do not publish a score until the dataset contains a meaningful set of
diverse repositories and its labels have been reviewed. The example is a schema
template, not benchmark evidence.

For an answer-quality study, keep a separate evaluation set with fixed prompts,
model versions, answer rubrics, and disclosed API costs. This selection runner
does not claim to measure LLM answer quality.
