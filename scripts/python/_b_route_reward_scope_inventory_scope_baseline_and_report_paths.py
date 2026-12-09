"""Scope baseline and report paths."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def build_committed_baseline(_owner, inventory_payload: dict[str, Any]) -> dict[str, Any]:
    """Extract the minimal EOL-invariant versioned governance baseline (no volatile fields)."""
    committed_gap_map = _owner.copy.deepcopy(inventory_payload["reuse_gap_map"])
    committed_gap_map["tracked_file_digests"] = [
        {
            "path": item["path"],
            "normalized_digest": item["normalized_digest"],
        }
        for item in committed_gap_map.get("tracked_file_digests", [])
    ]
    body = {
        "schema_version": _owner.SCHEMA_VERSION,
        "story_key": _owner.STORY_KEY_ID,
        "source_set_audit": _owner.copy.deepcopy(inventory_payload["source_set_audit"]),
        "reuse_gap_map": committed_gap_map,
        "replacement_boundary": _owner.copy.deepcopy(inventory_payload["replacement_boundary"]),
        "scope_guardrails": _owner.copy.deepcopy(inventory_payload["scope_guardrails"]),
        "pre_task_proof": _owner.copy.deepcopy(inventory_payload["pre_task_proof"]),
        "contract_reuse_audit": _owner.copy.deepcopy(inventory_payload["contract_reuse_audit"]),
        "invariants": dict(_owner.INVARIANTS),
    }
    return {
        **body,
        "content_digest": _owner.codec.canonical_digest(body),
    }


def validate_scope_report_path(_owner, root: Path | str, report_rel: Any) -> tuple[Path, str, Path]:
    """Validate non-reserved logs/**/*.json report path with ancestor no_reparse and no overwrite."""
    return _owner.alignment.validate_alignment_report_path(root, report_rel)


def write_scope_report(_owner, root: Path | str, report_rel: str, payload: dict[str, Any]) -> Path:
    """Atomically write an exclusive JSON report under non-reserved logs/**/*.json."""
    return _owner.alignment.write_alignment_report(root, report_rel, payload)
