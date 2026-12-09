"""Input set baseline validation."""

from __future__ import annotations

from typing import Any


def _validate_baseline_header(_owner, doc, expected_task_id, resume_ref):
    if type(doc) is not dict:
        _owner._fail(
            _owner.codec.ReasonCode.SCHEMA_VALIDATION_FAILED,
            stage=_owner.codec.Stage.SCHEMA,
            entity_id=str(expected_task_id),
            expected="InputSet JSON object",
            actual=type(doc).__name__,
            resume_ref=resume_ref,
        )
    if doc.get("schema_version") != _owner.SCHEMA:
        _owner._fail(
            _owner.codec.ReasonCode.SCHEMA_VALIDATION_FAILED,
            stage=_owner.codec.Stage.SCHEMA,
            entity_id=str(expected_task_id),
            expected=_owner.SCHEMA,
            actual=doc.get("schema_version"),
            resume_ref=resume_ref,
        )
    if type(doc.get("task_id")) is not int:
        _owner._fail(
            _owner.codec.ReasonCode.SCHEMA_VALIDATION_FAILED,
            stage=_owner.codec.Stage.SCHEMA,
            entity_id=str(expected_task_id),
            expected="integer task_id",
            actual=type(doc.get("task_id")).__name__,
            resume_ref=resume_ref,
        )
    if doc.get("task_id") != expected_task_id:
        _owner._fail(
            _owner.codec.ReasonCode.MAPPING_MISMATCH,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=str(expected_task_id),
            expected=expected_task_id,
            actual=doc.get("task_id"),
            resume_ref=resume_ref,
        )
    route = doc.get("route")
    if type(route) is not str or route not in ("B", "A", "explicit_not_enabled_a"):
        _owner._fail(
            _owner.codec.ReasonCode.SCHEMA_VALIDATION_FAILED,
            stage=_owner.codec.Stage.SCHEMA,
            entity_id=str(expected_task_id),
            expected="baseline route in ('B', 'A', 'explicit_not_enabled_a')",
            actual=route,
            resume_ref=resume_ref,
        )
    uses_cand = doc.get("uses_candidate_binding")
    if type(uses_cand) is not bool:
        _owner._fail(
            _owner.codec.ReasonCode.SCHEMA_VALIDATION_FAILED,
            stage=_owner.codec.Stage.SCHEMA,
            entity_id=str(expected_task_id),
            expected="boolean uses_candidate_binding",
            actual=type(uses_cand).__name__,
            resume_ref=resume_ref,
        )
    claimed_digest = doc.get("input_set_digest")
    if type(claimed_digest) is not str or _owner._DIGEST_RE.fullmatch(claimed_digest) is None:
        _owner._fail(
            _owner.codec.ReasonCode.SCHEMA_VALIDATION_FAILED,
            stage=_owner.codec.Stage.SCHEMA,
            entity_id=str(expected_task_id),
            expected="sha256:<64 hex> baseline input_set_digest",
            actual=claimed_digest,
            resume_ref=resume_ref,
        )
    items = doc.get("items")
    if type(items) is not list or not items:
        _owner._fail(
            _owner.codec.ReasonCode.SCHEMA_VALIDATION_FAILED,
            stage=_owner.codec.Stage.SCHEMA,
            entity_id=str(expected_task_id),
            expected="nonempty baseline items list",
            actual=type(items).__name__,
            resume_ref=resume_ref,
        )
    return route, uses_cand, claimed_digest, items


