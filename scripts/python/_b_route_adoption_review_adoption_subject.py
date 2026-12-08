"""Adoption review adoption subject."""

from __future__ import annotations

from pathlib import Path


def _observe_subject_native_receipts(_owner, snapshot, dual):
    native_threads, native_turns = set(), set()
    protocol_paths = snapshot.origin_capsule['native_capture']['files'] if dual else snapshot.files
    for name in protocol_paths:
        if name.endswith(('.app-server.jsonl', '.gemini-stream.jsonl')):
            if dual:
                from _b_route_frozen_native_reader import _safe
                protocol_raw = _safe(Path(name)).read_bytes()
                _owner.require(_owner.codec.raw_digest(protocol_raw) == protocol_paths[name], 'original protocol raw', name)
            else:
                protocol_raw = snapshot.read(name)
            gemini_prompt_sha = None
            for line in protocol_raw.splitlines():
                # Native eligibility already replays every required successful
                # chain. Retained failed/unselected histories may end mid-line;
                # keep their raw identity and collect every observable ID, but
                # do not promote their malformed tail into a prerequisite.
                try:
                    row = _owner.codec.strict_json_loads(line)
                except _owner.codec.CodecError:
                    continue
                if type(row) is not dict:
                    continue
                if name.endswith('.gemini-stream.jsonl'):
                    if row.get('event') == 'gemini_cli_launch' and type(row.get('prompt_sha256')) is str:
                        gemini_prompt_sha = row['prompt_sha256']
                    else:
                        inner = row.get('line') if row.get('direction') == 'stdout' and type(row.get('line')) is dict else row
                        sid = None
                        if inner.get('type') == 'init' and type(inner.get('session_id')) is str and inner['session_id'].strip():
                            sid = inner['session_id']
                        elif inner.get('event') == 'init' and type(inner.get('conversation_id')) is str and inner['conversation_id'].strip():
                            sid = inner['conversation_id']
                        if sid:
                            native_threads.add(sid)
                            if gemini_prompt_sha:
                                from _gemini_cli_protocol import deterministic_turn_id
                                native_turns.add(deterministic_turn_id(sid, gemini_prompt_sha))
                    continue
                message = row.get('message', {})
                if type(message) is not dict:
                    continue
                result = message.get('result', {})
                if type(result) is dict:
                    thread = result.get('thread')
                    turn = result.get('turn')
                    thread = thread.get('id') if type(thread) is dict else None
                    turn = turn.get('id') if type(turn) is dict else None
                    if type(thread) is str:
                        native_threads.add(thread)
                    if type(turn) is str:
                        native_turns.add(turn)
    return native_threads, native_turns


def make_subject(_owner, snapshot, request, frozen):
    from _b_route_operation_scope import resource_scopes
    scopes = set(frozen['scope_ids'])
    dual = hasattr(snapshot, 'origin_capsule')
    records = {path: _owner.deepcopy(value) for path, value in snapshot.committed
               if set(resource_scopes(plan_ids=[value['plan_id']])) & scopes}
    tasks = {str(key): _owner.deepcopy(value) for key, value in snapshot.task_payloads.items()
             if set(resource_scopes(task_ids=[key])) & scopes}
    authorities = []
    # Execution proofs are machine-replayed and their exact identities remain
    # in preview.authority_refs. The semantic frame retains complete native
    # content/prepared sources/protection, affected records/Tasks and any extra
    # explicitly supplied authority/lineage bytes; it does not duplicate opaque
    # protocol/base64 execution histories as semantic text.
    for ref in request['material']['authority_refs'] + request['material']['lineage_refs']:
        data = snapshot.read(ref['path'])
        _owner.require(_owner.codec.raw_digest(data) == ref['raw_digest'], ref['raw_digest'], ref['path'])
        try:
            decoded_text = data.decode('utf-8', errors='strict')
        except UnicodeDecodeError:
            _owner.require(False, 'valid UTF-8 authority or lineage text', ref['path'], _owner.codec.ReasonCode.INVALID_UTF8)
        authorities.append({'reference': _owner.deepcopy(ref), 'raw_base64': _owner.base64.b64encode(data).decode('ascii'),
                            'text': decoded_text})
    before = []
    for target in frozen['targets']:
        data = snapshot.read(target['path'], optional=True)
        _owner.require((_owner.codec.raw_digest(data) if data is not None else None) == target['before_raw_digest'],
                target['before_raw_digest'], target['path'], _owner.codec.ReasonCode.INPUT_STALE)
        decoded_before = None
        if data is not None:
            try:
                decoded_before = data.decode('utf-8', errors='strict')
            except UnicodeDecodeError:
                _owner.require(False, 'valid UTF-8 target before text', target['path'], _owner.codec.ReasonCode.INVALID_UTF8)
        before.append({'path': target['path'], 'raw_base64': _owner.base64.b64encode(data).decode('ascii') if data is not None else None,
                       'text': decoded_before})
    plan_ids = {value['plan_id'] for value in records.values()}
    plan_ids.add(frozen['allocations']['plan_id'])
    catalog = snapshot.catalog
    affected_catalog = None if catalog is None else {
        'policy_ref': _owner.deepcopy(catalog['policy_ref']), 'origins_ref': _owner.deepcopy(catalog['origins_ref']),
        'scope_heads': [_owner.deepcopy(row) for row in catalog['scope_heads']
                        if any(ref['entity_id'] in plan_ids
                               for family in ('plan_refs', 'binding_refs') for ref in row[family])],
        'task_index': [_owner.deepcopy(row) for row in catalog['task_index'] if str(row['task_id']) in tasks],
        'definition_owners': [_owner.deepcopy(row) for row in catalog['definition_owners']
                              if row['plan_ref']['entity_id'] in plan_ids]}
    native_threads, native_turns = _observe_subject_native_receipts(_owner, snapshot, dual)
    preview = _owner.deepcopy(frozen)
    preview['request'] = _owner.request_body(request)
    value = {'schema_version': _owner.SUBJECT, 'operation_id': request['operation_id'],
        'request': _owner.request_body(request), 'policy_identity': _owner.policy_identity(), 'preview': preview,
        'native_content': _owner.deepcopy(snapshot.handoff['proposal']['content']),
        'prepared': _owner.deepcopy(snapshot.prepared), 'protection': _owner.deepcopy(snapshot.protection),
        'related_records': records, 'task_definitions': tasks, 'authority_files': authorities,
        'target_before_files': before, 'affected_catalog': affected_catalog,
        'native_threads': sorted(native_threads), 'native_turns': sorted(native_turns)}
    if dual:
        from _b_route_qualified_origin import SUBJECT as DUAL_SUBJECT, public_subject
        value['schema_version'] = DUAL_SUBJECT
        value['origin_capsule'] = _owner.deepcopy(snapshot.origin_capsule)
        value['target_dependencies'] = _owner._target_dependencies(snapshot)
        public_subject(value)
    if snapshot.native_capture is not None:
        value['native_capture'] = {key: _owner.deepcopy(snapshot.native_capture[key]) for key in
            ('schema_version', 'run_identity', 'source_identity', 'files', 'directories', 'result_digest')}
    return value
