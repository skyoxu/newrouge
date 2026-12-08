"""Serve read-only project health views and published assets."""

from pathlib import Path


def handle(m, self, root, token, operation_guard, operation_state):
    if not self.allowed_host():
        self.send({'reason': 'Invalid Host'}, 403)
        return
    parsed = m.urlsplit(self.path)
    params = m.parse_qs(parsed.query)
    try:

        route = parsed.path
        if route in ("/api/knowledge/session","/api/knowledge/operation","/api/knowledge/status",
                     "/api/knowledge/config","/api/knowledge/topology"):
            return _get_state(m, self, root, parsed, params, token, operation_guard, operation_state)
        if route == "/api/knowledge/b-route-projection":
            return m._b_route_read.projection(m, self, root, parsed)
        if route == "/api/knowledge/b-route-planning":
            return m._b_route_read.planning(m, self, root, parsed)
        if route == "/api/knowledge/b-route-observability":
            return m._b_route_read.observability(m, self, root, parsed)
        if route in ("/api/knowledge/scene-graph","/api/knowledge/mvg-progress","/api/knowledge/mvg-overview",
                     "/api/knowledge/planning","/api/knowledge/planning-source","/api/knowledge/godot/scene",
                     "/api/knowledge/godot/script","/api/knowledge/godot/unreachable","/api/knowledge/tasks",
                     "/api/knowledge/task","/api/knowledge/source","/api/knowledge/image"):
            return _get_catalog(m, self, root, parsed, params)
        return _get_asset(m, self, root, parsed)
    except Exception as exc:
        self.send({'status': 'failed', 'reason': str(exc)}, 422)


def _get_state(m, self, root, parsed, params, token, operation_guard, operation_state):
    if parsed.path == '/api/knowledge/session':
        self.send({'token': token, 'service': 'project-health-knowledge-v1'})
    elif parsed.path == '/api/knowledge/operation':
        with operation_guard:
            self.send(dict(operation_state))
    elif parsed.path == '/api/knowledge/status':
        self.cli('status')
    elif parsed.path == '/api/knowledge/config':
        self.send(m.load_config(root))
    elif parsed.path == '/api/knowledge/topology':
        mode = params.get('mode', ['main'])[0]
        if mode == 'main':
            snapshot = m.base_dir(root) / 'latest.json'
            state = m.read_json(snapshot) if snapshot.exists() else {}
            topology = m.generated_view(root, 'capability') or state.get('semantic_topology')
            if not isinstance(topology, dict):
                topology = {
                    'schema_version': 'newrouge.semantic-topology-view.v1',
                    'available': False, 'fresh': False,
                    'identity': {'kind': 'main', 'revision': state.get('revision')},
                    'status': 'legacy_unmapped',
                    'reason': 'No semantic topology is attached to the current main scan',
                    'nodes': {'source_blocks': [], 'requirements': [], 'capabilities': [], 'tasks': [], 'acceptance': []},
                    'edges': [], 'task_trace': {}, 'summary': {}, 'problems': [],
                }
            self.send(topology)
        elif mode == 'workspace':
            workspace_view = params.get('view', ['attempt'])[0]
            if workspace_view not in ('attempt', 'stable', 'stabilized'):
                self.send({'reason': 'Unknown workspace topology view'}, 400)
            else:
                self.send(m.load_workspace_topology(root, workspace_view))
        else:
            self.send({'reason': 'Unknown topology identity'}, 400)



def _get_catalog(m, self, root, parsed, params):
    if parsed.path == '/api/knowledge/scene-graph':
        snapshot = m.base_dir(root) / 'latest.json'
        state = m.read_json(snapshot) if snapshot.exists() else {}
        graph = state.get('scene_graph') or {
            'schema_version': 'newrouge.godot-scene-graph.v1',
            'main_scene': None, 'nodes': {}, 'edges': [],
            'code_references': [], 'diagnostics': [],
            'snapshot_available': bool(snapshot.exists()),
        }
        # The image endpoint is revision-bound; expose the snapshot
        # revision alongside graph data so refreshed pages can load
        # previews without using a stale or empty token.
        self.send({'revision': state.get('revision'), 'file_manifest': state.get('file_manifest', []), **graph})
    elif parsed.path == '/api/knowledge/mvg-progress':
        self.send(m.mvg_progress(root))
    elif parsed.path == '/api/knowledge/mvg-overview':
        snapshot = m.base_dir(root) / 'latest.json'
        state = m.read_json(snapshot) if snapshot.exists() else {}
        generated = m.generated_view(root, 'mvg')
        overview = state.get('mvg_overview')
        if generated:
            if isinstance(overview, dict) and overview.get('revision') == generated['revision']:
                generated = {**generated, 'versions': overview.get('versions', generated['versions'])}
            self.send(m.with_runtime_evidence(generated, root))
            return
        if not isinstance(overview, dict) or overview.get('revision') != state.get('revision'):
            self.send({'reason': 'Scan local main to build the GDD version and MVG view'}, 409)
        else:
            self.send(m.with_runtime_evidence(overview, root))
    elif parsed.path == '/api/knowledge/planning':
        self.send(m.public_job(m.read_job(root, params.get('job_id', [''])[0])))
    elif parsed.path == '/api/knowledge/planning-source':
        self.send(m.planning_source(root, params.get('job_id', [''])[0], params.get('path', [''])[0]))
    elif parsed.path in ('/api/knowledge/godot/scene', '/api/knowledge/godot/script', '/api/knowledge/godot/unreachable'):
        snapshot = m.base_dir(root) / 'latest.json'
        state = m.read_json(snapshot) if snapshot.exists() else {}
        graph = state.get('scene_graph') or {'main_scene': None, 'nodes': {}, 'edges': [], 'code_references': [], 'diagnostics': []}
        if parsed.path.endswith('/unreachable'):
            self.send({'revision': state.get('revision'), 'items': [n for n in graph.get('nodes', {}).values() if n.get('classification') == 'unreachable-candidate']})
        else:
            path = params.get('path', [''])[0].replace('\\', '/')
            m.safe_file(root, path)
            if parsed.path.endswith('/scene'):
                item = graph.get('nodes', {}).get(path)
            else:
                item = [ref for ref in graph.get('code_references', []) if ref.get('source') == path]
            if item is None or item == []:
                self.send({'reason': 'Scene or script not found'}, 404)
            else:
                self.send({'revision': state.get('revision'), 'path': path, 'item': item})
    elif parsed.path == '/api/knowledge/tasks':
        args = ['--page', params.get('page', ['1'])[0]]
        if params.get('filter_kind', [''])[0]:
            args.extend(['--filter-kind', params['filter_kind'][0],
                         '--filter-value', params.get('filter_value', [''])[0]])
        self.cli('tasks', args)
    elif parsed.path == '/api/knowledge/task':
        self.cli('task', ['--task-id', params.get('id', [''])[0]])
    elif parsed.path == '/api/knowledge/source':
        self.cli('source', ['--path', params.get('path', [''])[0]])
    elif parsed.path == '/api/knowledge/image':
        data, mime = m.image_bytes(root, params.get('path', [''])[0], params.get('revision', [''])[0])
        self.send(data, content_type=mime)



