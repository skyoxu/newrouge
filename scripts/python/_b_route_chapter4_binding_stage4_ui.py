"""Chapter4 binding stage4 ui."""

from __future__ import annotations

from typing import Any


def _prepare_governed_ui_slice(_owner, ui_req, plan_id, parts_map):
    inputs = list(ui_req.get("inputs") or [])
    methods = list(ui_req.get("methods") or [])
    wiring = list(ui_req.get("wiring") or [])
    human_zones = list(ui_req.get("human_zones") or [])
    modified_zones = list(ui_req.get("modified_zones") or [])
    direct_writes = list(ui_req.get("direct_state_writes") or [])

    _owner._require(
        bool(inputs) and bool(methods) and bool(wiring),
        "nonempty UI inputs, methods, and wiring lists",
        {"inputs": inputs, "methods": methods, "wiring": wiring},
        _owner.codec.ReasonCode.SEMANTIC_ERROR,
        entity_id=plan_id,
        return_stage="4",
    )
    missing_zones = [z for z in _owner.REQUIRED_HUMAN_ZONES if z not in human_zones]
    _owner._require(
        not missing_zones,
        list(_owner.REQUIRED_HUMAN_ZONES),
        {"human_zones": human_zones, "missing": missing_zones},
        _owner.codec.ReasonCode.SEMANTIC_ERROR,
        entity_id=plan_id,
        return_stage="4",
    )
    encroached = sorted(set(modified_zones) & set(_owner.REQUIRED_HUMAN_ZONES))
    _owner._require(
        not encroached,
        "zero modifications encroaching on human-owned zones (layout, art, animation)",
        {"encroached_zones": encroached},
        _owner.codec.ReasonCode.SEMANTIC_ERROR,
        entity_id=plan_id,
        return_stage="4",
    )
    _owner._require(
        not direct_writes,
        "zero direct state writes from UI (must route through production commands)",
        {"direct_state_writes": direct_writes},
        _owner.codec.ReasonCode.SEMANTIC_ERROR,
        entity_id=plan_id,
        return_stage="4",
    )
    ui_meta = {
        "applicable": True,
        "rationale": ui_req.get("rationale") or "UI slice governed with human-owned layout/art/animation zones.",
        "inputs": inputs,
        "methods": methods,
        "wiring": wiring,
        "human_zones": sorted(set(human_zones)),
        "chapter7_required": True,
    }
    chapter7_required = True
    # Ensure scene part is applicable when UI is applicable.
    if parts_map["scene"]["applicability"] != "applicable":
        parts_map["scene"]["applicability"] = "applicable"
        parts_map["scene"]["rationale"] = ui_meta["rationale"]
        if not parts_map["scene"]["responsibilities"]:
            parts_map["scene"]["responsibilities"].append("Governed UI scene entry/return and wiring.")
    return ui_meta, chapter7_required


def _build_stage4_ui_metadata(_owner, plan, prior_binding, request, plan_id, plan_ref):
    plan_ui_applicable, plan_no_ui_rationales, parts_map = _owner._plan_ui_policy(plan)
    # Also incorporate prior binding parts if plan had zero flows (legal non-Flow).
    if not plan["definitions"]["flows"]:
        for p in prior_binding.get("parts", []):
            parts_map[p["kind"]] = _owner.deepcopy(p)
            if p["kind"] == "scene" and p["applicability"] == "applicable":
                plan_ui_applicable = True
            elif p["kind"] == "scene" and p["applicability"] == "not_applicable" and p.get("rationale"):
                plan_no_ui_rationales.append(p["rationale"])

    ui_req = request.get("ui_slice")
    if ui_req is None:
        if plan_ui_applicable:
            _owner._fail(
                _owner.codec.ReasonCode.MISSING_REQUIRED_FIELD,
                "explicit ui_slice specification for UI-applicable 3B flow",
                None,
                entity_id=plan_id,
                resume_ref=plan_ref["path"],
                return_stage="4",
            )
        _owner._require(
            bool(plan_no_ui_rationales),
            "3B rationale for non-UI flow",
            plan_id,
            _owner.codec.ReasonCode.SEMANTIC_ERROR,
            entity_id=plan_id,
            resume_ref=plan_ref["path"],
            return_stage="3B",
        )
        ui_meta = {
            "applicable": False,
            "rationale": plan_no_ui_rationales[0],
            "inputs": [],
            "methods": [],
            "wiring": [],
            "human_zones": [],
            "chapter7_required": False,
        }
        chapter7_required = False
    elif ui_req["applicable"] is False:
        _owner._require(
            not plan_ui_applicable and bool(plan_no_ui_rationales),
            "3B explicit rationale when declaring UI not applicable (undeclared UI exemption forbidden)",
            {"plan_ui_applicable": plan_ui_applicable, "plan_no_ui_rationales": plan_no_ui_rationales},
            _owner.codec.ReasonCode.SEMANTIC_ERROR,
            entity_id=plan_id,
            resume_ref=plan_ref["path"],
            return_stage="3B",
        )
        ui_meta = {
            "applicable": False,
            "rationale": ui_req.get("rationale") or plan_no_ui_rationales[0],
            "inputs": [],
            "methods": [],
            "wiring": [],
            "human_zones": [],
            "chapter7_required": False,
        }
        chapter7_required = False
    else:
        ui_meta, chapter7_required = _prepare_governed_ui_slice(_owner, ui_req, plan_id, parts_map)
    return ui_meta, chapter7_required, parts_map


def _plan_ui_policy(_owner, plan: dict[str, Any]) -> tuple[bool, list[str], dict[str, dict[str, Any]]]:
    """Derive 3B UI applicability, non-UI rationales, and four-part applicability from committed 3B plan."""
    flows = plan["definitions"]["flows"]
    ui_applicable = False
    no_ui_rationales: list[str] = []
    merged_parts: dict[str, dict[str, Any]] = {}

    for kind in _owner.PART_KINDS:
        merged_parts[kind] = {
            "kind": kind,
            "applicability": "not_applicable",
            "rationale": f"{kind} is not applicable for this plan.",
            "responsibilities": [],
        }

    for flow in flows:
        if "ui" in flow:
            ui_obj = flow["ui"]
            if ui_obj.get("applicability") == "applicable":
                ui_applicable = True
            else:
                rat = str(ui_obj.get("rationale") or "").strip()
                if rat:
                    no_ui_rationales.append(rat)
        for part in flow.get("parts", []):
            kind = part["kind"]
            if part["applicability"] == "applicable":
                if kind == "scene" and "ui" not in flow:
                    ui_applicable = True
                slot = merged_parts[kind]
                slot["applicability"] = "applicable"
                slot["rationale"] = part["rationale"]
                for resp in part.get("responsibilities", []):
                    if resp not in slot["responsibilities"]:
                        slot["responsibilities"].append(resp)
            else:
                if kind == "scene" and "ui" not in flow:
                    rat = str(part.get("rationale") or "").strip()
                    if rat:
                        no_ui_rationales.append(rat)
                if merged_parts[kind]["applicability"] != "applicable":
                    merged_parts[kind]["rationale"] = part["rationale"]

    return ui_applicable, no_ui_rationales, merged_parts
