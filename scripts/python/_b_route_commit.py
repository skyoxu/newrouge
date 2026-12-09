"""One shared apply/verify/catalog-last owner. No dispatch or automatic recovery."""
from contextlib import contextmanager, nullcontext
from contextvars import ContextVar
from copy import deepcopy
import base64
import importlib
import os
from pathlib import Path
import threading
import uuid

import _b_route_codec as codec
import _b_route_records as records
import _b_route_commit_projection as projection
import _planning_apply_journal as journal
from _b_route_operation_scope import business_guard, writer_boundary
from _planning_skill_common import atomic_json_temp_path, atomic_json_win32_paths_fit
from functools import partial as _bind_child
from _plan_mvg_runtime import _LiveModuleProxy
import _b_route_commit_boot_policy_access as _boot_policy_access
import _b_route_commit_pass_cache as _pass_cache
import _b_route_commit_record_memo_entry as _record_memo_entry
import _b_route_commit_commit_diagnostics as _commit_diagnostics
import _b_route_commit_intent_envelope as _intent_envelope
import _b_route_commit_sealed_target_evidence as _sealed_target_evidence
import _b_route_commit_local_intent_checks as _local_intent_checks
import _b_route_commit_commit_storage as _commit_storage
import _b_route_commit_catalog_frames as _catalog_frames
import _b_route_commit_verify_entry as _verify_entry
import _b_route_commit_boundary_facts as _boundary_facts
import _b_route_commit_initial_intent as _initial_intent
import _b_route_commit_inflight_governance as _inflight_governance
import _b_route_commit_history_validation as _history_validation
import _b_route_commit_commit_entry as _commit_entry
import _b_route_commit_commit_recovery as _commit_recovery
import _b_route_commit_committed_record_reads as _committed_record_reads

_OWNER = _LiveModuleProxy()
_OWNER.bind(globals())

SCHEMA = 'newrouge.b-route-commit-intent.v1'
PHASES = ('intent', 'applied', 'verified', 'publishing', 'published', 'complete')
SCHEMA_PATH = Path(__file__).resolve().parents[2] / 'docs/planning/b-route/schemas/commit-intent.schema.json'
FLAGS = {'readiness': False, 'runtime_verified': False, 'default_b_enabled': False}
_load_default_switch = _bind_child(_boot_policy_access._load_default_switch, _OWNER)
_load_a_revocation = _bind_child(_boot_policy_access._load_a_revocation, _OWNER)

_COMMIT_CACHE_LOCK = threading.RLock()
_task_doc_digest_cache = {}
_PUB_HISTORY_CACHE = {}
_PASS_CACHE = ContextVar('b_route_pass_cache', default=None)

@contextmanager


def pass_cache_scope(*, fresh=False):
    yield from _pass_cache.pass_cache_scope(_OWNER, fresh=fresh)
_install_records_memo = _bind_child(_record_memo_entry._install_records_memo, _OWNER)

_install_records_memo()


_BOUNDARY = ContextVar('b_route_commit_boundary', default=None)
_READ_OPERATION_ID = ContextVar('b_route_read_operation_id', default=None)
_READ_PRESYNC_BYTES = ContextVar('b_route_read_presync_bytes', default=None)


@contextmanager
def read_operation_context(operation_id, *, pre_sync_bytes=None):
    """Allow an owning prepared/reserved operation to revalidate its own committed base."""
    token = _READ_OPERATION_ID.set(operation_id)
    presync_token = _READ_PRESYNC_BYTES.set(pre_sync_bytes)
    try:
        yield
    finally:
        _READ_PRESYNC_BYTES.reset(presync_token)
        _READ_OPERATION_ID.reset(token)


def _fail(expected, actual, code=codec.ReasonCode.CONFLICT, resume=None):
    return _commit_diagnostics._fail(_OWNER, expected, actual, code, resume)


def _require(condition, expected, actual, code=codec.ReasonCode.CONFLICT):
    return _commit_diagnostics._require(_OWNER, condition, expected, actual, code)
_encode = _bind_child(_commit_diagnostics._encode, _OWNER)
_decode = _bind_child(_commit_diagnostics._decode, _OWNER)
_digest = _bind_child(_commit_diagnostics._digest, _OWNER)
_paths = _bind_child(_commit_diagnostics._paths, _OWNER)

