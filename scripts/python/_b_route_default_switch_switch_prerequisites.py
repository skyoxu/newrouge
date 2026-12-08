"""Switch prerequisites."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _verify_pre_switch_align_and_e2e(_owner, root_path, diagnostics, include_alignment_probes):
    align_report = _owner.alignment.audit_b_route_consumer_alignment(
        root_path,
        probe_temp_contracts=include_alignment_probes,
    )
    align_ok = bool(align_report.get("ok"))
    if not align_ok:
        for d in align_report.get("diagnostics") or []:
            diagnostics.append(d)
        if not align_report.get("diagnostics"):
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.BUNDLE,
                "story_4_9_consumer_alignment",
                "Story 4.9 consumer alignment audit ok=True",
                align_report.get("status"),
                "docs/workflows/b-route-consumer-alignment.md",
            ))

    # 2. Story 4.10 E2E Windows fault & recovery readiness
    e2e_locators: list[dict[str, _owner.Any]] = []
    e2e_ok = True
    for rel in _owner.E2E_PREREQ_FILES:
        try:
            raw = _owner._read_bytes(root_path, rel)
            assert raw is not None
            e2e_locators.append({"path": rel, "exists": True, "raw_digest": _owner.codec.raw_digest(raw)})
        except (OSError, ValueError, _owner.codec.CodecError) as exc:
            e2e_ok = False
            e2e_locators.append({"path": rel, "exists": False, "raw_digest": None})
            diagnostics.append(_owner._diag(
                exc.diagnostic.reason_code if isinstance(exc, _owner.codec.CodecError) else _owner.codec.ReasonCode.FILE_NOT_FOUND,
                _owner.codec.Stage.PATH,
                rel,
                "existing Story 4.10 E2E Windows fault/recovery deliverable",
                str(exc)[:200],
                rel,
            ))
    return align_ok, e2e_locators, e2e_ok


def _verify_sealed_reward_prerequisite(_owner, root_path, diagnostics):
    ev_raw: bytes | None = None
    ev_doc: dict[str, _owner.Any] | None = None
    try:
        ev_raw, ev_doc = _owner._read_json(root_path, _owner.REWARD_DUAL_PATH_EVIDENCE_PATH)
    except (OSError, ValueError, _owner.codec.CodecError) as exc:
        diagnostics.append(_owner._diag(
            exc.diagnostic.reason_code if isinstance(exc, _owner.codec.CodecError) else _owner.codec.ReasonCode.FILE_NOT_FOUND,
            _owner.codec.Stage.PATH,
            _owner.REWARD_DUAL_PATH_EVIDENCE_PATH,
            "readable committed Story 5.7 reward-dual-path-evidence.v1.json",
            str(exc)[:200],
            _owner.REWARD_DUAL_PATH_EVIDENCE_PATH,
        ))

    dual_report = _owner.dual_path.verify_reward_dual_path_evidence(root_path)
    dual_ok = bool(dual_report.get("ok"))
    if not dual_ok:
        for d in dual_report.get("diagnostics") or []:
            diagnostics.append(d)
    real_runtime_check = _owner._check_real_windows_godot_evidence(ev_doc or {}, diagnostics)
    return dual_ok, real_runtime_check


def _observe_pending_and_governance_preimages(_owner, root_path, diagnostics):
    pending_clear = True
    overlapping_pending: list[str] = []
    try:
        _owner.op_scope._legacy_pending(root_path, None)
        policy_scopes = set(_owner._policy_scope_ids())
        for row in _owner.journal.active_operation_inventory(root_path):
            op_scopes = set((row.get("frozen") or {}).get("scope_ids") or [])
            if op_scopes & policy_scopes:
                overlapping_pending.append(str(row.get("operation_id")))
        if overlapping_pending:
            pending_clear = False
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.PENDING,
                _owner.codec.Stage.BUNDLE,
                "policy:default",
                "zero unresolved overlapping pending operations",
                {"overlapping_operations": overlapping_pending},
                _owner.journal.OPERATION_STORE + "/pending.json",
            ))
    except _owner.codec.CodecError as err:
        pending_clear = False
        diagnostics.append(err.diagnostic.to_dict())

    # 5. Exact current before digests
    before_digests: dict[str, str | None] = {}
    for key, rel in (
        ("policy_raw_digest", _owner.POLICY_PATH),
        ("origins_raw_digest", _owner.ORIGINS_PATH),
        ("catalog_raw_digest", _owner.CATALOG_PATH),
        ("adr_0040_raw_digest", _owner.ADR_0040_PATH),
        ("reward_dual_path_evidence_digest", _owner.REWARD_DUAL_PATH_EVIDENCE_PATH),
    ):
        try:
            raw = _owner._read_bytes(root_path, rel)
            assert raw is not None
            before_digests[key] = _owner.codec.raw_digest(raw)
        except (OSError, ValueError, _owner.codec.CodecError) as exc:
            before_digests[key] = None
            diagnostics.append(_owner._diag(
                exc.diagnostic.reason_code if isinstance(exc, _owner.codec.CodecError) else _owner.codec.ReasonCode.FILE_NOT_FOUND,
                _owner.codec.Stage.PATH,
                rel,
                f"existing readable file {rel}",
                str(exc)[:200],
                rel,
            ))
    return pending_clear, overlapping_pending, before_digests


def _check_real_windows_godot_evidence(_owner, ev_doc: dict[str, Any], diagnostics: list[dict[str, Any]]) -> dict[str, Any]:
    env = ev_doc.get("environment_and_snapshot") if isinstance(ev_doc, dict) else None
    if not isinstance(env, dict):
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.SCHEMA_MISMATCH,
            _owner.codec.Stage.CONTENT,
            _owner.REWARD_DUAL_PATH_EVIDENCE_PATH,
            "environment_and_snapshot object with real Windows + Godot 4.5.1 + .NET runtime evidence",
            type(env).__name__,
            _owner.REWARD_DUAL_PATH_EVIDENCE_PATH,
        ))
        return {"ok": False}

    os_platform = str(env.get("os_platform") or "")
    godot_version = str(env.get("godot_version") or "")
    godot_bin_kind = str(env.get("godot_bin_kind") or "")
    real_runtime = (
        env.get("protocol_fixture_only") is False
        and env.get("evidence_authenticity") == "real_runtime"
        and os_platform.startswith("Windows")
        and env.get("godot_genuine") is True
        and env.get("dotnet_genuine") is True
        and "4.5.1" in godot_version
        and godot_bin_kind == "real_godot"
        and env.get("run1_automated_scope_passed") is True
        and env.get("run1_runtime_verified") is True
        and env.get("run1_challenge_input_passed") is True
        and env.get("run2_automated_scope_passed") is True
        and env.get("run2_runtime_verified") is True
        and env.get("same_snapshot_digest_across_runs") is True
        and env.get("run2_per_test_dirs_isolated") is True
        and env.get("run2_pollution_detected") is False
    )
    if not real_runtime:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            _owner.REWARD_DUAL_PATH_EVIDENCE_PATH,
            "real Windows + Godot 4.5.1 + C# dual-path runtime evidence (not doc/diagram/schema-only or protocol fixture)",
            {
                "protocol_fixture_only": env.get("protocol_fixture_only"),
                "evidence_authenticity": env.get("evidence_authenticity"),
                "os_platform": os_platform,
                "godot_version": godot_version,
                "godot_genuine": env.get("godot_genuine"),
                "dotnet_genuine": env.get("dotnet_genuine"),
            },
            _owner.REWARD_DUAL_PATH_EVIDENCE_PATH,
        ))
    return {
        "ok": real_runtime,
        "os_platform": os_platform,
        "godot_version": godot_version,
        "dotnet_version": env.get("dotnet_version"),
        "protocol_fixture_only": env.get("protocol_fixture_only"),
        "evidence_authenticity": env.get("evidence_authenticity"),
        "run1_id": env.get("run1_id"),
        "run2_id": env.get("run2_id"),
    }


def check_prerequisites(_owner, root: Path | str, *, include_alignment_probes: bool) -> dict[str, Any]:
    """AC-1: Re-verify Stories 4.9, 4.10, 5.7, zero overlapping pending ops, and exact before digests."""
    root_path = _owner.observability._validate_root(root)
    diagnostics: list[dict[str, _owner.Any]] = []

    # 1. Story 4.9 consumer alignment audit
    align_ok, e2e_locators, e2e_ok = _verify_pre_switch_align_and_e2e(
        _owner, root_path, diagnostics, include_alignment_probes,
    )

    # 3. Story 5.7 Windows real-input Reward dual-path evidence
    dual_ok, real_runtime_check = _verify_sealed_reward_prerequisite(_owner, root_path, diagnostics)

    # 4. Zero unresolved overlapping pending operations
    pending_clear, overlapping_pending, before_digests = _observe_pending_and_governance_preimages(
        _owner, root_path, diagnostics,
    )

    ok = (
        len(diagnostics) == 0
        and align_ok
        and e2e_ok
        and dual_ok
        and real_runtime_check.get("ok") is True
        and pending_clear
        and all(v is not None for v in before_digests.values())
    )
    return {
        "ok": ok,
        "consumer_alignment_ok": align_ok,
        "e2e_recovery_ready": e2e_ok,
        "e2e_locators": e2e_locators,
        "reward_dual_path_ok": dual_ok,
        "real_windows_godot_evidence": real_runtime_check,
        "pending_clear": pending_clear,
        "overlapping_pending": overlapping_pending,
        "before_digests": before_digests,
        "diagnostics": diagnostics,
    }
