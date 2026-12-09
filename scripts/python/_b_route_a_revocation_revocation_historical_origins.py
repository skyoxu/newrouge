"""Revocation historical origins."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _read_historical_revocation_sources(_owner, root_path):
    pol_raw, pol_doc = _owner._read_json(root_path, _owner.POLICY_PATH)
    orig_raw, orig_doc = _owner._read_json(root_path, _owner.ORIGINS_PATH)
    cat_raw, _ = _owner._read_json(root_path, _owner.CATALOG_PATH)
    _, m_doc = _owner._read_json(root_path, _owner.a_exit_gate.TRIPLET["master"])
    _, b_doc = _owner._read_json(root_path, _owner.a_exit_gate.TRIPLET["back"])
    _, g_doc = _owner._read_json(root_path, _owner.a_exit_gate.TRIPLET["gameplay"])
    return pol_raw, pol_doc, orig_raw, orig_doc, cat_raw, m_doc, b_doc, g_doc


def _verify_historical_read_scope_authority(
    _owner, pol_doc, root_path, orig_doc, sample_tid, has_full_prot_archive, expect_revoked_policy,
    post_code_cleanup,
):
    sb = pol_doc.get("switch_boundary") or {}
    a_write_allowed = sb.get("a_write_allowed")
    allowed_ops = list(sb.get("allowed_a_operations") or [])
    if expect_revoked_policy and not (
        a_write_allowed is False and allowed_ops == list(_owner.REVOKED_ALLOWED_A_OPERATIONS)
    ):
        return {
            "ok": False,
            "route": "blocked",
            "a_write_allowed": a_write_allowed,
            "allowed_a_operations": allowed_ops,
        }
    for auth_ref in sb.get("authority_refs") or []:
        if not isinstance(auth_ref, dict):
            return {"ok": False, "route": "blocked", "a_write_allowed": a_write_allowed, "allowed_a_operations": allowed_ops}
        for fentry in auth_ref.get("files") or []:
            fpath = fentry.get("path") if isinstance(fentry, dict) else None
            fdg = fentry.get("raw_digest") if isinstance(fentry, dict) else None
            if type(fpath) is not str or type(fdg) is not str:
                return {"ok": False, "route": "blocked", "a_write_allowed": a_write_allowed, "allowed_a_operations": allowed_ops}
            fraw = _owner._read_bytes(root_path, fpath, optional=fpath.startswith("logs/"))
            if fraw is not None and _owner.codec.raw_digest(fraw) != fdg:
                return {"ok": False, "route": "blocked", "a_write_allowed": a_write_allowed, "allowed_a_operations": allowed_ops}
            if fraw is None and not fpath.startswith("logs/"):
                return {"ok": False, "route": "blocked", "a_write_allowed": a_write_allowed, "allowed_a_operations": allowed_ops}

    if not post_code_cleanup and has_full_prot_archive:
        orig_ro = _owner.task_resolver.resolve_task_origin(root_path, sample_tid, operation="resume-task")
        fab = orig_ro.get("frozen_a_boundary") or {}
        ro_ok = bool(
            orig_ro.get("ok")
            and orig_ro.get("route") in ("A", "B")
            and (not expect_revoked_policy or orig_ro.get("route") == "B" or fab.get("a_write_allowed") is False)
        )
        return {
            "ok": ro_ok,
            "route": orig_ro.get("route"),
            "a_write_allowed": fab.get("a_write_allowed") if orig_ro.get("route") == "A" else a_write_allowed,
            "allowed_a_operations": fab.get("allowed_a_operations") if orig_ro.get("route") == "A" else allowed_ops,
        }
    b_ids = {
        r["task_id"]
        for r in (orig_doc.get("tasks") or [])
        if isinstance(r, dict) and type(r.get("task_id")) is int
    }
    return {
        "ok": True,
        "route": "B" if sample_tid in b_ids else "A",
        "a_write_allowed": a_write_allowed,
        "allowed_a_operations": allowed_ops,
    }


def _pick_sample_legacy_a_task_id(_owner, root: Path) -> int | None:
    """Find a historical legacy-A task ID (present in Taskmaster master, absent from B origins)."""
    try:
        _, m_doc = _owner._read_json(root, _owner.a_exit_gate.TRIPLET["master"], optional=True)
        _, o_doc = _owner._read_json(root, _owner.ORIGINS_PATH, optional=True)
        if not isinstance(m_doc, dict) or not isinstance(o_doc, dict):
            return None
        b_ids = {
            r["task_id"]
            for r in (o_doc.get("tasks") or [])
            if isinstance(r, dict) and type(r.get("task_id")) is int
        }
        master_ids = sorted(
            r["id"]
            for r in ((m_doc.get("master") or {}).get("tasks") or [])
            if isinstance(r, dict) and type(r.get("id")) is int
        )
        # Prefer Task 128 if it is still a legacy-A task (proven frozen-A baseline).
        if 128 in master_ids and 128 not in b_ids:
            return 128
        for tid in master_ids:
            if tid not in b_ids:
                return tid
    except (_owner.codec.CodecError, OSError, ValueError):
        return None
    return None


def _expected_historical_task_ids_from_governance(_owner, root_path: Path, pol_doc: dict[str, Any], orig_doc: dict[str, Any]) -> tuple[bool, set[int], bool]:
    """Verify frozen_a_refs & frozen_legacy_refs and collect expected historical task IDs + archive presence."""
    frozen_a_refs = pol_doc.get("frozen_a_refs")
    frozen_legacy_refs = orig_doc.get("frozen_legacy_refs")
    if not isinstance(frozen_a_refs, list) or not frozen_a_refs or not isinstance(frozen_legacy_refs, list) or not frozen_legacy_refs:
        return False, set(), False
    expected_ids: set[int] = set()
    snapshot_files_seen = 0
    snapshot_archives_complete = True
    for ref_group in (frozen_a_refs, frozen_legacy_refs):
        for fref in ref_group:
            if not isinstance(fref, dict) or not isinstance(fref.get("files"), list) or not fref["files"]:
                return False, set(), False
            owner = fref.get("owner")
            for fentry in fref["files"]:
                fpath = fentry.get("path") if isinstance(fentry, dict) else None
                fdg = fentry.get("raw_digest") if isinstance(fentry, dict) else None
                if type(fpath) is not str or type(fdg) is not str:
                    return False, set(), False
                is_log = fpath.startswith("logs/")
                fraw = _owner._read_bytes(root_path, fpath, optional=is_log)
                if fraw is None:
                    if not is_log:
                        return False, set(), False
                    if owner == "frozen_a_inventory":
                        snapshot_archives_complete = False
                    continue
                if _owner.codec.raw_digest(fraw) != fdg:
                    return False, set(), False
                if fpath.endswith(".json"):
                    fdoc = _owner.codec.strict_json_loads(fraw)
                    if not isinstance(fdoc, dict):
                        return False, set(), False
                    for key in ("task_ids", "included_task_ids"):
                        vals = fdoc.get(key)
                        if isinstance(vals, list):
                            for v in vals:
                                if type(v) is int and v >= 1:
                                    expected_ids.add(v)
                    if owner == "frozen_a_inventory":
                        snapshot_files_seen += 1
                        for trow in fdoc.get("tasks") or []:
                            if isinstance(trow, dict) and type(trow.get("task_id")) is int:
                                expected_ids.add(trow["task_id"])
                        for crow in ((fdoc.get("frozen_a") or {}).get("candidates") or []):
                            if isinstance(crow, dict) and type(crow.get("task_id")) is int:
                                expected_ids.add(crow["task_id"])
                        snap_dir = (root_path / fpath).parent
                        if not (snap_dir / "inventory.json").is_file() or not (snap_dir / "raw").is_dir():
                            snapshot_archives_complete = False
    return True, expected_ids, (snapshot_files_seen > 0 and snapshot_archives_complete)


def _verify_historical_origin_readonly(_owner, root_path: Path, sample_tid: int, *, post_code_cleanup: bool, expect_revoked_policy: bool) -> dict[str, Any]:
    """Read-only verification of historical origin/triplet/authority records (with or without raw/*.bin archive)."""
    pol_raw, pol_doc, orig_raw, orig_doc, cat_raw, m_doc, b_doc, g_doc = _read_historical_revocation_sources(
        _owner, root_path,
    )
    if (
        pol_raw is None
        or orig_raw is None
        or cat_raw is None
        or not isinstance(m_doc, dict)
        or not isinstance(b_doc, list)
        or not isinstance(g_doc, list)
    ):
        return {"ok": False, "route": "blocked", "a_write_allowed": None, "allowed_a_operations": None}
    if not (
        _owner.records.validate_record(pol_raw, path=_owner.POLICY_PATH).ok
        and _owner.records.validate_record(orig_raw, path=_owner.ORIGINS_PATH).ok
        and _owner.records.validate_record(cat_raw, path=_owner.CATALOG_PATH).ok
        and isinstance(pol_doc, dict)
        and isinstance(orig_doc, dict)
    ):
        return {"ok": False, "route": "blocked", "a_write_allowed": None, "allowed_a_operations": None}
    try:
        master_by_id, _ = _owner.records.TaskJoinContext(master=m_doc, back=b_doc, gameplay=g_doc).indexes()
    except _owner.codec.CodecError:
        return {"ok": False, "route": "blocked", "a_write_allowed": None, "allowed_a_operations": None}
    mapped_view_tids = {
        row["taskmaster_id"]
        for row in (*b_doc, *g_doc)
        if isinstance(row, dict) and type(row.get("taskmaster_id")) is int
    }
    if sample_tid not in master_by_id or sample_tid not in mapped_view_tids:
        return {"ok": False, "route": "blocked", "a_write_allowed": None, "allowed_a_operations": None}
    refs_ok, expected_hist_ids, has_full_prot_archive = _owner._expected_historical_task_ids_from_governance(
        root_path, pol_doc, orig_doc,
    )
    if not refs_ok:
        return {"ok": False, "route": "blocked", "a_write_allowed": None, "allowed_a_operations": None}
    if any(tid not in master_by_id or tid not in mapped_view_tids for tid in expected_hist_ids):
        return {"ok": False, "route": "blocked", "a_write_allowed": None, "allowed_a_operations": None}

    return _verify_historical_read_scope_authority(
        _owner, pol_doc, root_path, orig_doc, sample_tid, has_full_prot_archive, expect_revoked_policy,
        post_code_cleanup,
    )
