"""Opt-in segmented execution; never a legacy native qualification producer.

All four phases share the original isolated runner, captured protocol verifier,
and native accounting session. New native born-contract activation is deliberately
owned by the original runtime, not by a flag or a caller-supplied approval here.
"""
from __future__ import annotations

import base64
from collections.abc import Mapping
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re
import weakref

import _b_route_codec as codec
import _b_route_inventory as inventory
import _b_route_sources as sources
import _b_route_segmented_response_wire as response_wire
from functools import partial as _bind_child
from _plan_mvg_runtime import _LiveModuleProxy
import _b_route_segmented_workflow_workflow_primitives as _workflow_primitives
import _b_route_segmented_workflow_manifest_validation as _manifest_validation
import _b_route_segmented_workflow_plan_validation as _plan_validation
import _b_route_segmented_workflow_run_policy as _run_policy
import _b_route_segmented_workflow_request_binding as _request_binding
import _b_route_segmented_workflow_protocol_output as _protocol_output
import _b_route_segmented_workflow_phase_envelope as _phase_envelope
import _b_route_segmented_workflow_response_checks as _response_checks
import _b_route_segmented_workflow_completion_contract as _completion_contract
import _b_route_segmented_workflow_turn_identity as _turn_identity
import _b_route_segmented_workflow_execution_close as _execution_close
import _b_route_segmented_workflow_verified_result as _verified_result
import _b_route_segmented_workflow_workflow_execution as _workflow_execution

_OWNER = _LiveModuleProxy()
_OWNER.bind(globals())

PROTOCOL = "newrouge.b-route-segmented-workflow.v1"
MANIFEST = "newrouge.b-route-segmented-manifest.v1"
PLAN = "newrouge.b-route-segmented-plan.v1"
ENVELOPE = "newrouge.b-route-segmented-envelope.v1"
RESPONSE = "newrouge.b-route-segmented-response.v1"
RESPONSE_WIRE = response_wire.SCHEMA
RESULT = "newrouge.b-route-segmented-verified-result.v1"
COMPLETION = "newrouge.b-route-segmented-completion.v1"
NATIVE_RUN = "newrouge.b-route-segmented-native-run.v1"
BORN = "newrouge.b-route-segmented-born.v1"
PHASES = ("generation", "synthesis", "independent-review", "selection")
KINDS = {"definition", "requirement", "edge", "order", "non-flow", "preservation", "interaction"}
_SEAL = object()
_ISSUED = weakref.WeakKeyDictionary()
_COMPLETIONS = weakref.WeakKeyDictionary()

class SegmentedBlocked(ValueError):
    """A bounded diagnostic; no retry, refund, or fallback is implied."""

class DependencyUnavailable(SegmentedBlocked):
    pass


_require = _bind_child(_workflow_primitives._require, _OWNER)
_keys = _bind_child(_workflow_primitives._keys, _OWNER)

def _strings(value, field, *, empty=False):
    return _workflow_primitives._strings(_OWNER, value, field, empty=empty)
_raw = _bind_child(_workflow_primitives._raw, _OWNER)
_same = _bind_child(_workflow_primitives._same, _OWNER)
_digest = _bind_child(_workflow_primitives._digest, _OWNER)
_safe = _bind_child(_workflow_primitives._safe, _OWNER)
_read = _bind_child(_workflow_primitives._read, _OWNER)
_ref = _bind_child(_workflow_primitives._ref, _OWNER)

def freeze_manifest(root, *, run_id, materials, candidates, final_required_segments=()):
    """Freeze complete original bytes, not semantic qualification.

    materials: exact material_id/path/version/role/candidate_label/boundaries.
    boundaries are the governed owner's semantic atom boundaries, not a tokenizer
    split. This mechanical function cannot approve their semantic correctness.
    """
    return _manifest_validation.freeze_manifest(_OWNER, root, run_id=run_id, materials=materials, candidates=candidates, final_required_segments=final_required_segments)


def verify_manifest(root, manifest):
    return _manifest_validation.verify_manifest(_OWNER, root, manifest)
_closure = _bind_child(_plan_validation._closure, _OWNER)

def build_plan(manifest, *, planner, dimensions, obligations, dependency_edges, nodes, candidate_contract=None):
    return _plan_validation.build_plan(_OWNER, manifest, planner=planner, dimensions=dimensions, obligations=obligations, dependency_edges=dependency_edges, nodes=nodes, candidate_contract=candidate_contract)


def validate_plan(plan):
    return _plan_validation.validate_plan(_OWNER, plan)


def policy_identity(root):
    return _run_policy.policy_identity(_OWNER, root)


def require_segmented_run(root, run_dir, state, plan):
    """No existing run is retroactively opted in by this adapter."""
    return _run_policy.require_segmented_run(_OWNER, root, run_dir, state, plan)


