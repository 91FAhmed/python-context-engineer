# RAG and retrieval

Retrieval augmented generation mode (`--rag`) selects task-relevant chunks from candidate files instead of including all of each selected file. This is useful when source files are large or a repository contains more relevant code than the context budget can hold.

## Quick start

```bash
ctx f "Find where API keys are validated" --rag --rag-max-chunks 12 -o api-key-context.md
```

The result is still a regular context bundle. Review the chosen chunks and their paths before passing it to an assistant.

## Retrieval modes

- **Lexical retrieval** works in the base installation and matches task terms against chunks.
- **Semantic retrieval** uses local embeddings and requires `python -m pip install 'ctxeng[semantic]'`.

Semantic mode may need to load or download the selected embedding model on first use. The default lexical workflow does not call a hosted model service.

## Tuning

The CLI exposes chunk count, chunk size, overlap, surrounding context, and optional embedding settings through `--rag-*` options. Check exact defaults with `ctx f --help`.

Start with default chunking, then adjust `--rag-max-chunks` if context is too broad or too narrow. Use `ctx why QUERY` to understand which files entered retrieval and `ctx p QUERY` to measure the run.

## RAG with imports and skeleton mode

Import-graph expansion can add related files to retrieval. Skeleton mode replaces Python function bodies with structure. When combining these options, inspect the generated context and use a release that includes fixes for preserving multiple chunks and skeletonizing imported Python files.

For a visual and benchmark walkthrough, see [Proof and benchmarks](PROOF.md). Retrieval metrics there describe the bundled synthetic fixtures; they are not guarantees for every repository.
