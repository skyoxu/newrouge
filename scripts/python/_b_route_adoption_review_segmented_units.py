"""Adoption review segmented units."""

from __future__ import annotations


def _split_singleton_sequence_unit(_owner, unit, payload, parent_digest, max_raw_bytes):
    inner_budget = max(4096, max_raw_bytes - 1024)
    while True:
        inner_parts = _owner._split_oversized_unit(
            {
                'unit_id': f"{unit['unit_id']}:i0",
                'section': unit['section'],
                'key': f"{unit['key']}[0]",
                'payload': payload[0],
            },
            max_raw_bytes=inner_budget,
        )
        wrapped = [
            {
                'unit_id': p['unit_id'],
                'section': p['section'],
                'key': p['key'],
                'parent_digest': parent_digest,
                'payload': [p['payload']],
            }
            for p in inner_parts
        ]
        if all(len(_owner.text(w).encode('utf-8')) <= max_raw_bytes for w in wrapped) or inner_budget <= 4096:
            return wrapped
        inner_budget = max(4096, inner_budget // 2)


def _split_oversized_review_text(_owner, unit, payload, parent_digest, max_raw_bytes):
    lines = payload.splitlines(keepends=True)
    chunk_limit = max(2048, max_raw_bytes - 2048)
    while True:
        chunks, buf, buf_bytes, start_line = [], [], 0, 1
        for line_idx, line in enumerate(lines, 1):
            line_bytes = _owner._json_escaped_str_bytes(line)
            if line_bytes > chunk_limit:
                if buf:
                    chunks.append((start_line, line_idx - 1, ''.join(buf)))
                    buf, buf_bytes = [], 0
                for piece in _owner._slice_str_by_json_bytes(line, chunk_limit):
                    chunks.append((line_idx, line_idx, piece))
                start_line = line_idx + 1
                continue
            if buf and buf_bytes + line_bytes > chunk_limit:
                chunks.append((start_line, line_idx - 1, ''.join(buf)))
                buf, buf_bytes, start_line = [], 0, line_idx
            buf.append(line)
            buf_bytes += line_bytes
        if buf or not chunks:
            chunks.append((start_line, max(start_line, len(lines)), ''.join(buf)))
        total_parts = len(chunks)
        result = [
            {
                'unit_id': f"{unit['unit_id']}:s{idx:03d}",
                'section': unit['section'],
                'key': f"{unit['key']}:part{idx + 1}of{total_parts}",
                'parent_digest': parent_digest,
                'payload': {
                    'part_index': idx + 1,
                    'part_count': total_parts,
                    'start_line': s_line,
                    'end_line': e_line,
                    'text_chunk': chunk_str,
                },
            }
            for idx, (s_line, e_line, chunk_str) in enumerate(chunks)
        ]
        if all(len(_owner.text(item).encode('utf-8')) <= max_raw_bytes for item in result) or chunk_limit <= 1024:
            return result
        chunk_limit = max(1024, chunk_limit // 2)


def segmented_adoption_required(_owner, subject):
    if (type(subject) is not dict
            or subject.get('schema_version') != _owner.SUBJECT
            or subject.get('producer') == 'compensation'
            or _owner.machine_mode(subject) is not None):
        return False
    prepared = subject.get('prepared')
    if type(prepared) is dict and len(_owner.text(prepared).encode('utf-8')) > _owner.SEGMENTED_MAX_TURN_BYTES:
        return True
    if len(_owner.text(subject).encode('utf-8')) > _owner.SEGMENTED_MAX_TURN_BYTES:
        return True
    digest = _owner.codec.canonical_digest(subject)
    with _owner._POLICY_OBS_LOCK:
        cached_needed = _owner._SEGMENTED_REQUIRED_CACHE.get(digest)
    if cached_needed is not None:
        return cached_needed
    needed = len(_owner._legacy_request_payload(subject).encode('utf-8')) > _owner.SEGMENTED_MAX_TURN_BYTES
    with _owner._POLICY_OBS_LOCK:
        _owner._SEGMENTED_REQUIRED_CACHE[digest] = needed
    return needed


def _json_escaped_str_bytes(_owner, value):
    return len(_owner.text(value).encode('utf-8')) - 2


def _slice_str_by_json_bytes(_owner, value, max_escaped_bytes):
    pieces = []
    pos = 0
    total = len(value)
    limit = max(256, max_escaped_bytes)
    while pos < total:
        hi = min(total, pos + limit)
        if _owner._json_escaped_str_bytes(value[pos:hi]) <= limit:
            pieces.append(value[pos:hi])
            pos = hi
            continue
        lo = pos + 1
        best = lo
        while lo <= hi:
            mid = (lo + hi) // 2
            if _owner._json_escaped_str_bytes(value[pos:mid]) <= limit:
                best = mid
                lo = mid + 1
            else:
                hi = mid - 1
        pieces.append(value[pos:best])
        pos = best
    return pieces


def _split_oversized_unit(_owner, unit, *, max_raw_bytes):
    encoded = _owner.text(unit).encode('utf-8')
    if len(encoded) <= max_raw_bytes:
        return [_owner.deepcopy(unit)]
    payload = unit.get('payload')
    parent_digest = _owner.codec.canonical_digest(payload)
    if type(payload) is dict and len(payload) > 1:
        keys = sorted(payload)
        mid = max(1, len(keys) // 2)
        parts = []
        for idx, sub_keys in enumerate((keys[:mid], keys[mid:])):
            sub_unit = {
                'unit_id': f"{unit['unit_id']}:d{idx}",
                'section': unit['section'],
                'key': f"{unit['key']}:d{idx}",
                'parent_digest': parent_digest,
                'payload': {k: _owner.deepcopy(payload[k]) for k in sub_keys},
            }
            parts.extend(_owner._split_oversized_unit(sub_unit, max_raw_bytes=max_raw_bytes))
        return parts
    if type(payload) is list and len(payload) > 1:
        mid = max(1, len(payload) // 2)
        parts = []
        for idx, sub_items in enumerate((payload[:mid], payload[mid:])):
            sub_unit = {
                'unit_id': f"{unit['unit_id']}:l{idx}",
                'section': unit['section'],
                'key': f"{unit['key']}:l{idx}",
                'parent_digest': parent_digest,
                'payload': _owner.deepcopy(sub_items),
            }
            parts.extend(_owner._split_oversized_unit(sub_unit, max_raw_bytes=max_raw_bytes))
        return parts
    if type(payload) is list and len(payload) == 1 and type(payload[0]) in (dict, list, str):
        return _split_singleton_sequence_unit(_owner, unit, payload, parent_digest, max_raw_bytes)
    if type(payload) is dict and len(payload) == 1:
        only_k = next(iter(payload))
        only_v = payload[only_k]
        if type(only_v) in (dict, list, str):
            key_overhead = _owner._json_escaped_str_bytes(only_k) + 1024
            inner_budget = max(4096, max_raw_bytes - key_overhead)
            while True:
                inner_parts = _owner._split_oversized_unit(
                    {
                        'unit_id': f"{unit['unit_id']}:{only_k}",
                        'section': unit['section'],
                        'key': f"{unit['key']}.{only_k}",
                        'payload': only_v,
                    },
                    max_raw_bytes=inner_budget,
                )
                wrapped = [
                    {
                        'unit_id': p['unit_id'],
                        'section': p['section'],
                        'key': p['key'],
                        'parent_digest': parent_digest,
                        'payload': {only_k: p['payload']},
                    }
                    for p in inner_parts
                ]
                if all(len(_owner.text(w).encode('utf-8')) <= max_raw_bytes for w in wrapped) or inner_budget <= 4096:
                    return wrapped
                inner_budget = max(4096, inner_budget // 2)
    if type(payload) is str:
        return _split_oversized_review_text(_owner, unit, payload, parent_digest, max_raw_bytes)
    return [_owner.deepcopy(unit)]
