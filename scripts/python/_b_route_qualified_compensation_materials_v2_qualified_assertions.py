"""Qualified assertions."""

from __future__ import annotations

def need(_owner, ok, expected, actual):
    _owner.accounting.require(ok, expected, actual)


def shape(_owner, value, fields, label):
    _owner.accounting.shape(value, fields, label)


def ordered(_owner, value):
    return _owner.json.dumps(value, ensure_ascii=False, separators=(',', ':'), allow_nan=False)


def raw(_owner, value):
    return (_owner.json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n').encode('utf-8')
