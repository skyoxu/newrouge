"""Freeze reviewed adoption operations; never apply or publish formal records."""
from __future__ import annotations

import base64
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import replace
from functools import wraps
import hashlib
import json
from pathlib import Path
import stat
import string
from types import ModuleType
import uuid

import _b_route_codec as codec
import _b_route_sources as sources
import _planning_apply_journal as journal
from functools import partial as _bind_child
from _plan_mvg_runtime import _LiveModuleProxy
import _b_route_adoption_adoption_diagnostics as _adoption_diagnostics
import _b_route_adoption_native_reader_bridge as _native_reader_bridge
import _b_route_adoption_committed_authority as _committed_authority
import _b_route_adoption_completed_capture as _completed_capture
import _b_route_adoption_allocation_schema_checks as _allocation_schema_checks
import _b_route_adoption_operation_claims as _operation_claims
import _b_route_adoption_allocation_proposals as _allocation_proposals
import _b_route_adoption_target_projection as _target_projection
import _b_route_adoption_freeze_operation as _freeze_operation
import _b_route_adoption_adoption_result as _adoption_result
import _b_route_adoption_operation_run as _operation_run
import _b_route_adoption_review_entrypoints as _review_entrypoints
import _b_route_adoption_public_lifecycle as _public_lifecycle

_OWNER = _LiveModuleProxy()
_OWNER.bind(globals())

PLAN = 'newrouge.b-route-plan.v1'
BINDING = 'newrouge.b-route-binding.v1'
CATALOG = 'docs/planning/b-route/catalog.v1.json'
TRIPLET = {'master': '.taskmaster/tasks/tasks.json',
           'back': '.taskmaster/tasks/tasks_back.json',
           'gameplay': '.taskmaster/tasks/tasks_gameplay.json'}
FLAGS = {'formal_adoption': False, 'readiness': False, 'runtime_verified': False}


def fail(reason, expected, actual, operation_id=None, resume_ref=None):
    return _adoption_diagnostics.fail(_OWNER, reason, expected, actual, operation_id, resume_ref)


def require(value, expected, actual, reason=codec.ReasonCode.IDENTITY_UNPROVABLE):
    return _adoption_diagnostics.require(_OWNER, value, expected, actual, reason)


def operation_ref(operation_id):
    return _adoption_diagnostics.operation_ref(_OWNER, operation_id)


def safe_path(root, name):
    return _adoption_diagnostics.safe_path(_OWNER, root, name)


@contextmanager
def _frozen_native_reader():
    """Execute the checked reader source, never an import or bytecode cache."""
    yield from _native_reader_bridge._frozen_native_reader(_OWNER)
_reader_capture_source = _bind_child(_native_reader_bridge._reader_capture_source, _OWNER)

class Snapshot:
    """Hash the exact observed closure; recheck it at the persistence boundary."""
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.files = {}
        self.directories = {}
        self.handoff = None
        self.prepared = None
        self.protection = None
        self.committed = []
        self.catalog = None
        self.tasks = {}
        self.task_payloads = {}
        self.proof_paths = set()
        self.metadata_locks = {}
        self.native_capture = None
        self._qualified_history_handles = []

    def read(self, name, *, optional=False):
        path = safe_path(self.root, name)
        try:
            raw = path.read_bytes()
        except FileNotFoundError:
            if not optional:
                fail(codec.ReasonCode.FILE_NOT_FOUND, 'existing original evidence', name)
            raw = None
        digest = codec.raw_digest(raw) if raw is not None else None
        require(name not in self.files or self.files[name] == digest,
                'stable observed input', name, codec.ReasonCode.INPUT_STALE)
        self.files[name] = digest
        return raw

    def ref(self, ref):
        require(type(ref) is dict and set(ref) == {'path', 'schema_version', 'raw_digest'},
                'complete raw-bound reference', ref, codec.ReasonCode.INVALID_REFERENCE)
        raw = self.read(ref['path'])
        require(codec.raw_digest(raw) == ref['raw_digest'], ref['raw_digest'], ref['path'],
                codec.ReasonCode.DIGEST_MISMATCH)
        if ref['schema_version'] == 'raw.bytes.v1':
            return raw
        value = codec.strict_json_loads(raw)
        require(type(value) is dict and value.get('schema_version') == ref['schema_version'],
                ref['schema_version'], ref['path'], codec.ReasonCode.SCHEMA_MISMATCH)
        return value

    def tree(self, name):
        root = safe_path(self.root, name)
        found = []
        if root.exists():
            require(root.is_dir(), 'directory', name, codec.ReasonCode.INVALID_TYPE)
            for path in sorted(root.rglob('*')):
                require(not path.is_symlink() and not (getattr(path.lstat(), 'st_file_attributes', 0) & 0x400),
                        'plain proof path', str(path), codec.ReasonCode.UNSAFE_PATH)
                if path.is_file():
                    relative = path.relative_to(self.root).as_posix()
                    if path.name == 'capability-coordinator.lock':
                        info = path.lstat()
                        require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_size == 1,
                                'plain native coordinator byte lock', relative, codec.ReasonCode.UNSAFE_PATH)
                        self.metadata_locks[relative] = (info.st_dev, info.st_ino)
                    else:
                        self.read(relative)
                    found.append(relative)
        self.directories[name] = found
        return found

    def verify(self):
        for handle in self._qualified_history_handles:
            handle.recheck()
        if self.native_capture is not None:
            with _frozen_native_reader() as reader:
                _reader_capture_source(reader, self.native_capture)
                reader.verify_capture(self.root, self.native_capture)
        for name, identity in self.metadata_locks.items():
            info = safe_path(self.root, name).lstat()
            require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_size == 1
                    and (info.st_dev, info.st_ino) == identity,
                    'same native coordinator metadata file', name, codec.ReasonCode.INPUT_STALE)
        for name, expected in list(self.files.items()):
            path = safe_path(self.root, name)
            require(not path.exists() or path.is_file(), 'original regular file or absence', name,
                    codec.ReasonCode.INPUT_STALE)
            raw = path.read_bytes() if path.is_file() else None
            require((codec.raw_digest(raw) if raw is not None else None) == expected,
                    expected, name, codec.ReasonCode.INPUT_STALE)
        for name, expected in list(self.directories.items()):
            root = safe_path(self.root, name)
            actual = []
            if root.exists():
                require(root.is_dir(), 'directory', name, codec.ReasonCode.INPUT_STALE)
                for path in sorted(root.rglob('*')):
                    require(not path.is_symlink() and not (getattr(path.lstat(), 'st_file_attributes', 0) & 0x400),
                            'plain proof path', str(path), codec.ReasonCode.UNSAFE_PATH)
                    if path.is_file():
                        actual.append(path.relative_to(self.root).as_posix())
            require(actual == expected, expected, name, codec.ReasonCode.INPUT_STALE)