def validate_request_identity(root, plan, node, identity, workspace, witness, *, rendered_request, completed_prefix):
    """Charge only the genuine final-render token and its current original bytes."""
    return _request_binding.validate_request_identity(_OWNER, root, plan, node, identity, workspace, witness, rendered_request=rendered_request, completed_prefix=completed_prefix)


def validate_paid_binding(root, plan, node, reservation, binding, *, request_sha256):
    """Close real request evidence to the immutable already-paid reservation.

    The input-only archive is permanent, outside the model workspace, and fixed
    before reserve. The request owner invokes the unchanged official serializer
    there and compares the original workspace's three actual input byte strings;
    no generated sidecar is moved, masked or treated as an input.
    """
    return _request_binding.validate_paid_binding(_OWNER, root, plan, node, reservation, binding, request_sha256=request_sha256)


def phase_instruction(phase, final=False):
    return _protocol_output.phase_instruction(_OWNER, phase, final)
_object = _bind_child(_protocol_output._object, _OWNER)
_array = _bind_child(_protocol_output._array, _OWNER)
_logical_output_schema = _bind_child(_protocol_output._logical_output_schema, _OWNER)

def output_schema(envelope):
    """The actual paid request requires the explicit citation-set wire."""
    return _protocol_output.output_schema(_OWNER, envelope)


def encode_response_wire(response):
    """Pure producer/fixture helper; it cannot qualify or rewrite paid output."""
    return _protocol_output.encode_response_wire(_OWNER, response)


def decode_response_wire(value, envelope):
    """Restore complete logical data only from the new physical response."""
    return _protocol_output.decode_response_wire(_OWNER, value, envelope)


def _envelope(root, plan, node, results, *, run_dir=None):
    return _phase_envelope._envelope(_OWNER, root, plan, node, results, run_dir=run_dir)


def verify_response(plan, node, response, *, candidate_products=(), candidate_contract=None):
    """Host structural/source closure; independent semantic proof is separate."""
    return _response_checks.verify_response(_OWNER, plan, node, response, candidate_products=candidate_products, candidate_contract=candidate_contract)


class _Opaque(Mapping):
    __hash__ = object.__hash__
    __eq__ = object.__eq__

    def __init__(self, value, seal=None):
        _require(seal is _SEAL, "opaque.factory_only")
        _ISSUED[self] = deepcopy(value)

    def __setattr__(self, key, value):
        raise SegmentedBlocked("segmented_opaque_immutable")

    def __getitem__(self, key):
        _require(self in _ISSUED, "opaque.unissued")
        return deepcopy(_ISSUED[self][key])

    def __iter__(self):
        _require(self in _ISSUED, "opaque.unissued")
        return iter(_ISSUED[self])

    def __len__(self):
        _require(self in _ISSUED, "opaque.unissued")
        return len(_ISSUED[self])

    def as_dict(self):
        _require(self in _ISSUED, "opaque.unissued")
        return deepcopy(_ISSUED[self])


class _ExecutionClose(_Opaque):
    pass


class VerifiedResult(_Opaque):
    pass


class _CompletedPrefix(_Opaque):
    pass


class _WorkflowCompletion(_Opaque):
    pass
_completion = _bind_child(_completion_contract._completion, _OWNER)

def validate_completion(root, plan, completion):
    return _completion_contract.validate_completion(_OWNER, root, plan, completion)
_capture_prefix = _bind_child(_completion_contract._capture_prefix, _OWNER)

def capture_completed_prefix(root, plan, results):
    """Only genuine, already protocol-verified result tokens can issue a prefix."""
    return _completion_contract.capture_completed_prefix(_OWNER, root, plan, results)


def verify_completed_prefix(root, plan, capture):
    return _completion_contract.verify_completed_prefix(_OWNER, root, plan, capture)
_turn = _bind_child(_turn_identity._turn, _OWNER)
_fresh_turn = _bind_child(_turn_identity._fresh_turn, _OWNER)

def validate_result_independence(root, run_dir, plan, completed_prefix, result):
    return _turn_identity.validate_result_independence(_OWNER, root, run_dir, plan, completed_prefix, result)
_capture_execution_close = _bind_child(_execution_close._capture_execution_close, _OWNER)

def verify_execution_close(root, capture, *, workspace):
    return _execution_close.verify_execution_close(_OWNER, root, capture, workspace=workspace)


def validate_verified_result(plan, node, reservation, result):
    return _verified_result.validate_verified_result(_OWNER, plan, node, reservation, result)


def replay_verified_result(root, plan, node, reservation, stored):
    """Resume replays captured original protocol; persisted booleans grant none."""
    return _verified_result.replay_verified_result(_OWNER, root, plan, node, reservation, stored)


def execute_workflow(root, *, run_dir, plan):
    """Capture actual complete host authority before acquiring activity locks."""
    return _workflow_execution.execute_workflow(_OWNER, root, run_dir=run_dir, plan=plan)
_execute_verified = _bind_child(_workflow_execution._execute_verified, _OWNER)
