"""Prepare, reserve, read, and classify operation storage."""


def read_operation(m, root, *, operation_id):
    """Inspect an intact operation without changing any file or allocation."""
    import _b_route_codec as codec
    m._operation_key(operation_id)
    for value in m.operation_inventory(root):
        if value["operation_id"] == operation_id:
            return value
    m._operation_fail(codec.ReasonCode.FILE_NOT_FOUND, "existing operation ID", operation_id,
                    operation_id=operation_id, resume_ref=m._operation_ref(operation_id))


def _operation_write(m, root, value, inventory, *, verify):
    import _b_route_codec as codec
    path = m._operation_path(root, m._operation_ref(value["operation_id"]))
    index_path = m._operation_path(root, m.OPERATION_STORE + "/pending.json")
    # Shared actual-final/fixed-temp UTF-16/NUL preflight, before any mkdir.
    if m.os.name == "nt" and any(not m.atomic_json_win32_paths_fit(item) for item in (path, index_path)):
        m._operation_fail(codec.ReasonCode.UNSAFE_PATH, "Win32 atomic-write path capacity", "operation root too long",
                        operation_id=value["operation_id"], resume_ref=m._operation_ref(value["operation_id"]))
    rows = [item for item in inventory if item["operation_id"] != value["operation_id"]] + [value]
    rows.sort(key=lambda item: item["operation_id"])
    try:
        # Ordered separate writes intentionally retain an observable partial state.
        m.atomic_json(path, value)
        with path.open("r+b") as stream:
            m.os.fsync(stream.fileno())
        m.atomic_json(index_path, {"schema_version": m.PENDING_SCHEMA,
                                "operations": [m._operation_index_row(item) for item in rows]})
        with index_path.open("r+b") as stream:
            m.os.fsync(stream.fileno())
    except OSError as error:
        m._operation_fail(codec.ReasonCode.CONFLICT, "complete durable operation/index write", type(error).__name__,
                        operation_id=value["operation_id"], resume_ref=m._operation_ref(value["operation_id"]))
    if not verify:
        return value
    verified = next((item for item in m.operation_inventory(root) if item["operation_id"] == value["operation_id"]), None)
    if verified is None or codec.canonical_digest(verified) != codec.canonical_digest(value):
        m._operation_fail(codec.ReasonCode.CONFLICT, "unchanged persisted operation", "post-write drift",
                        operation_id=value["operation_id"], resume_ref=m._operation_ref(value["operation_id"]))
    return verified


def draft_operation(m, root, *, request_raw, frozen, state):
    """Validate an auxiliary draft before the caller's short write boundary."""
    import _b_route_codec as codec
    request = m.validate_operation_request(request_raw)
    version = (m.COMPENSATION_SCHEMA if request['schema_version'] == m.COMPENSATION_REQUEST else
               m.TASK_COMPILATION_SCHEMA if request['schema_version'] == m.TASK_COMPILATION_REQUEST else
               m.CHAPTER4_BINDING_SCHEMA if request['schema_version'] == m.CHAPTER4_BINDING_REQUEST else
               m.STAGE5_OBLIGATIONS_SCHEMA if request['schema_version'] == m.STAGE5_OBLIGATIONS_REQUEST else
               m.POLICY_SWITCH_SCHEMA if request['schema_version'] == m.POLICY_SWITCH_REQUEST else
               m.A_REVOCATION_SCHEMA if request['schema_version'] == m.A_REVOCATION_REQUEST else
               m.ADOPTION_V2_SCHEMA if request['schema_version'] == m.ADOPTION_V2_REQUEST else m.OPERATION_SCHEMA)
    value = {'schema_version': version, 'codec_version': codec.CODEC_VERSION,
        'operation_id': request['operation_id'], 'state': state,
        'request_raw_base64': m.base64.b64encode(request_raw).decode('ascii'),
        'request_raw_digest': codec.raw_digest(request_raw), 'request_digest': codec.canonical_digest(request),
        'frozen': frozen, 'frozen_digest': codec.canonical_digest(frozen)}
    return m._operation_validate(root, value)


