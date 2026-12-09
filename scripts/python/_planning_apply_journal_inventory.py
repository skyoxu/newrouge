"""Read and cross-check the operation store and pending index."""

from pathlib import Path


def _iter_request_reference_paths(m, frozen: dict) -> list[str]:
    """Extract all request-specific reference paths from a validated frozen request."""
    request = frozen["request"]
    schema_version = request["schema_version"]
    ref_list: list[str] = []
    if schema_version == m.COMPENSATION_REQUEST:
        ref_list.append(request["selection"]["plan_ref"]["path"])
        if request["selection"]["binding_ref"] is not None:
            ref_list.append(request["selection"]["binding_ref"]["path"])
        if "host_review_ref" in request:
            ref_list.append(request["host_review_ref"]["path"])
    elif schema_version == m.TASK_COMPILATION_REQUEST:
        ref_list.append(request["audit_ref"]["path"])
        ref_list.append(request["preview_ref"]["path"])
        for optional_key in ("protection_ref", "manifest_ref", "change_intents_ref"):
            if request.get(optional_key) is not None:
                ref_list.append(request[optional_key]["path"])
    elif schema_version == m.CHAPTER4_BINDING_REQUEST:
        for entry in frozen["refinement"]["public_sync_entries"]:
            ref_list.append(entry["path"])
    elif schema_version == m.STAGE5_OBLIGATIONS_REQUEST:
        for entry in frozen["binding_meta"]["public_sync_entries"]:
            ref_list.append(entry["path"])
    elif schema_version == m.POLICY_SWITCH_REQUEST:
        prereq_ev = request["prerequisites"].get("reward_dual_path_evidence_path")
        if prereq_ev is not None:
            ref_list.append(prereq_ev)
        reh_ref = request["prerequisites"].get("rehearsal_receipt_ref")
        if reh_ref is not None:
            ref_list.append(reh_ref)
    elif schema_version == m.A_REVOCATION_REQUEST:
        prior_ref = request["gate_binding"].get("prior_eligibility_ref")
        if prior_ref is not None:
            ref_list.append(prior_ref)
        comp = request.get("compensates")
        if type(comp) is dict and type(comp.get("operation_id")) is str and comp["operation_id"]:
            ref_list.append("docs/planning/b-route/commits/" + comp["operation_id"] + ".json")
    else:
        material = request["material"]
        for ref_obj in [
            request["review_ref"],
            *([request["host_review_ref"]] if "host_review_ref" in request else []),
            material["handoff_ref"],
            material["protection_ref"],
            *material["authority_refs"],
            *material["lineage_refs"],
        ]:
            ref_list.append(ref_obj["path"])
    return ref_list


def _extract_operation_path_summary(m, value: dict) -> tuple[tuple[str, ...], tuple[str, ...]]:
    frozen = value["frozen"]
    ref_list = [r["path"] for r in frozen["authority_refs"]]
    ref_list.extend(m._iter_request_reference_paths(frozen))
    target_list = [t["path"] for t in frozen["targets"]]
    return tuple(dict.fromkeys(ref_list)), tuple(target_list)


