"""Adoption allocation schema checks."""

from __future__ import annotations


def _shape(_owner, value, keys, label):
    _owner.require(type(value) is dict and set(value) == set(keys), keys, label,
            _owner.codec.ReasonCode.UNKNOWN_FIELD)


def validate_allocations(_owner, value):
    """Interpret the service's host claim without Python bool/int coercion."""
    import _b_route_schema_resources as schemas
    _owner._shape(value, ('plan_id', 'plan_revision', 'binding_revision', 'requirements', 'flows', 'task_definitions'),
           'host allocations')
    _owner.codec.validate_business_id(value['plan_id'])
    _owner.codec._positive_integer(value['plan_revision'], _owner.codec.Stage.CONTENT)
    if value['binding_revision'] is not None:
        _owner.codec._positive_integer(value['binding_revision'], _owner.codec.Stage.CONTENT)
    for kind in ('requirements', 'flows'):
        _owner.require(type(value[kind]) is dict, 'complete typed identity map', kind, _owner.codec.ReasonCode.INVALID_TYPE)
        for candidate, stable in value[kind].items():
            _owner.codec.validate_business_id(candidate)
            _owner.codec.validate_business_id(stable)
        _owner.require(len(set(value[kind].values())) == len(value[kind]), 'one-to-one identity mapping', kind)
    _owner.require(type(value['task_definitions']) is dict, 'joined Task definition claims', 'task_definitions')
    validator = schemas.validator(_owner.PLAN).evolve(schema={'$ref': 'newrouge.b-route-common.v1#/$defs/Digest'})
    for task_id, digest in value['task_definitions'].items():
        _owner.require(type(task_id) is str and task_id.isascii() and task_id.isdecimal()
                and str(_owner.codec.validate_task_id(int(task_id))) == task_id,
                'canonical existing Task ID key', task_id, _owner.codec.ReasonCode.INVALID_TYPE)
        _owner.require(validator.is_valid(digest), 'shared strict digest', task_id, _owner.codec.ReasonCode.INVALID_DIGEST)
