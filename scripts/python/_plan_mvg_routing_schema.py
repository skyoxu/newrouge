"""Candidate routing lifecycle, schema, and envelope validation helpers."""

from __future__ import annotations

import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any

from _plan_mvg_runtime import pm


def promote_candidate_routing(candidate_root: Path) -> bool:
    """Atomically publish a fully admitted route; pending routes are never read as committed state."""
    pending = candidate_root / "candidate-routing.pending.json"
    committed = candidate_root / "candidate-routing.json"
    if not pending.is_file():
        return False
    os.replace(pending, committed)
    return True


def discard_candidate_routing_pending(candidate_root: Path) -> None:
    """Drop an uncommitted route left by a process interruption."""
    (candidate_root / "candidate-routing.pending.json").unlink(missing_ok=True)


def validate_candidate_routing(rows: list[dict[str, Any]], permitted: dict[str, set[str] | None],
                               requirements: dict[str, dict[str, Any]],
                               prepared: Path | None = None) -> list[str]:
    """Validate a model-owned whole-candidate route without assigning semantics."""
    errors, seen = [], set()
    if not isinstance(rows, list):
        return ["routing_rows_not_array"]
    for row in rows:
        if not isinstance(row, dict):
            errors.append("routing_row_not_object")
            continue
        rid = str(row.get("requirement_id") or "")
        if rid not in permitted or rid in seen:
            errors.append(f"routing_requirement_duplicate_or_foreign:{rid}")
        seen.add(rid)
        disposition = row.get("disposition")
        if disposition == "flow":
            eligible = permitted.get(rid, set())
            flow_id = row.get("flow_id")
            if (eligible is None and not (isinstance(flow_id, str) and re.fullmatch(r"routing-[a-z0-9]+(?:-[a-z0-9]+)*", flow_id))) or (
                    eligible is not None and flow_id not in eligible):
                errors.append(f"routing_flow_outside_evidence:{rid}")
            if any(row.get(key) is not None for key in ("sink_id", "verification_ref", "authority_ref")):
                errors.append(f"routing_flow_refs_forbidden:{rid}")
        elif disposition in {"other_verification", "deferred", "source_gap"}:
            if row.get("flow_id") is not None:
                errors.append(f"routing_nonruntime_flow_forbidden:{rid}")
            if disposition == "other_verification":
                sink_rows = requirements.get(rid, {}).get("non_task_sinks", []) or []
                sinks = {str(item.get("sink_id") or item.get("id")) if isinstance(item, dict) else str(item)
                         for item in sink_rows} if isinstance(sink_rows, list) else set()
                if not sinks or row.get("sink_id") not in sinks:
                    errors.append(f"routing_verification_sink_unavailable:{rid}")
                ref = row.get("verification_ref")
                if not ref or prepared is None or pm._prepared_reference(prepared, str(ref)) is None:
                    errors.append(f"routing_verification_source_missing:{rid}")
            elif disposition == "deferred":
                ref = row.get("authority_ref")
                if not ref or prepared is None or pm._prepared_reference(prepared, str(ref)) is None:
                    errors.append(f"routing_deferral_source_missing:{rid}")
            elif any(row.get(key) is not None for key in ("sink_id", "verification_ref", "authority_ref")):
                errors.append(f"routing_gap_invented_evidence:{rid}")
        else:
            errors.append(f"routing_disposition_invalid:{rid}")
    errors.extend(f"routing_requirement_missing:{rid}" for rid in sorted(set(permitted) - seen))
    return sorted(set(errors))


