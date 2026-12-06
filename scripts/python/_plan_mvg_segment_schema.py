"""CLI-enforced JSON schema builders for routed MVG planning segments."""

from __future__ import annotations

import re
from typing import Any

from _plan_mvg_runtime import pm

_NONEMPTY_STRING: dict[str, Any] = {"type": "string", "minLength": 1}
_INTEGER: dict[str, Any] = {"type": "integer"}


def _nullable(schema: dict[str, Any]) -> dict[str, Any]:
    return {"anyOf": [schema, {"type": "null"}]}


def _array(item: dict[str, Any]) -> dict[str, Any]:
    return {"type": "array", "items": item}


def _strict_object(properties: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


def _bounded_path(paths: list[str] | None) -> dict[str, Any]:
    values = sorted({str(path).replace("\\", "/") for path in (paths or []) if str(path).strip()})
    return {"type": "string", "enum": values} if values else _NONEMPTY_STRING


def _bounded_test_path(allowed_test_paths: list[str] | None, prefix: str, suffix: str) -> dict[str, Any]:
    values = sorted({
        str(path).replace("\\", "/")
        for path in (allowed_test_paths or [])
        if str(path).replace("\\", "/").startswith(prefix)
        and str(path).replace("\\", "/").endswith(suffix)
    })
    if values:
        return {"type": "string", "enum": values}
    return {"type": "string", "pattern": rf"^{re.escape(prefix)}.+{re.escape(suffix)}$"}


def _build_flow_and_coverage_schemas(
    *,
    flow_id: dict[str, Any],
    test_id: dict[str, Any],
    source_path: dict[str, Any],
    contract_path: dict[str, Any],
    reference_path: dict[str, Any],
    allowed_requirement_ids: list[str] | None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    req_schema = (
        {"type": "string", "enum": allowed_requirement_ids}
        if allowed_requirement_ids is not None
        else _NONEMPTY_STRING
    )
    handoff = _strict_object({
        "producer_task": _INTEGER,
        "consumer_task": _INTEGER,
        "owner_task": _INTEGER,
        "contract_ref": contract_path,
        "contract_refs": _nullable(_array(_NONEMPTY_STRING)),
        "behavior": _NONEMPTY_STRING,
        "test_ids": {"type": "array", "items": test_id, "minItems": 1},
        "from": _nullable(_NONEMPTY_STRING),
        "to": _nullable(_NONEMPTY_STRING),
    })
    flow = _strict_object({
        "id": flow_id,
        "outcome": _NONEMPTY_STRING,
        "requirement_ids": {"type": "array", "items": req_schema, "minItems": 1},
        "capability_refs": {"type": "array", "items": _NONEMPTY_STRING, "minItems": 1},
        "task_ids": {"type": "array", "items": _INTEGER, "minItems": 1},
        "source_paths": {"type": "array", "items": source_path, "minItems": 1},
        "handoffs": {"type": "array", "items": handoff, "minItems": 1},
        "test_ids": {"type": "array", "items": test_id, "minItems": 1},
    })
    coverage = _strict_object({
        "requirement_id": req_schema,
        "flow_id": _nullable(flow_id),
        "capability_ref": _nullable(_NONEMPTY_STRING),
        "task_id": _nullable(_INTEGER),
        "disposition": {"type": "string", "enum": ["flow", "other_verification", "deferred"]},
        "rationale": _NONEMPTY_STRING,
        "sink_id": _nullable(_NONEMPTY_STRING),
        "verification_ref": _nullable(reference_path),
        "authority_ref": _nullable(reference_path),
        "authority_review": _nullable(_strict_object({
            "status": _NONEMPTY_STRING,
            "rationale": _NONEMPTY_STRING,
        })),
    })
    coverage["allOf"] = [{
        "if": {"properties": {"disposition": {"const": "flow"}}, "required": ["disposition"]},
        "then": {"properties": {
            "verification_ref": {"type": "null"},
            "authority_ref": {"type": "null"},
            "authority_review": {"type": "null"},
        }},
    }]
    return flow, coverage


def _build_entrypoint_and_test_schemas(
    *,
    section: str,
    flow_id: dict[str, Any],
    test_id: dict[str, Any],
    allowed_flow_ids: list[str] | None,
    allowed_test_paths: list[str] | None,
    available_entrypoint_paths: list[str] | None,
    allow_planned_verification: bool,
) -> tuple[dict[str, Any], dict[str, Any]]:
    flexible_text = {"anyOf": [_NONEMPTY_STRING, _array(_NONEMPTY_STRING), {"type": "null"}]}
    entrypoint = _strict_object({
        "status": {"type": "string", "enum": ["planned", "existing_verified"]},
        "flow_ids": {"type": "array", "items": flow_id, "minItems": 1},
        "owner_task": _INTEGER,
        "path": _NONEMPTY_STRING,
        "symbol": _NONEMPTY_STRING,
        "inputs": flexible_text,
        "state": flexible_text,
        "assertions": flexible_text,
        "implementation_acceptance": flexible_text,
    })
    if available_entrypoint_paths is not None:
        prepared_entrypoints = sorted({
            str(path).replace("\\", "/") for path in available_entrypoint_paths if str(path).strip()
        })
        existing_path = (
            {"type": "string", "enum": prepared_entrypoints}
            if prepared_entrypoints
            else {"type": "string", "const": "__no_prepared_existing_entrypoint__"}
        )
        entrypoint["allOf"] = [{
            "if": {"properties": {"status": {"const": "existing_verified"}}, "required": ["status"]},
            "then": {"properties": {"path": existing_path}},
        }]
    test_common = {
        "id": test_id,
        "flow_id": flow_id,
        "test_refs": _array(_NONEMPTY_STRING),
        "state": {"type": "string", "enum": ["planned", "implemented"]},
        "selector": _NONEMPTY_STRING,
        "min_tests": {"type": "integer", "minimum": 1},
    }
    test: dict[str, Any] = {"anyOf": [
        _strict_object({
            **test_common,
            "kind": {"type": "string", "const": "dotnet"},
            "path": _bounded_test_path(allowed_test_paths, "Game.Core.Tests/", ".cs"),
            "evidence_level": {"type": "string", "const": "domain-integration"},
        }),
        _strict_object({
            **test_common,
            "kind": {"type": "string", "const": "gdunit"},
            "path": _bounded_test_path(allowed_test_paths, "Tests.Godot/tests/", ".gd"),
            "evidence_level": {"type": "string", "enum": ["scene-method", "engine-input"]},
        }),
    ]}
    if section == "tests" and allow_planned_verification and allowed_flow_ids:
        for fid in allowed_flow_ids:
            for kind, prefix, suffix, levels in (
                ("dotnet", "Game.Core.Tests/", ".cs", ["domain-integration"]),
                ("gdunit", "Tests.Godot/tests/", ".gd", ["scene-method", "engine-input"]),
            ):
                test["anyOf"].append(_strict_object({
                    **test_common,
                    "id": {"type": "string", "pattern": "^" + re.escape(f"verify-{fid}-") + "[a-z0-9][a-z0-9-]*$"},
                    "flow_id": {"type": "string", "enum": [fid], "const": fid},
                    "state": {"type": "string", "const": "planned"},
                    "kind": {"type": "string", "const": kind},
                    "path": {"type": "string", "pattern": "^" + re.escape(prefix) + ".+" + re.escape(suffix) + "$"},
                    "evidence_level": {"type": "string", "enum": levels},
                    "owner_task": _INTEGER,
                    "requirement_ids": {"type": "array", "items": _NONEMPTY_STRING, "minItems": 1},
                    "handoff_indexes": {"type": "array", "items": {"type": "integer", "minimum": 0}, "minItems": 1},
                    "inputs": _NONEMPTY_STRING,
                    "assertions": _NONEMPTY_STRING,
                    "implementation_acceptance": _NONEMPTY_STRING,
                }))
    return entrypoint, test


def _resolve_segment_field_schemas(
    *,
    section: str,
    scope_id: str,
    available_source_paths: list[str] | None,
    available_contract_paths: list[str] | None,
    allowed_flow_ids: list[str] | None,
    allowed_test_ids: list[str] | None,
    available_reference_paths: list[str] | None,
    allow_planned_verification: bool,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any]]:
    source_path = _bounded_path(available_source_paths)
    contract_path = _bounded_path(available_contract_paths)
    flow_id = _bounded_path(allowed_flow_ids)
    test_id = _bounded_path(allowed_test_ids)
    if section == "flows" and allow_planned_verification and allowed_flow_ids:
        test_id = {"anyOf": [test_id, *[
            {"type": "string", "pattern": "^" + re.escape(f"verify-{fid}-") + "[a-z0-9][a-z0-9-]*$"}
            for fid in allowed_flow_ids
        ]]}
    reference_path = _NONEMPTY_STRING
    if available_reference_paths is not None:
        paths = sorted({str(path).replace("\\", "/") for path in available_reference_paths if str(path).strip()})
        reference_path = {"type": "string", "enum": paths} if paths else {"type": "string", "const": ""}
    if section == "tests" and allowed_test_ids is None:
        test_id = {**_NONEMPTY_STRING, "pattern": "^" + re.escape(scope_id + "-")}
    if section == "flows" and allowed_flow_ids is None:
        flow_id = {**_NONEMPTY_STRING, "pattern": "^" + re.escape(scope_id + "-")}
    return source_path, contract_path, flow_id, test_id, reference_path


def segment_output_schema(
    *,
    section: str,
    identity: str,
    scope_id: str,
    available_source_paths: list[str] | None = None,
    available_contract_paths: list[str] | None = None,
    allowed_flow_ids: list[str] | None = None,
    allowed_test_ids: list[str] | None = None,
    allowed_test_paths: list[str] | None = None,
    available_reference_paths: list[str] | None = None,
    available_entrypoint_paths: list[str] | None = None,
    allowed_change_ids: list[str] | None = None,
    allowed_requirement_ids: list[str] | None = None,
    allow_planned_verification: bool = False,
    proposal_sha256: str | None = None,
) -> dict[str, Any]:
    """Build the CLI-enforced envelope for one routed segment request."""
    payload_key = {"flows": "flows", "coverage": "coverage_table", "entrypoints": "entrypoints", "tests": "tests"}.get(section)
    if payload_key is None:
        raise ValueError(f"unsupported MVG segment section: {section}")
    source_path, contract_path, flow_id, test_id, reference_path = _resolve_segment_field_schemas(
        section=section, scope_id=scope_id, available_source_paths=available_source_paths,
        available_contract_paths=available_contract_paths, allowed_flow_ids=allowed_flow_ids,
        allowed_test_ids=allowed_test_ids, available_reference_paths=available_reference_paths,
        allow_planned_verification=allow_planned_verification,
    )
    flow, coverage = _build_flow_and_coverage_schemas(
        flow_id=flow_id, test_id=test_id, source_path=source_path,
        contract_path=contract_path, reference_path=reference_path,
        allowed_requirement_ids=allowed_requirement_ids,
    )
    entrypoint, test = _build_entrypoint_and_test_schemas(
        section=section, flow_id=flow_id, test_id=test_id,
        allowed_flow_ids=allowed_flow_ids, allowed_test_paths=allowed_test_paths,
        available_entrypoint_paths=available_entrypoint_paths,
        allow_planned_verification=allow_planned_verification,
    )
    payload_schema = _array({"flows": flow, "coverage_table": coverage, "entrypoints": entrypoint, "tests": test}[payload_key])
    if (section == "tests" and allowed_test_ids == [] and not allow_planned_verification) or (section == "flows" and allowed_test_ids == []):
        payload_schema["maxItems"] = 0
    schema: dict[str, Any] = {
        "type": "object",
        "required": ["schema_version", "analysis_identity_sha256", "section", "scope_id", payload_key],
        "properties": {
            "schema_version": {"type": "string", "const": pm.SEGMENT_SCHEMA},
            "analysis_identity_sha256": {"type": "string", "const": identity},
            "section": {"type": "string", "const": section},
            "scope_id": {"type": "string", "const": scope_id},
            payload_key: payload_schema,
        },
        "additionalProperties": False,
    }
    if section == "flows" and allowed_change_ids is not None:
        schema["required"].append("change_reviews")
        schema["properties"]["change_reviews"] = _array(_strict_object({
            "id": {"type": "string", "enum": allowed_change_ids},
            "reason": _NONEMPTY_STRING,
            "authority_ref": reference_path,
            "authority_review": _strict_object({"status": {"type": "string", "const": "reviewed"}, "rationale": _NONEMPTY_STRING}),
        }))
    if proposal_sha256 is not None:
        schema["properties"]["proposal_sha256"] = {"type": "string", "const": proposal_sha256}
        schema["required"].append("proposal_sha256")
    return schema


EXPORTS = ("segment_output_schema",)
