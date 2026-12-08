"""Validate frozen operation requests and their targets."""


def validate_operation_request(m, value):
    """Validate the single auxiliary request schema without stripping its content."""
    import _b_route_codec as codec
    if type(value) in (bytes, str):
        value = codec.strict_json_loads(value)
    m._operation_schema(value, "Request")
    codec.validate_business_id(value["operation_id"])
    # Business alignment/template interpretation belongs to the adoption owner.
    return value


def _operation_validate(m, root, value):
    import _b_route_codec as codec
    m._operation_schema(value)
    codec.validate_business_id(value["operation_id"])
    if value["codec_version"] != codec.CODEC_VERSION:
        m._operation_fail(codec.ReasonCode.UNKNOWN_CODEC_VERSION, codec.CODEC_VERSION, value["codec_version"])
    try:
        raw = m.base64.b64decode(value["request_raw_base64"], validate=True)
    except (ValueError, UnicodeError) as error:
        m._operation_fail(codec.ReasonCode.INVALID_JSON, "intact base64 request bytes", type(error).__name__)
    request = m.validate_operation_request(raw)
    if request["operation_id"] != value["operation_id"]:
        m._operation_fail(codec.ReasonCode.CONFLICT, "same operation ID", "request/envelope ID mismatch")
    expected_schema = (m.COMPENSATION_SCHEMA if request['schema_version'] == m.COMPENSATION_REQUEST else
                       m.TASK_COMPILATION_SCHEMA if request['schema_version'] == m.TASK_COMPILATION_REQUEST else
                       m.CHAPTER4_BINDING_SCHEMA if request['schema_version'] == m.CHAPTER4_BINDING_REQUEST else
                       m.STAGE5_OBLIGATIONS_SCHEMA if request['schema_version'] == m.STAGE5_OBLIGATIONS_REQUEST else
                       m.POLICY_SWITCH_SCHEMA if request['schema_version'] == m.POLICY_SWITCH_REQUEST else
                       m.A_REVOCATION_SCHEMA if request['schema_version'] == m.A_REVOCATION_REQUEST else
                       m.ADOPTION_V2_SCHEMA if request['schema_version'] == m.ADOPTION_V2_REQUEST else m.OPERATION_SCHEMA)
    if value['schema_version'] != expected_schema:
        m._operation_fail(codec.ReasonCode.SCHEMA_MISMATCH, 'same request/envelope version', value['schema_version'])
    frozen = value["frozen"]
    if (codec.raw_digest(raw) != value["request_raw_digest"]
            or codec.canonical_digest(request) != value["request_digest"]
            or codec.canonical_digest(frozen["request"]) != value["request_digest"]
            or codec.canonical_digest(frozen) != value["frozen_digest"]):
        m._operation_fail(codec.ReasonCode.DIGEST_MISMATCH, "complete original request/frozen identities", "digest mismatch")
    scopes = frozen["scope_ids"]
    if scopes != sorted(set(scopes)) or any(not scope.strip() or scope != scope.strip() for scope in scopes):
        m._operation_fail(codec.ReasonCode.CONFLICT, "sorted distinct unpadded scopes", scopes)
    m._operation_references(root, frozen["authority_refs"])

    references = _request_references(m, root, value, request, frozen, codec)
    for reference in references:
        m._operation_path(root, reference["path"])
    _validate_frozen_targets(m, root, frozen, codec)
    return value


def _request_references(m, root, value, request, frozen, codec):
    if request['schema_version'] == m.COMPENSATION_REQUEST:
        if value['schema_version'] != m.COMPENSATION_SCHEMA or frozen['producer'] != 'compensation':
            m._operation_fail(codec.ReasonCode.CONFLICT, 'exact compensation producer dispatch', value['schema_version'])
        references = [request['selection']['plan_ref']]
        if request['selection']['binding_ref'] is not None:
            references.append(request['selection']['binding_ref'])
        if 'host_review_ref' in request:
            references.append(request['host_review_ref'])
        if frozen['compensation']['relation'] != request['compensates']:
            m._operation_fail(codec.ReasonCode.CONFLICT, 'same exact reviewed compensation relation', value['operation_id'])
    elif request['schema_version'] == m.TASK_COMPILATION_REQUEST:
        if value['schema_version'] != m.TASK_COMPILATION_SCHEMA or frozen['producer'] != 'task_compilation':
            m._operation_fail(codec.ReasonCode.CONFLICT, 'exact task compilation producer dispatch', value['schema_version'])
        references = [request['audit_ref'], request['preview_ref']]
        for optional_key in ('protection_ref', 'manifest_ref', 'change_intents_ref'):
            if request.get(optional_key) is not None:
                references.append(request[optional_key])
    elif request['schema_version'] == m.CHAPTER4_BINDING_REQUEST:
        if value['schema_version'] != m.CHAPTER4_BINDING_SCHEMA or frozen['producer'] != 'chapter4_binding':
            m._operation_fail(codec.ReasonCode.CONFLICT, 'exact chapter4 binding producer dispatch', value['schema_version'])
        references = []
        for entry in frozen['refinement']['public_sync_entries']:
            m._operation_path(root, entry['path'])
    elif request['schema_version'] == m.STAGE5_OBLIGATIONS_REQUEST:
        if value['schema_version'] != m.STAGE5_OBLIGATIONS_SCHEMA or frozen['producer'] != 'stage5_obligations':
            m._operation_fail(codec.ReasonCode.CONFLICT, 'exact stage5 obligations producer dispatch', value['schema_version'])
        references = []
        for entry in frozen['binding_meta']['public_sync_entries']:
            m._operation_path(root, entry['path'])
    elif request['schema_version'] == m.POLICY_SWITCH_REQUEST:
        if value['schema_version'] != m.POLICY_SWITCH_SCHEMA or frozen['producer'] != 'policy_switch':
            m._operation_fail(codec.ReasonCode.CONFLICT, 'exact policy switch producer dispatch', value['schema_version'])
        references = []
        prereq_ev = request['prerequisites'].get('reward_dual_path_evidence_path')
        if prereq_ev is not None:
            m._operation_path(root, prereq_ev)
        reh_ref = request['prerequisites'].get('rehearsal_receipt_ref')
        if reh_ref is not None:
            m._operation_path(root, reh_ref)
    elif request['schema_version'] == m.A_REVOCATION_REQUEST:
        _validate_revocation_request(m, root, value, request, frozen, codec)
        references = []
    else:
        if value['schema_version'] not in (m.OPERATION_SCHEMA, m.ADOPTION_V2_SCHEMA):
            m._operation_fail(codec.ReasonCode.CONFLICT, 'exact adoption producer dispatch', value['schema_version'])
        material = request['material']
        references = [request['review_ref'], *([request['host_review_ref']] if 'host_review_ref' in request else []),
                      material['handoff_ref'], material['protection_ref'],
                      *material['authority_refs'], *material['lineage_refs']]
    return references


