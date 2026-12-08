"""Commit pass cache."""

from __future__ import annotations


def pass_cache_scope(_owner, *, fresh):
    current = _owner._PASS_CACHE.get()
    if not fresh and current is not None:
        yield current
        return
    cache = {}
    token = _owner._PASS_CACHE.set(cache)
    try:
        yield cache
    finally:
        _owner._PASS_CACHE.reset(token)
