"""Read published binding semantics after catalog and receipt checks."""


def _read(m, root, op_id):
    graph = m._guard_stage5_operation(root, op_id)
    if op_id in graph["resolved_by"]:
        return m.commit._resolved_result(op_id, graph["resolved_by"][op_id])
    receipt, receipt_path = _qualified_receipt(m, root, op_id, graph)
    read_scopes = [s for s in receipt["scopes"] if not s.startswith("file:")] or receipt["scopes"]
    value = m.commit.read_committed(root, scope_ids=read_scopes)
    return _with_semantics(m, root, op_id, receipt, receipt_path, value)


def _qualified_receipt(m, root, op_id, graph):
    inv_map = {r["operation_id"]: r for r in graph["operations"]}
    if op_id in inv_map:
        op_row = inv_map[op_id]
        if not m.commit.terminal_valid(root, op_row):
            raise m.codec.CodecError(
                m.codec.Diagnostic(
                    m.codec.ReasonCode.UNPUBLISHED,
                    m.codec.Stage.BUNDLE,
                    op_id,
                    "published terminal stage5_obligations operation",
                    "unpublished",
                    m.journal._operation_ref(op_id),
                )
            )
    catalog_raw = m.codec.read_reference_bytes(root, m.records.CATALOG_PATH)
    catalog_doc = m.codec.strict_json_loads(catalog_raw)
    receipt_path = m.records.BASE + "commits/" + op_id + ".json"
    raw = m.codec.read_reference_bytes(root, receipt_path)
    checked = m.records.validate_record(raw, path=receipt_path)
    if not checked.ok:
        raise m.codec.CodecError(checked.diagnostic)
    receipt = m.codec.strict_json_loads(raw)
    if receipt["operation_id"] != op_id:
        raise m.codec.CodecError(
            m.codec.Diagnostic(
                m.codec.ReasonCode.CONFLICT,
                m.codec.Stage.BUNDLE,
                op_id,
                "receipt matching operation_id",
                receipt["operation_id"],
                receipt_path,
            )
        )
    receipt_ref = m.projection.reference(receipt_path, raw)
    m.records._publication_history(root, catalog_raw=catalog_raw, receipt_ref=receipt_ref)
    if op_id not in inv_map:
        selected_receipts = [head["receipt_ref"] for head in catalog_doc.get("scope_heads", [])]
        if receipt_ref not in selected_receipts:
            raise m.codec.CodecError(
                m.codec.Diagnostic(
                    m.codec.ReasonCode.UNPUBLISHED,
                    m.codec.Stage.BUNDLE,
                    op_id,
                    "published receipt selected by catalog.scope_heads",
                    receipt_path,
                    m.records.CATALOG_PATH,
                )
            )
    return receipt, receipt_path



def _with_semantics(m, root, op_id, receipt, receipt_path, value):
    # Load live master tasks (read-only) to evaluate requires_reverification without copying status.
    master_raw = m.codec.read_reference_bytes(root, m.service.TRIPLET["master"])
    master_doc = m.codec.strict_json_loads(master_raw)
    master_tasks = {row["id"]: row for row in master_doc["master"]["tasks"]}
    target_paths = {row["path"] for row in receipt["targets"]}
    stage5_semantics_list = []

    for bref in receipt["binding_refs"]:
        b_doc = _binding(m, root, op_id, bref, target_paths)
        if b_doc is not None and b_doc.get("stage") == "5":
            p_doc = _plan(m, root, op_id, b_doc)
            manifests = _manifests(m, root, op_id, bref, b_doc, master_tasks)
            stage5_semantics_list.append(
                m.service.extract_stage5_semantics(p_doc, b_doc, master_tasks=master_tasks, manifests=manifests)
            )
    if not stage5_semantics_list:
        raise m.codec.CodecError(
            m.codec.Diagnostic(
                m.codec.ReasonCode.SCHEMA_MISMATCH,
                m.codec.Stage.BUNDLE,
                op_id,
                "at least one stage=5 binding target produced by receipt",
                [bref["path"] for bref in receipt["binding_refs"]],
                receipt_path,
            )
        )
    value = {**value, "stage5_semantics": stage5_semantics_list}
    return value


def _binding(m, root, op_id, bref, target_paths):
    if bref["path"] not in target_paths:
        return None
    b_raw = m.codec.read_reference_bytes(root, bref["path"])
    b_checked = m.records.validate_record(b_raw, path=bref["path"])
    if not b_checked.ok:
        raise m.codec.CodecError(b_checked.diagnostic)
    b_doc = m.codec.strict_json_loads(b_raw)
    b_digest = (
        m.codec.raw_digest(b_raw)
        if bref["verification_mode"] == "raw"
        else m.codec.canonical_digest(b_doc)
    )
    if b_digest != bref["digest"]:
        raise m.codec.CodecError(
            m.codec.Diagnostic(
                m.codec.ReasonCode.DIGEST_MISMATCH,
                m.codec.Stage.REFERENCE,
                op_id,
                bref["digest"],
                b_digest,
                bref["path"],
            )
        )
    return b_doc



def _plan(m, root, op_id, b_doc):
    p_ref = b_doc["plan_ref"]
    p_raw = m.codec.read_reference_bytes(root, p_ref["path"])
    p_checked = m.records.validate_record(p_raw, path=p_ref["path"])
    if not p_checked.ok:
        raise m.codec.CodecError(p_checked.diagnostic)
    p_doc = m.codec.strict_json_loads(p_raw)
    p_digest = (
        m.codec.raw_digest(p_raw)
        if p_ref["verification_mode"] == "raw"
        else m.codec.canonical_digest(p_doc)
    )
    if p_digest != p_ref["digest"]:
        raise m.codec.CodecError(
            m.codec.Diagnostic(
                m.codec.ReasonCode.DIGEST_MISMATCH,
                m.codec.Stage.REFERENCE,
                op_id,
                p_ref["digest"],
                p_digest,
                p_ref["path"],
            )
        )
    return p_doc



def _manifests(m, root, op_id, bref, b_doc, master_tasks):
    manifests_map = {}
    for mref in b_doc.get("manifest_refs", []):
        m_files = mref.get("files") if type(mref) is dict else None
        if type(m_files) is not list or not m_files:
            raise m.codec.CodecError(
                m.codec.Diagnostic(
                    m.codec.ReasonCode.INVALID_REFERENCE,
                    m.codec.Stage.REFERENCE,
                    op_id,
                    "nonempty manifest_ref.files",
                    mref,
                    bref["path"],
                )
            )
        for frow in m_files:
            m_rel = m.codec.validate_reference_path(frow["path"])
            m_raw = m.codec.read_reference_bytes(root, m_rel)
            actual_dg = m.codec.raw_digest(m_raw)
            if actual_dg != frow["raw_digest"]:
                raise m.codec.CodecError(
                    m.codec.Diagnostic(
                        m.codec.ReasonCode.DIGEST_MISMATCH,
                        m.codec.Stage.REFERENCE,
                        op_id,
                        frow["raw_digest"],
                        actual_dg,
                        m_rel,
                    )
                )
            m_doc, _m_sha = m.service._validate_manifest_decoupled(
                root=root,
                manifest_rel=m_rel,
                manifest_raw=m_raw,
                master_tasks=master_tasks,
                entity_id=m_rel,
            )
            manifests_map[m_rel] = m_doc
    return manifests_map
