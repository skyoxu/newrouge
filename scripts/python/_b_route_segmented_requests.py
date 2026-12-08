"""Exact final-input rendering for the explicit shared segmented protocol.

This module grants no semantic, native, execution or retry authority. The engine
owns dependency closure and fairness; this boundary checks literal bindings,
fresh workspace inputs and the complete serialized request's two size limits.
"""
from collections.abc import Mapping
from copy import deepcopy
import ast
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
import weakref
from functools import partial as _bind_child
from _plan_mvg_runtime import _LiveModuleProxy
import _b_route_segmented_requests_json_serialization as _json_serialization
import _b_route_segmented_requests_candidate_projection as _candidate_projection
import _b_route_segmented_requests_envelope_validation as _envelope_validation
import _b_route_segmented_requests_workspace_inputs as _workspace_inputs
import _b_route_segmented_requests_wire_encoding as _wire_encoding
import _b_route_segmented_requests_request_measurement as _request_measurement
import _b_route_segmented_requests_public_rendering as _public_rendering
import _b_route_segmented_requests_archive_storage as _archive_storage
import _b_route_segmented_requests_archive_read_proof as _archive_read_proof
import _b_route_segmented_requests_archived_request_contract as _archived_request_contract

_OWNER = _LiveModuleProxy()
_OWNER.bind(globals())

PROTOCOL = "newrouge.b-route-segmented-workflow.v1"
ENVELOPE = "newrouge.b-route-segmented-envelope.v1"
ARCHIVE = "newrouge.b-route-segmented-input-archive.v1"
INPUT_WIRE = "newrouge.b-route-segmented-wire-input.v1"
INPUT_CODEC = "newrouge.b-route-compact-literal.v2"
INPUT_TOKEN_LIMIT = 70000
CONTEXT_TOKEN_LIMIT = 96000
MAX_REQUEST_BYTES = 1024 * 1024
_INPUT_NAMES = frozenset({"prompt.txt", "input.json", "output-schema.json"})
_WIRE_KEYS = ("schema_version", "codec", "original_json_raw_digest", "literal")
_WIRE_FIELDS = frozenset(_WIRE_KEYS)
_ARCHIVE_FIELDS = frozenset({"schema_version", "protocol", "workspace", "archive", "inputs", "request_sha256",
    "envelope_digest", "schema_digest", "model_prompt_digest", "measurement"})
_ARCHIVE_REQUEST_FIELDS = frozenset({"protocol", "plan_digest", "node_id", "phase", "request_sha256",
    "input_measurement", "output_reserve", "source_hashes", "schema_digest", "request_ref", "schema_ref",
    "timeout_sec", "input_archive_ref"})
_ENVELOPE_FIELDS = frozenset({"schema_version", "protocol", "run_id", "plan_digest", "manifest_digest",
    "node_id", "phase", "ordinal", "candidate_labels", "dimensions", "segment_refs", "citation_catalog", "global_constraints",
    "original_segments", "predecessors", "obligations", "dependency_edges", "output_reserve", "final",
    "candidate_contract", "candidate_products"})
_DIGEST = re.compile(r"sha256:[0-9a-f]{64}\Z")
_SENSITIVE = frozenset({".git", ".ssh", ".aws", ".codex", ".env", "auth.json", "credentials",
    "credentials.json", "sessions", "archived_sessions", "id_rsa", "id_ed25519"})
_SEAL = object()
_ISSUED = weakref.WeakKeyDictionary()


_fail = _bind_child(_json_serialization._fail, _OWNER)
_json_text = _bind_child(_json_serialization._json_text, _OWNER)
_raw_digest = _bind_child(_json_serialization._raw_digest, _OWNER)
_identity = _bind_child(_json_serialization._identity, _OWNER)
_text = _bind_child(_json_serialization._text, _OWNER)
_digest = _bind_child(_json_serialization._digest, _OWNER)
_closed = _bind_child(_json_serialization._closed, _OWNER)