def _validate_revocation_request(m, root, value, request, frozen, codec):
    if value['schema_version'] != m.A_REVOCATION_SCHEMA or frozen['producer'] != 'a_revocation':
        m._operation_fail(codec.ReasonCode.CONFLICT, 'exact a_revocation producer dispatch', value['schema_version'])
    action = request.get('action')
    cand_pol = request.get('candidate_policy')
    cand_sb = cand_pol.get('switch_boundary') if type(cand_pol) is dict else {}
    gate_binding = request.get('gate_binding') or {}
    comp = request.get('compensates')
    rev_meta = frozen.get('revocation_meta') or {}
    prior_ref = gate_binding.get('prior_eligibility_ref')
    prior_dg = gate_binding.get('prior_eligibility_digest')
    if (prior_ref is None) != (prior_dg is None):
        m._operation_fail(codec.ReasonCode.CONFLICT, 'paired prior_eligibility_ref and prior_eligibility_digest', value['operation_id'])
    if prior_ref is not None:
        m._operation_path(root, prior_ref)
    if len(frozen['targets']) != 1 or rev_meta.get('action') != action:
        m._operation_fail(codec.ReasonCode.CONFLICT, 'single governed policy target matching action', value['operation_id'])
    for target in frozen['targets']:
        if target.get('path') != 'docs/planning/b-route/policy.v1.json':
            m._operation_fail(codec.ReasonCode.UNSAFE_PATH, 'governed policy target only; journal never deletes source files', target.get('path'))
        if target.get('after_payload') != cand_pol:
            m._operation_fail(codec.ReasonCode.CONFLICT, 'target after_payload matches candidate_policy', value['operation_id'])
    if action == 'revoke_a_write_compatibility':
        if (
            cand_sb.get('a_write_allowed') is not False
            or list(cand_sb.get('allowed_a_operations') or []) != ['resume-task', 'chapter6-route']
            or comp is not None
            or gate_binding.get('eligibility_status') != 'allowed'
        ):
            m._operation_fail(codec.ReasonCode.CONFLICT, 'consistent revoke_a_write_compatibility payload', value['operation_id'])
    elif action == 'compensate_a_revocation':
        if (
            cand_sb.get('a_write_allowed') is not True
            or list(cand_sb.get('allowed_a_operations') or []) != ['resume-task', 'chapter6-route', 'run-single-task-chapter6']
            or type(comp) is not dict
            or type(comp.get('operation_id')) is not str
            or not comp['operation_id']
            or comp['operation_id'] == value['operation_id']
            or gate_binding.get('eligibility_status') != 'compensation_reviewed'
        ):
            m._operation_fail(codec.ReasonCode.CONFLICT, 'consistent compensate_a_revocation payload', value['operation_id'])
        comp_receipt_rel = 'docs/planning/b-route/commits/' + comp['operation_id'] + '.json'
        m._operation_no_reparse(m._operation_path(root, comp_receipt_rel))
    else:
        m._operation_fail(codec.ReasonCode.CONFLICT, 'known a_revocation action', action)



def _validate_frozen_targets(m, root, frozen, codec):
    import stat

    targets = set()
    for target in frozen["targets"]:
        path = m._operation_path(root, target["path"])
        info = m._operation_no_reparse(path)
        if info is not None and (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1):
            m._operation_fail(codec.ReasonCode.UNSAFE_PATH, "plain unaliased formal target", target["path"])
        key = m.os.path.normcase(str(path))
        if key in targets:
            m._operation_fail(codec.ReasonCode.CONFLICT, "unique target paths", "duplicate target")
        targets.add(key)
        raw_after = (m.json.dumps(target["after_payload"], ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        if codec.raw_digest(raw_after) != target["after_raw_digest"]:
            m._operation_fail(codec.ReasonCode.DIGEST_MISMATCH, "original complete after bytes", target["path"])
        if target["verification_mode"] == "task_definition_projection" and "after_projection_digest" in target:
            import _b_route_records as records
            if records.task_document_digest(target["path"], raw_after) != target["after_projection_digest"]:
                m._operation_fail(codec.ReasonCode.DIGEST_MISMATCH, "original projected triplet digest", target["path"])
