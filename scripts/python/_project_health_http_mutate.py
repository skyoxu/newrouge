"""Execute existing operations under their original locks."""


def mvg(m, self, root, request, operation, operation_guard, operation_state):
    godot_bin = m.os.environ.get('GODOT_BIN')
    if not godot_bin:
        raise ValueError('GODOT_BIN is required for MVG verification')
    if not operation.acquire(blocking=False):
        self.send({'reason': 'Another operation is running'}, 409)
        return
    try:
        with operation_guard:
            operation_state.update(active=True, action='mvg-run', task_ids=[],
                                   verification_mode='main', started_at=m.datetime.now(m.timezone.utc).isoformat())
        code, payload = m.run_mvg_manifest(root, request.get('revision', ''), godot_bin,
                                         request.get('manifest', ''))
        self.send(payload, code)
    finally:
        with operation_guard:
            operation_state.update(active=False, action=None, task_ids=[],
                                   verification_mode=None, started_at=None)
        operation.release()



def b_route(m, self, root, request, operation, operation_guard, operation_state):
    if not operation.acquire(blocking=False):
        self.send({'reason': 'Another operation is running'}, 409)
        return
    try:
        req_tid = request.get('task_id')
        req_mode = str(request.get('mode') or 'main')
        with operation_guard:
            operation_state.update(
                active=True,
                action='b-route',
                task_ids=[str(req_tid)] if req_tid is not None else [],
                verification_mode=req_mode,
                started_at=m.datetime.now(m.timezone.utc).isoformat(),
            )
        payload = m._trigger_b_route(root, request)
        self.send(payload, 200 if payload.get('ok') else 422)
    finally:
        with operation_guard:
            operation_state.update(
                active=False,
                action=None,
                task_ids=[],
                verification_mode=None,
                started_at=None,
            )
        operation.release()



def planning(m, self, root, request, operation, operation_guard, operation_state):
    from _b_route_planning_page import execute_planning_page_action, is_read_only_request
    if is_read_only_request(root, request):
        payload = execute_planning_page_action(root, request)
        self.send(payload, 200 if payload.get('ok') else 422)
        return
    if not operation.acquire(blocking=False):
        self.send({'reason': 'Another operation is running'}, 409)
        return
    try:
        req_tid = request.get('task_id')
        with operation_guard:
            operation_state.update(
                active=True,
                action='b-route-planning:' + str(request.get('action')),
                task_ids=[str(req_tid)] if req_tid is not None else [],
                verification_mode=str(request.get('mode') or 'workspace_preview'),
                started_at=m.datetime.now(m.timezone.utc).isoformat(),
            )
        payload = execute_planning_page_action(root, request)
        self.send(payload, 200 if payload.get('ok') else 422)
    finally:
        with operation_guard:
            operation_state.update(active=False, action=None, task_ids=[],
                                   verification_mode=None, started_at=None)
        operation.release()
