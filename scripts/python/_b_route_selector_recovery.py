"""One selector-only continuation of twelve completed, admitted m4 calls.

Original native proof was actually captured by the fixed original R19 helper.
Only its Root-pinned, held-handle OS0 result can create a retained capture here.
Metadata closing never invents admission, clears an unknown call or starts a model.
"""
from copy import deepcopy
from contextlib import contextmanager
from contextvars import ContextVar
import base64
import json
import math
import os
from pathlib import Path
import re
import stat
import uuid

import _b_route_codec as codec
import _b_route_sources as sources
from functools import partial as _bind_child
from _plan_mvg_runtime import _LiveModuleProxy
import _b_route_selector_recovery_selector_primitives as _selector_primitives
import _b_route_selector_recovery_original_artifact_shape as _original_artifact_shape
import _b_route_selector_recovery_retained_authority as _retained_authority
import _b_route_selector_recovery_retained_manifest_projection as _retained_manifest_projection
import _b_route_selector_recovery_retained_current_pins as _retained_current_pins
import _b_route_selector_recovery_selector_config as _selector_config
import _b_route_selector_recovery_retained_candidate_materials as _retained_candidate_materials
import _b_route_selector_recovery_metadata_transactions as _metadata_transactions
import _b_route_selector_recovery_transaction_outputs as _transaction_outputs
import _b_route_selector_recovery_transaction_journal as _transaction_journal
import _b_route_selector_recovery_publication_artifacts as _publication_artifacts
import _b_route_selector_recovery_metadata_apply as _metadata_apply
import _b_route_selector_recovery_selector_admission as _selector_admission
import _b_route_selector_recovery_selector_reconciliation as _selector_reconciliation

_OWNER = _LiveModuleProxy()
_OWNER.bind(globals())

SCHEMA = "newrouge.b-route-selector-recovery.v1"
REFERENCE = "b_route_selector_recovery"
SELECTOR_EPOCH_SCHEMA = "newrouge.b-route-selector-source-epoch.v1"
CAPTURE_SCHEMA = "newrouge.b-route-selector-retained-capture.v1"
NAMESPACE = "s1"
RUN_REF = "logs/ci/mvg-planning/m4"
PRIOR_COMMIT = "1d126b85b908ba1eea4b27ceeb8a9669a771e6f3"
ORIGINAL_RUN_DIGEST = "sha256:351fe198ae4a9d049fd79d673f7a3f08f81af4d8ab1a6e4e93e3cf3bf15d7227"
HELPER_REF = "capture_story25_selector_retained_v18b.py"
HELPER_DIGEST = "sha256:3008a98c48e041f1e081f553a7cecc78a14163020aaa659cdb04cbb1334cbf04"
CAPTURE_HOME = "logs/ci/2026-11-07/story25-selector-original-capture-02"
# Sealed only after the real original capture reaches its natural terminal.
ANCHOR_DIGEST = "sha256:0a587887dddff98397b5d727042391b75aeead446033c6cfbefbbc77ba0816e1"
CAPTURE_EXIT_DIGEST = "sha256:42f486b504aed1968fe9baa3bcda654402353704258c5643f0c4d4f8d37d0232"
_SEAL = object()
_PROJECTIONS = frozenset({RUN_REF + "/run.json", RUN_REF + "/model-execution.json"})
_POLICY = "newrouge.b-route-compact-literal.v3"
TRANSACTION_SCHEMA = "newrouge.b-route-selector-metadata-transaction.v1"
_TRANSACTIONS = ("prepare", "reservation", "unknown")
_PUBLICATION_MATERIALS = ContextVar("selector_publication_materials", default=None)
_CAPTURE_FIELDS = {"schema_version", "utc", "artifact_root", "source", "run_ref", "original_run_raw_digest",
                   "original_state", "manifest", "runtime_binding", "selection", "admissions", "budget",
                   "terminal_controls", "helper_sha256", "original_m1_ref", "scope", "actual_model_dispatches"}


