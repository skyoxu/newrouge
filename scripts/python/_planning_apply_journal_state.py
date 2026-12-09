"""Derive read-only operation state from terminal proofs."""


def active_operation_inventory(m, root):
    """Keep all original history; release only certified explicit terminals.

    The original exact operation/index pair stays unchanged. Absence of a
    marker, a receipt or a catalog alone never completes an operation.
    Public callers always receive independent deep copies.
    """
    graph = m._operation_state_graph_shared(root)
    return m.copy.deepcopy([value for value in graph['operations'] if value['operation_id'] not in graph['terminals']
            and value['operation_id'] not in graph['resolved_by']])


def operation_state_graph(m, root):
    """Public graph view: an independent deep copy never sharing cached objects."""
    return m.copy.deepcopy(m._operation_state_graph_shared(root))


def _operation_state_graph_shared(m, root):
    """Derive resolution from one immutable inventory and actual terminal proofs.

    Never mutate an old operation, index row, marker, budget or native journal.
    Terminal proof does not call active inventory, so cycles cannot recurse.
    Internal only: the result may share read-only cached objects.
    """
    import stat
    import _b_route_codec as codec
    import _b_route_commit as commit
    import _b_route_compensation as compensation
    def _safe_local_bytes(name):
        path = m._operation_path(root, name)
        info = m._operation_no_reparse(path)
        if info is None:
            return None
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            m._operation_fail(codec.ReasonCode.UNSAFE_PATH, "single plain local operation file", name, resume_ref=name)
        return codec.read_reference_bytes(root, name)
    with commit.pass_cache_scope():
        operations = m.operation_inventory(root, _skip_local_commit=True)
        names = {m.OPERATION_STORE + '/pending.json', 'docs/planning/b-route/catalog.v1.json'}
        for row in operations:
            op_home = m._operation_ref(row['operation_id']).rsplit('/', 1)[0]
            names.update((m._operation_ref(row['operation_id']), *commit._paths(row['operation_id']),
                          'docs/planning/b-route/commits/' + row['operation_id'] + '.json'))
            if row['schema_version'] in (m.CHAPTER4_BINDING_SCHEMA, m.STAGE5_OBLIGATIONS_SCHEMA):
                names.update((op_home + '/public-sync-journal.json', op_home + '/public-sync.pending.json'))
        local_bytes = {name: _safe_local_bytes(name) for name in names}
        intents = {row['operation_id']: commit.validate_local(root, row, _readonly=True) for row in operations}
        graph = {'operations': operations, 'intents': intents, 'terminals': set(), 'resolved_by': {},
                 'local_bytes': local_bytes, 'catalog_raw': local_bytes['docs/planning/b-route/catalog.v1.json']}
        claims = {}
        by_id = {row['operation_id']: row for row in operations}
        for row in operations:
            if row['schema_version'] != m.COMPENSATION_SCHEMA:
                continue
            compensation.validate_relation(row['frozen'], operations)
            previous = row['frozen']['request']['compensates']['operation_id']
            if previous in claims:
                m._operation_fail(codec.ReasonCode.CONFLICT, 'one compensation per original claim', previous)
            claims[previous] = row['operation_id']
        for origin in claims:
            seen, current = set(), origin
            while current in claims:
                if current in seen:
                    m._operation_fail(codec.ReasonCode.CONFLICT, 'acyclic compensation graph', origin)
                seen.add(current)
                current = claims[current]
        for row in operations:
            if commit.terminal_valid(root, row, intents[row['operation_id']], graph=graph):
                graph['terminals'].add(row['operation_id'])
        for previous, successor in claims.items():
            if successor in graph['terminals']:
                compensation.prove_resolution(root, by_id[successor], by_id[previous], graph)
                graph['resolved_by'][previous] = successor
    bypass_token = commit._PASS_CACHE.set(None)
    try:
        for name, expected in local_bytes.items():
            if _safe_local_bytes(name) != expected:
                m._operation_fail(codec.ReasonCode.INPUT_STALE, 'same complete local operation/intent/publication graph', name)
    finally:
        commit._PASS_CACHE.reset(bypass_token)
    return graph