def _strings(value, label, *, empty=False):
    return _json_serialization._strings(_OWNER, value, label, empty=empty)
_reference = _bind_child(_json_serialization._reference, _OWNER)
_candidate_json = _bind_child(_candidate_projection._candidate_json, _OWNER)
_candidate_products = _bind_child(_candidate_projection._candidate_products, _OWNER)
_envelope = _bind_child(_envelope_validation._envelope, _OWNER)
_location = _bind_child(_workspace_inputs._location, _OWNER)
_read_plain = _bind_child(_workspace_inputs._read_plain, _OWNER)
_model_prompt = _bind_child(_wire_encoding._model_prompt, _OWNER)
_input_codec = _bind_child(_wire_encoding._input_codec, _OWNER)

def wire_instruction(instruction):
    """The fixed lossless transport explanation plus unchanged phase instructions."""
    return _wire_encoding.wire_instruction(_OWNER, instruction)


def encode_input_envelope(envelope):
    """Encode the entire ordered logical envelope using exactly the fixed v2 codec."""
    return _wire_encoding.encode_input_envelope(_OWNER, envelope)


def decode_input_envelope(value):
    """Restore complete ordered JSON; neither a raw fallback nor a v3 decoder."""
    return _wire_encoding.decode_input_envelope(_OWNER, value)
_input_envelope_bytes = _bind_child(_wire_encoding._input_envelope_bytes, _OWNER)

def read_input_envelope(root, workspace):
    """Read only fixed input.json, closing its plain bytes and directory identity."""
    return _wire_encoding.read_input_envelope(_OWNER, root, workspace)
_measure = _bind_child(_request_measurement._measure, _OWNER)
_measurement = _bind_child(_request_measurement._measurement, _OWNER)

class RenderedRequest(Mapping):
    """In-process issuer-bound request, never reconstructible from journal JSON."""
    __slots__ = ("_data", "__weakref__")
    __hash__ = object.__hash__
    __eq__ = object.__eq__

    def __init__(self, seal, data):
        if seal is not _SEAL:
            _fail("request_not_issued")
        object.__setattr__(self, "_data", deepcopy(data))

    def __setattr__(self, name, value):
        _fail("immutable_request")

    def __getitem__(self, name):
        return deepcopy(self._data[name])

    def __iter__(self):
        return iter(self._data)

    def __len__(self):
        return len(self._data)


def render_request(root, *, envelope, schema, instruction, workspace, output_reserve):
    """Create three new input files and bound the exact native JSON wrapper."""
    return _public_rendering.render_request(_OWNER, root, envelope=envelope, schema=schema, instruction=instruction, workspace=workspace, output_reserve=output_reserve)


def verify_rendered_request(root, request, *, execution_close=None):
    """Close original inputs; post-execution files require the core's typed grant."""
    return _public_rendering.verify_rendered_request(_OWNER, root, request, execution_close=execution_close)
_archive_paths = _bind_child(_archive_storage._archive_paths, _OWNER)
_archive_json = _bind_child(_archive_storage._archive_json, _OWNER)
_write_archive_file = _bind_child(_archive_storage._write_archive_file, _OWNER)
_archive_observation = _bind_child(_archive_read_proof._archive_observation, _OWNER)

def archive_request_inputs(root, rendered_request):
    """Permanently copy exactly three issued inputs outside the model workspace."""
    return _archived_request_contract.archive_request_inputs(_OWNER, root, rendered_request)


def verify_request_archive(root, *, archive_ref, workspace, request_identity):
    """Rebuild cold input from permanent bytes and compare the original claim.

    The core calls this owner directly with its actual immutable reservation.
    This fresh literal observation is not execution/output/semantic authority.
    """
    return _archived_request_contract.verify_request_archive(_OWNER, root, archive_ref=archive_ref, workspace=workspace, request_identity=request_identity)
