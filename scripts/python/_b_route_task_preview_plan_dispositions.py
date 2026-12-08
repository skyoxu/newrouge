"""Task preview plan dispositions."""

from __future__ import annotations

from typing import Any


def _verify_plan_dispositions(_owner, plan: dict[str, Any], plan_path: str) -> dict[str, Any]:
    req_by_id = {row["requirement_id"]: row for row in plan["requirements"]}
    ver_by_id: dict[str, dict[str, Any]] = {}
    for row in plan["requirement_verification"]:
        rid = row["requirement_id"]
        if rid in ver_by_id:
            _owner._fail(
                _owner.codec.ReasonCode.MAPPING_MISMATCH,
                owning_stage="3B",
                stage=_owner.codec.Stage.CONTENT,
                entity_id=rid,
                expected="unique authoritative requirement_verification entry per requirement_id",
                actual="duplicate requirement_verification entry",
                resume_ref=plan_path,
                path=plan_path,
            )
        ver_by_id[rid] = row
        if row["disposition"] == "source_gap":
            _owner._fail(
                _owner.codec.ReasonCode.SEMANTIC_ERROR,
                owning_stage="3B",
                stage=_owner.codec.Stage.CONTENT,
                entity_id=rid,
                expected="resolved disposition (flow | other_verification | deferred); source_gap blocks 3C",
                actual={"disposition": "source_gap", "rationale": row.get("rationale")},
                resume_ref=plan_path,
                path=plan_path,
            )

    app_by_id = {row["requirement_id"]: row for row in plan["applicability"]}
    for rid, row in app_by_id.items():
        if row["disposition"] == "source_gap":
            _owner._fail(
                _owner.codec.ReasonCode.SEMANTIC_ERROR,
                owning_stage="3B",
                stage=_owner.codec.Stage.CONTENT,
                entity_id=rid,
                expected="resolved applicability disposition; source_gap blocks 3C",
                actual={"disposition": "source_gap", "rationale": row.get("rationale")},
                resume_ref=plan_path,
                path=plan_path,
            )

    dedup_evidence: list[dict[str, Any]] = []
    seen_evidence: set[tuple[str, str]] = set()
    for row in plan.get("requirement_evidence", []):
        key = (row["requirement_id"], row["evidence_id"])
        if key not in seen_evidence:
            seen_evidence.add(key)
            dedup_evidence.append(_owner.copy.deepcopy(row))

    route_memberships: list[dict[str, Any]] = []
    seen_routes: set[tuple[str, str]] = set()
    for row in plan.get("requirement_route_memberships", []):
        key = (row["requirement_id"], row["flow_id"])
        if key not in seen_routes:
            seen_routes.add(key)
            route_memberships.append(_owner.copy.deepcopy(row))

    counts = {"flow": 0, "other_verification": 0, "deferred": 0, "source_gap": 0}
    for row in ver_by_id.values():
        counts[row["disposition"]] = counts.get(row["disposition"], 0) + 1

    return {
        "requirements": req_by_id,
        "verifications": ver_by_id,
        "applicability": app_by_id,
        "route_memberships": route_memberships,
        "shared_evidence": dedup_evidence,
        "dispositions_summary": counts,
    }


def _load_triplet(_owner, obs: preflight.Observations) -> dict[str, Any]:
    master_raw = obs.read(_owner.inventory.TRIPLET["master"])
    back_raw = obs.read(_owner.inventory.TRIPLET["back"])
    gameplay_raw = obs.read(_owner.inventory.TRIPLET["gameplay"])
    master_doc = _owner.codec.strict_json_loads(master_raw)
    back_doc = _owner.codec.strict_json_loads(back_raw)
    gameplay_doc = _owner.codec.strict_json_loads(gameplay_raw)
    try:
        master_tasks, view_ids = _owner.records.TaskJoinContext(
            master=master_doc, back=back_doc, gameplay=gameplay_doc
        ).indexes()
    except _owner.codec.CodecError as error:
        tagged = _owner._tag_diagnostic(
            error.diagnostic,
            owning_stage="3C",
            resume_ref=_owner.inventory.TRIPLET["master"],
            path=_owner.inventory.TRIPLET["master"],
        )
        raise _owner.codec.CodecError(
            _owner.codec.Diagnostic(
                error.diagnostic.reason_code,
                error.diagnostic.stage or _owner.codec.Stage.BUNDLE,
                tagged["entity_id"],
                tagged["expected"],
                tagged["actual"],
                tagged["resume_ref"],
            )
        ) from error

    back_by_tid = {row["taskmaster_id"]: row for row in back_doc}
    gameplay_by_tid = {row["taskmaster_id"]: row for row in gameplay_doc}
    back_by_bid = {row["id"]: row for row in back_doc}
    gameplay_by_bid = {row["id"]: row for row in gameplay_doc}
    return {
        "documents": {"master": master_doc, "back": back_doc, "gameplay": gameplay_doc},
        "master": master_tasks,
        "view_ids": view_ids,
        "back_by_tid": back_by_tid,
        "gameplay_by_tid": gameplay_by_tid,
        "back_by_bid": back_by_bid,
        "gameplay_by_bid": gameplay_by_bid,
    }
