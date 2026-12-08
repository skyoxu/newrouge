"""Completion verdict verdict scope inputs."""

from __future__ import annotations

from typing import Any


def _observe_completion_scope_manifest(_owner, root_path, norm_scope_arg, norm_manifest_arg, handoff_doc, norm_handoff_arg, payload):
    scope_doc: dict[str, Any] | None = None
    scope_rel: str | None = None
    if norm_scope_arg is not None:
        scope_doc, scope_rel = _owner._load_and_verify_scope(root_path, norm_scope_arg)
        payload["verification_scope_path"] = scope_rel
        payload["scope_id"] = scope_doc.get("scope_id")
        payload["input_set_digest"] = scope_doc.get("input_set_digest")

    # Cross-check handoff scope_id against loaded VerificationScope
    if isinstance(handoff_doc, dict) and isinstance(handoff_doc.get("b_route_verification_scope"), dict) and scope_doc is not None:
        h_sid = handoff_doc["b_route_verification_scope"].get("scope_id")
        if h_sid and h_sid != scope_doc.get("scope_id"):
            raise _owner._err(
                _owner.codec.ReasonCode.INPUT_STALE,
                _owner.codec.Stage.CONTENT,
                norm_handoff_arg or scope_rel,
                scope_doc.get("scope_id"),
                h_sid,
                scope_rel,
            )

    # Load & validate MVG manifest if provided
    manifest_doc: dict[str, Any] | None = None
    manifest_rel: str | None = None
    manifest_sha: str | None = None
    if norm_manifest_arg is not None:
        manifest_doc, manifest_rel, manifest_sha = _owner._load_and_verify_manifest(root_path, norm_manifest_arg)
        payload["manifest_path"] = manifest_rel

    manifest_tests: dict[str, dict[str, Any]] = {}
    if isinstance(manifest_doc, dict):
        for t in manifest_doc.get("tests") or []:
            if isinstance(t, dict) and isinstance(t.get("id"), str):
                manifest_tests[t["id"]] = t
    return scope_doc, manifest_doc, manifest_rel, manifest_sha, manifest_tests


def _record_completion_codec_failure(_owner, err, payload, root_path, events_target, started):
    d = err.diagnostic.to_dict()
    payload["ok"] = False
    payload["verdict_status"] = "blocked"
    payload["reason_code"] = d["reason_code"]
    actual = d.get("actual")
    if isinstance(actual, dict) and actual.get("reason") == "cross_snapshot_report_splicing_forbidden":
        payload["reason"] = "cross_snapshot_report_splicing_forbidden"
        payload["cross_snapshot_splicing_detected"] = True
    else:
        payload["reason"] = f"blocked:{d['reason_code']}"
    payload["diagnostics"] = [d]
    payload["flow_completed"] = False
    payload["cumulative_full_mvg_completed"] = False
    payload["milestone_completed"] = False
    payload["runtime_verified"] = False
    return _owner._finalize_verdict(root_path, payload, None, events_target, started)
