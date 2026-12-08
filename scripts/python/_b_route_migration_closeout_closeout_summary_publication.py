"""Closeout summary publication."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def write_migration_closeout_summary(_owner, root: Path | str) -> tuple[Path, dict[str, Any]]:
    """Explicitly write deterministic docs/planning/b-route/migration-closeout.v1.json (only under --write-summary)."""
    root_path = _owner.observability._validate_root(root)
    state = _owner._collect_live_closeout_state(root_path)
    if not state["snapshot_present"]:
        _owner._fail(
            _owner.codec.ReasonCode.FILE_NOT_FOUND,
            "existing frozen-A protection snapshot before --write-summary",
            _owner.SNAPSHOT_REL,
            entity_id=_owner.SNAPSHOT_REL,
            resume_ref=_owner.SNAPSHOT_REL,
            stage=_owner.codec.Stage.PATH,
        )
    summary = _owner._build_summary_from_state(state)
    live_checks, diags, _ = _owner._verify_live_reconciliation(
        root_path, state, summary, verify_committed_summary=False,
    )
    if not all(live_checks.values()):
        if diags:
            first = diags[0]
            raise _owner.codec.CodecError(_owner.codec.Diagnostic(
                _owner.codec.ReasonCode(first["reason_code"]),
                _owner.codec.Stage(first["stage"]),
                first.get("entity_id"),
                first.get("expected"),
                first.get("actual"),
                first.get("resume_ref"),
            ))
        _owner._fail(_owner.codec.ReasonCode.CONFLICT, "all live reconciliation checks passing before --write-summary", live_checks)
    target = _owner.journal._operation_path(root_path, _owner.CLOSEOUT_SUMMARY_PATH)
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        _owner.observability._check_ancestors_no_reparse(root_path, target)
        tmp = target.with_name(target.name + ".tmp")
        _owner.inventory.no_reparse(tmp)
    except ValueError as exc:
        _owner._fail(
            _owner.codec.ReasonCode.UNSAFE_PATH,
            "non-reparse summary target path",
            str(exc)[:200],
            entity_id=_owner.CLOSEOUT_SUMMARY_PATH,
            resume_ref=_owner.CLOSEOUT_SUMMARY_PATH,
            stage=_owner.codec.Stage.PATH,
        )
    data = (_owner.json.dumps(summary, ensure_ascii=True, allow_nan=False, indent=2, sort_keys=False) + "\n").encode("utf-8")
    with open(tmp, "wb") as handle:
        handle.write(data)
        handle.flush()
        _owner.os.fsync(handle.fileno())
    _owner.os.replace(tmp, target)
    return target, summary


def _strip_snapshot_only_fields(_owner, summary_doc: dict[str, Any]) -> dict[str, Any]:
    """Strip only the gitignored snapshot.json-dependent runtime fields for clean-clone tracked comparison."""
    cleaned = _owner.deepcopy(summary_doc)
    cleaned.pop("live_a_exit_eligibility", None)
    handoff = cleaned.get("a_exit_and_revocation_handoff")
    if isinstance(handoff, dict):
        for key in (
            "live_a_exit_eligibility",
            "snapshot_present_in_workspace",
            "expected_frozen_a_count",
            "active_a_count",
            "historical_evidence_not_proven_count",
        ):
            handoff.pop(key, None)
    return cleaned
