"""Adoption review segmented verdict admission."""

from __future__ import annotations


def _verify_adoption_segment_verdict(_owner, output_bytes, jsonschema, seg, sid, approved_checks, segment_evidences, evidence):
    verdict_val = _owner.codec.strict_json_loads(output_bytes)
    _owner.require(not list(jsonschema.Draft202012Validator(seg['schema']).iter_errors(verdict_val)),
            'complete strict segment verdict schema', sid, _owner.codec.ReasonCode.SCHEMA_VALIDATION_FAILED)
    rows = verdict_val['checks']
    _owner.require(len({r['id'] for r in rows}) == len(rows)
            and {r['id'] for r in rows} == set(seg['required_checks']),
            'complete unique segment check denominator', rows)
    _owner.require(all(r['rationale'].strip() for r in rows), 'nonempty substantive rationale', rows)
    blocked = [r['rationale'] for r in rows if r['verdict'] == 'blocked']
    findings = list(verdict_val['findings'])
    if (verdict_val['verdict'] == 'blocked'
            and bool(blocked)
            and findings
            and len(set(findings)) == len(findings)
            and all(item.strip() for item in findings)
            and set(findings) != set(blocked)):
        findings = list(dict.fromkeys(blocked))
    _owner.require(len(set(findings)) == len(findings)
            and set(findings) == set(blocked)
            and (verdict_val['verdict'] == 'blocked') == bool(blocked),
            'exact segment findings/check accounting', findings)
    _owner.require(not blocked and verdict_val['verdict'] == 'approved',
            'no unresolved host adoption findings in segment ' + sid, blocked,
            _owner.codec.ReasonCode.SEMANTIC_ERROR)
    approved_checks.update(r['id'] for r in rows)
    segment_evidences.append({
        'segment_id': sid,
        'thread_id': evidence['thread_id'],
        'turn_id': evidence['turn_id'],
        'protocol_digest': evidence['protocol_sha256'],
        'request_bytes': len(seg['request_bytes']),
        'runtime_configuration': {
            'model': evidence['model'],
            'provider': evidence['model_provider'],
            'reasoning_effort': 'high',
        },
    })


def _verify_segmented_adoption_semantic(_owner, root, subject):
    import jsonschema
    from _planning_execution_binding import receipt_from, validate_execution
    home = _owner.location(subject['operation_id'])
    plan = _owner.build_segmented_adoption_plan(subject)
    _owner.require(_owner.path(root, home + '/segmented-plan.json').read_bytes() == _owner.raw(plan['plan_record']),
            'exact deterministic segmented adoption review plan', home + '/segmented-plan.json')
    seen_threads, seen_turns = set(), set()
    approved_checks = set()
    segment_evidences = []
    expected_provider = None
    expected_segment_model = None
    for seg in plan['segments']:
        sid = seg['segment_id']
        workspace = _owner.path(root, f'{home}/s/{sid}/w')
        _owner.require(_owner.path(root, f'{home}/s/{sid}/w/p.txt').read_bytes() == seg['prompt_bytes']
                and _owner.path(root, f'{home}/s/{sid}/w/s.json').read_bytes() == seg['schema_bytes']
                and _owner.path(root, f'{home}/s/{sid}/req.txt').read_bytes() == seg['request_bytes']
                and len(seg['request_bytes']) <= _owner.SEGMENTED_MAX_TURN_BYTES,
                'exact <=70k segment prompt/schema/request bytes', f'{home}/s/{sid}')
        execution = _owner.codec.strict_json_loads(_owner.path(root, f'{home}/s/{sid}/exec.json').read_bytes())
        allowed_cmds = _owner._allowed_runner_commands_for_workspace(
            workspace, prompt_name='p.txt', output_name='o.json', schema_name='s.json')
        matched_provider = next((prov for prov, cmd in allowed_cmds.items() if execution.get('command') == cmd), None)
        _owner.require(matched_provider is not None,
                'captured exact owner segment runner command', execution.get('command'))
        if expected_provider is None:
            expected_provider = matched_provider
        else:
            _owner.require(matched_provider == expected_provider,
                    'consistent official runner provider across segments', matched_provider)
        output_bytes = _owner.path(root, f'{home}/s/{sid}/w/o.json').read_bytes()
        receipt = receipt_from(execution)
        expected_model = _owner._expected_review_model(matched_provider, root)
        validate_execution(workspace, execution, receipt, expected_model, output_bytes,
                           prompt=seg['request_text'], schema=seg['schema'],
                           require_runtime=True, expected_reasoning_effort='high')
        evidence = receipt['model_identity_evidence'][0]
        if expected_segment_model is None:
            expected_segment_model = evidence['model']
        else:
            _owner.require(evidence['model'] == expected_segment_model,
                    'consistent runtime model across segments', evidence['model'])
        _owner.require(evidence['model_provider'] == matched_provider
                and evidence['thread_id'] not in subject['native_threads']
                and evidence['turn_id'] not in subject['native_turns']
                and evidence['thread_id'] not in seen_threads
                and evidence['turn_id'] not in seen_turns,
                'official fresh isolated review turn independent across segments and native candidate',
                evidence['thread_id'])
        seen_threads.add(evidence['thread_id'])
        seen_turns.add(evidence['turn_id'])
        _verify_adoption_segment_verdict(_owner,
            output_bytes, jsonschema, seg, sid, approved_checks, segment_evidences, evidence,
        )
    _owner.require(approved_checks == set(_owner.obligations(subject)),
            'complete approved denominator across all adoption review segments', sorted(approved_checks))
    return {
        'delivery': _owner.SEGMENTED_ADOPTION_DELIVERY,
        'plan_digest': plan['plan_digest'],
        'segment_count': len(segment_evidences),
        'segments': segment_evidences,
        'thread_id': segment_evidences[0]['thread_id'],
        'turn_id': segment_evidences[0]['turn_id'],
        'protocol_digest': _owner.codec.canonical_digest([row['protocol_digest'] for row in segment_evidences]),
        'runtime_configuration': _owner.deepcopy(segment_evidences[0]['runtime_configuration']),
        'provider_actual_model': 'unknown',
        'physical_requests': 'unknown',
    }