def require(value, reason):
    return _selector_primitives.require(_OWNER, value, reason)


def same(left, right):
    return _selector_primitives.same(_OWNER, left, right)
_closed_publication_images = _bind_child(_selector_primitives._closed_publication_images, _OWNER)

@contextmanager
def _publication_material_scope(root, images):
    """Carry raw input only; no verification result, witness or cache is shared."""
    yield from _selector_primitives._publication_material_scope(_OWNER, root, images)
_images_for_action = _bind_child(_selector_primitives._images_for_action, _OWNER)
_integer = _bind_child(_selector_primitives._integer, _OWNER)
_number = _bind_child(_selector_primitives._number, _OWNER)

def read(root, reference):
    return _selector_primitives.read(_OWNER, root, reference)


def is_selector_recovery(state):
    return _selector_primitives.is_selector_recovery(_OWNER, state)


def image(raw):
    return _selector_primitives.image(_OWNER, raw)


def image_bytes(value):
    return _selector_primitives.image_bytes(_OWNER, value)


def retained_shape(state):
    """Closed twelve-call metadata only; actual admission came from the capture."""
    return _original_artifact_shape.retained_shape(_OWNER, state)


class _RetainedSelectorCapture:
    __slots__ = ("_seal", "_root", "_anchor", "_identity")

    def __init__(self, seal, root, anchor, identity):
        require(seal is _SEAL, "factory_only_capture")
        self._seal, self._root = seal, root
        self._anchor, self._identity = anchor, identity

    def __getitem__(self, key):
        require(key == "anchor_identity" and self._seal is _SEAL, "closed_capture_key")
        return deepcopy(self._identity)
_trusted_anchor = _bind_child(_retained_authority._trusted_anchor, _OWNER)
_anchor_identity = _bind_child(_retained_authority._anchor_identity, _OWNER)

def capture_retained_selector(root):
    """Load only the actual Root-pinned original validation, never caller proof."""
    return _retained_authority.capture_retained_selector(_OWNER, root)
_original_admissions = _bind_child(_retained_authority._original_admissions, _OWNER)
_current_projection = _bind_child(_retained_manifest_projection._current_projection, _OWNER)
_close_sources = _bind_child(_retained_manifest_projection._close_sources, _OWNER)
_new_paths = _bind_child(_retained_current_pins._new_paths, _OWNER)

def _old_files_close(root, anchor, state, *, publication_images=None):
    return _retained_current_pins._old_files_close(_OWNER, root, anchor, state, publication_images=publication_images)


def verify_retained_selector_capture(root, capture, *, current_state):
    """No runtime/transition/native recursion: actual raw/current/source close."""
    return _retained_current_pins.verify_retained_selector_capture(_OWNER, root, capture, current_state=current_state)


def selector_workspace(root, state, index, attempt):
    return _selector_config.selector_workspace(_OWNER, root, state, index, attempt)


def selector_transport_policy(root, state):
    return _selector_config.selector_transport_policy(_OWNER, root, state)
_record = _bind_child(_selector_config._record, _OWNER)

def validate_recovery(root, state):
    return _selector_config.validate_recovery(_OWNER, root, state)


def retained_candidate_artifacts(root, run_dir, state, scopes, index, accepted, prefix, admission, *, check_originals=True):
    return _retained_candidate_materials.retained_candidate_artifacts(_OWNER, root, run_dir, state, scopes, index, accepted, prefix, admission, check_originals=check_originals)


def _durable(path, value, *, exclusive=False):
    return _metadata_transactions._durable(_OWNER, path, value, exclusive=exclusive)
_json_bytes = _bind_child(_metadata_transactions._json_bytes, _OWNER)

def _transaction_operations(kind, record, before, after, row=None):
    return _metadata_transactions._transaction_operations(_OWNER, kind, record, before, after, row)


