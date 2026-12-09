"""Exit recovery evidence."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _complete_recovery_and_migration_checks(_owner, digests, issues, root, diagnostics):
    ev_raw, ev_doc, ev_err = _owner._safe_read_json(root, _owner.REWARD_DUAL_PATH_EVIDENCE_PATH)
    digests[_owner.REWARD_DUAL_PATH_EVIDENCE_PATH] = _owner.codec.raw_digest(ev_raw) if ev_raw is not None else None
    if ev_err is not None or not isinstance(ev_doc, dict):
        issues.append("story_5_7_evidence_missing_or_corrupt")
        diagnostics.append(ev_err or _owner._diag(
            _owner.codec.ReasonCode.IDENTITY_UNPROVABLE,
            _owner.codec.Stage.SCHEMA,
            _owner.REWARD_DUAL_PATH_EVIDENCE_PATH,
            "readable Story 5.7 reward-dual-path-evidence.v1.json",
            "missing_or_invalid",
            _owner.REWARD_DUAL_PATH_EVIDENCE_PATH,
        ))
    else:
        env_snap = ev_doc.get("environment_and_snapshot")
        if not isinstance(env_snap, dict) or env_snap.get("protocol_fixture_only") is not False:
            issues.append("story_5_7_protocol_fixture_rejected")
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.BUNDLE,
                _owner.REWARD_DUAL_PATH_EVIDENCE_PATH,
                {"protocol_fixture_only": False},
                env_snap,
                _owner.REWARD_DUAL_PATH_EVIDENCE_PATH,
            ))

    sw_raw, sw_doc, sw_err = _owner._safe_read_json(root, _owner.SWITCH_RECORD_PATH)
    digests[_owner.SWITCH_RECORD_PATH] = _owner.codec.raw_digest(sw_raw) if sw_raw is not None else None
    if sw_err is not None or not isinstance(sw_doc, dict):
        issues.append("story_5_8_switch_record_missing_or_corrupt")
        diagnostics.append(sw_err or _owner._diag(
            _owner.codec.ReasonCode.IDENTITY_UNPROVABLE,
            _owner.codec.Stage.SCHEMA,
            _owner.SWITCH_RECORD_PATH,
            "readable Story 5.8 default-switch-record.v1.json",
            "missing_or_invalid",
            _owner.SWITCH_RECORD_PATH,
        ))
    else:
        reh = sw_doc.get("rehearsal")
        if not isinstance(reh, dict) or reh.get("isolated_compensation_verified") is not True:
            issues.append("story_5_8_compensation_rehearsal_unproven")
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.IDENTITY_UNPROVABLE,
                _owner.codec.Stage.BUNDLE,
                _owner.SWITCH_RECORD_PATH,
                {"isolated_compensation_verified": True},
                reh,
                _owner.SWITCH_RECORD_PATH,
            ))

    return {
        "ok": len(issues) == 0,
        "issues": issues,
        "digests": digests,
    }, digests


def _check_recovery_and_migration_proofs(_owner, root: Path, diagnostics: list[dict[str, Any]]) -> tuple[dict[str, Any], dict[str, str | None]]:
    """Verify recovery, ADR-0040, Story 4.10, Story 5.7, and Story 5.8 counterexample/compensation proofs."""
    digests: dict[str, str | None] = {}
    issues: list[str] = []

    adr_raw, adr_err = _owner._safe_read_bytes(root, _owner.ADR_0040_PATH)
    digests[_owner.ADR_0040_PATH] = _owner.codec.raw_digest(adr_raw) if adr_raw is not None else None
    if adr_err is not None or adr_raw is None:
        issues.append("adr_0040_missing")
        diagnostics.append(adr_err or _owner._diag(
            _owner.codec.ReasonCode.FILE_NOT_FOUND,
            _owner.codec.Stage.PATH,
            _owner.ADR_0040_PATH,
            "readable ADR-0040 authority document",
            "missing",
            _owner.ADR_0040_PATH,
        ))

    e2e_raw, e2e_err = _owner._safe_read_bytes(root, _owner.E2E_MATRIX_MODULE_PATH)
    digests[_owner.E2E_MATRIX_MODULE_PATH] = _owner.codec.raw_digest(e2e_raw) if e2e_raw is not None else None
    if e2e_err is not None or e2e_raw is None:
        issues.append("story_4_10_recovery_module_missing")
        diagnostics.append(e2e_err or _owner._diag(
            _owner.codec.ReasonCode.FILE_NOT_FOUND,
            _owner.codec.Stage.PATH,
            _owner.E2E_MATRIX_MODULE_PATH,
            "readable Story 4.10 E2E Windows fault/recovery module",
            "missing",
            _owner.E2E_MATRIX_MODULE_PATH,
        ))

    return _complete_recovery_and_migration_checks(_owner, digests, issues, root, diagnostics)
