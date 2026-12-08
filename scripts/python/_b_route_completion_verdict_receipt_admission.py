"""Completion verdict receipt admission."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import _b_route_completion_verdict_receipt_test_entries as _receipt_test_entries


def _validate_completion_receipt_header(_owner, doc, rel):
    if _owner.evidence_reuse.is_planning_adoption_payload(doc):
        raise _owner._err(
            _owner.codec.ReasonCode.SCHEMA_MISMATCH,
            _owner.codec.Stage.SCHEMA,
            rel,
            _owner.scope_runner.RECEIPT_SCHEMA,
            doc.get("schema_version"),
            rel,
        )
    if doc.get("schema_version") != _owner.scope_runner.RECEIPT_SCHEMA:
        raise _owner._err(
            _owner.codec.ReasonCode.UNKNOWN_SCHEMA,
            _owner.codec.Stage.SCHEMA,
            rel,
            _owner.scope_runner.RECEIPT_SCHEMA,
            doc.get("schema_version"),
            rel,
        )
    if not _owner.evidence_reuse.verify_receipt_seal(doc):
        raise _owner._err(
            _owner.codec.ReasonCode.DIGEST_MISMATCH,
            _owner.codec.Stage.CONTENT,
            rel,
            "valid sealed coverage-receipt.json receipt_id",
            doc.get("receipt_id"),
            rel,
        )

    if doc.get("mode") != "run":
        raise _owner._err(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            rel,
            "mode == 'run'",
            doc.get("mode"),
            rel,
        )


def _validate_completion_receipt_scope(_owner, doc, rel, scope):
    if scope is not None:
        if doc.get("scope_id") != scope.get("scope_id"):
            raise _owner._err(
                _owner.codec.ReasonCode.INPUT_STALE,
                _owner.codec.Stage.CONTENT,
                rel,
                scope.get("scope_id"),
                doc.get("scope_id"),
                rel,
            )
        if doc.get("input_set_digest") != scope.get("input_set_digest"):
            raise _owner._err(
                _owner.codec.ReasonCode.INPUT_STALE,
                _owner.codec.Stage.CONTENT,
                rel,
                scope.get("input_set_digest"),
                doc.get("input_set_digest"),
                rel,
            )

    drift = doc.get("drift")
    if isinstance(drift, dict):
        if drift.get("drift_detected") is True or drift.get("post_run_valid") is False:
            raise _owner._err(
                _owner.codec.ReasonCode.INPUT_STALE,
                _owner.codec.Stage.CONTENT,
                rel,
                {"drift_detected": False, "post_run_valid": True},
                drift,
                rel,
            )

    iso = doc.get("state_isolation")
    if isinstance(iso, dict) and iso.get("pollution_detected") is True:
        raise _owner._err(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            rel,
            {"pollution_detected": False},
            iso.get("polluted_tests"),
            rel,
        )

    snap_digest = doc.get("snapshot_digest")
    if type(snap_digest) is not str or not _owner._SNAPSHOT_DIGEST_RE.fullmatch(snap_digest):
        raise _owner._err(
            _owner.codec.ReasonCode.INVALID_DIGEST,
            _owner.codec.Stage.CONTENT,
            rel,
            "64-hex or sha256:<64-hex> snapshot_digest",
            snap_digest,
            rel,
        )
    return snap_digest


def _validate_receipt_snapshot_manifest(_owner, root, file_path, rel, snap_digest):
    run_dir = file_path.parent
    input_manifest_rel = (run_dir / "input-manifest.json").relative_to(root.resolve()).as_posix()
    im_doc, _, _ = _owner._load_strict_json(root, input_manifest_rel, label="input_manifest", allow_logs=True)
    im_snap = im_doc.get("snapshot_digest")
    if type(im_snap) is not str or not _owner._SNAPSHOT_DIGEST_RE.fullmatch(im_snap):
        raise _owner._err(
            _owner.codec.ReasonCode.INVALID_DIGEST,
            _owner.codec.Stage.CONTENT,
            input_manifest_rel,
            "64-hex or sha256:<64-hex> snapshot_digest in input-manifest.json",
            im_snap,
            rel,
        )
    if _owner._raw_hex(im_snap) != _owner._raw_hex(snap_digest):
        raise _owner._err(
            _owner.codec.ReasonCode.DIGEST_MISMATCH,
            _owner.codec.Stage.CONTENT,
            input_manifest_rel,
            snap_digest,
            im_snap,
            rel,
        )
    return run_dir, im_doc


def _load_and_verify_receipt(
    _owner, root: Path, raw_receipt: Any, *, scope: dict[str, Any] | None,
    manifest_tests: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    target, rel = _owner._normalize_repo_path(root, raw_receipt, label="receipt", allow_logs=True)
    if target.is_dir():
        target = target / "coverage-receipt.json"
        rel = rel.rstrip("/") + "/coverage-receipt.json"
        _owner._check_no_reparse_chain(target, root, rel)
    doc, file_path, rel = _owner._load_strict_json(root, rel, label="coverage_receipt", allow_logs=True)
    _validate_completion_receipt_header(_owner, doc, rel)
    snap_digest = _validate_completion_receipt_scope(_owner, doc, rel, scope)
    run_dir, im_doc = _validate_receipt_snapshot_manifest(_owner, root, file_path, rel, snap_digest)
    raw_reverified_tests, failed_tests, skipped_tests, any_step_protocol_fixture = _receipt_test_entries._reverify_coverage_receipt_entries(_owner,
        root, run_dir, doc, manifest_tests, rel,
    )

    env = doc.get("environment") if isinstance(doc.get("environment"), dict) else {}
    protocol_fixture_only = (
        env.get("protocol_fixture_only") is True
        or str(env.get("evidence_authenticity") or "").strip().lower() == "protocol_fixture"
        or any_step_protocol_fixture
    )
    automated_scope_passed = (
        doc.get("automated_scope_passed") is True
        and not failed_tests
        and not skipped_tests
    )
    return {
        "path": rel,
        "run_dir": run_dir,
        "doc": doc,
        "snapshot_digest": snap_digest,
        "source_revision": doc.get("source_revision"),
        "workspace_dirty": bool(doc.get("workspace_dirty")),
        "protocol_fixture_only": protocol_fixture_only,
        "automated_scope_passed": automated_scope_passed,
        "runtime_verified": (doc.get("runtime_verified") is True) and not protocol_fixture_only,
        "reverified_tests": raw_reverified_tests,
        "failed_tests": failed_tests,
        "skipped_tests": skipped_tests,
        "not_run": list(doc.get("not_run") or []),
        "manual_obligations": list(doc.get("manual_obligations") or []),
    }


def _check_cross_snapshot_consistency(_owner, loaded_receipts: list[dict[str, Any]]) -> tuple[str | None, str | None, bool | None]:
    if not loaded_receipts:
        return None, None, None
    first = loaded_receipts[0]
    snap = first["snapshot_digest"]
    rev = first["source_revision"]
    dirty = first["workspace_dirty"]
    for other in loaded_receipts[1:]:
        if (
            _owner._raw_hex(other["snapshot_digest"]) != _owner._raw_hex(snap)
            or other["source_revision"] != rev
            or other["workspace_dirty"] != dirty
        ):
            raise _owner._err(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.CONTENT,
                other["path"],
                {"snapshot_digest": snap, "source_revision": rev, "workspace_dirty": dirty},
                {
                    "reason": "cross_snapshot_report_splicing_forbidden",
                    "snapshot_digest": other["snapshot_digest"],
                    "source_revision": other["source_revision"],
                    "workspace_dirty": other["workspace_dirty"],
                },
                other["path"],
            )
    return snap, rev, dirty
