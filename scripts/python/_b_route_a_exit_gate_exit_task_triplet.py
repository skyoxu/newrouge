"""Exit task triplet."""

from __future__ import annotations

from typing import Any


def _read_exit_task_triplet(_owner, diagnostics, authority_missing_or_corrupt, root_path):
    triplet_raw_digests: dict[str, str | None] = {}
    master_by_id: dict[int, dict[str, _owner.Any]] = {}
    back_by_id: dict[int, list[dict[str, _owner.Any]]] = {}
    gameplay_by_id: dict[int, list[dict[str, _owner.Any]]] = {}

    m_raw, m_doc, m_err = _owner._safe_read_json(root_path, _owner.TRIPLET["master"])
    triplet_raw_digests[_owner.TRIPLET["master"]] = _owner.codec.raw_digest(m_raw) if m_raw is not None else None
    if m_err is not None or not isinstance(m_doc, dict) or not isinstance((m_doc.get("master") or {}).get("tasks"), list):
        authority_missing_or_corrupt = True
        diagnostics.append(m_err or _owner._diag(
            _owner.codec.ReasonCode.SCHEMA_VALIDATION_FAILED,
            _owner.codec.Stage.SCHEMA,
            _owner.TRIPLET["master"],
            "Taskmaster master.tasks list",
            type(m_doc).__name__,
            _owner.TRIPLET["master"],
        ))
    else:
        for row in m_doc["master"]["tasks"]:
            if isinstance(row, dict) and type(row.get("id")) is int and row["id"] >= 1:
                if row["id"] in master_by_id:
                    authority_missing_or_corrupt = True
                    diagnostics.append(_owner._diag(
                        _owner.codec.ReasonCode.CONFLICT,
                        _owner.codec.Stage.SCHEMA,
                        f"task:{row['id']}",
                        "unique master task id",
                        "duplicate_task_id",
                        _owner.TRIPLET["master"],
                    ))
                master_by_id[row["id"]] = row
            else:
                authority_missing_or_corrupt = True
                diagnostics.append(_owner._diag(
                    _owner.codec.ReasonCode.INVALID_TYPE,
                    _owner.codec.Stage.SCHEMA,
                    _owner.TRIPLET["master"],
                    "task object with positive integer id",
                    row.get("id") if isinstance(row, dict) else type(row).__name__,
                    _owner.TRIPLET["master"],
                ))

    view_docs: dict[str, list[_owner.Any] | None] = {"back": None, "gameplay": None}
    view_raws: dict[str, bytes | None] = {"back": None, "gameplay": None}
    for key, target_map in (("back", back_by_id), ("gameplay", gameplay_by_id)):
        rel = _owner.TRIPLET[key]
        v_raw, v_doc, v_err = _owner._safe_read_json(root_path, rel)
        view_raws[key] = v_raw
        triplet_raw_digests[rel] = _owner.codec.raw_digest(v_raw) if v_raw is not None else None
        if v_err is not None or not isinstance(v_doc, list):
            authority_missing_or_corrupt = True
            diagnostics.append(v_err or _owner._diag(
                _owner.codec.ReasonCode.SCHEMA_VALIDATION_FAILED,
                _owner.codec.Stage.SCHEMA,
                rel,
                f"Taskmaster {key} view list",
                type(v_doc).__name__,
                rel,
            ))
        else:
            view_docs[key] = v_doc
            for row in v_doc:
                if isinstance(row, dict) and type(row.get("taskmaster_id")) is int and row["taskmaster_id"] >= 1:
                    target_map.setdefault(row["taskmaster_id"], []).append(row)
    return authority_missing_or_corrupt, triplet_raw_digests, master_by_id, back_by_id, gameplay_by_id, m_raw, m_doc, m_err, view_docs, view_raws


