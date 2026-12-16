# Security and privacy

## Local processing by default

Repository discovery, ranking, redaction, token accounting, and output generation happen locally. The standard `ctx` build workflow does not send repository content to an LLM or another hosted service.

Optional LLM client integrations are called only when you explicitly use them. Semantic retrieval may access local model files and may need to retrieve model files when they are not already available.

## Redaction

Pattern-based redaction is enabled by default and masks common secret and personal-information patterns before token counting, tracing, and rendering. It is a defense-in-depth filter, not a guarantee. Review generated context before sharing, especially if redaction is disabled.

```bash
ctx f "Review authentication" --no-redact
```

Use `--no-redact` only when you understand the contents and destination of the generated output.

## Review generated artifacts

Context output, traces, and snapshots can contain source excerpts, paths, and derived repository metadata. Keep generated artifacts out of commits unless you intend to publish their contents. Configure `.ctxengignore` and path filters to exclude files that should not be scanned.

## Reporting a vulnerability

Do not include credentials or exploit details in a public issue. Use GitHub's private vulnerability reporting for this repository if enabled; otherwise contact the maintainers privately through a verified channel.
