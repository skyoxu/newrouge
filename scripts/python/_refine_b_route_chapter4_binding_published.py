"""Read published binding semantics after catalog and receipt checks."""


def _read(m, root, op_id):
    graph = m.journal.operation_state_graph(root)
    if op_id in graph["resolved_by"]:
        return m.commit._resolved_result(op_id, graph["resolved_by"][op_id])
    receipt, receipt_path = _qualified_receipt(m, root, op_id, graph)
    read_scopes = [s for s in receipt["scopes"] if not s.startswith("file:")] or receipt["scopes"]
    value = m.commit.read_committed(root, scope_ids=read_scopes)
    return _with_semantics(m, root, op_id, receipt, receipt_path, value)


def _qualified_receipt(m, root, op_id, graph):
    inv_map = {r["operation_id"]: r for r in m.journal.operation_inventory(root)}
    if op_id in inv_map:
        op_row = inv_map[op_id]
        if op_row["schema_version"] != m.service.OPERATION_SCHEMA:
            raise m.codec.CodecError(
                m.codec.Diagnostic(
                    m.codec.ReasonCode.SCHEMA_MISMATCH,
                    m.codec.Stage.BUNDLE,
                    op_id,
                    m.service.OPERATION_SCHEMA,
                    op_row["schema_version"],
                    m.journal._operation_ref(op_id),
                )
            )
        if not m.commit.terminal_valid(root, op_row):
            raise m.codec.CodecError(
                m.codec.Diagnostic(
                    m.codec.ReasonCode.UNPUBLISHED,
                    m.codec.Stage.BUNDLE,
                    op_id,
                    "published terminal chapter4_binding operation",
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
    # Attach clean-clone extract_stage4_semantics directly from published formal records.
    target_paths = {row["path"] for row in receipt["targets"]}
    stage4_semantics_list = []
    for bref in receipt["binding_refs"]:
        if bref["path"] not in target_paths:
            continue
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
        if b_doc.get("stage") == "4":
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
            stage4_semantics_list.append(m.service.extract_stage4_semantics(p_doc, b_doc))
    if not stage4_semantics_list:
        raise m.codec.CodecError(
            m.codec.Diagnostic(
                m.codec.ReasonCode.SCHEMA_MISMATCH,
                m.codec.Stage.BUNDLE,
                op_id,
                "at least one stage=4 binding target produced by receipt",
                [bref["path"] for bref in receipt["binding_refs"]],
                receipt_path,
            )
        )
    value = {**value, "stage4_semantics": stage4_semantics_list}
    return value
