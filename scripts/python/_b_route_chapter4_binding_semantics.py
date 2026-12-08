"""Chapter4 binding semantics."""

from __future__ import annotations

from typing import Any


def _implementation_semantics(_owner, binding):
    commands: list[dict[str, Any]] = []
    read_only_states: list[dict[str, Any]] = []
    adapters: list[dict[str, Any]] = []
    bindings_list: list[dict[str, Any]] = []
    scenes_and_resources: list[dict[str, Any]] = []
    planned_objects: list[dict[str, Any]] = []
    existing_objects: list[dict[str, Any]] = []

    for obj in binding.get("implementation_objects", []):
        meta = _owner._parse_prefixed_json(obj.get("lifecycle", ""), _owner.STAGE4_LIFECYCLE_PREFIX) or {}
        base_entry = {
            "id": obj["id"],
            "kind": obj["kind"],
            "availability": obj["availability"],
            "responsible_task_ids": list(obj["responsible_task_ids"]),
            "expected_type": obj["expected_type"],
            "later_checks": list(obj["later_checks"]),
            "target_ref": _owner.deepcopy(obj["target_ref"]),
            "handoff": meta.get("handoff"),
        }
        if obj["availability"] == "planned":
            planned_objects.append(_owner.deepcopy(base_entry))
        else:
            existing_objects.append(_owner.deepcopy(base_entry))

        kind = obj["kind"]
        if kind == "command":
            commands.append(
                {
                    **base_entry,
                    "owner": meta.get("owner"),
                    "preconditions": list(meta.get("preconditions", [])),
                    "postconditions": list(meta.get("postconditions", [])),
                    "invariants": list(meta.get("invariants", [])),
                    "contract_ref": meta.get("contract_ref"),
                }
            )
        elif kind == "read_only_state":
            read_only_states.append(
                {
                    **base_entry,
                    "single_owner": meta.get("single_owner"),
                    "read_only_views": list(meta.get("read_only_views", [])),
                    "forbidden_direct_writers": list(meta.get("forbidden_direct_writers", ["adapter", "ui"])),
                    "contract_ref": meta.get("contract_ref"),
                }
            )
        elif kind == "adapter":
            adapters.append(
                {
                    **base_entry,
                    "dependencies": list(meta.get("dependencies", [])),
                    "lifecycle_spec": meta.get("lifecycle"),
                    "forbidden_arbitration": bool(meta.get("forbidden_arbitration", True)),
                }
            )
        elif kind == "binding":
            bindings_list.append(
                {
                    **base_entry,
                    "control_to_target": _owner.deepcopy(meta.get("control_to_target", [])),
                }
            )
        elif kind in ("scene", "resource"):
            scenes_and_resources.append(
                {
                    **base_entry,
                    "scene_entry": list(meta.get("scene_entry", [])),
                    "scene_return": list(meta.get("scene_return", [])),
                }
            )
    return commands, read_only_states, adapters, bindings_list, scenes_and_resources, planned_objects, existing_objects


def _tagged_binding_semantics(_owner, binding):
    parts_summary: dict[str, dict[str, Any]] = {}
    ui_slice: dict[str, Any] = {
        "applicable": False,
        "rationale": "",
        "inputs": [],
        "methods": [],
        "wiring": [],
        "human_zones": [],
        "chapter7_required": False,
    }
    for part in binding.get("parts", []):
        part_meta: dict[str, Any] = {}
        plain_resps: list[str] = []
        ui_meta = _owner._parse_prefixed_json(part.get("rationale", ""), _owner.STAGE4_UI_PREFIX)
        if ui_meta is not None:
            ui_slice = _owner.deepcopy(ui_meta)
        for resp in part.get("responsibilities", []):
            parsed_part = _owner._parse_prefixed_json(resp, _owner.STAGE4_PART_PREFIX)
            if parsed_part is not None:
                part_meta.update(parsed_part)
                continue
            parsed_ui = _owner._parse_prefixed_json(resp, _owner.STAGE4_UI_PREFIX)
            if parsed_ui is not None:
                ui_slice = _owner.deepcopy(parsed_ui)
                continue
            plain_resps.append(resp)
        parts_summary[part["kind"]] = {
            "applicability": part["applicability"],
            "rationale": part["rationale"].split(" | " + _owner.STAGE4_UI_PREFIX, 1)[0],
            "responsibilities": plain_resps,
            "stage4_meta": part_meta,
        }

    obligations_summary: list[dict[str, Any]] = []
    for obl in binding.get("obligations", []):
        obl_meta = _owner._parse_prefixed_json(obl.get("responsibility", ""), _owner.STAGE4_OBL_PREFIX) or {}
        plain_resp = obl["responsibility"].split(" | " + _owner.STAGE4_OBL_PREFIX, 1)[0]
        obligations_summary.append(
            {
                "id": obl["id"],
                "requirement_ids": list(obl["requirement_ids"]),
                "flow_ids": list(obl["flow_ids"]),
                "test_ids": list(obl["test_ids"]),
                "responsibility": plain_resp,
                "verification_refs": _owner.deepcopy(obl["verification_refs"]),
                "stage4_meta": obl_meta,
            }
        )
    return parts_summary, ui_slice, obligations_summary


