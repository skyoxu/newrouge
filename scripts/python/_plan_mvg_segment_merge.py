"""Bounded segment merge helpers for MVG planning proposals."""

from __future__ import annotations

import json
from copy import deepcopy
from typing import Any

from _plan_mvg_runtime import pm


def _validate_merge_inputs(base: dict[str, Any], segments: list[dict[str, Any]]) -> None:
    from _mvg_requirement_accounting import key_errors, manifest_key_errors

    shape_errors = key_errors(base) + manifest_key_errors(base)
    for segment in segments:
        if not isinstance(segment, dict):
            raise ValueError("planning_segment_invalid")
        shape_errors += key_errors(segment)
        for field in ("flows", "tests", "coverage_table", "entrypoints"):
            if field in segment and (
                not isinstance(segment[field], list)
                or any(not isinstance(row, dict) for row in segment[field])
            ):
                shape_errors.append("planning_segment_" + field + "_invalid")
        for family, key in (("flows", "id"), ("tests", "id")):
            if isinstance(segment.get(family), list) and any(
                not isinstance(row.get(key), str) for row in segment[family] if isinstance(row, dict)
            ):
                shape_errors.append("planning_segment_" + family + "_key_invalid")
    if shape_errors:
        raise ValueError(";".join(shape_errors))


def _merge_segment_accounting(
    result: dict[str, Any],
    segment: dict[str, Any],
    input_accounting_keys: set[tuple[Any, ...]],
    *,
    repair: bool,
) -> None:
    from _mvg_requirement_accounting import EVIDENCE, VERIFICATION, evidence_rows, key_errors, verification_rows

    if VERIFICATION not in segment and EVIDENCE not in segment:
        return
    errors = key_errors(segment)
    if errors:
        raise ValueError(";".join(errors))
    prior_authority_ids = {row["requirement_id"] for row in verification_rows(result)}
    result.setdefault(VERIFICATION, verification_rows(result))
    for field, project, keys in (
        (VERIFICATION, verification_rows, ("requirement_id",)),
        (EVIDENCE, evidence_rows, ("requirement_id", "evidence_id")),
    ):
        if field not in segment:
            continue
        target = result.setdefault(field, project(result))
        existing = {tuple(row.get(key) for key in keys): row for row in target}
        for row in segment[field]:
            key = tuple(row.get(key) for key in keys)
            input_key = (field, *key)
            if input_key in input_accounting_keys:
                raise ValueError(field + "_duplicate:" + ":".join(key) + ":segments")
            input_accounting_keys.add(input_key)
            if key in existing and existing[key] != row:
                if not repair:
                    raise ValueError(field + "_conflict:" + ":".join(key))
                existing[key].clear()
                existing[key].update(deepcopy(row))
            elif key not in existing:
                target.append(deepcopy(row))
                existing[key] = target[-1]
    if EVIDENCE in segment:
        for row in segment[EVIDENCE]:
            authority_row = next(
                (item for item in result.get(VERIFICATION, []) if item.get("requirement_id") == row["requirement_id"]),
                None,
            )
            if (
                authority_row is not None
                and row["requirement_id"] in prior_authority_ids
                and row["evidence_id"] not in authority_row.get("evidence_ids", [])
            ):
                authority_row.setdefault("evidence_ids", []).append(row["evidence_id"])


def _merge_segment_routes(
    result: dict[str, Any],
    segment: dict[str, Any],
    input_pairs: set[tuple[str, str]],
    *,
    repair: bool,
) -> None:
    if pm.ROUTE_FIELD not in segment:
        return
    errors = pm.pair_errors(segment[pm.ROUTE_FIELD])
    if errors:
        raise ValueError(";".join(errors))
    if pm.ROUTE_FIELD not in result:
        result[pm.ROUTE_FIELD] = pm.memberships(result)
    target_routes = result[pm.ROUTE_FIELD]
    route_map = {(row["requirement_id"], row["flow_id"]): row for row in target_routes}
    for row in segment[pm.ROUTE_FIELD]:
        pair = (row["requirement_id"], row["flow_id"])
        if pair in input_pairs:
            raise ValueError(f"requirement_route_pair_duplicate:{pair[0]}:{pair[1]}:segments")
        input_pairs.add(pair)
        if pair in route_map:
            if route_map[pair] != row and not repair:
                raise ValueError(f"requirement_route_pair_conflict:{pair[0]}:{pair[1]}")
            route_map[pair].update(deepcopy(row))
        else:
            target_routes.append(deepcopy(row))
            route_map[pair] = target_routes[-1]


