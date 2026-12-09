"""Input set item comparison."""

from __future__ import annotations

from typing import Any
import _b_route_input_set_baseline_validation as _baseline_validation


def _record_added_input_item(_owner, cat, loc, c_row, base_map, curr_map, invalidated):
    add_stage = c_row["return_stage"]
    if cat == "flow_peer_task":
        # Flow peer membership enters the InputSet strictly via Stage-5 MVG manifests.
        add_stage = "5"
    elif cat == "dependency_producer" and loc.startswith("dependency_producer:task:"):
        tid_str = loc.split(":", 2)[2]
        fp_key = ("flow_peer_task", f"flow_peer:task:{tid_str}")
        dt_key = ("dependency_task", f"dependency:task:{tid_str}")
        if fp_key in curr_map and fp_key not in base_map and dt_key not in curr_map:
            add_stage = "5"
    invalidated.append(
        {
            "category": cat,
            "locator": loc,
            "change_kind": "added",
            "return_stage": add_stage,
            "baseline_digest": None,
            "current_digest": c_row["normalized_digest"],
        }
    )


def _record_removed_input_item(_owner, cat, loc, b_row, base_map, curr_map, invalidated):
    rem_stage = b_row["return_stage"]
    if cat == "flow_peer_task":
        rem_stage = "5"
    elif cat == "dependency_producer" and loc.startswith("dependency_producer:task:"):
        tid_str = loc.split(":", 2)[2]
        fp_key = ("flow_peer_task", f"flow_peer:task:{tid_str}")
        dt_key = ("dependency_task", f"dependency:task:{tid_str}")
        if fp_key in base_map and fp_key not in curr_map and dt_key not in base_map:
            rem_stage = "5"
    elif cat == "stage4_obligation_meta" and loc.startswith("stage4_obligation_meta:"):
        pid = loc.split(":", 1)[1]
        curr_b = curr_map.get(("binding", f"binding:{pid}"))
        if curr_b is not None and curr_b.get("details", {}).get("stage") == "5":
            rem_stage = "5"
    invalidated.append(
        {
            "category": cat,
            "locator": loc,
            "change_kind": "removed",
            "return_stage": rem_stage,
            "baseline_digest": b_row["normalized_digest"],
            "current_digest": None,
        }
    )


def _record_changed_input_item(_owner, cat, loc, b_row, c_row, invalidated):
    b_sig = (
        b_row["normalization_mode"],
        b_row["codec_version"],
        b_row["normalized_digest"],
        b_row["committed"],
    )
    c_sig = (
        c_row["normalization_mode"],
        c_row["codec_version"],
        c_row["normalized_digest"],
        c_row["committed"],
    )
    if b_sig != c_sig:
        b_stage = b_row["return_stage"]
        c_stage = c_row["return_stage"]
        if (
            cat in ("binding", "task_origins", "dependency_producer", "stage4_obligation_meta")
            and _owner.STAGE_RANK[c_stage] > _owner.STAGE_RANK[b_stage]
        ):
            stage = c_stage
        else:
            stage = _owner._earliest_stage([b_stage, c_stage]) or "5"
        invalidated.append(
            {
                "category": cat,
                "locator": loc,
                "change_kind": "changed",
                "return_stage": stage,
                "baseline_digest": b_row["normalized_digest"],
                "current_digest": c_row["normalized_digest"],
            }
        )


def _compare_input_item_maps(_owner, base_map, curr_map):
    invalidated: list[dict[str, Any]] = []
    for key in sorted(set(base_map) | set(curr_map)):
        cat, loc = key
        b_row = base_map.get(key)
        c_row = curr_map.get(key)
        if b_row is None and c_row is not None:
            _record_added_input_item(_owner, cat, loc, c_row, base_map, curr_map, invalidated)
        elif b_row is not None and c_row is None:
            _record_removed_input_item(_owner, cat, loc, b_row, base_map, curr_map, invalidated)
        elif b_row is not None and c_row is not None:
            _record_changed_input_item(_owner, cat, loc, b_row, c_row, invalidated)
    return invalidated


def compare_input_sets(_owner, baseline: dict[str, Any], current: dict[str, Any]) -> dict[str, Any]:
    """Compare two validated InputSet payloads and compute invalidated_items + return_stage."""
    task_id = _baseline_validation._validate_comparison_documents(_owner, current, baseline)

    base_map = {(row["category"], row["locator"]): row for row in baseline["items"]}
    curr_map = {(row["category"], row["locator"]): row for row in current["items"]}

    invalidated = _compare_input_item_maps(_owner, base_map, curr_map)

    if baseline["route"] != current["route"]:
        invalidated.append(
            {
                "category": "route",
                "locator": f"route:task:{task_id}",
                "change_kind": "changed",
                "return_stage": "3C",
                "baseline_digest": None,
                "current_digest": None,
            }
        )

    if baseline["uses_candidate_binding"] != current["uses_candidate_binding"]:
        cand_stages = [
            row["return_stage"]
            for row in (*baseline["items"], *current["items"])
            if row["category"] == "binding" and not row["committed"]
        ]
        invalidated.append(
            {
                "category": "candidate_binding",
                "locator": f"candidate_binding:task:{task_id}",
                "change_kind": "changed",
                "return_stage": _owner._earliest_stage(cand_stages) or "4",
                "baseline_digest": None,
                "current_digest": None,
            }
        )

    b_digest = baseline["input_set_digest"]
    c_digest = current["input_set_digest"]
    is_fresh = (b_digest == c_digest) and not invalidated
    ret_stage: str | None = None
    diagnostics: list[dict[str, Any]] = []
    if not is_fresh:
        ret_stage = _owner._earliest_stage([row["return_stage"] for row in invalidated]) or "5"
        diagnostics.append(
            _owner._diag(
                _owner.codec.ReasonCode.INPUT_STALE,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id=str(task_id),
                expected=b_digest,
                actual={
                    "current_digest": c_digest,
                    "return_stage": ret_stage,
                    "invalidated_count": len(invalidated),
                },
                resume_ref=invalidated[0]["locator"] if invalidated else None,
            )
        )
    return {
        "compared": True,
        "fresh": is_fresh,
        "status": "fresh" if is_fresh else "stale",
        "baseline_digest": b_digest,
        "current_digest": c_digest,
        "return_stage": ret_stage,
        "invalidated_items": invalidated,
        "diagnostics": diagnostics,
    }
