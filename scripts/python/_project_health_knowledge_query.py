"""Query the local dictionary or exploratory knowledge catalog."""

from __future__ import annotations

from pathlib import Path


def query(m, root: Path, state: dict, request: dict) -> dict:
    query_text = request.get('query')
    if not isinstance(query_text, str) or not query_text.strip() or len(query_text) > 2000:
        raise ValueError('Query must contain 1 to 2000 characters')
    queries = [query_text]
    for key, values in state['config']['query_aliases'].items():
        if key.casefold() in query_text.casefold():
            queries.extend(values)
    queries = list(dict.fromkeys(queries))[:12]
    consumer = request.get('consumer', 'repository-session')
    if consumer == 'dictionary':
        return _dictionary_query(m, root, state, queries, consumer)
    return _catalog_query(m, root, state, request, queries, consumer)


def _dictionary_query(m, root, state, queries, consumer):
    entries = (state.get('scene_graph') or {}).get('data_dictionary', {}).get('entries', {})
    hits = []
    for text in queries:
        needles = m._search_terms(text)
        for path, entry in entries.items():
            haystack = f"{path} {entry.get('description', '')}"
            matched, total = m._term_score(haystack, needles)
            if matched and (matched == total or matched >= min(2, total)):
                hits.append((matched, path, text, entry))
    unique = {}
    for score, path, text, entry in sorted(hits, key=lambda item: (-item[0], item[1])):
        unique.setdefault(path, {'path': path, 'line_start': 0, 'line_end': 0,
                                 'matched_query': text, 'dictionary': entry,
                                 'score': score})
    result = {'status': 'exploratory', 'handoff_eligible': False, 'revision': state['revision'],
              'queries': queries, 'consumer': consumer, 'knowledge': list(unique.values()),
              'gdd_supplements': [], 'impact_targets': [], 'impact_target_total': 0,
              'impact_preview': None, 'impact_skipped_methods': [],
              'actionable_results': {'tasks': {'items': [], 'total': 0, 'truncated': 0},
                                     'configs': {'items': [], 'total': 0, 'truncated': 0},
                                     'code': {'items': [], 'total': 0, 'truncated': 0},
                                     'tests': {'items': [], 'total': 0, 'truncated': 0}},
              'scene_graph': state.get('scene_graph', {}),
              'snapshot_freshness': m._snapshot_freshness(root, state['revision']),
              'next_step': 'Dictionary results are based on the latest local snapshot.'}
    evidence = m.base_dir(root) / 'queries' / (m.uuid.uuid4().hex + '.json')
    m.write_json(evidence, result)
    m.prune_query_evidence(root)
    result['evidence_path'] = evidence.relative_to(root).as_posix()
    return result



def _catalog_query(m, root, state, request, queries, consumer):
    policy = next((p for p in state['policies']['policies'] if p['consumer'] == consumer), None)
    projection = next((p for p in state['projections']['projections'] if p['consumer'] == consumer), None)
    if not policy or not projection:
        raise ValueError('Unknown knowledge consumer')
    candidates = {}
    for text in queries:
        found = m.locate({'query': text}, state['catalog'], policy, set(projection['eligible_module_ids']), 12)
        for item in found['candidates']:
            candidates.setdefault(item['module_id'], {**item, 'matched_query': text})
    supplemental = []
    for item in state['gdd_files']:
        content = state['sources'].get(item['path'], '')
        if item['available'] and any(any(t in content.casefold() for t in m.tokens(q)) for q in queries):
            supplemental.append(item)
    analyzer = m.ImpactAnalyzer.from_exploratory_sources(state.get('sources', {}), state['revision'])
    targets = []
    needles = set(t for q in queries for t in m.tokens(q))
    # Exploratory scans may not have a formal Impact index. Catalog/query results
    # remain useful, while formal handoff is explicitly unavailable.
    if analyzer:
        for symbol in analyzer.resolver.symbol_index.symbols:
            if symbol.kind.startswith('__'):
                continue
            if any(t in symbol.identity.casefold() for t in needles):
                targets.append({'type': symbol.kind, 'id': symbol.identity, 'path': symbol.path})
        for path in analyzer.hashes:
            if any(t in path.casefold() for t in needles):
                targets.append({'type': 'file', 'id': path, 'path': path})
    try:
        preview = analyzer.explore(request['target']) if analyzer and request.get('target') else None
    except m.ImpactIndexError as exc:
        preview = {'status': 'blocked', 'code': exc.code, 'reason': exc.reason, 'handoff_eligible': False}
    freshness = m._snapshot_freshness(root, state['revision'])
    result = {'status': 'exploratory', 'handoff_eligible': False, 'revision': state['revision'],
              'queries': queries, 'consumer': consumer, 'knowledge': list(candidates.values()),
              'gdd_supplements': supplemental, 'impact_targets': targets[:80],
              'impact_target_total': len(targets), 'impact_preview': preview,
              'impact_skipped_methods': analyzer.resolver.symbol_index.skipped_methods if analyzer else [],
              'actionable_results': m._actionable_results(root, state, queries),
              'scene_graph': state.get('scene_graph', {}),
              'snapshot_freshness': freshness,
              'next_step': 'Select an exact Impact target. Formal handoff requires existing KCP accept/freeze and analyze_impact CLI.'}
    evidence = m.base_dir(root) / 'queries' / (m.uuid.uuid4().hex + '.json')
    m.write_json(evidence, result)
    m.prune_query_evidence(root)
    result['evidence_path'] = evidence.relative_to(root).as_posix()
    return result
