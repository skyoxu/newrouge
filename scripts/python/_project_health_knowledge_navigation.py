"""Attach published semantics and navigation to project-health results."""

from __future__ import annotations

from pathlib import Path


def attach_published_semantics(m, root: Path, task_id: str, navigation: dict, state: dict) -> None:
    from chapter6_semantic_publication import load_for_navigation
    semantic, publication = load_for_navigation(root, task_id, state)
    if publication is not None:
        navigation['semantic_publication'] = publication
    if semantic is not None:
        m.attach_semantic_navigation(navigation, semantic, state.get('sources', {}))


def attach_semantic_navigation(m, navigation: dict, semantic: dict, sources: dict | None) -> None:
    sources = sources or {}
    by_key = {(item.get('kind'), item.get('path')): item for item in semantic.get('entries', [])
              if isinstance(item, dict)}
    for group, kind in (('configs', 'config'), ('assets', 'asset'), ('scenes', 'scene')):
        for item in navigation.get(group, []):
            item['semantic'] = by_key.get((kind, item.get('path')))
            if kind != 'config':
                continue
            confirmed = {field.get('pointer'): {**field, 'confirmation': 'static_record_identity'}
                         for field in item.get('focused_fields', []) if field.get('pointer')}
            reader_text = '\n'.join(sources.get(reader.get('reader'), '') for reader in item.get('readers', []))
            quoted_keys = set(m.re.findall(r'["\']([A-Za-z_][A-Za-z0-9_]*)["\']', reader_text))
            fields_by_pointer = {field.get('pointer'): field for field in item.get('fields', [])}
            for parameter in (item.get('semantic') or {}).get('parameters', []):
                pointer = parameter.get('pointer') or parameter.get('key')
                segments = [segment.replace('~1', '/').replace('~0', '~')
                            for segment in str(pointer or '').split('/') if segment and not segment.isdigit()]
                if (pointer in fields_by_pointer and segments and segments[-1] in quoted_keys
                        and any(segment in quoted_keys for segment in segments[:-1])):
                    confirmed[pointer] = {**fields_by_pointer[pointer],
                                          'confirmation': 'semantic_reconstruction+static_reader_key_chain'}
            item['confirmed_fields'] = list(confirmed.values())
