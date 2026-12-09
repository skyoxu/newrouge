"""Transport metering."""

from __future__ import annotations

def _live(_owner, work, phase, metrics, buffers):
    """Reserve actual owner-held graphs/raw buffers before the next allocation."""
    import _b_route_compact_literal as compact
    work.spend(8 + 6 * len(metrics) + 3 * len(buffers), phase=phase)
    size = sum(metric[0] for metric in metrics) + sum(buffers)
    nodes = sum(metric[1] for metric in metrics) + len(buffers)
    depth = max((metric[2] for metric in metrics), default=1)
    compact._metric(size, nodes, depth, phase=phase)
    return size, nodes, depth


def _ordered(_owner, value, work, metrics, buffers, phase):
    import json
    import _b_route_compact_literal as compact
    measured = compact._json_preflight(value, work)
    _owner._live(work, phase, (*metrics, measured), (*buffers, measured[5]))
    work.spend(measured[5], phase=phase)
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'), allow_nan=False), measured


def _ordered_digest(_owner, text, bound, work, metrics, buffers):
    # bound is the same action's actual JSON preflight, never a wire len field.
    _owner._live(work, 'transport.digest.utf8', metrics, (*buffers, bound, bound))
    work.spend(len(text) + bound, phase='transport.digest.utf8')
    raw = text.encode('utf-8', errors='strict')
    work.spend(len(raw) + 8, phase='transport.digest.hash')
    return _owner.codec.raw_digest(raw)
