"""Context snapshotting (versioned, reproducible context builds)."""

from __future__ import annotations

import json
import time
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from ctxeng.models import Context


@dataclass(frozen=True)
class SnapshotManifest:
    snapshot_id: str
    created_at: str
    root: str
    model: str
    fmt: str
    query: str
    total_tokens: int
    included_paths: list[str]
    metadata: dict[str, Any]


def snapshot_dir(root: Path) -> Path:
    return root / ".ctxeng" / "snapshots"


def write_snapshot(root: Path, ctx: Context, *, fmt: str, snapshot_id: str | None = None) -> Path:
    root = root.resolve()
    sid = snapshot_id or uuid.uuid4().hex
    out_dir = snapshot_dir(root) / sid
    out_dir.mkdir(parents=True, exist_ok=True)

    rendered = ctx.to_string(fmt)
    (out_dir / "context.txt").write_text(rendered, encoding="utf-8")
    (out_dir / "context.json").write_text(ctx.to_string("json"), encoding="utf-8")

    manifest = SnapshotManifest(
        snapshot_id=sid,
        created_at=time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime()),
        root=str(root),
        model=str(ctx.metadata.get("model", "")),
        fmt=fmt,
        query=ctx.query,
        total_tokens=ctx.total_tokens,
        included_paths=[f.path.as_posix() for f in ctx.files],
        metadata=dict(ctx.metadata),
    )
    (out_dir / "manifest.json").write_text(json.dumps(asdict(manifest), indent=2), encoding="utf-8")
    return out_dir


def list_snapshots(root: Path) -> list[Path]:
    base = snapshot_dir(root.resolve())
    if not base.is_dir():
        return []
    return sorted([p for p in base.iterdir() if p.is_dir()], key=lambda p: p.name, reverse=True)


def diff_snapshots(root: Path, before: str | Path, after: str | Path) -> dict[str, Any]:
    """Compare two snapshots by included paths, file contents, scores, and token totals."""
    def resolve(value: str | Path) -> Path:
        candidate = Path(value)
        if not candidate.is_absolute():
            direct = root.resolve() / candidate
            candidate = direct if direct.exists() else snapshot_dir(root.resolve()) / candidate
        if candidate.is_file() and candidate.name == "manifest.json":
            candidate = candidate.parent
        if not (candidate / "manifest.json").is_file():
            raise FileNotFoundError(f"Snapshot manifest not found: {candidate / 'manifest.json'}")
        return candidate

    def load(directory: Path) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
        manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
        context_path = directory / "context.json"
        context = json.loads(context_path.read_text(encoding="utf-8")) if context_path.is_file() else {}
        files = {
            str(item["path"]).replace("\\", "/"): item
            for item in context.get("files", [])
            if isinstance(item, dict) and "path" in item
        }
        if not files:
            files = {str(path).replace("\\", "/"): {} for path in manifest.get("included_paths", [])}
        return manifest, files

    before_dir = resolve(before)
    after_dir = resolve(after)
    before_manifest, before_files = load(before_dir)
    after_manifest, after_files = load(after_dir)
    before_paths = set(before_files)
    after_paths = set(after_files)
    modified = []
    for path in sorted(before_paths & after_paths):
        old = before_files[path]
        new = after_files[path]
        if "content" in old and "content" in new and old["content"] != new["content"]:
            modified.append(
                {
                    "path": path,
                    "before_score": old.get("relevance_score"),
                    "after_score": new.get("relevance_score"),
                }
            )

    return {
        "before": before_manifest,
        "after": after_manifest,
        "added": sorted(after_paths - before_paths),
        "removed": sorted(before_paths - after_paths),
        "modified": modified,
        "token_delta": int(after_manifest.get("total_tokens", 0)) - int(before_manifest.get("total_tokens", 0)),
    }

