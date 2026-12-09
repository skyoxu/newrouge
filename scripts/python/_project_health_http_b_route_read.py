"""Serve guarded B-route projection, planning and diagnostics."""


def projection(m, self, root, parsed):
    VALID_MODES, build_b_route_knowledge_projection = m._projection_contract()
    from _b_route_codec import CodecError, Diagnostic, ReasonCode, Stage
    query = m.parse_qs(parsed.query, keep_blank_values=True)
    filter_keys = ('scope_id', 'flow_id', 'capability_id', 'task_id')
    allowed = {'mode', 'strict', *filter_keys}

    def invalid(name, expected, actual, code=422):
        self.send({'status': 'invalid_arguments', 'ok': False, 'diagnostics': [Diagnostic(
            ReasonCode.INVALID_ARGUMENT, Stage.TARGET, name, expected, actual, None).to_dict()]}, code)

    unknown = sorted(set(query) - allowed)
    duplicated = sorted(key for key, values in query.items() if len(values) > 1)
    mode = query.get('mode', ['main'])[0]
    strict_raw = query.get('strict', ['0'])[0]
    blank = sorted(key for key in filter_keys if key in query and not query[key][0].strip())
    if unknown:
        invalid(unknown[0], sorted(allowed), unknown)
    elif 'mode' in duplicated:
        invalid('mode', 'single mode value', query['mode'], 400)
    elif duplicated:
        invalid(duplicated[0], 'single query value', query[duplicated[0]])
    elif not mode or mode not in VALID_MODES:
        self.send({'reason': 'Unknown B-route projection mode', 'status': 'invalid_arguments',
                   'ok': False, 'diagnostics': [Diagnostic(
                       ReasonCode.INVALID_ARGUMENT, Stage.TARGET, 'mode', list(VALID_MODES), mode,
                       None).to_dict()]}, 400)
    elif blank:
        invalid(blank[0], 'nonblank filter value', '')
    elif strict_raw not in ('0', '1', 'true', 'false'):
        invalid('strict', ['0', '1', 'true', 'false'], strict_raw)
    else:
        filters = {key: query[key][0] for key in filter_keys if key in query}
        try:
            payload = build_b_route_knowledge_projection(root, mode=mode, **filters)
        except CodecError as exc:
            self.send({'status': 'invalid_arguments', 'ok': False,
                       'diagnostics': [exc.diagnostic.to_dict()]}, 422)
        else:
            strict = strict_raw in ('1', 'true')
            self.send(payload, 422 if strict and not payload.get('ok') else 200)



def planning(m, self, root, parsed):
    # Read-only state; never takes the operation lock so progress and
    # diagnostics stay readable while a planning job is running.
    PAGE_INVARIANTS, PAGE_SCHEMA, PAGE_MODES, inspect_planning_page_state = m._planning_contract()
    from _b_route_codec import CodecError, Diagnostic, ReasonCode, Stage
    query = m.parse_qs(parsed.query, keep_blank_values=True)
    filter_keys = ('scope_id', 'flow_id', 'capability_id', 'task_id', 'run_id', 'operation_id')
    allowed = {'mode', 'strict', *filter_keys}

    def invalid_page(name, expected, actual, code=422):
        self.send({'schema_version': PAGE_SCHEMA, 'status': 'invalid_arguments', 'ok': False,
                   'runtime_verified': False, 'ui_contract_only_not_godot_gameplay': True,
                   'invariants': dict(PAGE_INVARIANTS),
                   'diagnostics': [Diagnostic(ReasonCode.INVALID_ARGUMENT, Stage.TARGET, name,
                                              expected, actual, None).to_dict()]}, code)

    unknown = sorted(set(query) - allowed)
    duplicated = sorted(key for key, values in query.items() if len(values) > 1)
    mode = query.get('mode', ['workspace_preview'])[0]
    strict_raw = query.get('strict', ['0'])[0]
    blank = sorted(key for key in filter_keys if key in query and not query[key][0].strip())
    if unknown:
        invalid_page(unknown[0], sorted(allowed), unknown)
    elif 'mode' in duplicated:
        invalid_page('mode', 'single mode value', query['mode'], 400)
    elif duplicated:
        invalid_page(duplicated[0], 'single query value', query[duplicated[0]])
    elif not mode or mode not in PAGE_MODES:
        invalid_page('mode', list(PAGE_MODES), mode, 400)
    elif blank:
        invalid_page(blank[0], 'nonblank filter value', '')
    elif strict_raw not in ('0', '1', 'true', 'false'):
        invalid_page('strict', ['0', '1', 'true', 'false'], strict_raw)
    else:
        filters = {key: query[key][0] for key in filter_keys if key in query}
        try:
            payload = inspect_planning_page_state(root, mode=mode, **filters)
        except CodecError as exc:
            self.send({'schema_version': PAGE_SCHEMA, 'status': 'invalid_arguments', 'ok': False,
                       'runtime_verified': False, 'ui_contract_only_not_godot_gameplay': True,
                       'invariants': dict(PAGE_INVARIANTS),
                       'diagnostics': [exc.diagnostic.to_dict()]}, 422)
        else:
            strict = strict_raw in ('1', 'true')
            self.send(payload, 422 if strict and not payload.get('ok') else 200)



