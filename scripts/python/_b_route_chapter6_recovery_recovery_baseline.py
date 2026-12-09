"""Chapter6 recovery recovery baseline."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def load_run_recovery_baseline(_owner, root_path: Path, run_dir: Path | None) -> dict[str, Any] | None:
    """Load frozen recovery-input-set.json strictly (fail-closed on corrupt file) or gate event fallback."""
    if run_dir is None or not run_dir.is_dir():
        return None
    frozen_file = run_dir / _owner.RECOVERY_INPUT_SET_FILENAME
    frozen_rel = _owner._repo_rel(root_path, frozen_file)
    if _owner.os.path.lexists(frozen_file):
        try:
            _owner.inventory.no_reparse(frozen_file)
            if not frozen_file.is_file():
                return {"_corrupt": True, "_path": frozen_rel, "_error": "not_a_regular_file"}
            doc = _owner.codec.strict_json_loads(frozen_file.read_bytes())
        except (_owner.codec.CodecError, OSError, ValueError) as exc:
            return {"_corrupt": True, "_path": frozen_rel, "_error": f"{type(exc).__name__}: {exc}"}
        if not isinstance(doc, dict):
            return {"_corrupt": True, "_path": frozen_rel, "_error": "root_not_object"}
        if doc.get("schema_version") != _owner.RECOVERY_INPUT_SET_SCHEMA:
            return {"_corrupt": True, "_path": frozen_rel, "_error": f"invalid_schema_version:{doc.get('schema_version')}"}
        raw_digest = doc.get("input_set_digest")
        if not isinstance(raw_digest, str) or _owner.ch6_gate._DIGEST_RE.fullmatch(raw_digest) is None:
            return {"_corrupt": True, "_path": frozen_rel, "_error": "missing_or_invalid_input_set_digest"}
        return {**doc, "_path": frozen_rel}
    for ev_name in ("chapter6-gate-events.jsonl", "b_route_gate_events.jsonl"):
        rows = _owner._safe_read_jsonl(run_dir / ev_name)
        for row in reversed(rows):
            if row.get("input_set_digest"):
                return {
                    "schema_version": _owner.RECOVERY_INPUT_SET_SCHEMA,
                    "task_id": row.get("task_id"),
                    "input_set_digest": row.get("input_set_digest"),
                    "applicable_set_digest": row.get("applicable_set_digest"),
                    "scope_ids": list(row.get("scope_ids") or []),
                    "binding_revisions": dict(row.get("binding_revisions") or {}),
                    "plan_ids": list(row.get("plan_ids") or []),
                    "recovery_epoch": row.get("recovery_epoch"),
                    "_path": _owner._repo_rel(root_path, run_dir / ev_name),
                }
    return None


def _compare_run_baseline_to_live(
    _owner, *, tid: int, run_baseline: dict[str, Any], gate_res: dict[str, Any],
    live_iset: dict[str, Any] | None,
) -> dict[str, Any]:
    """Compare a prior run's frozen InputSet baseline strictly against live gate/InputSet state."""
    entity_id = str(tid)
    base_digest = run_baseline.get("input_set_digest") or None
    live_digest = gate_res.get("input_set_digest") or None
    base_app = run_baseline.get("applicable_set_digest") or None
    live_app = gate_res.get("applicable_set_digest") or None
    base_scopes = sorted(str(s) for s in list(run_baseline.get("scope_ids") or []) if s)
    live_scopes = sorted(str(s) for s in list(gate_res.get("scope_ids") or []) if s)
    base_bindings = run_baseline.get("binding_revisions") if isinstance(run_baseline.get("binding_revisions"), dict) else {}
    live_bindings = _owner._extract_binding_revisions(gate_res)
    base_ref = str(run_baseline.get("_path") or _owner.RECOVERY_INPUT_SET_FILENAME)

    digest_mismatch = (base_digest != live_digest)
    app_mismatch = (base_app != live_app)
    scope_mismatch = (base_scopes != live_scopes)
    binding_mismatch = (base_bindings != live_bindings)

    if not (digest_mismatch or app_mismatch or scope_mismatch or binding_mismatch):
        return {
            "ok": True,
            "reason_code": _owner.codec.ReasonCode.OK.value,
            "reason": "baseline_matches_live",
            "return_stage": None,
            "diagnostics": [],
        }

    diags: list[dict[str, Any]] = []
    rstage: str | None = None
    if isinstance(run_baseline.get("input_set_snapshot"), dict) and isinstance(live_iset, dict):
        cmp_res = _owner.input_set.compare_input_sets(run_baseline["input_set_snapshot"], live_iset)
        diags = list(cmp_res.get("diagnostics") or [])
        rstage = cmp_res.get("return_stage")

    if not rstage:
        if app_mismatch or scope_mismatch or (set(base_bindings) != set(live_bindings)):
            rstage = "3C"
        elif binding_mismatch:
            rstage = "4"
        else:
            rstage = "5"

    if not diags:
        diags = [
            _owner._diag(
                _owner.codec.ReasonCode.INPUT_STALE,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id=entity_id,
                expected={
                    "input_set_digest": base_digest,
                    "applicable_set_digest": base_app,
                    "scope_ids": base_scopes,
                    "binding_revisions": base_bindings,
                    "return_stage": rstage,
                },
                actual={
                    "input_set_digest": live_digest,
                    "applicable_set_digest": live_app,
                    "scope_ids": live_scopes,
                    "binding_revisions": live_bindings,
                    "return_stage": rstage,
                },
                resume_ref=base_ref,
            )
        ]

    reason_code = str(diags[0].get("reason_code") or _owner.codec.ReasonCode.INPUT_STALE.value)
    return {
        "ok": False,
        "reason_code": reason_code,
        "reason": "run_baseline_input_set_drifted",
        "return_stage": rstage,
        "diagnostics": diags,
    }
