# Contributing

Contributions are welcome. Before opening a pull request, read the repository's [contribution guide](https://github.com/Sayeem3051/python-context-engineer/blob/main/CONTRIBUTING.md) for setup, style, tests, and review expectations.

## Preview the documentation

```bash
python -m pip install -r docs/requirements.txt
mkdocs serve
```

Open the local URL printed by MkDocs to preview changes with search and navigation enabled. To check the production build, run `mkdocs build --strict`.

The Documentation workflow builds the site for pull requests. A push to `main` publishes it to GitHub Pages. The repository's **Settings → Pages → Build and deployment** source must be set to **GitHub Actions** for the first deployment.

For changes to file selection, ranking, retrieval, or token budgeting, include a small reproducible example or benchmark case when practical. Documentation improvements should include commands that match the current CLI and configuration.

Browse [open issues](https://github.com/Sayeem3051/python-context-engineer/issues) for bugs and feature requests. Please comment on an issue before starting a substantial change so the intended behavior can be discussed.
