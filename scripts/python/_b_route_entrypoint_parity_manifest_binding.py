"""Entrypoint parity manifest binding."""

from __future__ import annotations


def _match_governed_manifest_binding(_owner, root_path, bref, tid, origins_rel, norm_manifest):
    if not isinstance(bref, dict) or not isinstance(bref.get("path"), str) or not bref["path"].strip():
        return False, _owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=str(tid),
            expected="valid typed binding_ref with path",
            actual={"binding_ref": bref, "return_stage": "5"},
            resume_ref=origins_rel,
        )
    brel = _owner._norm_rel(bref["path"])
    try:
        bpath = _owner.inventory.safe_input(root_path, brel, allow_logs=False)
    except (_owner.codec.CodecError, ValueError, OSError) as exc:
        return False, _owner._diag(
            _owner.codec.ReasonCode.UNSAFE_PATH,
            stage=_owner.codec.Stage.PATH,
            entity_id=str(tid),
            expected=brel,
            actual={"error": str(exc), "return_stage": "5"},
            resume_ref=brel,
        )
    if not bpath.is_file():
        return False, _owner._diag(
            _owner.codec.ReasonCode.FILE_NOT_FOUND,
            stage=_owner.codec.Stage.PATH,
            entity_id=str(tid),
            expected=brel,
            actual={"exists": False, "return_stage": "5"},
            resume_ref=brel,
        )
    try:
        bdoc = _owner.codec.strict_json_loads(bpath.read_bytes())
    except _owner.codec.CodecError as err:
        d = err.diagnostic.to_dict()
        d["resume_ref"] = brel
        return False, d
    if not isinstance(bdoc, dict):
        return False, _owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            stage=_owner.codec.Stage.DECODE,
            entity_id=str(tid),
            expected="binding JSON object",
            actual={"path": brel, "return_stage": "5"},
            resume_ref=brel,
        )
    return _owner._json_contains_exact_path(bdoc, norm_manifest), None


def _resolve_manifest_task_matches(_owner, root_path, origins_doc, manifest_rel, norm_manifest, origins_rel):
    matched: list[int] = []
    for row in origins_doc.get("tasks") or []:
        if not isinstance(row, dict):
            return [], _owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id=manifest_rel,
                expected="object row in task-origins.v1.json",
                actual={"row_type": type(row).__name__, "return_stage": "3C"},
                resume_ref=origins_rel,
            )
        try:
            tid = _owner.ch6_gate.parse_strict_task_id(row.get("task_id"))
        except _owner.codec.CodecError as err:
            d = err.diagnostic.to_dict()
            d["resume_ref"] = origins_rel
            return [], d
        row_origin = str(row.get("origin") or "").strip()
        if row_origin not in {"B", "A"}:
            return [], _owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id=str(tid),
                expected="provable origin ('B' or 'A') in task-origins.v1.json",
                actual={"task_id": tid, "origin": row_origin, "return_stage": "3C"},
                resume_ref=origins_rel,
            )
        if row_origin == "A":
            continue
        brefs = row.get("binding_refs")
        if not isinstance(brefs, list) or not brefs:
            return [], _owner._diag(
                _owner.codec.ReasonCode.MISSING_REQUIRED_FIELD,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id=str(tid),
                expected="non-empty binding_refs for B-origin task",
                actual={"task_id": tid, "binding_refs": brefs, "return_stage": "5"},
                resume_ref=origins_rel,
            )
        for bref in brefs:
            matches, binding_diag = _match_governed_manifest_binding(_owner,
                root_path, bref, tid, origins_rel, norm_manifest,
            )
            if binding_diag is not None:
                return [], binding_diag
            if matches:
                matched.append(tid)
    return matched, None