def prepare_operation(m, root, *, operation_id, request_raw, frozen):
    """Persist already-reviewed frozen content; never allocate or apply a target."""
    import _b_route_codec as codec
    m._operation_key(operation_id)
    if type(request_raw) is not bytes:
        m._operation_fail(codec.ReasonCode.INVALID_TYPE, "complete request bytes", type(request_raw).__name__)
    request = m.validate_operation_request(request_raw)
    if request["operation_id"] != operation_id:
        m._operation_fail(codec.ReasonCode.CONFLICT, "request bound to original operation ID", "operation ID mismatch")
    inventory = m.operation_inventory(root)
    for value in inventory:
        if value["operation_id"] == operation_id:
            if codec.canonical_digest(request) != value["request_digest"]:
                m._operation_fail(codec.ReasonCode.CONFLICT, "same complete request for original operation ID", "different content",
                                operation_id=operation_id, resume_ref=m._operation_ref(operation_id))
            return value
    codec.validate_json_value(frozen)
    frozen = codec.strict_json_loads(m.json.dumps(frozen, ensure_ascii=False))
    frozen_digest = codec.canonical_digest(frozen)
    version = (m.COMPENSATION_SCHEMA if request['schema_version'] == m.COMPENSATION_REQUEST else
               m.TASK_COMPILATION_SCHEMA if request['schema_version'] == m.TASK_COMPILATION_REQUEST else
               m.CHAPTER4_BINDING_SCHEMA if request['schema_version'] == m.CHAPTER4_BINDING_REQUEST else
               m.STAGE5_OBLIGATIONS_SCHEMA if request['schema_version'] == m.STAGE5_OBLIGATIONS_REQUEST else
               m.POLICY_SWITCH_SCHEMA if request['schema_version'] == m.POLICY_SWITCH_REQUEST else
               m.A_REVOCATION_SCHEMA if request['schema_version'] == m.A_REVOCATION_REQUEST else
               m.ADOPTION_V2_SCHEMA if request['schema_version'] == m.ADOPTION_V2_REQUEST else m.OPERATION_SCHEMA)
    value = {"schema_version": version, "codec_version": codec.CODEC_VERSION,
        "operation_id": operation_id, "state": "prepared",
        "request_raw_base64": m.base64.b64encode(request_raw).decode("ascii"),
        "request_raw_digest": codec.raw_digest(request_raw), "request_digest": codec.canonical_digest(request),
        "frozen": frozen, "frozen_digest": frozen_digest}
    m._operation_validate(root, value)
    return m._operation_write(root, value, inventory)


def reserve_operation(m, root, *, operation_id):
    """Advance only the lifecycle state under the caller's common lease."""
    import _b_route_codec as codec
    m._operation_key(operation_id)
    inventory = m.operation_inventory(root)
    for value in inventory:
        if value["operation_id"] == operation_id:
            if value["state"] == "reserved":
                return value
            value = {**value, "state": "reserved"}
            return m._operation_write(root, value, inventory)
    m._operation_fail(codec.ReasonCode.FILE_NOT_FOUND, "existing prepared operation", operation_id,
                    operation_id=operation_id, resume_ref=m._operation_ref(operation_id))


def classify_frozen_target(m, root, target, *, expected_before_raw_digest, expected_after_raw_digest):
    """Read an exact frozen image without writing, creating or repairing anything.

    This is not apply authorization or a TOCTOU-proof write reservation. The
    commit owner must hold shared leases and call again immediately before any
    replacement. Unknown bytes are preserved and reported as a conflict.
    """
    import stat
    import _b_route_codec as codec
    m._operation_schema(target, "Target")
    path = m._operation_path(root, target["path"])
    raw_after = (m.json.dumps(target["after_payload"], ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    if codec.raw_digest(raw_after) != target["after_raw_digest"]:
        m._operation_fail(codec.ReasonCode.DIGEST_MISMATCH, target["after_raw_digest"],
                        "changed frozen payload", resume_ref=target["path"])
    info = m._operation_no_reparse(path)
    if info is None:
        raw_bytes = None
        actual = None
    else:
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            m._operation_fail(codec.ReasonCode.UNSAFE_PATH, "single plain target file", target["path"],
                            resume_ref=target["path"])
        raw_bytes = codec.read_reference_bytes(root, target["path"])
        actual = codec.raw_digest(raw_bytes)
    if expected_before_raw_digest is not None or expected_after_raw_digest is not None:
        before_expected = expected_before_raw_digest
        after_expected = expected_after_raw_digest if expected_after_raw_digest is not None else target["after_raw_digest"]
        if actual == after_expected:
            state = "after"
        elif actual == before_expected:
            state = "before"
        else:
            m._operation_fail(codec.ReasonCode.CONFLICT,
                            {"before": before_expected, "after": after_expected},
                            actual, resume_ref=target["path"])
        return {"path": target["path"], "state": state, "actual_raw_digest": actual}
    if target["verification_mode"] == "task_definition_projection" and "before_projection_digest" in target:
        if raw_bytes is None:
            m._operation_fail(codec.ReasonCode.CONFLICT,
                            {"before_projection": target["before_projection_digest"],
                             "after_projection": target["after_projection_digest"]},
                            None, resume_ref=target["path"])
        import _b_route_records as records
        actual_proj = records.task_document_digest(target["path"], raw_bytes)
        if actual_proj == target["after_projection_digest"]:
            state = "after"
        elif actual_proj == target["before_projection_digest"]:
            state = "before"
        else:
            m._operation_fail(codec.ReasonCode.CONFLICT,
                            {"before_projection": target["before_projection_digest"],
                             "after_projection": target["after_projection_digest"]},
                            actual_proj, resume_ref=target["path"])
        return {"path": target["path"], "state": state, "actual_raw_digest": actual,
                "actual_projection_digest": actual_proj}
    if actual == target["after_raw_digest"]:
        state = "after"
    elif actual == target["before_raw_digest"]:
        state = "before"
    else:
        m._operation_fail(codec.ReasonCode.CONFLICT,
                        {"before": target["before_raw_digest"], "after": target["after_raw_digest"]},
                        actual, resume_ref=target["path"])
    return {"path": target["path"], "state": state, "actual_raw_digest": actual}
