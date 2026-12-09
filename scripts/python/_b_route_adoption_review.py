"""Owned adoption-review production and replay; never dispatch a model or apply.

Mechanical preservation is re-proved, not accepted from an approved boolean.
Other changes consume a completed, independently captured high/no-tools turn
against the owner's complete subject and fixed output schema. Dispatch and its
existing campaign authority remain outside this offline owner.
"""
from __future__ import annotations

import base64
from contextlib import contextmanager
from contextvars import ContextVar
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import stat
import sys
import threading

import _b_route_codec as codec
import _b_route_compensation_review_profiles as profiles
from functools import partial as _bind_child
from _plan_mvg_runtime import _LiveModuleProxy
import _b_route_adoption_review_review_primitives as _review_primitives
import _b_route_adoption_review_policy_sources as _policy_sources
import _b_route_adoption_review_adoption_subject as _adoption_subject
import _b_route_adoption_review_mechanical_adoption as _mechanical_adoption
import _b_route_adoption_review_legacy_packet as _legacy_packet
import _b_route_adoption_review_segmented_units as _segmented_units
import _b_route_adoption_review_subject_projection as _subject_projection
import _b_route_adoption_review_segmented_review_plan as _segmented_review_plan
import _b_route_adoption_review_segmented_support as _segmented_support
import _b_route_adoption_review_review_runner_identity as _review_runner_identity
import _b_route_adoption_review_segmented_verdict_admission as _segmented_verdict_admission
import _b_route_adoption_review_legacy_verify as _legacy_verify
import _b_route_adoption_review_review_input_packet as _review_input_packet
import _b_route_adoption_review_origin_review as _origin_review
import _b_route_adoption_review_current_review_output as _current_review_output
import _b_route_adoption_review_semantic_review as _semantic_review

_OWNER = _LiveModuleProxy()
_OWNER.bind(globals())

SUBJECT = 'newrouge.b-route-adoption-review-subject.v1'
PROOF = 'newrouge.b-route-adoption-review-proof.v1'
VERDICT = 'newrouge.b-route-adoption-review-verdict.v1'
SEGMENTED_ADOPTION_PLAN = 'newrouge.b-route-segmented-adoption-review-plan.v1'
SEGMENTED_ADOPTION_HEADER = 'newrouge.b-route-segmented-adoption-review-header.v1'
SEGMENTED_ADOPTION_VERDICT = 'newrouge.b-route-segmented-adoption-review-verdict.v1'
SEGMENTED_ADOPTION_DELIVERY = 'newrouge.b-route-segmented-adoption-review-delivery.v1'
SEGMENTED_RESERVED_OUTPUT_TOKENS = 4000
COMPENSATION_PROOF = 'newrouge.b-route-compensation-review-proof.v2'
COMPENSATION_VERDICT = 'newrouge.b-route-compensation-review-verdict.v2'
ADOPTION_V2_SUBJECT = 'newrouge.b-route-adoption-review-subject.v2'
ADOPTION_V2_PROOF = 'newrouge.b-route-adoption-review-proof.v2'
ADOPTION_V2_VERDICT = 'newrouge.b-route-adoption-review-verdict.v2'
MATERIAL_MODE = 'semantic_materials'
_VERIFY_GRAPH = ContextVar('b_route_saved_review_graph', default=None)
BASE = 'logs/ci/b-route-adoption-reviews'
SHARED = ('source_identity', 'requirements', 'definitions', 'logical_references',
          'requirement_verification', 'requirement_route_memberships', 'requirement_evidence',
          'evidence_source_refs', 'coverage_table', 'applicability')


def _script_file(name):
    local = Path(__file__).resolve().parent / name
    if local.is_file():
        return local
    return Path(codec.__file__).resolve().parent / name


def _repo_root():
    local_root = Path(__file__).resolve().parents[2]
    if (local_root / 'docs/planning/b-route/schemas/commit-intent.schema.json').is_file():
        return local_root
    return Path(codec.__file__).resolve().parents[2]


def require(value, expected, actual, code=codec.ReasonCode.IDENTITY_UNPROVABLE):
    return _review_primitives.require(_OWNER, value, expected, actual, code)


def shape(value, keys, label):
    return _review_primitives.shape(_OWNER, value, keys, label)


def text(value):
    return _review_primitives.text(_OWNER, value)


def raw(value):
    return _review_primitives.raw(_OWNER, value)


def request_body(request):
    return _review_primitives.request_body(_OWNER, request)


def location(operation_id):
    return _review_primitives.location(_OWNER, operation_id)