def _read(root, relative, *, optional=False):
    return _commit_diagnostics._read(_OWNER, root, relative, optional=optional)


_COMMIT_INTENT_VALIDATOR_CACHE = {}
_schema = _bind_child(_intent_envelope._schema, _OWNER)

def _seal(value, *, _skip_schema=False):
    return _intent_envelope._seal(_OWNER, value, _skip_schema=_skip_schema)
_is_task_compilation = _bind_child(_intent_envelope._is_task_compilation, _OWNER)
_is_chapter4_binding = _bind_child(_intent_envelope._is_chapter4_binding, _OWNER)
_is_stage5_obligations = _bind_child(_intent_envelope._is_stage5_obligations, _OWNER)
_is_policy_switch = _bind_child(_intent_envelope._is_policy_switch, _OWNER)
_is_a_revocation = _bind_child(_intent_envelope._is_a_revocation, _OWNER)
_has_projection_targets = _bind_child(_intent_envelope._has_projection_targets, _OWNER)
_sealed_targets = _bind_child(_sealed_target_evidence._sealed_targets, _OWNER)

def _target_after_raw(envelope, target, *, before_files=None):
    return _sealed_target_evidence._target_after_raw(_OWNER, envelope, target, before_files=before_files)
_target_overrides = _bind_child(_sealed_target_evidence._target_overrides, _OWNER)

def _target_task_join(root, envelope, before_files=None):
    return _sealed_target_evidence._target_task_join(_OWNER, root, envelope, before_files)


def _classify_target(root, target, *, sealed=None):
    return _sealed_target_evidence._classify_target(_OWNER, root, target, sealed=sealed)


_VALIDATE_LOCAL_CACHE: dict[tuple[str, str, str | None, str | None], dict | None] = {}


def validate_local(root, envelope, *, _readonly=False):
    """Validate optional local commit metadata without erasing operation history."""
    return _local_intent_checks.validate_local(_OWNER, root, envelope, _readonly=_readonly)
_checkpoint = _bind_child(_commit_storage._checkpoint, _OWNER)
_write = _bind_child(_commit_storage._write, _OWNER)
_replace = _bind_child(_commit_storage._replace, _OWNER)

def _save(root, intent, phase=None, **changes):
    return _commit_storage._save(_OWNER, root, intent, phase, **changes)
_task_join = _bind_child(_commit_storage._task_join, _OWNER)
_receipt_path = _bind_child(_commit_storage._receipt_path, _OWNER)

def _candidates(root, envelope, *, before_files=None):
    return _commit_storage._candidates(_OWNER, root, envelope, before_files=before_files)


def _draft(root, envelope, catalog_before, *, before_files=None, target_overrides=None):
    return _commit_storage._draft(_OWNER, root, envelope, catalog_before, before_files=before_files, target_overrides=target_overrides)
_observations = _bind_child(_commit_storage._observations, _OWNER)

def _catalog_frame(root, envelope, raw, before_files, *, origins_raw=None):
    return _catalog_frames._catalog_frame(_OWNER, root, envelope, raw, before_files, origins_raw=origins_raw)
_owned_paths = _bind_child(_catalog_frames._owned_paths, _OWNER)

def _verify_observations(root, envelope, intent, *, published=False, initial=False):
    return _verify_entry._verify_observations(_OWNER, root, envelope, intent, published=published, initial=initial)


class _VerifiedFacts:
    """Only a digest from the same read that passed its owning check enters."""
    def __init__(self):
        self.files = {}
        self.directories = {}
        self.trees = {}

    def file(self, name, digest):
        _require(name not in self.files or self.files[name] == digest,
                 'one unchanged validated observation', name, codec.ReasonCode.INPUT_STALE)
        self.files[name] = digest
_validated_policy_facts = _bind_child(_boundary_facts._validated_policy_facts, _OWNER)

def _validated_local_facts(root, envelope, intent, facts, *, initial=False):
    """Validate and pin operation/index and owned metadata before WRITER."""
    return _boundary_facts._validated_local_facts(_OWNER, root, envelope, intent, facts, initial=initial)
