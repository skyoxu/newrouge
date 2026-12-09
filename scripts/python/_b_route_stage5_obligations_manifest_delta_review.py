"""Stage5 obligations manifest delta review."""

from __future__ import annotations

from typing import Any


def _review_manifest_deltas(_owner, request, root, saved_public_sync, snapshot, triplet):
    virtual_files: dict[str, bytes] = {}
    sync_entries: list[dict[str, Any]] = []
    public_sync_path_set: set[str] = set()
    delta_specs = list(request.get("manifest_deltas") or [])
    saved_sync_by_path = {e["path"]: e for e in (saved_public_sync or [])}
    seen_delta_paths: set[str] = set()

    for dspec in delta_specs:
        m_path = _owner.codec.validate_reference_path(dspec["manifest_path"])
        _owner._require(
            m_path.casefold() not in seen_delta_paths,
            "unique manifest_path across manifest_deltas",
            m_path,
            _owner.codec.ReasonCode.CONFLICT,
            entity_id=m_path,
            resume_ref=m_path,
            return_stage="5",
        )
        seen_delta_paths.add(m_path.casefold())

        before_raw = _read_manifest_delta_origin(_owner, dspec, m_path, saved_sync_by_path, snapshot)
        after_raw = _build_reviewed_manifest_image(_owner, root, m_path, dspec, before_raw, triplet, virtual_files)
        entry = _seal_manifest_delta_entry(_owner, root, m_path, before_raw, after_raw, saved_sync_by_path)
        sync_entries.append(entry)
        public_sync_path_set.add(m_path)
        virtual_files[m_path] = after_raw
    return public_sync_path_set, sync_entries, virtual_files


def _read_manifest_delta_origin(_owner, dspec, m_path, saved_sync_by_path, snapshot):
    if m_path in saved_sync_by_path:
        before_raw = _owner._decode_b64(saved_sync_by_path[m_path]["before_base64"])
    else:
        before_raw = snapshot.read(m_path, optional=True)
    _owner._require(
        before_raw is not None,
        f"existing MVG manifest before delta at {m_path}",
        m_path,
        _owner.codec.ReasonCode.FILE_NOT_FOUND,
        entity_id=m_path,
        resume_ref=m_path,
        return_stage="5",
    )
    assert before_raw is not None
    if dspec.get("expected_manifest_sha256"):
        actual_before_sha = _owner.mvg_manifest.manifest_sha256(before_raw)
        _owner._require(
            actual_before_sha == dspec["expected_manifest_sha256"],
            dspec["expected_manifest_sha256"],
            actual_before_sha,
            _owner.codec.ReasonCode.INPUT_STALE,
            entity_id=m_path,
            resume_ref=m_path,
            return_stage="5",
        )
    return before_raw


def _build_reviewed_manifest_image(_owner, root, m_path, dspec, before_raw, triplet, virtual_files):
    before_doc = _owner.codec.strict_json_loads(before_raw)
    try:
        updated_doc = _owner.update_mvg_baseline.apply_delta(
            before_doc,
            dspec["delta"],
            root=root,
            validate_final=False,
        )
    except ValueError as exc:
        msg = str(exc)
        code = _owner.codec.ReasonCode.INPUT_STALE if "changed after delta review" in msg else _owner.codec.ReasonCode.SEMANTIC_ERROR
        _owner._fail(
            code,
            "reviewed anti-weakening MVG baseline delta passing update_mvg_baseline.apply_delta",
            {"manifest_path": m_path, "error": msg},
            entity_id=m_path,
            resume_ref=m_path,
            return_stage="5",
        )
    after_raw = _owner.projection.serialized(updated_doc)
    _owner._validate_manifest_decoupled(
        root=root,
        manifest_rel=m_path,
        manifest_raw=after_raw,
        master_tasks=triplet["master"],
        entity_id=m_path,
        virtual_files={**virtual_files, m_path: after_raw},
    )
    return after_raw


def _seal_manifest_delta_entry(_owner, root, m_path, before_raw, after_raw, saved_sync_by_path):
    entry = {
        "path": m_path,
        "kind": "mvg_manifest",
        "before_sha256": _owner.codec.raw_digest(before_raw),
        "before_base64": _owner._encode_b64(before_raw),
        "after_sha256": _owner.codec.raw_digest(after_raw),
        "after_base64": _owner._encode_b64(after_raw),
    }
    if m_path in saved_sync_by_path:
        _owner._require(
            saved_sync_by_path[m_path] == entry,
            "saved public_sync entry matching recomputed manifest delta",
            m_path,
            _owner.codec.ReasonCode.INPUT_STALE,
            entity_id=m_path,
            resume_ref=m_path,
            return_stage="5",
        )
        disk_now = _owner._read_bytes(root, m_path)
        assert disk_now is not None
        _owner._require(
            _owner.codec.raw_digest(disk_now) == entry["after_sha256"],
            entry["after_sha256"],
            _owner.codec.raw_digest(disk_now),
            _owner.codec.ReasonCode.INPUT_STALE,
            entity_id=m_path,
            resume_ref=m_path,
            return_stage="5",
        )
    return entry