def _recheck_operation_paths(m, root, value, *, _path_summary):
    import stat
    import _b_route_codec as codec
    import _b_route_commit as commit
    pc = commit._PASS_CACHE.get()
    base = Path(root).absolute()
    recheck_key = (base, value.get("frozen_digest"))
    if pc is not None and recheck_key[1] is not None:
        rechecked = pc.setdefault("op_rechecked_digests", set())
        if recheck_key in rechecked:
            return
    frozen = value["frozen"]
    m._operation_references(root, frozen["authority_refs"])
    if pc is not None and _path_summary is not None:
        ref_paths, target_paths = _path_summary
        checked_refs = pc.setdefault("op_checked_ref_strs", set())
        for ref_str in ref_paths:
            rkey = (base, ref_str)
            if rkey not in checked_refs:
                m._operation_path(root, ref_str)
                checked_refs.add(rkey)
    else:
        for ref_str in m._iter_request_reference_paths(frozen):
            m._operation_path(root, ref_str)
        target_paths = tuple(target["path"] for target in frozen["targets"])
    seg_nr = pc.get("op_seg_nr") if pc is not None else None
    checked_targets = pc.setdefault("op_checked_target_strs", set()) if pc is not None else None
    targets = set()
    for t_str in target_paths:
        path = m._operation_path(root, t_str)
        key = m.os.path.normcase(str(path))
        if key in targets:
            m._operation_fail(codec.ReasonCode.CONFLICT, "unique target paths", "duplicate target")
        targets.add(key)
        tkey = (base, t_str)
        if checked_targets is not None and tkey in checked_targets:
            continue
        info = seg_nr.get(path, m._SENTINEL) if seg_nr is not None else m._SENTINEL
        if info is m._SENTINEL:
            info = m._operation_no_reparse(path)
        if info is not None and (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1):
            m._operation_fail(codec.ReasonCode.UNSAFE_PATH, "plain unaliased formal target", t_str)
        if checked_targets is not None:
            checked_targets.add(tkey)
    if pc is not None and recheck_key[1] is not None:
        pc.setdefault("op_rechecked_digests", set()).add(recheck_key)


def _operation_index_row(m, value):
    return {"operation_id": value["operation_id"], "directory_key": m._operation_key(value["operation_id"]),
            "scope_ids": value["frozen"]["scope_ids"], "frozen_digest": value["frozen_digest"], "state": value["state"]}


def operation_inventory(m, root, *, _skip_local_commit):
    """Read the complete store/index pair; never repair an orphan or missing index."""
    import _b_route_codec as codec
    root = Path(root).absolute()
    try:
        home = m._operation_path(root, m.OPERATION_STORE)
        if not home.exists():
            return []
        if not home.is_dir():
            m._operation_fail(codec.ReasonCode.IDENTITY_UNPROVABLE, "operation store directory", "not a directory")
        for entry in home.iterdir():
            m._operation_no_reparse(entry)
            if entry.name not in {"operations", "pending.json", "locks"}:
                m._operation_fail(codec.ReasonCode.IDENTITY_UNPROVABLE, "known complete store entries", entry.name)
            if entry.name in {"operations", "locks"} and not entry.is_dir():
                m._operation_fail(codec.ReasonCode.IDENTITY_UNPROVABLE, "plain store directory", entry.name)
        directory = m._operation_path(root, m.OPERATION_STORE + "/operations")
        values = []

        if directory.exists():
            for child in sorted(directory.iterdir()):
                value, names = _read_inventory_entry(m, root, child, _skip_local_commit, codec)
                values.append(value)
                _validate_entry_local_material(m, root, value, names, _skip_local_commit)
        values.sort(key=lambda value: value["operation_id"])
        if len({value["operation_id"] for value in values}) != len(values):
            m._operation_fail(codec.ReasonCode.CONFLICT, "unique operation IDs", "duplicate operation ID")
        index_path = m._operation_path(root, m.OPERATION_STORE + "/pending.json")
        if not index_path.exists() and not values:
            return []
        index = m._operation_read(root, index_path)
        m._operation_schema(index, "Pending")
        expected = {"schema_version": m.PENDING_SCHEMA, "operations": [m._operation_index_row(value) for value in values]}
        if codec.canonical_digest(index) != codec.canonical_digest(expected):
            m._operation_fail(codec.ReasonCode.CONFLICT, "complete exact operation/index pair", "index mismatch",
                            resume_ref=m.OPERATION_STORE + "/pending.json")
        return values
    except codec.CodecError:
        raise
    except (OSError, ValueError, RuntimeError) as error:
        m._operation_fail(codec.ReasonCode.READ_ERROR, "complete readable operation inventory", type(error).__name__,
                        resume_ref=m.OPERATION_STORE)