def observability(m, self, root, parsed):
    # Read-only process observability & unified diagnostics; never takes the operation lock.
    from _b_route_observability import (GOVERNANCE_THRESHOLDS as OBS_THRESHOLDS,
                                        INVARIANTS as OBS_INVARIANTS,
                                        SCHEMA_VERSION as OBS_SCHEMA,
                                        normalize_unified_diagnostic)
    from _b_route_codec import CodecError, Diagnostic, ReasonCode, Stage
    query = m.parse_qs(parsed.query, keep_blank_values=True)
    filter_keys = ('operation_id', 'run_id', 'scope_id', 'flow_id', 'stage', 'task_id', 'baseline_ref')
    allowed = {'strict', *filter_keys}

    def invalid_obs(name, expected, actual, code=422):
        unified = normalize_unified_diagnostic(
            Diagnostic(ReasonCode.INVALID_ARGUMENT, Stage.TARGET, name, expected, actual, None).to_dict(),
        )
        self.send({'schema_version': OBS_SCHEMA, 'status': 'invalid_arguments', 'ok': False,
                   'reason_code': unified['reason_code'],
                   'governance_thresholds': dict(OBS_THRESHOLDS),
                   'implicit_global_refresh_performed': False,
                   'runtime_verified': False, 'default_b_enabled': False,
                   'invariants': dict(OBS_INVARIANTS),
                   'diagnostics': [unified],
                   'categories_present': [unified['diagnostic_category']]}, code)

    unknown = sorted(set(query) - allowed)
    duplicated = sorted(key for key, values in query.items() if len(values) > 1)
    strict_raw = query.get('strict', ['0'])[0]
    blank = sorted(key for key in filter_keys if key in query and not query[key][0].strip())
    if unknown:
        invalid_obs(unknown[0], sorted(allowed), unknown)
    elif duplicated:
        invalid_obs(duplicated[0], 'single query value', query[duplicated[0]])
    elif blank:
        invalid_obs(blank[0], 'nonblank filter value', '')
    elif strict_raw not in ('0', '1', 'true', 'false'):
        invalid_obs('strict', ['0', '1', 'true', 'false'], strict_raw)
    else:
        filters = {key: query[key][0] for key in filter_keys if key in query}
        try:
            payload = m._read_observability(root, **filters)
        except CodecError as exc:
            unified = normalize_unified_diagnostic(exc.diagnostic.to_dict())
            self.send({'schema_version': OBS_SCHEMA, 'status': 'invalid_arguments', 'ok': False,
                       'reason_code': unified['reason_code'],
                       'governance_thresholds': dict(OBS_THRESHOLDS),
                       'implicit_global_refresh_performed': False,
                       'runtime_verified': False, 'default_b_enabled': False,
                       'invariants': dict(OBS_INVARIANTS),
                       'diagnostics': [unified],
                       'categories_present': [unified['diagnostic_category']]}, 422)
        else:
            strict = strict_raw in ('1', 'true')
            self.send(payload, 422 if strict and not payload.get('ok') else 200)