def _validate_baseline_rows(_owner, items, expected_task_id, resume_ref):
    seen_keys: set[tuple[str, str]] = set()
    for row in items:
        if type(row) is not dict or not _owner._ITEM_REQUIRED_KEYS <= set(row):
            _owner._fail(
                _owner.codec.ReasonCode.SCHEMA_VALIDATION_FAILED,
                stage=_owner.codec.Stage.SCHEMA,
                entity_id=str(expected_task_id),
                expected=sorted(_owner._ITEM_REQUIRED_KEYS),
                actual=sorted(row.keys()) if type(row) is dict else type(row).__name__,
                resume_ref=resume_ref,
            )
        for skey in ("category", "locator", "normalization_mode", "codec_version"):
            if type(row[skey]) is not str or not row[skey]:
                _owner._fail(
                    _owner.codec.ReasonCode.SCHEMA_VALIDATION_FAILED,
                    stage=_owner.codec.Stage.SCHEMA,
                    entity_id=str(expected_task_id),
                    expected=f"nonempty string {skey}",
                    actual=type(row[skey]).__name__ if type(row[skey]) is not str else row[skey],
                    resume_ref=resume_ref,
                )
        if type(row["return_stage"]) is not str or row["return_stage"] not in _owner.STAGE_RANK:
            _owner._fail(
                _owner.codec.ReasonCode.SCHEMA_VALIDATION_FAILED,
                stage=_owner.codec.Stage.SCHEMA,
                entity_id=str(expected_task_id),
                expected=list(_owner.STAGE_ORDER),
                actual=row["return_stage"],
                resume_ref=resume_ref,
            )
        for dkey in ("raw_digest", "normalized_digest"):
            if type(row[dkey]) is not str or _owner._DIGEST_RE.fullmatch(row[dkey]) is None:
                _owner._fail(
                    _owner.codec.ReasonCode.SCHEMA_VALIDATION_FAILED,
                    stage=_owner.codec.Stage.SCHEMA,
                    entity_id=str(expected_task_id),
                    expected=f"valid sha256 {dkey}",
                    actual=row[dkey],
                    resume_ref=resume_ref,
                )
        if type(row["committed"]) is not bool or type(row["sealed_log"]) is not bool:
            _owner._fail(
                _owner.codec.ReasonCode.SCHEMA_VALIDATION_FAILED,
                stage=_owner.codec.Stage.SCHEMA,
                entity_id=str(expected_task_id),
                expected="boolean committed and sealed_log flags",
                actual={"committed": row["committed"], "sealed_log": row["sealed_log"]},
                resume_ref=resume_ref,
            )
        if type(row["details"]) is not dict:
            _owner._fail(
                _owner.codec.ReasonCode.SCHEMA_VALIDATION_FAILED,
                stage=_owner.codec.Stage.SCHEMA,
                entity_id=str(expected_task_id),
                expected="object details field",
                actual=type(row["details"]).__name__,
                resume_ref=resume_ref,
            )
        ikey = (row["category"], row["locator"])
        if ikey in seen_keys:
            _owner._fail(
                _owner.codec.ReasonCode.CONFLICT,
                stage=_owner.codec.Stage.SCHEMA,
                entity_id=str(expected_task_id),
                expected="unique (category, locator) in baseline items",
                actual=list(ikey),
                resume_ref=resume_ref,
            )
        seen_keys.add(ikey)


def _validate_comparison_documents(_owner, current, baseline):
    if type(current) is not dict:
        _owner._fail(
            _owner.codec.ReasonCode.SCHEMA_VALIDATION_FAILED,
            stage=_owner.codec.Stage.SCHEMA,
            expected="InputSet JSON object for current",
            actual=type(current).__name__,
        )
    if type(baseline) is not dict:
        _owner._fail(
            _owner.codec.ReasonCode.SCHEMA_VALIDATION_FAILED,
            stage=_owner.codec.Stage.SCHEMA,
            expected="InputSet JSON object for baseline",
            actual=type(baseline).__name__,
        )
    raw_tid = current.get("task_id")
    if type(raw_tid) is not int or raw_tid < 1:
        _owner._fail(
            _owner.codec.ReasonCode.SCHEMA_VALIDATION_FAILED,
            stage=_owner.codec.Stage.SCHEMA,
            expected="positive integer task_id in current InputSet",
            actual=raw_tid,
        )
    task_id = _owner.codec.validate_task_id(raw_tid)
    _owner._validate_baseline_doc(baseline, expected_task_id=task_id, resume_ref=None)
    _owner._validate_baseline_doc(current, expected_task_id=task_id, resume_ref=None)
    return task_id


def _validate_baseline_doc(_owner, doc: Any, *, expected_task_id: int, resume_ref: str | None) -> dict[str, Any]:
    route, uses_cand, claimed_digest, items = _validate_baseline_header(_owner, doc, expected_task_id, resume_ref)
    _validate_baseline_rows(_owner, items, expected_task_id, resume_ref)
    recomputed = _owner.compute_input_set_digest(
        task_id=expected_task_id,
        route=route,
        uses_candidate_binding=uses_cand,
        items=items,
    )
    if recomputed != claimed_digest:
        _owner._fail(
            _owner.codec.ReasonCode.DIGEST_MISMATCH,
            stage=_owner.codec.Stage.CONTENT,
            entity_id=str(expected_task_id),
            expected=recomputed,
            actual=claimed_digest,
            resume_ref=resume_ref,
        )
    return doc
