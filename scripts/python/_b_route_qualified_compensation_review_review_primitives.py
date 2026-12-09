"""Review primitives."""

from __future__ import annotations

def need(_owner, ok, expected, actual):
    _owner.review.require(ok,expected,actual)


def raw(_owner, value):
    return _owner.review.raw(value)


def same(_owner, a, b):
    return _owner.materials.ordered(a)==_owner.materials.ordered(b)


def action(_owner):
    graph=_owner._ACTION.get();token=None
    if graph is None:
        graph={'active':set(),'histories':{}}
        token=_owner._ACTION.set(graph)
    try:yield graph
    finally:
        if token is not None:_owner._ACTION.reset(token)