def _parse_prefixed_json(_owner, text: str, prefix: str) -> dict[str, Any] | None:
    if not isinstance(text, str):
        return None
    idx = text.find(prefix)
    if idx < 0:
        return None
    payload_text = text[idx + len(prefix) :].strip()
    value = _owner.codec.strict_json_loads(payload_text)
    if type(value) is not dict:
        _owner._fail(
            _owner.codec.ReasonCode.SCHEMA_VALIDATION_FAILED,
            "JSON object in Stage-4 semantic tag",
            type(value).__name__,
            stage=_owner.codec.Stage.CONTENT,
            return_stage="4",
        )
    return value


def extract_stage4_semantics(_owner, plan: dict[str, Any], binding: dict[str, Any]) -> dict[str, Any]:
    """Parse complete Stage-4 implementation semantics directly from formal plan and binding records.

    Works on clean clones without any logs/ directory or local operation store.
    """
    _owner._require(
        type(plan) is dict and plan.get("schema_version") == "newrouge.b-route-plan.v1",
        "formal newrouge.b-route-plan.v1 document",
        plan.get("schema_version") if type(plan) is dict else type(plan).__name__,
        _owner.codec.ReasonCode.SCHEMA_MISMATCH,
        stage=_owner.codec.Stage.SCHEMA,
        return_stage="3B",
    )
    _owner._require(
        type(binding) is dict and binding.get("schema_version") == "newrouge.b-route-binding.v1",
        "formal newrouge.b-route-binding.v1 document",
        binding.get("schema_version") if type(binding) is dict else type(binding).__name__,
        _owner.codec.ReasonCode.SCHEMA_MISMATCH,
        stage=_owner.codec.Stage.SCHEMA,
        return_stage="4",
    )
    _owner._require(
        binding.get("plan_id") == plan.get("plan_id"),
        plan.get("plan_id"),
        binding.get("plan_id"),
        _owner.codec.ReasonCode.MAPPING_MISMATCH,
        entity_id=str(binding.get("plan_id")),
        return_stage="4",
    )
    _owner._require(
        binding.get("stage") in ("4", "5"),
        "binding stage 4 or 5",
        binding.get("stage"),
        _owner.codec.ReasonCode.SEMANTIC_ERROR,
        entity_id=binding["plan_id"],
        return_stage="4",
    )

    commands, read_only_states, adapters, bindings_list, scenes_and_resources, planned_objects, existing_objects = _implementation_semantics(_owner,
        binding,
    )
    parts_summary, ui_slice, obligations_summary = _tagged_binding_semantics(_owner, binding)

    return {
        "schema_version": _owner.STAGE4_SEMANTICS_SCHEMA,
        "plan_id": plan["plan_id"],
        "plan_revision": plan["revision"],
        "binding_revision": binding["binding_revision"],
        "stage": binding["stage"],
        "task_ids": sorted(m["task_id"] for m in binding.get("task_mappings", [])),
        "task_mappings": _owner.deepcopy(binding.get("task_mappings", [])),
        "parts": parts_summary,
        "commands": commands,
        "read_only_states": read_only_states,
        "adapters": adapters,
        "bindings": bindings_list,
        "scenes_and_resources": scenes_and_resources,
        "obligations": obligations_summary,
        "ui_slice": ui_slice,
        "planned_objects": planned_objects,
        "existing_objects": existing_objects,
        **_owner.FLAGS,
    }
