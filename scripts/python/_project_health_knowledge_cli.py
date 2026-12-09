"""Run the main-only project-health knowledge CLI."""

from __future__ import annotations

from pathlib import Path


def main(m, description, argv) -> int:
    parser = m.argparse.ArgumentParser(description=description)
    parser.add_argument('action', choices=('scan', 'status', 'tasks', 'task', 'query', 'source'))
    parser.add_argument('--repo-root', type=Path, default=Path.cwd())
    parser.add_argument('--page', type=int, default=1)
    parser.add_argument('--task-id')
    parser.add_argument('--path')
    parser.add_argument('--filter-kind', choices=('task_status', 'godot_status'))
    parser.add_argument('--filter-value')
    args = parser.parse_args(argv)
    root = args.repo_root.resolve()
    try:
        if args.action == 'scan':
            result = m.scan(root)
        else:
            latest = m.base_dir(root) / 'latest.json'
            if latest.exists():
                state = m.read_json(latest)
            else:
                config = m.load_config(root)
                state = {'schema_version': 'newrouge.project-health-knowledge.v1',
                         'revision': None, 'scanned_at': None, 'branch': 'main',
                         'summary': {'total': 0, 'statuses': {}, 'godot': {}},
                         'gdd_files': [], 'publication': {'main_commit': None,
                         'matches_scan': False, 'note': 'No successful local main scan yet.'},
                         'config': config, 'tasks': [], 'sources': {}, 'policies': {},
                         'projections': {}, 'catalog': {}, 'index': {}}
            if args.action == 'status':
                m.apply_runtime_results(root, state)
                result = m.status(root, state)
            elif args.action == 'tasks':
                m.apply_runtime_results(root, state)
                result = m.task_page(state['tasks'], args.page, args.filter_kind, args.filter_value)
            elif args.action == 'task':
                m.apply_runtime_results(root, state)
                result = next((x for x in state['tasks'] if str(x['task']['id']) == args.task_id), None)
                if result is None:
                    raise ValueError('Task not found')
                result = {**result, 'navigation': m.build_navigation(result, state)}
                links_path = root / 'docs/knowledge/generated/task-resource-links.json'
                if links_path.exists():
                    links = m.read_json(links_path).get('generated', [])
                    result['resource_knowledge'] = [entry for entry in links if str(entry.get('task_id')) == str(args.task_id)]
                capture_path = root / 'docs/knowledge/generated' / f'chapter6-task-{args.task_id}-elements.json'
                if capture_path.exists():
                    result['chapter6_capture'] = m.read_json(capture_path)
                m.attach_published_semantics(root, args.task_id, result['navigation'], state)
                result['b_route_identity'] = m.b_route_identity(root, args.task_id)
            elif args.action == 'source':
                if args.path not in state['sources']:
                    raise ValueError('Source is not in the scanned allowlist')
                result = {'path': args.path, 'revision': state['revision'], 'content': state['sources'][args.path]}
            else:
                result = m.query(root, state, m.json.load(m.sys.stdin))
        print(m.json.dumps(result, ensure_ascii=False))
        return 0
    except Exception as exc:
        print(m.json.dumps({'status': 'failed', 'reason': str(exc)}, ensure_ascii=False))
        return 1
