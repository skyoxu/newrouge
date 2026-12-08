"""Chapter6 recovery external journal inventory."""

from __future__ import annotations

from typing import Any


def _scan_external_pending_journals(_owner, root_path, tid, scope_set, entity_id):
    for rel_dir, default_stage in (
        ("logs/ci/b-route-operations", "3C"),
        ("logs/ci/b-route-chapter4-binding", "4"),
        ("logs/ci/b-route-stage5-obligations", "5"),
    ):
        base = root_path / rel_dir
        if not _owner.os.path.lexists(base):
            continue
        try:
            _owner.inventory.no_reparse(base)
            if not base.is_dir():
                continue
            subdirs = sorted(base.iterdir())
        except (_owner.codec.CodecError, OSError, ValueError) as exc:
            diag = _owner._diag(
                _owner.codec.ReasonCode.UNSAFE_PATH,
                stage=_owner.codec.Stage.PATH,
                entity_id=entity_id,
                expected=f"safe directory {rel_dir}",
                actual={"error": f"{type(exc).__name__}: {exc}", "return_stage": default_stage},
                resume_ref=rel_dir,
            )
            return {
                "ok": False,
                "blocked": True,
                "reason_code": _owner.codec.ReasonCode.UNSAFE_PATH.value,
                "reason": f"unsafe_journal_dir:{rel_dir}",
                "return_stage": default_stage,
                "resume_ref": rel_dir,
                "post_edit_preserved": True,
                "legacy_routes": [],
                "pending_operations": [],
                "diagnostics": [diag],
            }
        for sub in subdirs:
            blocked = _inspect_external_journal_folder(_owner, root_path, tid, scope_set, entity_id, default_stage, sub)
            if blocked is not None:
                return blocked


def _load_external_journal_document(_owner, jfile, jrel, entity_id, default_stage, sub):
    try:
        _owner.inventory.no_reparse(jfile)
        if not jfile.is_file():
            raise ValueError("journal path is not a regular file")
        parsed = _owner.codec.strict_json_loads(jfile.read_bytes())
        if not isinstance(parsed, dict):
            raise ValueError("journal root must be a JSON object")
    except (_owner.codec.CodecError, OSError, ValueError) as exc:
        diag = _owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            stage=_owner.codec.Stage.DECODE,
            entity_id=entity_id,
            expected="valid B-route journal JSON",
            actual={"path": jrel, "error": f"{type(exc).__name__}: {exc}", "return_stage": default_stage},
            resume_ref=jrel,
        )
        return None, {
            "ok": False,
            "blocked": True,
            "reason_code": _owner.codec.ReasonCode.CONFLICT.value,
            "reason": f"damaged_b_route_journal:{sub.name}",
            "return_stage": default_stage,
            "resume_ref": jrel,
            "post_edit_preserved": True,
            "legacy_routes": [],
            "pending_operations": [{"operation_id": sub.name, "resume_ref": jrel}],
            "diagnostics": [diag],
        }
    return parsed, None


def _inspect_external_journal_file(_owner, root_path, tid, scope_set, entity_id, default_stage, sub, fname):
    jfile = sub / fname
    if not _owner.os.path.lexists(jfile):
        return None
    jrel = _owner._repo_rel(root_path, jfile)
    parsed, blocked = _load_external_journal_document(_owner, jfile, jrel, entity_id, default_stage, sub)
    if blocked is not None:
        return blocked
    state = str(parsed.get("state") or parsed.get("status") or "").strip().lower()
    if state not in _owner._INCOMPLETE_EXTERNAL_STATES:
        return None
    if not _owner._operation_overlaps_scope(parsed, tid, scope_set):
        return None
    ext_targets: list[dict[str, Any]] = []
    for key in ("targets", "writes", "files", "entries"):
        rows = parsed.get(key)
        if isinstance(rows, list):
            ext_targets.extend(r for r in rows if isinstance(r, dict))
    post_edit_diag = _owner._check_journal_target_post_edits(
        root_path,
        ext_targets,
        resume_ref=jrel,
        entity_id=entity_id,
    )
    if post_edit_diag is not None:
        return {
            "ok": False,
            "blocked": True,
            "reason_code": _owner.codec.ReasonCode.CONFLICT.value,
            "reason": f"b_route_journal_post_edit_conflict:{sub.name}",
            "return_stage": default_stage,
            "resume_ref": jrel,
            "post_edit_preserved": True,
            "legacy_routes": [],
            "pending_operations": [{"operation_id": sub.name, "resume_ref": jrel}],
            "diagnostics": [post_edit_diag],
        }
    diag = _owner._diag(
        _owner.codec.ReasonCode.PENDING,
        stage=_owner.codec.Stage.BUNDLE,
        entity_id=entity_id,
        expected="completed B-route journal before Chapter 6 execution",
        actual={"operation_id": sub.name, "state": state, "return_stage": default_stage},
        resume_ref=jrel,
    )
    return {
        "ok": False,
        "blocked": True,
        "reason_code": _owner.codec.ReasonCode.PENDING.value,
        "reason": f"b_route_pending_operation:{sub.name}",
        "return_stage": default_stage,
        "resume_ref": jrel,
        "post_edit_preserved": True,
        "legacy_routes": [],
        "pending_operations": [{"operation_id": sub.name, "resume_ref": jrel}],
        "diagnostics": [diag],
    }


def _inspect_external_journal_folder(_owner, root_path, tid, scope_set, entity_id, default_stage, sub):
    if sub.name in {"operations", "locks"}:
        return None
    try:
        _owner.inventory.no_reparse(sub)
        if not sub.is_dir():
            return None
    except (_owner.codec.CodecError, OSError, ValueError) as exc:
        sub_rel = _owner._repo_rel(root_path, sub)
        diag = _owner._diag(
            _owner.codec.ReasonCode.UNSAFE_PATH,
            stage=_owner.codec.Stage.PATH,
            entity_id=entity_id,
            expected="non-reparse journal directory",
            actual={"path": sub_rel, "error": str(exc), "return_stage": default_stage},
            resume_ref=sub_rel,
        )
        return {
            "ok": False,
            "blocked": True,
            "reason_code": _owner.codec.ReasonCode.UNSAFE_PATH.value,
            "reason": f"unsafe_journal_subdir:{sub.name}",
            "return_stage": default_stage,
            "resume_ref": sub_rel,
            "post_edit_preserved": True,
            "legacy_routes": [],
            "pending_operations": [],
            "diagnostics": [diag],
        }
    for fname in ("apply-journal.json", "public-sync-journal.json", "operation.json"):
        blocked = _inspect_external_journal_file(_owner, root_path, tid, scope_set, entity_id, default_stage, sub, fname)
        if blocked is not None:
            return blocked
