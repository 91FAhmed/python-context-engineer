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
The checked-in [initial study](real_cases.json) contains ten manually reviewed
tasks across Flask, Requests, HTTPX, Rich, and Typer. Each case pins a full commit
SHA, records its upstream repository, and lists task-relevant source/test files.
The labels are a compact gold set, not an exhaustive list of every file that
could help a developer.

Check out each repository at its pinned revision under `benchmarks/checkouts/`.
For example:

```bash
git clone https://github.com/pallets/flask benchmarks/checkouts/flask
git -C benchmarks/checkouts/flask checkout 49943b5a94413a530761350f04e896f76e8d620e
git clone https://github.com/psf/requests benchmarks/checkouts/requests
git -C benchmarks/checkouts/requests checkout 76dfda3dbbe33933fa68700320ad889a3b97aa6a
git clone https://github.com/encode/httpx benchmarks/checkouts/httpx
git -C benchmarks/checkouts/httpx checkout e347fb5e93b91f7cf63a575f595f33db8d90fe20
git clone https://github.com/Textualize/rich benchmarks/checkouts/rich
git -C benchmarks/checkouts/rich checkout 7d1483398facc2a90e7dd247cf5a355980fb2d97
git clone https://github.com/fastapi/typer benchmarks/checkouts/typer
git -C benchmarks/checkouts/typer checkout 2af372f774cbd108a2c00a2511701beaa8101325
```

Checkouts are ignored by Git and are not included in the package or benchmark
results. Run:

```bash
python benchmarks/run_repositories.py benchmarks/real_cases.json --top-k 10 \
  --output benchmarks/results/real_cases_initial.json
```

The [initial report](results/real_cases_initial.json) is a reproducible snapshot
for the pinned revisions. At K=10, macro results were:

| Method | Precision@10 | Recall@10 | MRR |
| --- | ---: | ---: | ---: |
| ctxeng | 0.14 | 0.65 | 0.2148 |
| Path order | 0.00 | 0.00 | 0.0000 |
| BM25 | 0.16 | 0.70 | 0.3367 |

On this small initial set, ctxeng beats path order, while BM25 is slightly ahead
of ctxeng. This is an early diagnostic, not evidence that ctxeng outperforms
retrieval baselines. The ten tasks cover five Python repositories and labels
were reviewed manually by inspecting each task's implementation and tests. Add
more languages, repositories, and independently reviewed tasks before making
broader quality claims. Per-case timing is machine-specific and should not be
compared as a stable score. The stored run records Python 3.12.10 and Windows 11
in its environment metadata.

## Ranking experiment: BM25 and exact-token blend

The initial run showed keyword repetition and long documents could crowd out
implementation files. The current ranker blends normalized, repository-wide
BM25 with exact-token query coverage (50% each). It tokenizes each
file once, reuses those counts for both signals, and records scanning/ranking
stage times. The [follow-up report](results/real_cases_keyword-hybrid.json)
compares the new ranker against the original run on the same cases and BM25:

| Method | Precision@10 | Recall@10 | MRR |
| --- | ---: | ---: | ---: |
| Original ctxeng | 0.14 | 0.65 | 0.2148 |
| ctxeng keyword blend | 0.16 | 0.725 | 0.2754 |
| BM25 | 0.16 | 0.70 | 0.3367 |

On this set, the change raises ctxeng's precision, recall, and MRR; BM25 still
has the higher MRR. The hybrid run averaged 1.88 seconds per build with 419 ms
in ranking, compared with 1.82 seconds and 372 ms for the original scorer, on
the recorded Windows/Python 3.12.10 environment. That is about 3.2% more total
build time and 12.8% more ranking time in these single runs. Repeat on the same
machine before drawing performance conclusions. Repositories with fewer than
20 candidate files keep the original keyword scoring; the three synthetic
regression cases retain their original MRR of 1.0.
The dataset remains small, manually labeled, and Python-only, so validate this
change on a larger and independently reviewed set before treating it as a
general ranking improvement.

The runner verifies the pinned checkout and fails if a labeled file is missing
or ignored, to help catch stale or invalid labels. Use the
[example manifest](real_cases.example.json) as a schema template for new cases.

For an answer-quality study, keep a separate evaluation set with fixed prompts,
model versions, answer rubrics, and disclosed API costs. This selection runner
does not claim to measure LLM answer quality.