_capture_boundary = _bind_child(_boundary_facts._capture_boundary, _OWNER)
_initial = _bind_child(_initial_intent._initial, _OWNER)

def _inflight_governance_before(root, envelope, current, *, graph=None):
    """Allow an in-flight operation's exact applied mutable governance targets to keep prior terminals valid.

    Only when one validated reserved operation anchored at this exact
    catalog_before has already written its exact frozen policy/task-origins
    after-image (before replacing catalog.v1.json) may historical lineage
    validation read its exact before_files image. Any external edit or conflict
    fails closed.
    """
    return _inflight_governance._inflight_governance_before(_OWNER, root, envelope, current, graph=graph)


_RECEIPT_SERIALIZED_CACHE = {}


def _serialized_receipt_cached(operation_id: str, frozen_digest: str, receipt: dict) -> bytes:
    # The key binds the exact receipt content: different catalog_before,
    # resolved_definitions, target overrides or a tampered intent receipt can
    # never return stale serialized bytes for the same operation/frozen pair.
    rkey = (operation_id, frozen_digest, codec.canonical_digest(receipt))
    with _COMMIT_CACHE_LOCK:
        cached = _RECEIPT_SERIALIZED_CACHE.get(rkey)
    if cached is not None:
        return cached
    raw_bytes = projection.serialized(receipt)
    with _COMMIT_CACHE_LOCK:
        if len(_RECEIPT_SERIALIZED_CACHE) >= 256:
            _RECEIPT_SERIALIZED_CACHE.clear()
        _RECEIPT_SERIALIZED_CACHE[rkey] = raw_bytes
    return raw_bytes


def _publication_proven(root, envelope, intent, *, graph=None, historical=False):
    """Prove publication lineage; only completed history omits current freshness."""
    return _history_validation._publication_proven(_OWNER, root, envelope, intent, graph=graph, historical=historical)


def _lineage_proven(root, envelope, intent, current, *, graph=None):
    """Exact saved publication ancestry; not current-state admission."""
    return _history_validation._lineage_proven(_OWNER, root, envelope, intent, current, graph=graph)


def terminal_valid(root, envelope, intent=None, *, graph=None):
    """Prove completed publication history, independently of current consumption."""
    return _history_validation.terminal_valid(_OWNER, root, envelope, intent, graph=graph)


def _result(envelope, intent, *, published=False, noop=False):
    return _commit_entry._result(_OWNER, envelope, intent, published=published, noop=noop)


@contextmanager
def _original_activity(root, envelope):
    """Keep unfinished authority stable against original managed producers.

    Reuse the native activity/coordinator owners in their existing order. This
    acquires no new mutex and does not execute a verifier or dispatch work.
    """
    yield from _commit_entry._original_activity(_OWNER, root, envelope)
_step = _bind_child(_commit_entry._step, _OWNER)

def execute(root, *, operation_id, stage):
    return _commit_entry.execute(_OWNER, root, operation_id=operation_id, stage=stage)
_verify_local = _bind_child(_commit_recovery._verify_local, _OWNER)
_cleanup_marker = _bind_child(_commit_recovery._cleanup_marker, _OWNER)

def inspect_recovery(root, *, operation_id):
    """Read physical facts without creating locks, repairing logs or granting apply.

    Full saved proof replay runs before short writer leases. Initial admission
    remains execute/apply's responsibility; inspection never fabricates one.
    """
    return _commit_recovery.inspect_recovery(_OWNER, root, operation_id=operation_id)


def recover(root, *, operation_id):
    """Advance only observed missing steps through the sole commit executor."""
    return _commit_recovery.recover(_OWNER, root, operation_id=operation_id)


def read_committed(root, *, scope_ids=None, operation_id=None, _held_scopes=None):
    """Protected formal consumption; local proof logs are not clone prerequisites.

    Coordination may initialize ordinary local lock metadata. Formal files are
    never written, repaired or classified from optional trace existence.
    """
    return _committed_record_reads.read_committed(_OWNER, root, scope_ids=scope_ids, operation_id=operation_id, _held_scopes=_held_scopes)
_resolved_result = _bind_child(_committed_record_reads._resolved_result, _OWNER)
