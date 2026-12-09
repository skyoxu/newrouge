"""Validate and dispatch bounded project health mutations."""


def handle(m, self, root, token, operation, operation_guard, operation_state):
    origin = f'http://127.0.0.1:{self.server.server_port}'
    if (not self.allowed_host() or self.headers.get('Origin') != origin
            or not m.secrets.compare_digest(self.headers.get('X-Project-Health-Token', ''), token)):
        try:
            drain = int(self.headers.get('Content-Length', '0'))
        except ValueError:
            drain = 0
        if 0 < drain <= 65536:
            self.rfile.read(drain)
        self.send({'reason': 'Same-origin session token required'}, 403)
        return
    try:

        parsed = _read_request(m, self)
        if parsed is None:
            return
        path, request = parsed
        return _dispatch(m, self, root, request, path, operation, operation_guard, operation_state)
    except Exception as exc:
        self.send({'status': 'failed', 'reason': str(exc)}, 422)


def _read_request(m, self):
    size = int(self.headers.get('Content-Length', '0'))
    if not 0 < size <= 65536 or self.headers.get('Content-Type', '').split(';')[0] != 'application/json':
        raise ValueError('Expected bounded JSON request')
    import _b_route_codec as codec
    raw_body = self.rfile.read(size)
    path = m.urlsplit(self.path).path
    try:
        request = codec.strict_json_loads(raw_body)
    except codec.CodecError as err:
        if path == '/api/knowledge/b-route-planning':
            from _b_route_planning_page import INVARIANTS as PAGE_INVARIANTS, SCHEMA_VERSION as PAGE_SCHEMA
            d = err.diagnostic.to_dict()
            self.send({'schema_version': PAGE_SCHEMA, 'status': 'invalid_arguments', 'ok': False,
                       'reason_code': d['reason_code'], 'diagnostics': [d],
                       'recommendation_only': True, 'runtime_verified': False,
                       'ui_contract_only_not_godot_gameplay': True,
                       'invariants': dict(PAGE_INVARIANTS)}, 422)
            return
        if path == '/api/knowledge/b-route':
            d = err.diagnostic.to_dict()
            self.send({
                'schema_version': 'newrouge.b-route-page-trigger.v1',
                'status': 'failed',
                'ok': False,
                'admitted': False,
                'route': 'blocked',
                'reason_code': d['reason_code'],
                'public_reason_code': d['reason_code'],
                'reason': f"invalid_json_request:{d['reason_code']}",
                'blocked_by': 'b_route_chapter6_gate',
                'return_stage': '5',
                'diagnostics': [d],
                'runtime_verified': False,
                'default_b_enabled': False,
            }, 422)
            return
        raise ValueError(f"Invalid JSON request: {err.diagnostic.reason_code.value}") from err
    if not isinstance(request, dict):
        raise ValueError('Expected JSON object')
    return path, request


def _dispatch(m, self, root, request, path, operation, operation_guard, operation_state):
    if path == '/api/knowledge/scan':
        self.cli('scan')
    elif path == '/api/knowledge/planning':
        m.start_planning(self, root, request, operation, operation_guard, operation_state)
    elif path == '/api/knowledge/planning-cancel':
        m.cancel_planning(self, root, request, operation_guard, operation_state)
    elif path == '/api/knowledge/mvg-clear':
        m.clear_mvg(self, root, request, operation)
    elif path == '/api/knowledge/mvg-run':
        return m._mutate.mvg(m, self, root, request, operation, operation_guard, operation_state)
    elif path == '/api/knowledge/runtime':
        return _runtime(m, self, request)
    elif path == '/api/knowledge/b-route':
        return m._mutate.b_route(m, self, root, request, operation, operation_guard, operation_state)
    elif path == '/api/knowledge/b-route-planning':
        return m._mutate.planning(m, self, root, request, operation, operation_guard, operation_state)
    elif path == '/api/knowledge/query':
        self.cli('query', request=request)
    elif path == '/api/knowledge/config':
        if not operation.acquire(blocking=False):
            self.send({'reason': 'Another operation is running'}, 409)
            return
        try:
            config = m.validate_config(root, request)
            m.write_json(m.safe_file(root, m.CONFIG), config)
            self.send({'status': 'saved', 'next_step': 'Scan main to apply the configuration'})
        finally:
            operation.release()
    else:
        self.send({'reason': 'Not found'}, 404)


def _runtime(m, self, request):
    godot_bin = m.os.environ.get('GODOT_BIN')
    if not godot_bin:
        raise ValueError('GODOT_BIN is required for runtime verification')
    args = ['--godot-bin', godot_bin]
    mode = request.get('mode', 'main')
    if mode not in ('main', 'workspace'):
        raise ValueError('Unknown runtime mode')
    args.extend(['--mode', mode])
    task_ids = request.get('task_ids')
    if request.get('all_gameplay') is True:
        if task_ids is not None or request.get('task_id') is not None:
            raise ValueError('all_gameplay cannot be combined with task selection')
        args.append('--all-gameplay')
    elif task_ids is not None:
        if (not isinstance(task_ids, list) or not task_ids or len(task_ids) > 200
                or any(not isinstance(value, (str, int)) for value in task_ids)):
            raise ValueError('task_ids must be a non-empty list with at most 200 ids')
        args.extend(['--task-ids', ','.join(str(value) for value in task_ids)])
    elif request.get('task_id') is not None:
        args.extend(['--task-id', str(request['task_id'])])
    self.cli('runtime', args)
