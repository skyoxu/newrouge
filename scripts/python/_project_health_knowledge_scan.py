"""Build and persist a complete project-health snapshot under its lock."""

from __future__ import annotations

from pathlib import Path


def scan(m, root: Path) -> dict:
    base = m.base_dir(root)
    base.mkdir(parents=True, exist_ok=True)
    lock = base / 'scan.lock'
    try:
        lock.mkdir()
    except FileExistsError as exc:
        raise RuntimeError('Scan already running; inspect scan.lock after an interrupted process') from exc
    try:
        return _scan_locked(m, root, base)
    finally:
        try:
            lock.rmdir()
        except OSError:
            pass


def _scan_locked(m, root, base):
    config = m.load_config(root)
    if (root / '.git').exists() or (root / '.git').is_file():
        trusted = m.LocalMainSnapshot(root, m.REF)
        revision = trusted.commit
    else:
        trusted = m.DirectorySnapshot(root, config['source_paths'] + config['gdd_paths'] + m.STRUCTURAL_SOURCE_PATHS + ['knowledge/policies'])
        revision = trusted.commit
    required = ['.taskmaster/tasks/tasks.json', '.taskmaster/tasks/tasks_back.json',
                '.taskmaster/tasks/tasks_gameplay.json', 'knowledge/policies/consumer-policies.v1.json',
                'knowledge/policies/source-exclusions.v1.json', *config['gdd_paths']]
    allowed = config['source_paths'] + config['gdd_paths'] + m.STRUCTURAL_SOURCE_PATHS + ['knowledge/policies', 'project.godot']
    for prefix in config['source_paths'] + config['gdd_paths']:
        if not any(p == prefix or p.startswith(prefix.rstrip('/') + '/') for p in trusted.paths):
            raise ValueError('Configured source does not exist: ' + prefix)
    trusted.paths = tuple(p for p in trusted.paths if any(p == prefix or p.startswith(prefix.rstrip('/') + '/') for prefix in allowed))
    for path in required:
        if path not in trusted.paths:
            raise ValueError('Required source missing from selected scope: ' + path)
    policies = m.codec.strict_json_loads(trusted.read_text('knowledge/policies/consumer-policies.v1.json'))
    exclusions = m.codec.strict_json_loads(trusted.read_text('knowledge/policies/source-exclusions.v1.json'))
    _, catalog, projections = m.build_layers(trusted, exclusions, policies)
    index = {'status': 'unavailable', 'reason': 'Impact index is not built by exploratory scan'}
    # Only tracked, bounded UTF-8 source files enter the investigation workspace.
    selected = {m['source_path'] for m in catalog['modules']}
    if 'project.godot' in trusted.paths:
        selected.add('project.godot')
    selected.update(config['gdd_paths'])
    selected.update(p for p in trusted.paths if p.startswith(('Game.Godot/', 'Game.Core/', 'Game.Core.Tests/', 'Tests.Godot/'))
                    and Path(p).suffix.lower() in ({'.tscn', '.cs', '.gd'} | m.CONFIG_SUFFIXES))
    sources = {}
    for path in sorted(selected & set(trusted.paths)):
        data = trusted.read_bytes(path)
        if len(data) <= 4 * 1024 * 1024:
            try:
                sources[path] = data.decode('utf-8-sig')
            except UnicodeDecodeError:
                pass
    details = m.task_details(trusted)
    m.attach_task_scenes(details, sources, config['task_scene_bindings'])
    semantic_topology = m.load_topology_from_snapshot(trusted, details, identity_kind='main')
    scene_graph = m.build_scene_graph(sources, details, known_paths=trusted.paths)
    m.attach_scene_design_trace(scene_graph, semantic_topology, details)
    mvg_overview = m.build_overview(trusted, details, semantic_topology, scene_graph)
    previous_index_path = root / 'docs/knowledge/catalog/godot-elements.json'
    previous_index = m.read_json(previous_index_path) if previous_index_path.exists() else None
    file_manifest = sorted(set(sources) | {p for p in trusted.paths
                         if p.startswith(('Game.Core/', 'Game.Godot/', 'Tests.Godot/', 'Game.Core.Tests/'))
                         and Path(p).suffix.lower() in m.ASSET_SUFFIXES})
    godot_elements = m.build_godot_element_index(root, scene_graph, sources, details, previous_index, file_manifest)
    godot_elements['source_revision'] = revision
    m.write_json(previous_index_path, godot_elements)
    gdds = [{'path': p, 'available': p in sources, 'role': 'supplementary-design-source',
             'sha256': trusted.digest(p) if p in sources else None}
            for p in config['gdd_paths']]
    publication = {}
    result = {'schema_version': 'newrouge.project-health-knowledge.v1', 'revision': revision,
              'scanned_at': m.datetime.now(m.timezone.utc).isoformat(), 'branch': 'main' if revision[:10] != 'directory:' else 'directory',
              'snapshot': None, 'summary': m.task_summary(details), 'tasks': details,
              'gdd_files': gdds, 'config': config, 'index': index,
              'catalog': catalog, 'policies': policies, 'projections': projections,
              'sources': sources, 'scene_graph': scene_graph, 'semantic_topology': semantic_topology,
              'mvg_overview': mvg_overview,
              'godot_elements': godot_elements,
              'file_manifest': file_manifest,
              'publication': {'main_commit': publication.get('main_commit'),
              'matches_scan': publication.get('main_commit') == revision,
              'note': 'Exploratory catalogs are not published or frozen KCP authority.'}}
    # Commit only complete successful scans; failures retain the previous dated result.
    m.write_json(base / 'latest.json', result)
    return m.status(root, result)