def _build_exit_task_join(
    _owner, diagnostics, authority_missing_or_corrupt, inflight_before_candidates, pol_doc, root_path,
    cat_raw, cat_doc, orig_doc, m_raw, m_doc, m_err, view_docs, view_raws,
):
    task_join: _owner.records.TaskJoinContext | None = None
    if (
        m_err is None
        and m_raw is not None
        and isinstance(m_doc, dict)
        and view_raws["back"] is not None
        and view_raws["gameplay"] is not None
        and isinstance(view_docs["back"], list)
        and isinstance(view_docs["gameplay"], list)
    ):
        try:
            import _b_route_fast_cache as fast_cache
            _docs_cached, _mt_cached, _vw_cached, task_join = fast_cache.cached_triplet_join(
                m_raw, view_raws["back"], view_raws["gameplay"], readonly=True
            )
        except _owner.codec.CodecError as exc:
            authority_missing_or_corrupt = True
            diagnostics.append(exc.diagnostic.to_dict())
            task_join = None

    if (
        pol_doc is not None
        and cat_doc is not None
        and orig_doc is not None
        and cat_raw is not None
        and task_join is not None
    ):
        try:
            _owner.records.published_bundle(
                root_path,
                catalog_raw=cat_raw,
                scope_ids=None,
                task_join=task_join,
                extra_candidates=inflight_before_candidates,
            )
        except _owner.codec.CodecError as exc:
            authority_missing_or_corrupt = True
            diagnostics.append(exc.diagnostic.to_dict())
        except (OSError, RuntimeError, ValueError) as exc:
            authority_missing_or_corrupt = True
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.IDENTITY_UNPROVABLE,
                _owner.codec.Stage.BUNDLE,
                _owner.CATALOG_PATH,
                "valid published B-route bundle",
                str(exc)[:200],
                _owner.CATALOG_PATH,
            ))
    return authority_missing_or_corrupt


def _project_exit_task_definitions(
    _owner, diagnostics, authority_missing_or_corrupt, triplet_raw_digests, master_by_id, back_by_id,
    gameplay_by_id,
):
    t_cache_key: tuple[str, str, str] | None = None
    if (
        not authority_missing_or_corrupt
        and triplet_raw_digests.get(_owner.TRIPLET["master"]) is not None
        and triplet_raw_digests.get(_owner.TRIPLET["back"]) is not None
        and triplet_raw_digests.get(_owner.TRIPLET["gameplay"]) is not None
    ):
        t_cache_key = (
            str(triplet_raw_digests[_owner.TRIPLET["master"]]),
            str(triplet_raw_digests[_owner.TRIPLET["back"]]),
            str(triplet_raw_digests[_owner.TRIPLET["gameplay"]]),
        )
    triplet_entry = None
    if t_cache_key is not None:
        with _owner._EXIT_GATE_CACHE_LOCK:
            triplet_entry = _owner._TRIPLET_PROJECTION_CACHE.get(t_cache_key)
    if triplet_entry is not None:
        cached_tp, cached_ts, triplet_projection_digest = triplet_entry
        task_projections = dict(cached_tp)
        task_statuses = dict(cached_ts)
    else:
        task_projections = {}
        task_statuses = {}
        for tid in sorted(master_by_id):
            m_row = master_by_id[tid]
            task_statuses[str(tid)] = str(m_row.get("status", ""))
            b_rows = back_by_id.get(tid, [])
            g_rows = gameplay_by_id.get(tid, [])
            if b_rows or g_rows:
                try:
                    proj_obj = {
                        "master": _owner.protection.task_definition_projection(m_row),
                        "back": [_owner.protection.task_definition_projection(row) for row in b_rows],
                        "gameplay": [_owner.protection.task_definition_projection(row) for row in g_rows],
                    }
                    task_projections[tid] = _owner.codec.canonical_digest(proj_obj)
                except _owner.codec.CodecError as exc:
                    authority_missing_or_corrupt = True
                    diagnostics.append(exc.diagnostic.to_dict())

        triplet_projection_digest = _owner.codec.canonical_digest({
            "projections": {str(k): v for k, v in sorted(task_projections.items())},
            "statuses": task_statuses,
        })
        if t_cache_key is not None and not authority_missing_or_corrupt:
            stored_tp = (
                dict(task_projections),
                dict(task_statuses),
                triplet_projection_digest,
            )
            with _owner._EXIT_GATE_CACHE_LOCK:
                if len(_owner._TRIPLET_PROJECTION_CACHE) >= 16:
                    _owner._TRIPLET_PROJECTION_CACHE.clear()
                _owner._TRIPLET_PROJECTION_CACHE[t_cache_key] = stored_tp
    return authority_missing_or_corrupt, triplet_projection_digest, task_projections
