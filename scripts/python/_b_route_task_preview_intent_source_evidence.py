"""Task preview intent source evidence."""

from __future__ import annotations

from typing import Any


def _check_string_diff_evidence(
    _owner, ev, entity, ci_path, ledger_blocks, plan_req_ids, allowed_flow_ids,
    check_evidence_path,
):
    if not ev.strip() or ev != ev.strip():
        _owner._fail(
            _owner.codec.ReasonCode.INVALID_TYPE,
            owning_stage="3C",
            entity_id=entity,
            expected="nonempty unpadded anchored source_diff_evidence entry",
            actual=ev,
            resume_ref=ci_path,
            path=ci_path,
        )
    if ev in ledger_blocks or ev in plan_req_ids or ev in allowed_flow_ids:
        return
    if "/" in ev:
        check_evidence_path(ev, entity)
        return
    _owner._fail(
        _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
        owning_stage="3C",
        entity_id=entity,
        expected="source_diff_evidence anchored to a 3A block_id, 3B requirement/flow ID, or existing source path",
        actual=ev,
        resume_ref=ci_path,
        path=ci_path,
    )


def _check_object_diff_evidence(
    _owner, ev, entity, ci_path, ledger_blocks, plan_req_ids, allowed_flow_ids,
    check_evidence_path,
):
    if not ev:
        _owner._fail(
            _owner.codec.ReasonCode.MISSING_REQUIRED_FIELD,
            owning_stage="3C",
            entity_id=entity,
            expected="nonempty anchored source_diff_evidence object",
            actual=ev,
            resume_ref=ci_path,
            path=ci_path,
        )
    anchored = False
    if "block_id" in ev:
        block_id = _owner._validate_nonempty_str(ev["block_id"], f"{entity}.source_diff_evidence.block_id", path=ci_path)
        if ledger_blocks and block_id not in ledger_blocks:
            _owner._fail(
                _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
                owning_stage="3C",
                entity_id=entity,
                expected="source_diff_evidence block_id present in 3A ledger",
                actual=block_id,
                resume_ref=ci_path,
                path=ci_path,
            )
        anchored = True
    if "requirement_id" in ev:
        rid = _owner._validate_nonempty_str(ev["requirement_id"], f"{entity}.source_diff_evidence.requirement_id", path=ci_path)
        if rid not in plan_req_ids:
            _owner._fail(
                _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
                owning_stage="3C",
                entity_id=entity,
                expected="source_diff_evidence requirement_id declared in committed 3B plan",
                actual=rid,
                resume_ref=ci_path,
                path=ci_path,
            )
        anchored = True
    if "flow_id" in ev:
        fid = _owner._validate_nonempty_str(ev["flow_id"], f"{entity}.source_diff_evidence.flow_id", path=ci_path)
        if fid not in allowed_flow_ids:
            _owner._fail(
                _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
                owning_stage="3C",
                entity_id=entity,
                expected="source_diff_evidence flow_id declared in committed 3B plan or catalog",
                actual=fid,
                resume_ref=ci_path,
                path=ci_path,
            )
        anchored = True
    for path_key in ("path", "source_ref"):
        if path_key in ev:
            raw_p = _owner._validate_nonempty_str(ev[path_key], f"{entity}.source_diff_evidence.{path_key}", path=ci_path)
            check_evidence_path(raw_p, entity)
            anchored = True
    if not anchored:
        _owner._fail(
            _owner.codec.ReasonCode.MISSING_REQUIRED_FIELD,
            owning_stage="3C",
            entity_id=entity,
            expected="source_diff_evidence object with block_id, requirement_id, flow_id, path, or source_ref",
            actual=ev,
            resume_ref=ci_path,
            path=ci_path,
        )


def _check_intent_source_refs(
    _owner, evidence, entity, ci_path, ledger_blocks, plan_req_ids, allowed_flow_ids,
    check_evidence_path,
):
    for ev in evidence:
        if isinstance(ev, str):
            _check_string_diff_evidence(_owner,
                ev, entity, ci_path, ledger_blocks, plan_req_ids, allowed_flow_ids, check_evidence_path,
            )
        elif isinstance(ev, dict):
            _check_object_diff_evidence(_owner,
                ev, entity, ci_path, ledger_blocks, plan_req_ids, allowed_flow_ids, check_evidence_path,
            )
        else:
            _owner._fail(
                _owner.codec.ReasonCode.INVALID_TYPE,
                owning_stage="3C",
                entity_id=entity,
                expected="string or object source_diff_evidence entry",
                actual=type(ev).__name__,
                resume_ref=ci_path,
                path=ci_path,
            )


def _build_intent_governance_check(_owner, obs, ci_path, ledger_blocks, plan_req_ids, allowed_flow_ids):
    def check_evidence_path(raw_ref: str, entity: str) -> None:
        base_path = raw_ref.split("#", 1)[0].split(":", 1)[0]
        canonical = _owner.preflight.path(base_path)
        obs.read(canonical)

    def check_governance_fields(op: dict[str, Any], entity: str) -> None:
        scope = op.get("scope")
        if not (
            (isinstance(scope, str) and scope.strip())
            or (isinstance(scope, dict) and bool(scope))
        ):
            _owner._fail(
                _owner.codec.ReasonCode.MISSING_REQUIRED_FIELD,
                owning_stage="3C",
                entity_id=entity,
                expected="nonempty scope for update/split/merge/retire",
                actual=scope,
                resume_ref=ci_path,
                path=ci_path,
            )
        evidence = op.get("source_diff_evidence")
        if type(evidence) is not list or not evidence:
            _owner._fail(
                _owner.codec.ReasonCode.MISSING_REQUIRED_FIELD,
                owning_stage="3C",
                entity_id=entity,
                expected="nonempty source_diff_evidence list grounded in 3A/3B sources",
                actual=evidence,
                resume_ref=ci_path,
                path=ci_path,
            )
        _check_intent_source_refs(_owner,
            evidence, entity, ci_path, ledger_blocks, plan_req_ids, allowed_flow_ids, check_evidence_path,
        )
        lineage = op.get("lineage")
        if type(lineage) is not dict or not lineage:
            _owner._fail(
                _owner.codec.ReasonCode.MISSING_REQUIRED_FIELD,
                owning_stage="3C",
                entity_id=entity,
                expected="explicit lineage mapping for update/split/merge/retire",
                actual=lineage,
                resume_ref=ci_path,
                path=ci_path,
            )
        rationale = op.get("rationale")
        if type(rationale) is not str or not rationale.strip():
            _owner._fail(
                _owner.codec.ReasonCode.MISSING_REQUIRED_FIELD,
                owning_stage="3C",
                entity_id=entity,
                expected="nonempty rationale for update/split/merge/retire",
                actual=rationale,
                resume_ref=ci_path,
                path=ci_path,
            )
    return check_governance_fields