def _get_asset(m, self, root, parsed):
    if parsed.path in ('/knowledge', '/knowledge/'):
        self.send(Path(__file__).with_name('project_health_knowledge.html').read_text(encoding='utf-8'),
                  content_type='text/html; charset=utf-8')
    elif parsed.path == '/knowledge/scenes/unreachable':
        html = Path(__file__).with_name('project_health_unreachable.html').read_text(encoding='utf-8')
        self.send(html, content_type='text/html; charset=utf-8')
    elif parsed.path == '/knowledge/scenes':
        html = Path(__file__).with_name('project_health_scenes.html').read_text(encoding='utf-8')
        self.send(html, content_type='text/html; charset=utf-8')
    elif parsed.path == '/knowledge/topology':
        html = Path(__file__).with_name('project_health_topology.html').read_text(encoding='utf-8')
        self.send(html, content_type='text/html; charset=utf-8')
    elif parsed.path == '/knowledge/unreachable.js':
        self.send(Path(__file__).with_name('project_health_unreachable.js').read_text(encoding='utf-8'), content_type='text/javascript')
    elif parsed.path == '/knowledge/scenes.js':
        self.send(Path(__file__).with_name('project_health_scenes.js').read_text(encoding='utf-8'), content_type='text/javascript')
    elif parsed.path == '/knowledge/mvg-versions.js':
        self.send(Path(__file__).with_name('project_health_mvg_versions.js').read_text(encoding='utf-8'), content_type='text/javascript')
    elif parsed.path == '/knowledge/topology.js':
        self.send(Path(__file__).with_name('project_health_topology.js').read_text(encoding='utf-8'), content_type='text/javascript')
    elif parsed.path == '/knowledge/planning.js':
        self.send(Path(__file__).with_name('project_health_planning.js').read_text(encoding='utf-8'), content_type='text/javascript')
    elif parsed.path == '/knowledge/treant.js':
        self.send((Path(__file__).parent / 'vendor' / 'Treant.js').read_bytes(), content_type='text/javascript')
    elif parsed.path == '/knowledge/raphael.js':
        self.send((Path(__file__).parent / 'vendor' / 'raphael.js').read_bytes(), content_type='text/javascript')
    elif parsed.path == '/knowledge/treant.css':
        self.send((Path(__file__).parent / 'vendor' / 'Treant.css').read_bytes(), content_type='text/css')
    elif parsed.path == '/knowledge/mermaid.min.js':
        self.send((Path(__file__).parent / 'vendor' / 'mermaid.min.js').read_bytes(), content_type='text/javascript')
    elif parsed.path in ('/knowledge/app.js', '/knowledge/style.css'):
        suffix = 'js' if parsed.path.endswith('.js') else 'css'
        text = Path(__file__).with_name('project_health_knowledge.' + suffix).read_text(encoding='utf-8')
        self.send(text, content_type='text/javascript' if suffix == 'js' else 'text/css')
    elif parsed.path in ('/', '/latest.html'):
        # The existing dashboard has inline scripts/styles; retain its rendering behavior.
        self.send((root / 'logs/ci/project-health/latest.html').read_text(encoding='utf-8'),
                  content_type='text/html; charset=utf-8')
    elif parsed.path.startswith('/api/'):
        self.send({'reason': 'Not found'}, 404)
    else:
        # Keep report JSON/Markdown links, but never serve private snapshots or directories.
        relative = parsed.path.lstrip('/')
        path = m.safe_file(root / 'logs/ci/project-health', relative)
        if path.suffix not in ('.json', '.md', '.txt') or not path.is_file():
            self.send({'reason': 'Not found'}, 404)
        else:
            self.send(path.read_text(encoding='utf-8'), content_type='text/plain; charset=utf-8')