def _merge_segment_sections(
    result: dict[str, Any],
    flows: list[dict[str, Any]],
    flow_map: dict[str, dict[str, Any]],
    segment: dict[str, Any],
) -> None:
    coverage_ids = [row.get("requirement_id") for row in segment.get("coverage_table", []) if isinstance(row, dict)]
    duplicate_ids = sorted({rid for rid in coverage_ids if coverage_ids.count(rid) > 1}, key=str)
    if duplicate_ids:
        raise ValueError(";".join(f"coverage_requirement_duplicate:{rid}" for rid in duplicate_ids))
    if "change_reviews" in segment:
        replaced_ids = {str(row.get("id")) for row in segment.get("flows", []) if isinstance(row, dict)}
        result["change_reviews"] = [
            row for row in result.get("change_reviews", []) if str(row.get("id")) not in replaced_ids
        ]
        result["change_reviews"].extend(json.loads(json.dumps(segment["change_reviews"])))
    for row in segment.get("flows", []) or []:
        if not isinstance(row, dict) or not str(row.get("id") or "").strip():
            continue
        row = deepcopy(row)
        if "handoffs" in row:
            row["handoffs"] = pm._canonical_handoffs(row["handoffs"])
        existing = flow_map.get(str(row["id"]))
        if existing is None:
            flows.append(row)
            flow_map[str(row["id"])] = row
        else:
            if (
                isinstance(existing.get("handoffs"), list)
                and row.get("handoffs") == pm._canonical_handoffs(existing["handoffs"])
            ):
                row["handoffs"] = deepcopy(existing["handoffs"])
            existing.update(row)
    for key in ("coverage_table", "entrypoints", "tests"):
        target = result.setdefault(key, [])
        identity_key = "requirement_id" if key == "coverage_table" else "id" if key == "tests" else None
        if key == "entrypoints":
            by_identity: dict[Any, dict[str, Any]] = {
                (row.get("owner_task"), str(row.get("path") or ""), str(row.get("symbol") or "")): row
                for row in target if isinstance(row, dict)
            }
        else:
            by_identity = {str(row.get(identity_key)): row for row in target if isinstance(row, dict)}
        for row in segment.get(key, []) or []:
            if not isinstance(row, dict):
                continue
            value: Any = (
                (row.get("owner_task"), str(row.get("path") or ""), str(row.get("symbol") or ""))
                if key == "entrypoints"
                else str(row.get(identity_key) or "")
            )
            if value and value in by_identity:
                by_identity[value].update(row)
            elif value:
                target.append(row)
                by_identity[value] = row


def merge_planning_segments(base: dict[str, Any], segments: list[dict[str, Any]], *, repair: bool = False) -> dict[str, Any]:
    """Merge bounded model sections without allowing replacement or deletion."""
    _validate_merge_inputs(base, segments)
    result = json.loads(json.dumps(base))
    manifest = result.setdefault("manifest_candidate", {})
    if "tests" not in result and isinstance(manifest.get("tests"), list):
        result["tests"] = json.loads(json.dumps(manifest["tests"]))
    flows = manifest.setdefault("flows", [])
    flow_map = {str(row.get("id")): row for row in flows if isinstance(row, dict)}
    input_pairs: set[tuple[str, str]] = set()
    input_accounting_keys: set[tuple[Any, ...]] = set()
    for segment in segments:
        _merge_segment_accounting(result, segment, input_accounting_keys, repair=repair)
        _merge_segment_routes(result, segment, input_pairs, repair=repair)
        _merge_segment_sections(result, flows, flow_map, segment)
    coverage = manifest.get("coverage")
    if isinstance(coverage, dict):
        coverage["required_flow_ids"] = [
            str(row.get("id")) for row in flows if isinstance(row, dict) and str(row.get("id") or "").strip()
        ]
    if pm.ROUTE_PROJECTION in result and any(pm.ROUTE_FIELD in segment for segment in segments):
        candidate = {key: value for key, value in result.items() if key != pm.ROUTE_PROJECTION}
        known = {rid for flow in flows for rid in flow.get("requirement_ids", [])}
        if not pm.route_errors(candidate, known):
            result.pop(pm.ROUTE_PROJECTION)
    return result


EXPORTS = ("merge_planning_segments",)
