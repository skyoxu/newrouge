"""Batch analysis schema, validation, reconciliation, packing, and audit helpers."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from _capability_input_integrity import retired_source_blocks
from _planning_skill_common import load_json


def task_view_refs_impl(row: dict[str, Any]) -> set[str]:
    refs: set[str] = set()
    for key in ("requirement_ids", "semantic_refs", "requirement_refs", "requirement_ref"):
        values = row.get(key, [])
        if isinstance(values, str):
            values = [values]
        if isinstance(values, list):
            refs.update(str(value).strip() for value in values if str(value).strip())
    return refs


def quote_matches_source_impl(quote: str, raw_text: str) -> bool:
    """Match a quote exactly after normalizing whitespace only.

    Models commonly turn a source newline into a space. No punctuation,
    wording, or token changes are tolerated by this comparison.
    """
    normalize = lambda value: re.sub(r"\s+", " ", str(value).strip())
    return bool(normalize(quote)) and normalize(quote) in normalize(raw_text)


def take_task_view_reconciliation_impl(value: dict[str, Any]) -> dict[str, list[str]]:
    """Remove intermediate audit metadata before synthesis and return it."""
    raw = value.pop("_task_view_reconciliation", {})
    if not isinstance(raw, dict):
        return {"ignored_unknown_task_rows": [], "ignored_duplicate_task_rows": []}
    return {
        "ignored_unknown_task_rows": sorted(str(item) for item in raw.get("ignored_unknown_task_rows", []) if str(item)),
        "ignored_duplicate_task_rows": sorted(str(item) for item in raw.get("ignored_duplicate_task_rows", []) if str(item)),
    }


def pack_analysis_tables_impl(value: dict[str, Any]) -> dict[str, Any]:
    """Encode repeated object keys once without dropping any evidence fields."""
    result = dict(value)
    for field in ("source_block_analyses", "requirement_analyses", "task_view_analyses"):
        rows = value.get(field)
        if not isinstance(rows, list) or not rows or not all(isinstance(row, dict) for row in rows):
            continue
        columns = list(rows[0])
        if not all(set(row) == set(columns) for row in rows):
            continue
        result[field] = {"columns": columns, "rows": [[row[key] for key in columns] for row in rows]}
    return result


def measured_request_text_impl(
    prompt: str,
    schema: dict[str, Any] | None,
    *,
    schema_name: str = "newrouge_capability_batch_analysis",
) -> str:
    """Canonical accounting payload for the prompt and structured schema sent together."""
    if schema is None:
        return prompt
    envelope = {"type": "json_schema", "name": schema_name, "strict": True, "schema": schema}
    return (
        prompt
        + "\n===== STRUCTURED OUTPUT SCHEMA =====\n"
        + json.dumps(envelope, ensure_ascii=False, separators=(",", ":"))
        + "\n===== END STRUCTURED OUTPUT SCHEMA ====="
    )


def _task_view_analysis_schema(task_view_rows: list[tuple[str, dict[str, Any]]], task_view_keys: list[str], task_ref_ids: list[str]) -> dict[str, Any]:
    return {
        "type": "array", "minItems": len(task_view_rows), "maxItems": len(task_view_rows),
        "items": {
            "type": "object", "additionalProperties": False,
            "required": ["task_view_key", "task_intent", "acceptance_signals", "verification_signals", "requirement_refs"],
            "properties": {
                "task_view_key": {"type": "string", "enum": task_view_keys} if task_view_keys else {"type": "string", "maxLength": 512},
                "task_intent": {"type": "string", "maxLength": 1200},
                "acceptance_signals": {"type": "array", "maxItems": 12, "items": {"type": "string", "maxLength": 400}},
                "verification_signals": {"type": "array", "maxItems": 12, "items": {"type": "string", "maxLength": 300}},
                "requirement_refs": {
                    "type": "array", "maxItems": len(task_ref_ids),
                    "items": {"type": "string", "enum": task_ref_ids} if task_ref_ids else {"type": "string", "maxLength": 128},
                },
            },
        },
    }


def batch_analysis_schema_impl(
    m: Any, batch: dict[str, Any], task_views: dict[str, list[dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    block_ids = [str(row["block_id"]) for row in batch.get("blocks", [])]
    requirement_ids = [str(row["requirement_id"]) for row in batch.get("requirements", [])]
    source_refs = sorted({str(v) for row in batch.get("requirements", []) for v in row.get("source_block_ids", [])})
    task_view_rows = [(path, row) for path, rows in (task_views or {}).items() for row in rows]
    task_view_keys = [f"{path}#{row.get('taskmaster_id', row.get('id', ''))}" for path, row in task_view_rows]
    task_ref_ids = sorted({ref for _path, row in task_view_rows for ref in m._task_view_refs(row)})
    block_id_schema = {"type": "string", **({"enum": block_ids} if block_ids else {})}
    requirement_id_schema = {"type": "string", **({"enum": requirement_ids} if requirement_ids else {})}
    source_ref_schema = {"type": "string", **({"enum": source_refs} if source_refs else {})}
    return {
        "type": "object", "additionalProperties": False,
        "required": ["schema_version", "batch_index", "source_block_analyses", "requirement_analyses", "task_view_analyses"],
        "properties": {
            "schema_version": {"type": "string", "const": "newrouge.capability-batch-analysis.v1"},
            "batch_index": {"type": "integer", "enum": [int(batch.get("batch_index") or 0)]},
            "source_block_analyses": {
                "type": "array", "minItems": len(block_ids), "maxItems": len(block_ids),
                "items": {
                    "type": "object", "additionalProperties": False,
                    "required": ["source_block_id", "summary", "boundary_signals"],
                    "properties": {
                        "source_block_id": block_id_schema,
                        "summary": {"type": "string", "maxLength": 1200},
                        "boundary_signals": {"type": "array", "maxItems": 8, "items": {"type": "string", "maxLength": 240}},
                    },
                },
            },
            "requirement_analyses": {
                "type": "array", "minItems": len(requirement_ids), "maxItems": len(requirement_ids),
                "items": {
                    "type": "object", "additionalProperties": False,
                    "required": ["requirement_id", "intent", "user_outcome", "boundary_signals", "source_block_ids"],
                    "properties": {
                        "requirement_id": requirement_id_schema,
                        "intent": {"type": "string", "maxLength": 1200},
                        "user_outcome": {"type": "string", "maxLength": 1200},
                        "boundary_signals": {"type": "array", "maxItems": 8, "items": {"type": "string", "maxLength": 240}},
                        "source_block_ids": {"type": "array", "maxItems": len(source_refs), "items": source_ref_schema},
                    },
                },
            },
            "task_view_analyses": _task_view_analysis_schema(task_view_rows, task_view_keys, task_ref_ids),
        },
    }


def _validate_source_and_req_rows(
    block_rows: list[Any],
    req_rows: list[Any],
    batch: dict[str, Any],
) -> None:
    expected_blocks = [str(row["block_id"]) for row in batch.get("blocks", [])]
    expected_requirements = [str(row["requirement_id"]) for row in batch.get("requirements", [])]
    actual_blocks = [str(row.get("source_block_id") or "") for row in block_rows if isinstance(row, dict)]
    actual_requirements = [str(row.get("requirement_id") or "") for row in req_rows if isinstance(row, dict)]
    if sorted(actual_blocks) != sorted(expected_blocks) or len(actual_blocks) != len(set(actual_blocks)):
        raise ValueError("capability_batch_analysis_source_block_coverage_mismatch")
    if sorted(actual_requirements) != sorted(expected_requirements) or len(actual_requirements) != len(set(actual_requirements)):
        raise ValueError("capability_batch_analysis_requirement_coverage_mismatch")
    expected_links = {
        str(row["requirement_id"]): sorted(str(item) for item in row.get("source_block_ids", []))
        for row in batch.get("requirements", [])
    }
    for row in req_rows:
        rid = str(row.get("requirement_id") or "")
        refs = row.get("source_block_ids")
        if not isinstance(refs, list) or sorted(str(item) for item in refs) != expected_links.get(rid):
            raise ValueError("capability_batch_analysis_requirement_source_links_mismatch:" + rid)
        if not str(row.get("intent") or "").strip() or not str(row.get("user_outcome") or "").strip():
            raise ValueError("capability_batch_analysis_requirement_semantics_missing:" + rid)
    for row in block_rows:
        block_id = str(row.get("source_block_id") or "")
        if not str(row.get("summary") or "").strip():
            raise ValueError("capability_batch_analysis_source_summary_missing:" + block_id)
        source = next((item for item in batch.get("blocks", []) if item.get("block_id") == block_id), {})
        raw_text = str(source.get("raw_text") or "")
        if not raw_text:
            raise ValueError("capability_batch_analysis_source_text_missing:" + block_id)
        row["evidence_quotes"] = [raw_text[:400]]


def _reconcile_task_view_rows(
    m: Any,
    task_rows: list[Any],
    expected_task_views: dict[str, dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, list[str]]]:
    normalized: dict[str, dict[str, Any]] = {}
    ignored_unknown: set[str] = set()
    ignored_duplicate: set[str] = set()
    for row in task_rows:
        if not isinstance(row, dict):
            ignored_unknown.add("<invalid-task-view-row>")
            continue
        key = str(row.get("task_view_key") or "")
        if key not in expected_task_views:
            ignored_unknown.add(key or "<missing-task-view-key>")
            continue
        if key in normalized:
            ignored_duplicate.add(key)
            continue
        normalized[key] = row
    missing_task_keys = sorted(set(expected_task_views).difference(normalized))
    if missing_task_keys:
        raise ValueError("capability_batch_analysis_task_view_coverage_missing:" + ",".join(missing_task_keys))
    reconciled: list[dict[str, Any]] = []
    for key, source in expected_task_views.items():
        row = dict(normalized[key])
        row["task_view_key"] = key
        row["requirement_refs"] = sorted(m._task_view_refs(source))
        if not str(row.get("task_intent") or "").strip():
            row["task_intent"] = str(source.get("title") or "")[:1200] or "Authoritative task intent"
        if not isinstance(row.get("acceptance_signals"), list) or not row["acceptance_signals"]:
            raise ValueError("capability_batch_analysis_task_acceptance_missing:" + key)
        if not isinstance(row.get("verification_signals"), list) or not row["verification_signals"]:
            raise ValueError("capability_batch_analysis_task_verification_missing:" + key)
        reconciled.append(row)
    return reconciled, {
        "ignored_unknown_task_rows": sorted(ignored_unknown),
        "ignored_duplicate_task_rows": sorted(ignored_duplicate),
    }


def validate_batch_analysis_impl(
    m: Any,
    value: dict[str, Any],
    batch: dict[str, Any],
    task_views: dict[str, list[dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    if value.get("schema_version") != "newrouge.capability-batch-analysis.v1":
        raise ValueError("capability_batch_analysis_schema_mismatch")
    if value.get("batch_index") != batch.get("batch_index"):
        raise ValueError("capability_batch_analysis_index_mismatch")
    block_rows = value.get("source_block_analyses")
    req_rows = value.get("requirement_analyses")
    task_rows = value.get("task_view_analyses", [])
    if not isinstance(block_rows, list) or not isinstance(req_rows, list) or not isinstance(task_rows, list):
        raise ValueError("capability_batch_analysis_rows_missing")
    if not batch.get("blocks") and not batch.get("requirements") and bool(task_views):
        block_rows = []
        req_rows = []
        value["source_block_analyses"] = []
        value["requirement_analyses"] = []
    _validate_source_and_req_rows(block_rows, req_rows, batch)
    expected_task_views = {
        f"{path}#{row.get('taskmaster_id', row.get('id', ''))}": row
        for path, rows in (task_views or {}).items()
        for row in rows
    }
    reconciled_task_rows, reconciliation = _reconcile_task_view_rows(m, task_rows, expected_task_views)
    value["task_view_analyses"] = reconciled_task_rows
    value["_task_view_reconciliation"] = reconciliation
    for row in reconciled_task_rows:
        key = str(row.get("task_view_key") or "")
        if not str(row.get("task_intent") or "").strip():
            raise ValueError("capability_batch_analysis_task_intent_missing:" + key)
        if (
            not isinstance(row.get("acceptance_signals"), list)
            or not row["acceptance_signals"]
            or not isinstance(row.get("verification_signals"), list)
            or not row["verification_signals"]
        ):
            raise ValueError("capability_batch_analysis_task_signals_missing:" + key)
        if any(
            not isinstance(item, str) or not item.strip()
            for item in row["acceptance_signals"] + row["verification_signals"]
        ):
            raise ValueError("capability_batch_analysis_task_signal_invalid:" + key)
    return value


def analysis_output_budget_impl(
    batch: dict[str, Any],
    task_views: dict[str, list[dict[str, Any]]] | None = None,
) -> int:
    """Plan space for complete source analyses, including reconciled evidence."""
    task_count = sum(len(rows) for rows in (task_views or {}).values())
    return max(
        4096 if not task_count else 3072,
        512 + 96 * len(batch.get("blocks", [])) + 144 * len(batch.get("requirements", [])) + 650 * task_count,
    )


def bounded_analysis_output_impl(
    m: Any,
    value: dict[str, Any],
    *,
    label: str,
    token_limit: int,
    byte_limit: int | None = None,
) -> str:
    """Serialize an accepted analysis only when it fits its declared output budget."""
    packed = m._pack_analysis_tables(value)
    text = json.dumps(packed, ensure_ascii=False, separators=(",", ":"))
    try:
        report = m.measure_request(
            text,
            max_bytes=byte_limit or m.DEFAULT_MAX_BYTES,
            max_input_tokens=max(1, int(token_limit)),
        )
    except ValueError as exc:
        raise ValueError(
            f"capability_batch_analysis_output_budget_exceeded:{label}:limit={token_limit}:{exc}"
        ) from exc
    if report["input_token_estimate"] > token_limit:
        raise ValueError(
            f"capability_batch_analysis_output_budget_exceeded:{label}:"
            f"estimated={report['input_token_estimate']};limit={token_limit}"
        )
    return text


def admit_analysis_for_synthesis_impl(
    m: Any,
    value: dict[str, Any],
    *,
    max_bytes: int,
    max_input_tokens: int,
) -> tuple[dict[str, Any], int]:
    """Measure a complete accepted analysis against real transport capacity."""
    packed = m._pack_analysis_tables(value)
    serialized = json.dumps(packed, ensure_ascii=False, separators=(",", ":"))
    report = m.measure_request(serialized, max_bytes=max_bytes, max_input_tokens=max_input_tokens)
    return packed, report["input_token_estimate"]


def error_type_impl(exc: BaseException) -> str:
    """Return a stable machine-readable class for runner audit records."""
    text = str(exc)
    if "synthesis-time budget exhausted" in text:
        return "runner_synthesis_timeout"
    for prefix in ("runner_input_too_large", "runner_context_budget_exceeded"):
        if text.startswith(prefix):
            return prefix
    if isinstance(exc, TimeoutError):
        return "runner_timeout"
    if isinstance(exc, json.JSONDecodeError):
        return "batch_invalid_json"
    if isinstance(exc, RuntimeError):
        return "runner_transport"
    if text.startswith("capability_batch_analysis_"):
        return "batch_validation"
    return type(exc).__name__.lower()


def persist_batch_integrity_impl(
    m: Any, workspace: Path, *, coverage: dict[str, Any], task_view_coverage: dict[str, Any],
    requests: list[dict[str, Any]], batch_attempts: list[dict[str, Any]], status: str,
    model_invoked: bool, error: BaseException | None = None, model_request_count: int = 0,
) -> None:
    """Persist an auditable snapshot after every batch transition."""
    payload: dict[str, Any] = {
        "status": status, "complete": status == "ready", "truncation_allowed": False,
        "coverage": coverage, "task_view_coverage": task_view_coverage,
        "requests": requests, "batch_attempts": batch_attempts,
        "model_invoked": model_invoked, "model_request_count": int(model_request_count),
        "request_count_complete": True,
        "execution_mode": "independent-evidence-batches-plus-bounded-synthesis",
    }
    if error is not None:
        payload.update({"error": str(error)[:1000], "error_type": m._error_type(error)})
    m.atomic_json(workspace / m.REPORT_NAME, payload)


def coverage_checklist_impl(workspace: Path) -> str:
    semantics = load_json(workspace / "analysis-input/semantic-requirements.v1.json", {})
    ledger = load_json(workspace / "analysis-input/source-blocks.v1.json", {})
    requirements = sorted(
        str(row["requirement_id"])
        for row in semantics.get("requirements", [])
        if isinstance(row, dict)
        and row.get("status", "active") == "active"
        and row.get("delivery_relevant") is True
        and row.get("requirement_id")
    )
    blocks = sorted(
        str(row["block_id"])
        for row in ledger.get("blocks", [])
        if isinstance(row, dict) and row.get("block_id")
    )
    return "\n\nMACHINE-GENERATED FINAL COVERAGE CHECKLIST (authoritative IDs):\n" + json.dumps({
        "active_delivery_requirement_ids": requirements,
        "source_block_ids": blocks,
        "source_accounting_index": {str(index): block_id for index, block_id in enumerate(blocks)},
        "excluded_source_blocks": retired_source_blocks(workspace),
        "retirement_rule": (
            "Excluded blocks are machine-audited historical sources, not generation evidence. "
            "Account for each as retired with empty capability_ids; do not invent analyses or Capabilities for them."
        ),
    }, ensure_ascii=False, separators=(",", ":"))