def initialize_namespace(root):
    """Create only the fixed review parent before a managed native capture."""
    return _review_primitives.initialize_namespace(_OWNER, root)
_is_segmented_support_relpath = _bind_child(_review_primitives._is_segmented_support_relpath, _OWNER)

def bind_review_support(snapshot, references, operation_id):
    """Read exact review outputs in their own lane, after target freezing."""
    return _review_primitives.bind_review_support(_OWNER, snapshot, references, operation_id)
_target_dependencies = _bind_child(_review_primitives._target_dependencies, _OWNER)

# Guards segmented adoption review caches (_SEGMENTED_REQUIRED_CACHE / _SEGMENTED_ADOPTION_PLAN_CACHE).
_POLICY_OBS_LOCK = threading.RLock()


def policy_identity():
    return _policy_sources.policy_identity(_OWNER)


def policy_observations():
    """Return the original identity and pins from the very same byte reads."""
    return _policy_sources.policy_observations(_OWNER)


def make_subject(snapshot, request, frozen):
    return _adoption_subject.make_subject(_OWNER, snapshot, request, frozen)


def machine_mode(subject):
    """A deliberately narrow, fully recomputable semantic preservation proof."""
    return _mechanical_adoption.machine_mode(_OWNER, subject)


def obligations(subject):
    return _mechanical_adoption.obligations(_OWNER, subject)
_legacy_verdict_schema = _bind_child(_legacy_packet._legacy_verdict_schema, _OWNER)
_legacy_prompt = _bind_child(_legacy_packet._legacy_prompt, _OWNER)
_legacy_check_verdict = _bind_child(_legacy_packet._legacy_check_verdict, _OWNER)
_legacy_request_payload = _bind_child(_legacy_packet._legacy_request_payload, _OWNER)

def path(root, relative):
    return _legacy_packet.path(_OWNER, root, relative)


def write_once(root, relative, data):
    return _legacy_packet.write_once(_OWNER, root, relative, data)


def read_subject(root, operation_id):
    return _legacy_packet.read_subject(_OWNER, root, operation_id)


SEGMENTED_MAX_TURN_BYTES = 70000


_SEGMENTED_REQUIRED_CACHE = {}


def segmented_adoption_required(subject):
    return _segmented_units.segmented_adoption_required(_OWNER, subject)
_json_escaped_str_bytes = _bind_child(_segmented_units._json_escaped_str_bytes, _OWNER)
_slice_str_by_json_bytes = _bind_child(_segmented_units._slice_str_by_json_bytes, _OWNER)

def _split_oversized_unit(unit, *, max_raw_bytes=22000):
    return _segmented_units._split_oversized_unit(_OWNER, unit, max_raw_bytes=max_raw_bytes)
_build_adopted_req_projection = _bind_child(_subject_projection._build_adopted_req_projection, _OWNER)
_decompose_adoption_subject = _bind_child(_subject_projection._decompose_adoption_subject, _OWNER)
_segmented_verdict_schema = _bind_child(_subject_projection._segmented_verdict_schema, _OWNER)
_segmented_prompt = _bind_child(_subject_projection._segmented_prompt, _OWNER)

_SEGMENTED_ADOPTION_PLAN_CACHE = {}


def build_segmented_adoption_plan(subject):
    return _segmented_review_plan.build_segmented_adoption_plan(_OWNER, subject)
_is_saved_segmented_adoption = _bind_child(_segmented_support._is_saved_segmented_adoption, _OWNER)
_assert_segmented_adoption_path_capacity = _bind_child(_segmented_support._assert_segmented_adoption_path_capacity, _OWNER)

def segmented_support_names(subject):
    return _segmented_support.segmented_support_names(_OWNER, subject)


def adoption_review_artifacts(subject, *, root=None):
    return _segmented_support.adoption_review_artifacts(_OWNER, subject, root=root)
_official_review_runner_scripts = _bind_child(_review_runner_identity._official_review_runner_scripts, _OWNER)

def _governed_gemini_model(root=None):
    return _review_runner_identity._governed_gemini_model(_OWNER, root)


def _expected_review_model(matched_provider, root=None):
    return _review_runner_identity._expected_review_model(_OWNER, matched_provider, root)


def _selected_review_runner_script(root=None):
    return _review_runner_identity._selected_review_runner_script(_OWNER, root)


def _review_required_environment(root=None):
    return _review_runner_identity._review_required_environment(_OWNER, root)


def _build_runner_command_for_workspace(workspace, script_name, *, prompt_name='prompt.txt', output_name='output.json', schema_name='schema.json'):
    return _review_runner_identity._build_runner_command_for_workspace(_OWNER, workspace, script_name, prompt_name=prompt_name, output_name=output_name, schema_name=schema_name)


