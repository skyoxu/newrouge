"""Chapter6 recovery recovery report."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def write_recovery_input_set(
    _owner, root: Path | str, out_dir: Path | str, recovery_result: dict[str, Any], *,
    input_set_snapshot: dict[str, Any] | None,
) -> Path:
    """Persist frozen recovery-input-set.json in out_dir during explicit recovery execution (never in recommendation-only)."""
    root_path = Path(root).resolve()
    out_path = Path(out_dir).resolve()
    out_path.mkdir(parents=True, exist_ok=True)
    reg_ok, reg_val, _ = _owner._read_mvg_recovery_registry_readonly(root_path)
    live_epoch = int((reg_val or {}).get("epoch") or 0) if reg_ok else 0
    fp = _owner._product_tree_fingerprint(root_path)
    plan_ids = sorted(
        {
            str(ref.get("entity_id") or ref.get("plan_id") or "").strip()
            for ref in (recovery_result.get("plan_refs") or [])
            if isinstance(ref, dict) and str(ref.get("entity_id") or ref.get("plan_id") or "").strip()
        }
    )
    payload = {
        "schema_version": _owner.RECOVERY_INPUT_SET_SCHEMA,
        "task_id": recovery_result.get("task_id"),
        "route": recovery_result.get("route"),
        "input_set_digest": recovery_result.get("input_set_digest"),
        "applicable_set_digest": recovery_result.get("applicable_set_digest"),
        "scope_ids": sorted(str(s) for s in list(recovery_result.get("scope_ids") or []) if s),
        "plan_ids": plan_ids,
        "binding_revisions": _owner.deepcopy(recovery_result.get("binding_revisions") or _owner._extract_binding_revisions(recovery_result.get("gate_result"))),
        "recovery_epoch": live_epoch,
        "product_tree_digest": fp["digest"],
        "requires_chapter6_reverification": bool(recovery_result.get("requires_chapter6_reverification")),
        "input_set_snapshot": _owner.deepcopy(input_set_snapshot) if isinstance(input_set_snapshot, dict) else None,
        **_owner.INVARIANT_FLAGS,
    }
    target = out_path / _owner.RECOVERY_INPUT_SET_FILENAME
    _owner.ch6_gate._atomic_write_json(target, payload)
    return target


def format_recovery_block_message(_owner, consumer: str, res: dict[str, Any]) -> str:
    rc = str(res.get("reason_code") or "conflict")
    rsn = str(res.get("reason") or "blocked")
    rstage = str(res.get("return_stage") or "5")
    rref = str(res.get("resume_ref") or "n/a")
    return (
        f"[{consumer}] BLOCKED by b-route-chapter6-recovery: "
        f"reason_code={rc} reason={rsn} return_stage={rstage} resume_ref={rref}"
    )