def _read_inventory_entry(m, root, child, _skip_local_commit, codec):
    import re
    import stat

    info = m._operation_no_reparse(child)
    if info is None or not stat.S_ISDIR(info.st_mode) or not re.fullmatch("[0-9a-f]{64}", child.name):
        m._operation_fail(codec.ReasonCode.IDENTITY_UNPROVABLE, "known operation directory key", child.name)
    contents = list(child.iterdir())
    names = {item.name for item in contents}
    allowed_base = {'operation.json', 'commit.json', 'commit.pending.json'}
    allowed_ch4 = allowed_base | {'public-sync-journal.json', 'public-sync.pending.json'}
    if 'operation.json' not in names or not names <= allowed_ch4:
        m._operation_fail(codec.ReasonCode.IDENTITY_UNPROVABLE, "complete single operation file", child.name,
            resume_ref=child.relative_to(root).as_posix())
    op_file = child / 'operation.json'
    op_info = m._operation_no_reparse(op_file)
    if op_info is None:
        m._operation_fail(codec.ReasonCode.FILE_NOT_FOUND, "existing operation record", "missing record",
                        resume_ref=op_file.relative_to(root).as_posix())
    if not stat.S_ISREG(op_info.st_mode) or op_info.st_nlink != 1:
        m._operation_fail(codec.ReasonCode.UNSAFE_PATH, "single plain operation file", "nonregular or aliased file")
    op_raw = codec.read_reference_bytes(root, op_file.relative_to(root).as_posix())
    op_dg = codec.raw_digest(op_raw)
    with m._JOURNAL_CACHE_LOCK:
        cached_op = m._VALIDATED_OP_BY_DIGEST.get(op_dg)
        psummary = m._OP_PATH_SUMMARY_BY_DIGEST.get(op_dg)
    if cached_op is not None:
        # Shallow sharing only for the private read-only graph owner;
        # every public result is an independent deep copy.
        value = dict(cached_op) if _skip_local_commit else m.copy.deepcopy(cached_op)
        if psummary is None:
            psummary = m._extract_operation_path_summary(cached_op)
            with m._JOURNAL_CACHE_LOCK:
                m._OP_PATH_SUMMARY_BY_DIGEST[op_dg] = psummary
        m._recheck_operation_paths(root, cached_op, _path_summary=psummary)
    else:
        value = m._operation_validate(root, codec.strict_json_loads(op_raw))
        stored_op = m.copy.deepcopy(value)
        stored_summary = m._extract_operation_path_summary(value)
        with m._JOURNAL_CACHE_LOCK:
            if len(m._VALIDATED_OP_BY_DIGEST) >= 128:
                m._VALIDATED_OP_BY_DIGEST.clear()
                m._OP_PATH_SUMMARY_BY_DIGEST.clear()
            m._VALIDATED_OP_BY_DIGEST[op_dg] = stored_op
            m._OP_PATH_SUMMARY_BY_DIGEST[op_dg] = stored_summary
    if value['schema_version'] not in (m.CHAPTER4_BINDING_SCHEMA, m.STAGE5_OBLIGATIONS_SCHEMA) and not names <= allowed_base:
        m._operation_fail(codec.ReasonCode.IDENTITY_UNPROVABLE, "complete single operation file", child.name,
            resume_ref=child.relative_to(root).as_posix())
    if m._operation_key(value["operation_id"]) != child.name:
        m._operation_fail(codec.ReasonCode.CONFLICT, "directory bound to original operation ID", child.name)
    return value, names



def _validate_entry_local_material(m, root, value, names, _skip_local_commit):
    if not _skip_local_commit and (names & {'commit.json', 'commit.pending.json'}):
        import _b_route_commit as commit
        commit.validate_local(root, value)
    if names & {'public-sync-journal.json', 'public-sync.pending.json'}:
        if value['schema_version'] == m.CHAPTER4_BINDING_SCHEMA:
            import _b_route_chapter4_binding as chapter4_binding
            chapter4_binding.validate_public_sync_local(root, value)
        else:
            import _b_route_stage5_obligations as stage5_obligations
            stage5_obligations.validate_public_sync_local(root, value)
