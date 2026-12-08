"""Transport ordered json."""

from __future__ import annotations

def _json2(_owner, source, work, metrics, buffers):
    """Bound the real source graph before formatting or allocating UTF-8."""
    import json
    import _b_route_compact_literal as compact
    measured = compact._json_preflight(source, work)
    _owner.require(type(source) is dict, 'complete original operation object', type(source).__name__)
    work.spend(12, phase='transport.json2.bound')
    bound = measured[5] + 4 * measured[1] * (measured[2] + 1) + 1
    # A JSON text is itself a restored string; include its escaped logical
    # bound, two transient formatter strings and a UTF-8 buffer concurrently.
    _owner._live(work, 'transport.json2.allocate', (*metrics, measured), (*buffers, 6 * bound + 2, 3 * bound))
    work.spend(3 * bound + measured[1] + 8, phase='transport.json2.format')
    text = json.dumps(source, ensure_ascii=False, indent=2, allow_nan=False) + '\n'
    work.spend(len(text) + bound, phase='transport.json2.utf8')
    raw = text.encode('utf-8', errors='strict')
    _owner.require(len(raw) <= bound, 'source-derived JSON2 allocation bound', len(raw))
    return text, raw, bound


def _json2_equals(_owner, source, target, work, metrics, buffers):
    import _b_route_compact_literal as compact
    _owner.require(type(target) is str, 'complete original document text', type(target).__name__)
    target_bytes = compact._utf8_size(target, work)
    text, raw, bound = _owner._json2(source, work, metrics, (*buffers, target_bytes))
    _owner._live(work, 'transport.json2.compare', metrics, (*buffers, 6 * bound + 2, len(raw), target_bytes))
    work.spend(len(target) + target_bytes, phase='transport.json2.target_utf8')
    original = target.encode('utf-8', errors='strict')
    work.spend(len(raw) + len(original) + 8, phase='transport.json2.compare')
    return raw == original
