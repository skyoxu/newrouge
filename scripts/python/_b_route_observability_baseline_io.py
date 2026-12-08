"""Observability baseline io."""

from __future__ import annotations


def _load_comparable_baseline_candidate(_owner, agg, root, baseline_ref):
    bpath, brel = _owner._safe_rel_path(root, baseline_ref, field="baseline_ref", allow_logs=True)
    if not brel.lower().endswith(".json"):
        raise _owner._error(_owner.codec.ReasonCode.INVALID_ARGUMENT, _owner.codec.Stage.PATH, "baseline_ref",
                     "repository-relative .json path", brel, brel)
    if not _owner.os.path.lexists(bpath):
        agg.add_diagnostic(_owner._make_diag(
            _owner.codec.ReasonCode.FILE_NOT_FOUND, _owner.codec.Stage.PATH, brel,
            "existing historical baseline JSON file", "missing", brel,
            original_locator=_owner._locator(brel, None),
        ))
        return None, {
            "available": False,
            "comparable": False,
            "status": "unknown",
            "reason": "baseline_file_not_found",
            "baseline_ref": brel,
            "factual_deltas": None,
            "is_gate": False,
        }

    bdata, bsha, _ = _owner._read_strict_json(agg, bpath)
    if bdata is None:
        return None, {
            "available": False,
            "comparable": False,
            "status": "corrupt",
            "reason": "baseline_corrupt_json",
            "baseline_ref": brel,
            "factual_deltas": None,
            "is_gate": False,
        }

    bsv = bdata.get("schema_version")
    if type(bsv) is not str or bsv not in _owner.BASELINE_SCHEMA_VERSIONS:
        agg.add_diagnostic(_owner._make_diag(
            _owner.codec.ReasonCode.UNKNOWN_SCHEMA, _owner.codec.Stage.SCHEMA, brel,
            sorted(_owner.BASELINE_SCHEMA_VERSIONS), bsv, brel,
            original_locator=_owner._locator(brel, bsha),
            explicit_category="unknown_version",
        ))
        agg.add_data_gap({
            "kind": "unknown_schema_version",
            "locator": brel,
            "reason_code": _owner.codec.ReasonCode.UNKNOWN_SCHEMA.value,
            "detail": str(bsv),
        })
        return None, {
            "available": False,
            "comparable": False,
            "status": "unknown_schema",
            "reason": "baseline_unknown_schema_version",
            "baseline_ref": _owner._locator(brel, bsha),
            "factual_deltas": None,
            "is_gate": False,
        }
    return (bdata, brel, bsha), None