def _transaction_value(kind, record, before, after, row=None):
    return _metadata_transactions._transaction_value(_OWNER, kind, record, before, after, row)
_validate_transaction = _bind_child(_metadata_transactions._validate_transaction, _OWNER)
_publication_paths = _bind_child(_transaction_outputs._publication_paths, _OWNER)
_plain_bytes = _bind_child(_transaction_outputs._plain_bytes, _OWNER)
_append_exact = _bind_child(_transaction_outputs._append_exact, _OWNER)
_prefix_path = _bind_child(_transaction_outputs._prefix_path, _OWNER)
_remember_prefix = _bind_child(_transaction_outputs._remember_prefix, _OWNER)
_exclusive_rename = _bind_child(_transaction_outputs._exclusive_rename, _OWNER)
_publish_transaction = _bind_child(_transaction_outputs._publish_transaction, _OWNER)
_publication_members = _bind_child(_transaction_journal._publication_members, _OWNER)
_has_transaction = _bind_child(_transaction_journal._has_transaction, _OWNER)

def _journal(root, kind, anchor, *, publication_image=None):
    return _transaction_journal._journal(_OWNER, root, kind, anchor, publication_image=publication_image)
_operation_paths = _bind_child(_transaction_journal._operation_paths, _OWNER)
_history_artifacts = _bind_child(_publication_artifacts._history_artifacts, _OWNER)
_transaction_artifacts = _bind_child(_publication_artifacts._transaction_artifacts, _OWNER)

def _journal_artifacts(root, anchor, *, publication_images=None):
    """Only journal-bound temporary bytes, including owned partial writes, enter."""
    return _publication_artifacts._journal_artifacts(_OWNER, root, anchor, publication_images=publication_images)
_targets_close = _bind_child(_publication_artifacts._targets_close, _OWNER)
_complete_publication = _bind_child(_publication_artifacts._complete_publication, _OWNER)
_apply_transaction = _bind_child(_metadata_apply._apply_transaction, _OWNER)

def _start_transaction(root, kind, record, before, after, *, row=None):
    return _metadata_apply._start_transaction(_OWNER, root, kind, record, before, after, row=row)
_prepared_state = _bind_child(_metadata_apply._prepared_state, _OWNER)

def prepare(root, run_dir, *, prior_source_root, prior_commit, original_source_root, current_commit, retained_capture):
    return _selector_admission.prepare(_OWNER, root, run_dir, prior_source_root=prior_source_root, prior_commit=prior_commit, original_source_root=original_source_root, current_commit=current_commit, retained_capture=retained_capture)


def path_preflight(root):
    """Conservative path arithmetic only; no filesystem or registry change."""
    return _selector_admission.path_preflight(_OWNER, root)


def authorize_selector_reservation(root, state, *, phase, candidate, request_identity, reservation=None):
    """One intent after actual final preflight; original reserve owns row13."""
    return _selector_admission.authorize_selector_reservation(_OWNER, root, state, phase=phase, candidate=candidate, request_identity=request_identity, reservation=reservation)


def reconcile(root, run_dir, *, retained_capture, publication_images=None):
    """Finish only proven metadata under the native lock; never authorize retry.

    An incomplete/unsettled reservation is conservatively charged as unknown and
    terminal. Missing row alone is not evidence that dispatch never happened.
    Old unjournaled partial preparation/intent remains blocked with originals.
    """
    return _selector_reconciliation.reconcile(_OWNER, root, run_dir, retained_capture=retained_capture, publication_images=publication_images)


def verify_retained_dispatches(root, run_dir, state):
    """Actual captured old12 plus the original full verifier for new13 only."""
    return _selector_reconciliation.verify_retained_dispatches(_OWNER, root, run_dir, state)


def preview_selector_materials(root, state):
    """Return complete real admitted inputs, no writes/intent/model authority."""
    return _selector_reconciliation.preview_selector_materials(_OWNER, root, state)
