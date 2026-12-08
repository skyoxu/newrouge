"""Evidence, workspace hygiene, and pre-dispatch ledger helpers for Stage-6b segmented adoption review."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
from typing import Any
import uuid

import _b_route_adoption_review as review
import _b_route_codec as codec
import _b_route_inventory as inventory
from _planning_execution_binding import receipt_from, validate_execution

DISPATCH_LEDGER_SCHEMA = "b-route.segmented-dispatch-ledger.v1"
DISPATCH_INTENT_SCHEMA = "b-route.segmented-dispatch-intent.v1"
NON_REUSABLE_DISPATCH_STATUSES = frozenset({
    "dispatched_unknown", "unknown_timeout", "failed_execution", "interrupted_unknown",
})
_UNVERIFIED_ACTUAL = "unverified_or_unknown_prior_dispatch_preserved"


def atomic_write_bytes(target: Path, payload: bytes) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(f"{target.name}.{uuid.uuid4().hex}.tmp")
    try:
        with tmp.open("xb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        tmp.replace(target)
    finally:
        tmp.unlink(missing_ok=True)


def diag_error(
    reason: codec.ReasonCode, stage: codec.Stage, operation_id: str,
    expected: str, actual: Any, resume_ref: str | None = None,
) -> codec.CodecError:
    return codec.CodecError(codec.Diagnostic(reason, stage, operation_id, expected, actual, resume_ref))


def conflict(operation_id: str, expected: str, actual: Any, resume_ref: str | None = None) -> codec.CodecError:
    return diag_error(codec.ReasonCode.CONFLICT, codec.Stage.TARGET, operation_id, expected, actual, resume_ref)


def no_reparse_tree(path: Path) -> None:
    """Reject any symlink/junction/reparse point anywhere under path."""
    inventory.no_reparse(path)
    if path.is_dir():
        for child in path.iterdir():
            no_reparse_tree(child)


def check_or_clean_workspace(workspace: Path, operation_id: str, seg_rel: str, *, resume: bool) -> None:
    """Validate reparse-free workspace; reject strays when fresh, clean strays on resume."""
    try:
        no_reparse_tree(workspace)
    except ValueError as exc:
        raise conflict(operation_id, "reparse-free prepared segment workspace", str(exc), seg_rel) from exc
    if not workspace.is_dir():
        return
    allowed = {"p.txt", "s.json", "o.json"} if resume else {"p.txt", "s.json"}
    for item in list(workspace.iterdir()):
        if item.name in allowed:
            continue
        if not resume:
            raise conflict(operation_id, "clean prepared segment workspace (only p.txt and s.json)", item.name, seg_rel)
        try:
            no_reparse_tree(item)
        except ValueError as exc:
            raise conflict(operation_id, "reparse-free segment workspace scratch entries", str(exc), seg_rel) from exc
        shutil.rmtree(item) if item.is_dir() else item.unlink(missing_ok=True)


def load_verified_plan(
    root_path: Path, operation_id: str, subject: dict[str, Any], home: str
) -> tuple[str, dict[str, Any]]:
    plan_rel = home + "/segmented-plan.json"
    plan_path = review.path(root_path, plan_rel)
    if not plan_path.is_file():
        raise diag_error(
            codec.ReasonCode.FILE_NOT_FOUND, codec.Stage.PATH, operation_id,
            "prepared segmented adoption plan", plan_rel, plan_rel,
        )
    plan_raw = plan_path.read_bytes()
    plan_doc = codec.strict_json_loads(plan_raw)
    expected_plan = review.build_segmented_adoption_plan(subject)
    if (
        type(plan_doc) is not dict or plan_raw != review.raw(expected_plan["plan_record"])
        or plan_doc.get("plan_digest") != expected_plan["plan_digest"]
    ):
        raise diag_error(
            codec.ReasonCode.DIGEST_MISMATCH, codec.Stage.CONTENT, operation_id,
            expected_plan["plan_digest"], plan_doc.get("plan_digest") if isinstance(plan_doc, dict) else None, plan_rel,
        )
    return plan_rel, expected_plan


def load_or_init_dispatch_ledger(
    ledger_path: Path, *, operation_id: str, plan_digest: str, provider: str, segment_count: int, ledger_rel: str,
) -> dict[str, Any]:
    """Load and validate an existing run-level dispatch ledger, or initialize a new one."""
    if not os.path.lexists(ledger_path):
        return {
            "schema_version": DISPATCH_LEDGER_SCHEMA, "operation_id": operation_id,
            "plan_digest": plan_digest, "provider": provider,
            "segment_count": segment_count, "logical_call_ceiling": segment_count, "slots": {},
        }
    try:
        inventory.no_reparse(ledger_path)
    except ValueError as exc:
        raise conflict(operation_id, "reparse-free segmented dispatch ledger", str(exc), ledger_rel) from exc
    if not ledger_path.is_file():
        raise conflict(operation_id, "segmented dispatch ledger file", ledger_rel, ledger_rel)
    try:
        doc = codec.strict_json_loads(ledger_path.read_bytes())
    except (codec.CodecError, OSError) as exc:
        raise conflict(operation_id, "valid segmented-dispatch-ledger.json", str(exc), ledger_rel) from exc
    if type(doc) is not dict or doc.get("schema_version") != DISPATCH_LEDGER_SCHEMA:
        raise conflict(operation_id, DISPATCH_LEDGER_SCHEMA, ledger_rel, ledger_rel)
    if doc.get("plan_digest") != plan_digest:
        raise diag_error(
            codec.ReasonCode.DIGEST_MISMATCH, codec.Stage.CONTENT, operation_id,
            plan_digest, doc.get("plan_digest"), ledger_rel,
        )
    if (
        doc.get("operation_id") != operation_id or doc.get("provider") != provider
        or doc.get("segment_count") != segment_count or doc.get("logical_call_ceiling") != segment_count
        or type(doc.get("slots")) is not dict
    ):
        raise conflict(
            operation_id, "segmented dispatch ledger matching current operation/plan/provider/ceiling",
            ledger_rel, ledger_rel,
        )
    return doc


def validate_dispatch_intent(
    intent_path: Path, *, operation_id: str, plan_digest: str, sid: str, intent_rel: str,
) -> dict[str, Any] | None:
    """Validate an existing per-segment dispatch-intent.json without mutating it."""
    if not os.path.lexists(intent_path):
        return None
    try:
        inventory.no_reparse(intent_path)
    except ValueError as exc:
        raise conflict(operation_id, "reparse-free dispatch-intent.json", str(exc), intent_rel) from exc
    if not intent_path.is_file():
        raise conflict(operation_id, "dispatch-intent.json file", _UNVERIFIED_ACTUAL, intent_rel)
    try:
        doc = codec.strict_json_loads(intent_path.read_bytes())
    except (codec.CodecError, OSError) as exc:
        raise conflict(operation_id, "valid dispatch-intent.json", _UNVERIFIED_ACTUAL, intent_rel) from exc
    if (
        type(doc) is not dict or doc.get("schema_version") != DISPATCH_INTENT_SCHEMA
        or doc.get("operation_id") != operation_id or doc.get("plan_digest") != plan_digest
        or doc.get("segment_id") != sid
    ):
        raise conflict(
            operation_id, "dispatch-intent.json bound to current operation/plan/segment",
            _UNVERIFIED_ACTUAL, intent_rel,
        )
    return doc


def record_dispatch_reservation(
    ledger_path: Path, ledger: dict[str, Any], intent_path: Path, *,
    operation_id: str, plan_digest: str, sid: str, provider: str,
    command: list[str], slot_index: int, intent_rel: str,
) -> dict[str, Any]:
    """Persist non-retryable pre-dispatch intent and ledger slot before spawning a subprocess."""
    slots = ledger["slots"]
    if sid in slots or len(slots) >= int(ledger["logical_call_ceiling"]):
        raise conflict(operation_id, "unused logical dispatch slot within segment ceiling", _UNVERIFIED_ACTUAL, intent_rel)
    intent = {
        "schema_version": DISPATCH_INTENT_SCHEMA, "status": "dispatched_unknown",
        "operation_id": operation_id, "plan_digest": plan_digest, "segment_id": sid,
        "provider": provider, "command": list(command), "slot_index": slot_index, "model_dispatched": True,
    }
    slots[sid] = dict(intent)
    atomic_write_bytes(intent_path, review.raw(intent))
    atomic_write_bytes(ledger_path, review.raw(ledger))
    return intent


def update_dispatch_outcome(
    ledger_path: Path, ledger: dict[str, Any], intent_path: Path, intent: dict[str, Any], *,
    status: str, exec_sha256: str | None = None, output_sha256: str | None = None, detail: str | None = None,
) -> None:
    """Atomically settle per-segment dispatch-intent.json and run-level ledger slot."""
    intent["status"] = status
    if exec_sha256 is not None:
        intent["exec_sha256"] = exec_sha256
    if output_sha256 is not None:
        intent["output_sha256"] = output_sha256
    if detail is not None:
        intent["detail"] = detail[:400]
    ledger["slots"][intent["segment_id"]] = dict(intent)
    atomic_write_bytes(intent_path, review.raw(intent))
    atomic_write_bytes(ledger_path, review.raw(ledger))


def _validate_execution_evidence(
    root_path: Path, workspace: Path, seg: dict[str, Any], expected_cmd: list[str],
    provider_key: str, exec_path: Path, out_path: Path, *,
    subject: dict[str, Any] | None, seen_threads: set[str] | None, seen_turns: set[str] | None,
    expected_segment_model: str | None, intent_doc: dict[str, Any] | None,
) -> tuple[dict[str, Any], bytes] | None:
    inventory.no_reparse(exec_path)
    inventory.no_reparse(out_path)
    if not (exec_path.is_file() and out_path.is_file()):
        return None
    exec_bytes, output_bytes = exec_path.read_bytes(), out_path.read_bytes()
    if intent_doc is not None:
        if intent_doc.get("status") != "completed":
            return None
        if "exec_sha256" in intent_doc and intent_doc["exec_sha256"] != codec.raw_digest(exec_bytes):
            return None
        if "output_sha256" in intent_doc and intent_doc["output_sha256"] != codec.raw_digest(output_bytes):
            return None
    execution = codec.strict_json_loads(exec_bytes)
    if type(execution) is not dict or execution.get("command") != expected_cmd:
        return None
    receipt = receipt_from(execution)
    expected_model = review._expected_review_model(provider_key, root_path)
    validate_execution(
        workspace, execution, receipt, expected_model, output_bytes,
        prompt=seg["request_text"], schema=seg["schema"], require_runtime=True, expected_reasoning_effort="high",
    )
    evidence = receipt["model_identity_evidence"][0]
    if evidence.get("model_provider") != provider_key:
        return None
    if expected_segment_model is not None and evidence.get("model") != expected_segment_model:
        return None
    if subject is not None and (
        evidence["thread_id"] in subject["native_threads"] or evidence["turn_id"] in subject["native_turns"]
    ):
        return None
    if (seen_threads is not None and evidence["thread_id"] in seen_threads) or (
        seen_turns is not None and evidence["turn_id"] in seen_turns
    ):
        return None
    return evidence, output_bytes


def _validate_segment_verdict(seg: dict[str, Any], output_bytes: bytes) -> bool:
    import jsonschema

    verdict_val = codec.strict_json_loads(output_bytes)
    if list(jsonschema.Draft202012Validator(seg["schema"]).iter_errors(verdict_val)):
        return False
    rows = verdict_val["checks"]
    row_ids = [r["id"] for r in rows]
    if len(set(row_ids)) != len(row_ids) or set(row_ids) != set(seg["required_checks"]):
        return False
    if not all(r["rationale"].strip() for r in rows):
        return False
    blocked = [r["rationale"] for r in rows if r["verdict"] == "blocked"]
    findings = list(verdict_val["findings"])
    if (
        verdict_val["verdict"] == "blocked" and bool(blocked) and findings
        and len(set(findings)) == len(findings) and all(item.strip() for item in findings)
        and set(findings) != set(blocked)
    ):
        findings = list(dict.fromkeys(blocked))
    if not (
        len(set(findings)) == len(findings) and set(findings) == set(blocked)
        and (verdict_val["verdict"] == "blocked") == bool(blocked)
    ):
        return False
    return not blocked and verdict_val["verdict"] == "approved"


def validate_reusable_segment(
    root_path: Path, workspace: Path, seg: dict[str, Any], expected_cmd: list[str],
    provider_key: str, exec_path: Path, out_path: Path, *,
    subject: dict[str, Any] | None = None, seen_threads: set[str] | None = None,
    seen_turns: set[str] | None = None, expected_segment_model: str | None = None,
    intent_doc: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Validate reusable segment capture with full _verify_segmented_adoption_semantic parity."""
    try:
        checked = _validate_execution_evidence(
            root_path, workspace, seg, expected_cmd, provider_key, exec_path, out_path,
            subject=subject, seen_threads=seen_threads, seen_turns=seen_turns,
            expected_segment_model=expected_segment_model, intent_doc=intent_doc,
        )
        if checked is None:
            return None
        evidence, output_bytes = checked
        if not _validate_segment_verdict(seg, output_bytes):
            return None
    except Exception:
        return None
    if seen_threads is not None:
        seen_threads.add(evidence["thread_id"])
    if seen_turns is not None:
        seen_turns.add(evidence["turn_id"])
    return {"thread_id": evidence["thread_id"], "turn_id": evidence["turn_id"], "model": evidence["model"]}


