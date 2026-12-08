"""Compensation fixture paths."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _restore_mutable_dirs(_owner, template_root: Path, work_root: Path) -> None:
    """Fast per-probe restoration of mutable directories (seeds work_root from template_root on first use)."""
    if not (work_root / "AGENTS.md").is_file():
        _owner.shutil.copytree(template_root, work_root, dirs_exist_ok=True)
        return
    (work_root / "docs/workflows/story-5-11-post-edit-marker.md").unlink(missing_ok=True)
    for rel in (
        "docs/planning/b-route",
        ".taskmaster/tasks",
        "logs",
        "_bmad-output/implementation-artifacts/b-route",
    ):
        dst = work_root / rel
        if dst.exists():
            _owner.shutil.rmtree(dst)
        src = template_root / rel
        if src.exists():
            _owner.shutil.copytree(src, dst)


def _switch_compensates_relation(_owner, iso: Path, prior_op_id: str) -> dict[str, Any]:
    """Derive exact compensates relation from journal envelope or committed formal receipt."""
    op_rel = _owner.journal._operation_ref(prior_op_id)
    if (iso / op_rel).is_file():
        prior_op = _owner.journal.read_operation(iso, operation_id=prior_op_id)
        return _owner.default_switch._relation_for(prior_op)
    commit_rel = f"docs/planning/b-route/commits/{prior_op_id}.json"
    commit_raw, commit_doc = _owner._read_json(iso, commit_rel)
    assert commit_raw is not None and isinstance(commit_doc, dict)
    return {
        "operation_id": prior_op_id,
        "frozen_digest": commit_doc["operation_digest"],
        "request_raw_digest": _owner.codec.raw_digest(commit_raw),
        "effects_digest": _owner.codec.canonical_digest(commit_doc["targets"]),
    }
