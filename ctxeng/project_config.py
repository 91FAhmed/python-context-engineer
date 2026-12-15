"""Validation and loading for the repository-level ``.ctxeng.yaml`` file."""

from __future__ import annotations

from pathlib import Path
from typing import Any

CONFIG_NAME = ".ctxeng.yaml"
_KEYS = {
    "version", "model", "format", "budget", "max_file_size_kb", "include",
    "exclude", "allow", "deny", "guidance", "gitignore", "redact",
    "import_graph", "import_graph_depth", "scoring",
}
_SCORING_KEYS = {"keyword", "path", "ast", "git", "semantic"}


def load_project_config(root: str | Path, config_path: str | Path | None = None) -> dict[str, Any]:
    """Load and validate a project config. Missing default config means defaults apply."""
    root_path = Path(root).resolve()
    path = Path(config_path) if config_path else root_path / CONFIG_NAME
    if not path.is_absolute():
        path = root_path / path
    if not path.is_file():
        if config_path:
            raise FileNotFoundError(f"ctxeng config file not found: {path}")
        return {}

    try:
        import yaml
    except ImportError as error:
        raise RuntimeError(
            "Reading .ctxeng.yaml requires PyYAML. Reinstall ctxeng or run `pip install PyYAML`."
        ) from error

    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except Exception as error:
        raise ValueError(f"Could not read ctxeng config {path}: {error}") from error
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise ValueError(f"ctxeng config must contain a YAML mapping: {path}")

    unknown = set(data) - _KEYS
    if unknown:
        names = ", ".join(sorted(str(key) for key in unknown))
        raise ValueError(f"Unknown ctxeng config key(s): {names}")
    if type(data.get("version", 1)) is not int or data.get("version", 1) != 1:
        raise ValueError("Unsupported .ctxeng.yaml version; expected version: 1")

    for key in ("include", "exclude", "allow", "deny"):
        value = data.get(key, [])
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            raise ValueError(f"Config `{key}` must be a list of strings")
    for key in ("guidance", "gitignore", "redact", "import_graph"):
        if key in data and not isinstance(data[key], bool):
            raise ValueError(f"Config `{key}` must be true or false")
    for key in ("budget", "max_file_size_kb", "import_graph_depth"):
        if key in data and data[key] is not None:
            value = data[key]
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise ValueError(f"Config `{key}` must be a positive integer")
    if "model" in data and not isinstance(data["model"], str):
        raise ValueError("Config `model` must be a string")
    if "format" in data and (
        not isinstance(data["format"], str)
        or data["format"] not in {"markdown", "xml", "plain", "json"}
    ):
        raise ValueError("Config `format` must be markdown, xml, plain, or json")
    scoring = data.get("scoring", {})
    if not isinstance(scoring, dict) or set(scoring) - _SCORING_KEYS:
        raise ValueError("Config `scoring` must contain only keyword, path, ast, git, and semantic")
    for key, value in scoring.items():
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
            raise ValueError(f"Config scoring `{key}` must be a non-negative number")
    return data
