"""Chapter6 recovery legacy pending inventory."""

from __future__ import annotations

from typing import Any


def _read_legacy_pending_routes(_owner, root_path, entity_id):
    try:
        legacy_routes = list(_owner.op_scope.legacy_recovery_routes(root_path))
    except _owner.codec.CodecError as err:
        diag = err.diagnostic.to_dict()
        if diag.get("entity_id") is None:
            diag["entity_id"] = entity_id
        rref = diag.get("resume_ref") or _owner.op_scope.CAP_PENDING
        raw_rc = str(diag.get("reason_code") or _owner.codec.ReasonCode.CONFLICT.value)
        mapped_rc = (
            _owner.codec.ReasonCode.CONFLICT.value
            if raw_rc in {_owner.codec.ReasonCode.INVALID_JSON.value, _owner.codec.ReasonCode.SCHEMA_VALIDATION_FAILED.value}
            else raw_rc
        )
        diag["reason_code"] = mapped_rc
        return [], {
            "ok": False,
            "blocked": True,
            "reason_code": mapped_rc,
            "reason": f"damaged_legacy_pending_journal:{mapped_rc}",
            "return_stage": "3C",
            "resume_ref": rref,
            "post_edit_preserved": True,
            "legacy_routes": [],
            "pending_operations": [],
            "diagnostics": [diag],
        }
    except (OSError, ValueError) as exc:
        diag = _owner._diag(
            _owner.codec.ReasonCode.IDENTITY_UNPROVABLE,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=entity_id,
            expected="readable legacy pending markers and apply journals",
            actual=f"{type(exc).__name__}: {exc}",
            resume_ref=_owner.op_scope.CAP_PENDING,
        )
        return [], {
            "ok": False,
            "blocked": True,
            "reason_code": diag["reason_code"],
            "reason": "legacy_pending_read_error",
            "return_stage": "3C",
            "resume_ref": _owner.op_scope.CAP_PENDING,
            "post_edit_preserved": True,
            "legacy_routes": [],
            "pending_operations": [],
            "diagnostics": [diag],
        }
    return legacy_routes, None


def _check_legacy_recovery_journal_targets(_owner, root_path, entity_id, legacy_routes):
    for route_entry in legacy_routes:
        jrel = str(route_entry.get("journal_path") or route_entry.get("resume_ref") or _owner.op_scope.CAP_PENDING)
        jpath = root_path / jrel
        jdoc: dict[str, Any] | None = None
        if _owner.os.path.lexists(jpath):
            try:
                _owner.inventory.no_reparse(jpath)
                if not jpath.is_file():
                    raise ValueError("legacy journal path is not a regular file")
                parsed_jdoc = _owner.codec.strict_json_loads(jpath.read_bytes())
                if not isinstance(parsed_jdoc, dict):
                    raise ValueError("legacy journal JSON root must be an object")
                jdoc = parsed_jdoc
            except (_owner.codec.CodecError, OSError, ValueError) as exc:
                diag = _owner._diag(
                    _owner.codec.ReasonCode.CONFLICT,
                    stage=_owner.codec.Stage.DECODE,
                    entity_id=entity_id,
                    expected="valid legacy apply journal JSON",
                    actual={"path": jrel, "error": f"{type(exc).__name__}: {exc}", "return_stage": "3C"},
                    resume_ref=jrel,
                )
                return {
                    "ok": False,
                    "blocked": True,
                    "reason_code": _owner.codec.ReasonCode.CONFLICT.value,
                    "reason": "damaged_legacy_apply_journal",
                    "return_stage": "3C",
                    "resume_ref": jrel,
                    "post_edit_preserved": True,
                    "legacy_routes": legacy_routes,
                    "pending_operations": [],
                    "diagnostics": [diag],
                }
        targets = list((jdoc or {}).get("entries") or (jdoc or {}).get("targets") or (jdoc or {}).get("writes") or [])
        post_edit_diag = _owner._check_journal_target_post_edits(
            root_path,
            targets,
            resume_ref=jrel,
            entity_id=entity_id,
        )
        if post_edit_diag is not None:
            return {
                "ok": False,
                "blocked": True,
                "reason_code": _owner.codec.ReasonCode.CONFLICT.value,
                "reason": "legacy_journal_post_edit_conflict",
                "return_stage": "3C",
                "resume_ref": jrel,
                "post_edit_preserved": True,
                "legacy_routes": legacy_routes,
                "pending_operations": [],
                "diagnostics": [post_edit_diag],
            }


def _block_pending_legacy_route(_owner, legacy_routes, entity_id):
    first = legacy_routes[0]
    jrel = str(first.get("journal_path") or first.get("resume_ref") or _owner.op_scope.CAP_PENDING)
    diag = _owner._diag(
        _owner.codec.ReasonCode.PENDING,
        stage=_owner.codec.Stage.BUNDLE,
        entity_id=entity_id,
        expected="resolved legacy apply journal via owning public apply contract",
        actual={
            "kind": first.get("kind"),
            "run_id": first.get("run_id"),
            "scope": first.get("scope") or "unknown",
            "owner_api": first.get("owner_api"),
            "requires_original_confirmation": True,
            "return_stage": "3C",
        },
        resume_ref=jrel,
    )
    return {
        "ok": False,
        "blocked": True,
        "reason_code": _owner.codec.ReasonCode.PENDING.value,
        "reason": f"legacy_pending_journal:{first.get('kind') or 'unknown'}",
        "return_stage": "3C",
        "resume_ref": jrel,
        "post_edit_preserved": True,
        "legacy_routes": legacy_routes,
        "pending_operations": [],
        "diagnostics": [diag],
    }