def _allowed_runner_commands_for_workspace(workspace, *, prompt_name='prompt.txt', output_name='output.json', schema_name='schema.json'):
    return _review_runner_identity._allowed_runner_commands_for_workspace(_OWNER, workspace, prompt_name=prompt_name, output_name=output_name, schema_name=schema_name)


def segment_runner_command(root, operation_id, segment_id):
    return _review_runner_identity.segment_runner_command(_OWNER, root, operation_id, segment_id)


def prepared_review_response(root, operation_id, subject, flags):
    return _review_runner_identity.prepared_review_response(_OWNER, root, operation_id, subject, flags)
_verify_segmented_adoption_semantic = _bind_child(_segmented_verdict_admission._verify_segmented_adoption_semantic, _OWNER)
_legacy_verify_semantic = _bind_child(_legacy_verify._legacy_verify_semantic, _OWNER)

def support_names(mode, *, subject=None, segmented=None):
    return _legacy_verify.support_names(_OWNER, mode, subject=subject, segmented=segmented)


def runner_command(root, operation_id):
    """Review-only command description; this owner never executes it."""
    return _legacy_verify.runner_command(_OWNER, root, operation_id)


@contextmanager
def _verification_graph():
    yield from _legacy_verify._verification_graph(_OWNER)
_segmented_support_role = _bind_child(_legacy_verify._segmented_support_role, _OWNER)

def verified_historical_support(root, original):
    """Replay the original saved owner; never reinterpret old raw as new wire."""
    return _legacy_verify.verified_historical_support(_OWNER, root, original)


def model_packet(root, subject):
    return _review_input_packet.model_packet(_OWNER, root, subject)


def verdict_bindings(subject, *, root=None, packet=None):
    """Return identities only; this is never an approval or verdict producer."""
    return _review_input_packet.verdict_bindings(_OWNER, subject, root=root, packet=packet)


def verdict_schema(subject, *, root=None, packet=None):
    return _review_input_packet.verdict_schema(_OWNER, subject, root=root, packet=packet)


def check_verdict(subject, value, *, root=None, packet=None):
    return _review_input_packet.check_verdict(_OWNER, subject, value, root=root, packet=packet)
_origin_verdict_schema = _bind_child(_origin_review._origin_verdict_schema, _OWNER)
_origin_prompt = _bind_child(_origin_review._origin_prompt, _OWNER)
_origin_check_verdict = _bind_child(_origin_review._origin_check_verdict, _OWNER)
_origin_verify_semantic = _bind_child(_origin_review._origin_verify_semantic, _OWNER)
_saved_material_delivery = _bind_child(_current_review_output._saved_material_delivery, _OWNER)

def prompt(subject, *, root=None, packet=None, delivery=None):
    return _current_review_output.prompt(_OWNER, subject, root=root, packet=packet, delivery=delivery)


def request_payload(subject, *, root=None, packet=None, delivery=None):
    return _current_review_output.request_payload(_OWNER, subject, root=root, packet=packet, delivery=delivery)


def _runner_frame(prompt_text, schema, *, schema_bytes=None, schema_name='schema.json'):
    return _current_review_output._runner_frame(_OWNER, prompt_text, schema, schema_bytes=schema_bytes, schema_name=schema_name)


def review_artifacts(root, subject, *, packet=None, delivery=None):
    """All expensive derivation/encoding is complete before the short writer."""
    return _current_review_output.review_artifacts(_OWNER, root, subject, packet=packet, delivery=delivery)
_support_buffers = _bind_child(_current_review_output._support_buffers, _OWNER)

def verify_semantic(root, subject, *, packet=None, buffers=None):
    return _semantic_review.verify_semantic(_OWNER, root, subject, packet=packet, buffers=buffers)


def produce_proof(root, operation_id):
    """Replay before the metadata lease; caller binds returned support bytes."""
    return _semantic_review.produce_proof(_OWNER, root, operation_id)


def seal(root, operation_id, value):
    """Commit the already verified proof under its caller's complete scopes."""
    return _semantic_review.seal(_OWNER, root, operation_id, value)


def verify_saved(root, request):
    """One action-local acyclic graph; cached proofs still recheck all raw pins."""
    return _semantic_review.verify_saved(_OWNER, root, request)
_verify_saved = _bind_child(_semantic_review._verify_saved, _OWNER)
_qualified_owner = _bind_child(_semantic_review._qualified_owner, _OWNER)
_qualified_owner_v2 = _bind_child(_semantic_review._qualified_owner_v2, _OWNER)