def candidate_routing_schema(identity: str, permitted: dict[str, set[str] | None]) -> dict[str, Any]:
    """Bind each route to its own Requirement/evidenced-flow domain in the CLI."""
    def obj(properties):
        return {"type": "object", "properties": properties, "required": list(properties),
                "additionalProperties": False}
    items = []
    for rid, flows in sorted(permitted.items()):
        properties = {
            "requirement_id": {"type": "string", "const": rid},
            "disposition": {"type": "string", "enum": ["flow", "other_verification", "deferred", "source_gap"]},
            "flow_id": {"anyOf": [{"type": "string", "pattern": r"^routing-[a-z0-9]+(?:-[a-z0-9]+)*$"}, {"type": "null"}]} if flows is None else
                       {"anyOf": [{"type": "string", "enum": sorted(flows)}, {"type": "null"}]} if flows else {"type": "null"},
            "rationale": {"type": "string", "minLength": 1},
            **{key: {"type": ["string", "null"]} for key in ("sink_id", "verification_ref", "authority_ref")},
        }
        for disposition in ("flow", "other_verification", "deferred", "source_gap"):
            variant = dict(properties)
            variant["disposition"] = {"type": "string", "const": disposition}
            if disposition == "flow":
                if flows is not None and not flows:
                    continue
                variant["flow_id"] = (
                    {"type": "string", "pattern": r"^routing-[a-z0-9]+(?:-[a-z0-9]+)*$"}
                    if flows is None else {"type": "string", "enum": sorted(flows)})
                for key in ("sink_id", "verification_ref", "authority_ref"):
                    variant[key] = {"type": "null"}
            else:
                variant["flow_id"] = {"type": "null"}
                if disposition == "other_verification":
                    variant["sink_id"] = {"type": "string", "minLength": 1}
                    variant["verification_ref"] = {"type": "string", "minLength": 1}
                    variant["authority_ref"] = {"type": "null"}
                elif disposition == "deferred":
                    variant["sink_id"] = {"type": "null"}
                    variant["verification_ref"] = {"type": "null"}
                    variant["authority_ref"] = {"type": "string", "minLength": 1}
                else:
                    for key in ("sink_id", "verification_ref", "authority_ref"):
                        variant[key] = {"type": "null"}
            items.append(obj(variant))
    return obj({"schema_version": {"type": "string", "const": pm.SEGMENT_SCHEMA},
                "analysis_identity_sha256": {"type": "string", "const": identity},
                "section": {"type": "string", "const": "routing"},
                "scope_id": {"type": "string", "const": "candidate-routing"},
                "routes": {"type": "array", "minItems": len(permitted), "maxItems": len(permitted),
                           "items": {"anyOf": items} if items else {"type": "object"}}})


def validate_candidate_routing_envelope(value: Any, identity: str,
                                        permitted: dict[str, set[str] | None]) -> list[str]:
    """Validate cached or fresh whole-route envelopes before reuse."""
    if not isinstance(value, dict):
        return ["routing_envelope_not_object"]
    expected = {"schema_version", "analysis_identity_sha256", "section", "scope_id", "routes"}
    if set(value) != expected:
        return ["routing_envelope_keys_invalid"]
    errors: list[str] = []
    if value.get("schema_version") != pm.SEGMENT_SCHEMA:
        errors.append("routing_schema_version_mismatch")
    if value.get("analysis_identity_sha256") != identity:
        errors.append("routing_analysis_identity_mismatch")
    if value.get("section") != "routing" or value.get("scope_id") != "candidate-routing":
        errors.append("routing_envelope_scope_mismatch")
    routes = value.get("routes")
    if not isinstance(routes, list) or len(routes) != len(permitted):
        errors.append("routing_route_count_mismatch")
    else:
        for row in routes:
            if not isinstance(row, dict) or set(row) != {"requirement_id", "disposition", "flow_id", "rationale", "sink_id", "verification_ref", "authority_ref"}:
                errors.append("routing_row_shape_invalid")
                continue
            if any(not isinstance(row.get(key), str) or not row[key].strip()
                   for key in ("requirement_id", "disposition", "rationale")):
                errors.append("routing_row_text_invalid")
            if any(row.get(key) is not None and not isinstance(row[key], str)
                   for key in ("flow_id", "sink_id", "verification_ref", "authority_ref")):
                errors.append("routing_row_ref_invalid")
    if not errors:
        try:
            from _planning_skill_common import validate_output_schema
            with tempfile.TemporaryDirectory() as directory:
                schema_path = Path(directory) / "routing-schema.json"
                output_path = Path(directory) / "routing.json"
                pm.atomic_json(schema_path, pm.candidate_routing_schema(identity, permitted))
                pm.atomic_json(output_path, value)
                validate_output_schema(output_path, schema_path)
        except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
            errors.append("routing_schema_invalid:" + str(exc))
    return sorted(set(errors))


def _canonical_handoffs(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Treat omitted optional fields and explicit null as the same handoff."""
    return [{key: value for key, value in row.items()
             if key not in {'contract_refs', 'from', 'to'} or value is not None}
            for row in rows]

EXPORTS = ('promote_candidate_routing', 'discard_candidate_routing_pending', 'validate_candidate_routing', 'candidate_routing_schema', 'validate_candidate_routing_envelope', '_canonical_handoffs',)
