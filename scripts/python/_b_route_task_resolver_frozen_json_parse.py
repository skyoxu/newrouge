"""Task resolver frozen json parse."""

from __future__ import annotations

from typing import Any


def _parse_frozen_json_cached(_owner, raw: bytes) -> Any:
    import _b_route_fast_cache as fast_cache
    return fast_cache.cached_json_document(raw, readonly=False)
