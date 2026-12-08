"""Commit boot policy access."""

from __future__ import annotations


def _load_default_switch(_owner):
    return _owner.importlib.import_module('_b_route_default_switch')


def _load_a_revocation(_owner):
    return _owner.importlib.import_module('_b_route_a_revocation')
