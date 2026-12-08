"""Completion verdict chapter7 report."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _extract_ch7_manual_ids(_owner, c7_doc: dict[str, Any]) -> list[str]:
    out: list[str] = []
    for mi in c7_doc.get("manual_items") or []:
        mid = str(mi.get("manual_id") or mi.get("id") or "") if isinstance(mi, dict) else str(mi)
        if mid.strip():
            out.append(mid.strip())
    return sorted(set(out))


def _load_and_verify_chapter7_report(
    _owner, root: Path, report_path: str, *, expected_flow_id: str | None,
    allowed_flow_ids: set[str] | None, expected_input_set_digest: str | None,
) -> tuple[dict[str, Any], str]:
    doc, _, rel = _owner._load_strict_json(root, report_path, label="chapter7_slice_report", allow_logs=True)
    if doc.get("schema_version") != _owner.ch7_slice.SCHEMA:
        raise _owner._err(
            _owner.codec.ReasonCode.UNKNOWN_SCHEMA,
            _owner.codec.Stage.SCHEMA,
            rel,
            _owner.ch7_slice.SCHEMA,
            doc.get("schema_version"),
            rel,
        )
    valid_flows = set(allowed_flow_ids or ())
    if expected_flow_id is not None:
        valid_flows.add(expected_flow_id)
    if expected_flow_id is not None and doc.get("target_flow_id") is not None and doc.get("target_flow_id") not in valid_flows:
        raise _owner._err(
            _owner.codec.ReasonCode.MAPPING_MISMATCH,
            _owner.codec.Stage.CONTENT,
            rel,
            expected_flow_id,
            doc.get("target_flow_id"),
            rel,
        )
    if expected_input_set_digest is not None and doc.get("input_set_digest") is not None:
        if doc.get("input_set_digest") != expected_input_set_digest:
            raise _owner._err(
                _owner.codec.ReasonCode.INPUT_STALE,
                _owner.codec.Stage.CONTENT,
                rel,
                expected_input_set_digest,
                doc.get("input_set_digest"),
                rel,
            )
    # Verify task_input_sets against live InputSet resolver (never trust drifted logs/** reports)
    tis = doc.get("task_input_sets")
    if tis is not None:
        if not isinstance(tis, dict):
            raise _owner._err(_owner.codec.ReasonCode.INVALID_TYPE, _owner.codec.Stage.CONTENT, rel, "task_input_sets object", type(tis).__name__, rel)
        for tid_key, tmeta in tis.items():
            tid_int = _owner.ch6_gate.parse_strict_task_id(tid_key)
            rec_digest = tmeta.get("input_set_digest") if isinstance(tmeta, dict) else None
            live_is = _owner.input_set_mod.resolve_input_set(root, tid_int)
            live_digest = live_is.get("input_set_digest")
            if not live_digest or rec_digest != live_digest:
                raise _owner._err(
                    _owner.codec.ReasonCode.INPUT_STALE,
                    _owner.codec.Stage.CONTENT,
                    rel,
                    {"task_id": tid_int, "input_set_digest": live_digest},
                    {"task_id": tid_int, "input_set_digest": rec_digest},
                    rel,
                )
    return doc, rel


def _is_ch7_doc_satisfied(
    _owner, c7_doc: dict[str, Any], *, passed_tests: dict[str, dict[str, Any]] | None,
) -> bool:
    if c7_doc.get("ok") is not True:
        return False
    if c7_doc.get("blocked_items"):
        return False
    for p_item in c7_doc.get("pending_items") or []:
        if (
            passed_tests is not None
            and isinstance(p_item, dict)
            and p_item.get("category") == "unexecuted_bound_test"
            and str(p_item.get("item_id") or "").startswith("unexecuted-test:")
        ):
            tid_key = str(p_item["item_id"]).removeprefix("unexecuted-test:")
            if tid_key and tid_key in passed_tests:
                continue
        return False
    if c7_doc.get("governed_gap_routing") or c7_doc.get("gap_routing"):
        return False
    if str(c7_doc.get("ui_applicability") or "").strip().lower() == "applicable":
        wi = c7_doc.get("wiring_inspection")
        if not isinstance(wi, dict) or wi.get("wiring_static_ok") is not True:
            return False
    return True