_task_context = _bind_child(_committed_authority._task_context, _OWNER)
_committed = _bind_child(_committed_authority._committed, _OWNER)

_VERIFIED_NATIVE_HANDOFF_CACHE = {}


@contextmanager
def capture_completed(root, material, review_ref):
    """Original candidate eligibility; host review is a distinct _run boundary."""
    yield from _completed_capture.capture_completed(_OWNER, root, material, review_ref)
_shape = _bind_child(_allocation_schema_checks._shape, _OWNER)

def validate_allocations(value):
    """Interpret the service's host claim without Python bool/int coercion."""
    return _allocation_schema_checks.validate_allocations(_OWNER, value)


def validate_operations(operations):
    """Unknown business claims cannot silently influence new allocation or scope."""
    return _operation_claims.validate_operations(_OWNER, operations)
_ids = _bind_child(_allocation_proposals._ids, _OWNER)
_current_plan_refs = _bind_child(_allocation_proposals._current_plan_refs, _OWNER)

def new_identity(prefix):
    return _allocation_proposals.new_identity(_OWNER, prefix)


def propose_allocations(snapshot, alignment, operations, existing=None):
    """Propose opaque values; only the checked persistence callback assigns them."""
    return _allocation_proposals.propose_allocations(_OWNER, snapshot, alignment, operations, existing)


def validate_lineage(payload, alignment, allocations, prior):
    return _target_projection.validate_lineage(_OWNER, payload, alignment, allocations, prior)


def adopted_plan_ref(target):
    return _target_projection.adopted_plan_ref(_OWNER, target)


def validate_binding_targets(allocations, targets):
    return _target_projection.validate_binding_targets(_OWNER, allocations, targets)


def _render(value, allocations, plan_ref=None):
    return _target_projection._render(_OWNER, value, allocations, plan_ref)
_target_path = _bind_child(_target_projection._target_path, _OWNER)

def build_frozen(snapshot, request, allocations):
    return _freeze_operation.build_frozen(_OWNER, snapshot, request, allocations)
_result = _bind_child(_adoption_result._result, _OWNER)

def public(function):
    return _adoption_result.public(_OWNER, function)


def _run(root, operation_id, request_raw, *, reserve_only=False):
    return _operation_run._run(_OWNER, root, operation_id, request_raw, reserve_only=reserve_only)


def _review_preview(root, request, *, seal=False, compensation_delivery=None):
    return _review_entrypoints._review_preview(_OWNER, root, request, seal=seal, compensation_delivery=compensation_delivery)


@public
def prepare_review(root, *, operation_id, request_ref, compensation_delivery=None):
    return _review_entrypoints.prepare_review(_OWNER, root, operation_id=operation_id, request_ref=request_ref, compensation_delivery=compensation_delivery)


@public
def preflight_segmented_compensation(root, *, operation_id, request_ref, compensation_delivery):
    return _review_entrypoints.preflight_segmented_compensation(_OWNER, root, operation_id=operation_id, request_ref=request_ref, compensation_delivery=compensation_delivery)


@public
def segmented_compensation_review(root, *, operation_id, stage,request_ref=None,model_request_budget=None):
    return _review_entrypoints.segmented_compensation_review(_OWNER, root, operation_id=operation_id, stage=stage, request_ref=request_ref, model_request_budget=model_request_budget)


@public
def complete_review(root, *, operation_id):
    return _review_entrypoints.complete_review(_OWNER, root, operation_id=operation_id)


@public
def repair_segmented_compensation_review(root, *, operation_id, stage,original_source_root=None,
                                        model_request_budget=None,authorization_source=None):
    return _review_entrypoints.repair_segmented_compensation_review(_OWNER, root, operation_id=operation_id, stage=stage, original_source_root=original_source_root, model_request_budget=model_request_budget, authorization_source=authorization_source)


@public
def prepare(root, *, operation_id, request_ref):
    return _public_lifecycle.prepare(_OWNER, root, operation_id=operation_id, request_ref=request_ref)


@public
def reserve(root, *, operation_id):
    return _public_lifecycle.reserve(_OWNER, root, operation_id=operation_id)


@contextmanager
def commit_context(root, *, operation_id):
    """Fresh initial commit admission; later owned writes use its closed intent.

    This does not reserve again or reinterpret a partially applied operation as
    a new before-only adoption. All native locks retain their original owner.
    """
    yield from _public_lifecycle.commit_context(_OWNER, root, operation_id=operation_id)


@public
def inspect(root, *, operation_id):
    return _public_lifecycle.inspect(_OWNER, root, operation_id=operation_id)