def classify_segment_state(
    root_path: Path, workspace: Path, seg: dict[str, Any], *,
    operation_id: str, plan_digest: str, seg_rel: str, expected_cmd: list[str],
    provider_key: str, exec_path: Path, out_path: Path, intent_path: Path,
    ledger: dict[str, Any], resume: bool, subject: dict[str, Any],
    seen_threads: set[str], seen_turns: set[str], expected_segment_model: str | None,
) -> tuple[str, dict[str, Any] | None]:
    """Decide whether a prepared segment is reusable or pending; preserve invalid/unknown bytes."""
    sid = seg["segment_id"]
    intent_rel = f"{seg_rel}/dispatch-intent.json"
    has_intent, has_slot = os.path.lexists(intent_path), sid in ledger.get("slots", {})
    has_capture = os.path.lexists(exec_path) or os.path.lexists(out_path)
    if has_intent or has_slot or has_capture:
        if not resume:
            raise conflict(operation_id, "clean segment workspace or explicit resume=True", seg_rel, f"{seg_rel}/exec.json")
        intent_doc = validate_dispatch_intent(
            intent_path, operation_id=operation_id, plan_digest=plan_digest, sid=sid, intent_rel=intent_rel,
        )
        if has_intent or has_slot:
            slot_status = (ledger.get("slots") or {}).get(sid, {}).get("status") if has_slot else "completed"
            if (
                intent_doc is None or intent_doc.get("status") != "completed"
                or intent_doc.get("status") in NON_REUSABLE_DISPATCH_STATUSES or slot_status != "completed"
            ):
                raise conflict(
                    operation_id, "completed verified segment dispatch; unverified or unknown prior dispatch is preserved",
                    _UNVERIFIED_ACTUAL, intent_rel,
                )
        info = validate_reusable_segment(
            root_path, workspace, seg, expected_cmd, provider_key, exec_path, out_path,
            subject=subject, seen_threads=seen_threads, seen_turns=seen_turns,
            expected_segment_model=expected_segment_model, intent_doc=intent_doc,
        )
        if info is not None:
            return "reuse", info
        actual = _UNVERIFIED_ACTUAL if (has_intent or has_slot) else "tampered_corrupt_or_partial_segment_capture"
        raise conflict(
            operation_id,
            "valid reusable segment capture (exec.json + w/o.json); invalid evidence is preserved, never deleted",
            actual, f"{seg_rel}/exec.json",
        )
    check_or_clean_workspace(workspace, operation_id, seg_rel, resume=resume)
    return "pending", None
