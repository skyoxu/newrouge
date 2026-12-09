"""Read and validate local project-health configuration and artifacts."""

from __future__ import annotations

from pathlib import Path


def base_dir(m, root: Path) -> Path:
    return root / 'logs/ci/project-health-knowledge'


def write_json(m, path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.' + m.uuid.uuid4().hex + '.tmp')
    temporary.write_text(m.json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    m.os.replace(temporary, path)


def build_godot_element_index(
    m,
    root: Path,
    scene_graph: dict,
    sources: dict,
    tasks: list[dict],
    previous: dict | None,
    file_manifest: list[str] | None,
) -> dict:
    """Build a project-level, deterministic index of Godot elements and documentation gaps."""
    task_text = [m.json.dumps(detail, ensure_ascii=False) for detail in tasks]
    elements = []
    scene_nodes = scene_graph.get('nodes', {}) if isinstance(scene_graph, dict) else {}
    references = scene_graph.get('code_references', []) if isinstance(scene_graph, dict) else []
    referenced_paths = {str(edge.get('target')) for edge in references if isinstance(edge, dict) and edge.get('target')}
    for path, scene in sorted(scene_nodes.items()):
        summary = scene.get('functional_summary', {})
        status = 'verified' if scene.get('classification') == 'confirmed-reachable' else 'inferred'
        elements.append({'path': path, 'kind': 'scene', 'status': status,
                         'nodes': [{'path': f"{node.get('parent') or '.'}/{node.get('name') or '(unnamed)'}", 'type': node.get('type')} for node in scene.get('nodes', [])],
                         'scripts': summary.get('scripts', []), 'events': summary.get('events', []),
                         'task_ids': sorted({str(x.get('task', {}).get('id')) for x in tasks if path in m.json.dumps(x, ensure_ascii=False)})})
    candidate_paths = set(sources)
    candidate_paths.update(file_manifest or [])
    for path in sorted(candidate_paths):
        suffix = Path(path).suffix.lower()
        if suffix not in ('.gd', '.cs', '.tres', '.res') and suffix not in m.CONFIG_SUFFIXES and suffix not in m.ASSET_SUFFIXES:
            continue
        if suffix == '.tscn':
            continue
        if suffix in ('.gd', '.cs') and not path.startswith('Game.Godot/'):
            continue
        if suffix not in ('.gd', '.cs') and not path.startswith('Game.Godot/') and path not in referenced_paths:
            continue
        kind = 'script' if suffix in ('.gd', '.cs') else 'config' if suffix in m.CONFIG_SUFFIXES or suffix in ('.tres', '.res') else 'asset'
        related_ids = sorted({str(x.get('task', {}).get('id')) for x, text in zip(tasks, task_text) if path in text})
        status = 'verified' if related_ids else 'unmapped'
        elements.append({'path': path, 'kind': kind, 'status': status, 'task_ids': related_ids})
    current = {item['path'] for item in elements}
    old = {item.get('path') for item in (previous or {}).get('elements', [])
           if item.get('path') and (str(item['path']).endswith('.tscn') or str(item['path']).startswith('Game.Godot/'))}
    stale = [{'path': path, 'status': 'stale', 'reason': 'Element existed in the previous index but is absent from the current scan.'} for path in sorted(old - current)]
    gaps = [{'severity': 'P1' if item['kind'] in {'scene', 'script'} else 'P2', 'path': item['path'], 'reason': 'Element has no verified task association.'} for item in elements if item['status'] == 'unmapped']
    return {'schema_version': 'newrouge.godot-element-index.v1', 'source_revision': None, 'elements': elements, 'stale': stale, 'documentation_gaps': gaps, 'blocking': False}


def prune_query_evidence(m, root: Path, keep: int) -> None:
    directory = m.base_dir(root) / 'queries'
    if not directory.exists():
        return
    files = sorted((p for p in directory.glob('*.json') if p.is_file()),
                   key=lambda p: p.stat().st_mtime, reverse=True)
    for path in files[max(0, keep):]:
        try:
            path.unlink()
        except OSError:
            continue


def read_json(m, path: Path):
    return m.codec.strict_json_loads(path.read_text(encoding='utf-8-sig'))


def git(m, root: Path, *args: str) -> str:
    result = m.subprocess.run(['git', '-C', str(root), *args], capture_output=True,
                            text=True, encoding='utf-8', errors='replace', timeout=120,
                            env={**m.os.environ, 'GIT_TERMINAL_PROMPT': '0'})
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or 'Git operation failed')
    return result.stdout.strip()


def safe_file(m, root: Path, relative: str) -> Path:
    p = m.PurePosixPath(relative)
    if not relative or not p.parts or relative == '.' or '\\' in relative or ':' in relative or p.is_absolute() or '..' in p.parts:
        raise ValueError('Expected a repository-relative path')
    candidate = root.joinpath(*p.parts)
    candidate.resolve().relative_to(root.resolve())
    if any(parent.is_symlink() or getattr(parent, 'is_junction', lambda: False)()
           for parent in (candidate, *candidate.parents) if parent != root.parent):
        raise ValueError('Symlinks are not supported')
    return candidate


def load_config(m, root: Path) -> dict:
    path = root / m.CONFIG
    config = m.read_json(path) if path.exists() else m.DEFAULT_CONFIG.copy()
    return m.validate_config(root, config)


def validate_config(m, root: Path, config: dict) -> dict:
    required = {'source_paths', 'gdd_paths', 'task_scene_bindings', 'query_aliases'}
    if (not isinstance(config, dict) or not required.issubset(config)
            or set(config) - required not in (set(), {'source_path_bindings'})):
        raise ValueError('Unexpected configuration keys')
    bindings = config.get('source_path_bindings')
    if bindings is not None:
        if (not isinstance(bindings, dict) or set(bindings) - set(m.SOURCE_PATH_BINDINGS)
                or not all(isinstance(value, str) for value in bindings.values())):
            raise ValueError('source_path_bindings must contain known string-valued categories')
        if [value for value in bindings.values() if value] != config['source_paths']:
            raise ValueError('source_paths must match non-empty source_path_bindings values')
    if not isinstance(config['source_paths'], list) or not config['source_paths'] or len(config['source_paths']) > 100:
        raise ValueError('source_paths must contain 1 to 100 repository-relative sources')
    if not isinstance(config['gdd_paths'], list):
        raise ValueError('gdd_paths must be an array')
    for value in config['source_paths'] + config['gdd_paths']:
        if not isinstance(value, str) or not value or value.split('/')[0].lower() in {'logs', '.git'}:
            raise ValueError('Invalid source path')
        if any(part in {'', '.', '..'} for part in value.split('/')):
            raise ValueError('Source paths must be canonical repository-relative paths')
        m.safe_file(root, value)
    if not isinstance(config['gdd_paths'], list) or len(config['gdd_paths']) > 100:
        raise ValueError('gdd_paths must be an array of at most 100 paths')
    for value in config['gdd_paths']:
        if not isinstance(value, str):
            raise ValueError('GDD paths must be strings')
        m.safe_file(root, value)
        if Path(value).suffix.lower() not in {'.md', '.txt', '.json'}:
            raise ValueError('GDD sources must be UTF-8 Markdown, text or JSON')
    if not isinstance(config['task_scene_bindings'], list) or not all(isinstance(x, dict) for x in config['task_scene_bindings']):
        raise ValueError('task_scene_bindings must be an array of objects')
    if not isinstance(config['query_aliases'], dict) or not all(
        isinstance(k, str) and isinstance(v, list) and all(isinstance(q, str) and len(q) <= 500 for q in v)
        for k, v in config['query_aliases'].items()
    ):
        raise ValueError('query_aliases must map text to arrays of query strings')
    return config
