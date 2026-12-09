"""One typed m4 synthesis continuation; retain every original paid result.

This owner never edits a model result, refunds a reservation, manufactures a
business issue or performs a model call. Source epoch and native admission
owners remain responsible for original/current qualification.
"""
from copy import deepcopy
import base64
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
import _b_route_mvg_synthesis_recovery_synthesis_primitives as _synthesis_primitives
import _b_route_mvg_synthesis_recovery_retained_synthesis_controls as _retained_synthesis_controls
import _b_route_mvg_synthesis_recovery_synthesis_snapshot as _synthesis_snapshot
import _b_route_mvg_synthesis_recovery_original_synthesis_evidence as _original_synthesis_evidence
import _b_route_mvg_synthesis_recovery_synthesis_record_proof as _synthesis_record_proof
import _b_route_mvg_synthesis_recovery_synthesis_packaging as _synthesis_packaging
import _b_route_mvg_synthesis_recovery_synthesis_materials as _synthesis_materials
import _b_route_mvg_synthesis_recovery_successor_proof as _successor_proof
import _b_route_mvg_synthesis_recovery_synthesis_recovery_entry as _synthesis_recovery_entry

_OWNER = _LiveModuleProxy()
_OWNER.bind(globals())

SCHEMA = "newrouge.b-route-mvg-synthesis-recovery.v1"
MVG_EPOCH_SCHEMA = "newrouge.b-route-mvg-source-epoch.v1"
REFERENCE = "b_route_mvg_synthesis_recovery"
NAMESPACE = "m1"
PRIOR_COMMIT = "dc245b3b3d14abd512879369b30692536dfac4fd"
RUN_REF = "logs/ci/mvg-planning/m4"
WORKSPACE = "candidates/candidate-2/scope-1"
REJECTION_POINTER = "/content/evidence_source_refs/0/files/0/raw_digest"
_CONTROL_HOME = "logs/ci/2026-11-06/story25-path-recovery/host-resume-v11/post-capability-v16/"
ROOT_CONTROL_REFS = {"supervisor_receipt": _CONTROL_HOME + "supervisor/exit.json",
                     "original_failure": _CONTROL_HOME + "native-mvg/failure.json",
                     "supervisor_started": _CONTROL_HOME + "supervisor/started.json",
                     "supervisor_claim": _CONTROL_HOME + "supervisor/claim.json",
                     "native_claim": "logs/ci/2026-11-06/story25-path-recovery/native-stages/mvg/claim.json"}
ROOT_CONTROL_PINS = {"supervisor_receipt": "sha256:1ddfbd0d3aa6768e4505e58075ea95dedf67dbf7adbb24884619738e3cd358d6",
                     "original_failure": "sha256:72bafb3ec2f11cbd953bd77752cab3f968ca0ac20b8c32357930dd9a00a51d80",
                     "supervisor_started": "sha256:1c795fd1e8f30f90c4fec10995cf54917f8c7582cc406df6077d7c3c9bba2131",
                     "supervisor_claim": "sha256:48af2cdb1ecc60ddadce5985b3c559d70523011bdbaa05b15b92b8d25d06b0b4",
                     "native_claim": "sha256:48c1870570469dfe1f9af80a32c1bd87b16d3e83f1530aa45cb7b77c295ad216"}
HINT_KEY = "known_synthesis_schema_recovery"
ROOT_MANIFEST_REF = "logs/ci/2026-11-07/story25-m4-v16-terminal-snapshot/manifest.json"
ROOT_MANIFEST_DIGEST = "sha256:2e3c7706f93c7ebc5f908a68faa2f5fe426437c635ca248ff7dfb6e7082d0b12"
ORIGINAL_RUN_DIGEST = "sha256:e7c8431eed6d15b0d041bec3de8d55b1b399ff4922308419c6e8287f441e2164"
ORIGINAL_APPEND_DIGEST = "sha256:5420ad6abc50b4026feec5357e641afcd4521570adb455ebb60b6d1592729ceb"
_MUTABLE = frozenset({"run.json", "model-execution.json", "capability-coordinator.lock",
                      "candidates/candidate-2/lineage-execution.json",
                      WORKSPACE + "/capability-append/append-ledger.json"})
_SEALED = ("analysis-input", "candidates/candidate-1", WORKSPACE + "/analysis-input",
           WORKSPACE + "/capability-append/c1", WORKSPACE + "/capability-append/c2", WORKSPACE + "/lifecycle")


def require(value, reason):
    return _synthesis_primitives.require(_OWNER, value, reason)


def same(left, right):
    return _synthesis_primitives.same(_OWNER, left, right)


def image(raw):
    return _synthesis_primitives.image(_OWNER, raw)


def image_bytes(value):
    return _synthesis_primitives.image_bytes(_OWNER, value)


def read(root, reference):
    return _synthesis_primitives.read(_OWNER, root, reference)
_number = _bind_child(_synthesis_primitives._number, _OWNER)
_integer = _bind_child(_synthesis_primitives._integer, _OWNER)
_active_recovery = _bind_child(_synthesis_primitives._active_recovery, _OWNER)

def retained_shape(state, append):
    """Exact known schema rejection, not an arbitrary failed/unknown proposal."""
    return _retained_synthesis_controls.retained_shape(_OWNER, state, append)
_root_snapshot = _bind_child(_retained_synthesis_controls._root_snapshot, _OWNER)

def _root_controls(root, observation=None):
    """Read literal-pinned original files; a caller's statement is never proof."""
    return _retained_synthesis_controls._root_controls(_OWNER, root, observation)


def root_terminal_observation(root):
    """Return a fact only after reading the literal-pinned original OS1 files."""
    return _retained_synthesis_controls.root_terminal_observation(_OWNER, root)


def graph_observations(draft):
    """Compare actual unedited declared endpoints, without issuing admission."""
    return _retained_synthesis_controls.graph_observations(_OWNER, draft)


def _snapshot(run, *, excluding=None):
    """Membership plus exact hashes; no broad unknown-directory/file mask."""
    return _synthesis_snapshot._snapshot(_OWNER, run, excluding=excluding)
_immutable_snapshot = _bind_child(_synthesis_snapshot._immutable_snapshot, _OWNER)
_close_immutable = _bind_child(_synthesis_snapshot._close_immutable, _OWNER)
_candidate = _bind_child(_synthesis_snapshot._candidate, _OWNER)
_verify_original = _bind_child(_original_synthesis_evidence._verify_original, _OWNER)

def json_request(runtime, frozen, drafts, batch, state):
    return _original_synthesis_evidence.json_request(_OWNER, runtime, frozen, drafts, batch, state)


def _durable(path, value, *, exclusive=False):
    return _synthesis_record_proof._durable(_OWNER, path, value, exclusive=exclusive)
_record = _bind_child(_synthesis_record_proof._record, _OWNER)
_retained_admission = _bind_child(_synthesis_record_proof._retained_admission, _OWNER)

def validate_recovery(root, state):
    """Read-only metadata closure; never recursively calls frozen_input/runtime."""
    return _synthesis_record_proof.validate_recovery(_OWNER, root, state)


def call_root(state, workspace, number, slot):
    return _synthesis_packaging.call_root(_OWNER, state, workspace, number, slot)
_resume_marker = _bind_child(_synthesis_packaging._resume_marker, _OWNER)
_check_synthesis_claim = _bind_child(_synthesis_packaging._check_synthesis_claim, _OWNER)
_retained_generation = _bind_child(_synthesis_packaging._retained_generation, _OWNER)

def preview_generation(root, state, workspace, frozen, accepted, prior=None, issue=None, context=1):
    """No claim/write/dispatch; this result is not admission or model evidence."""
    return _synthesis_packaging.preview_generation(_OWNER, root, state, workspace, frozen, accepted, prior, issue, context)


def resume_generation(root, state, workspace, frozen, accepted, prior, issue, context):
    """Retain both paid drafts, even rejected content; one new final synthesis."""
    return _synthesis_packaging.resume_generation(_OWNER, root, state, workspace, frozen, accepted, prior, issue, context)
_expected_recovery_materials = _bind_child(_synthesis_materials._expected_recovery_materials, _OWNER)

def expected_recovery_materials(root, state, materials):
    """Actual dispatch/proof path always requires the consumed one-use claim."""
    return _synthesis_materials.expected_recovery_materials(_OWNER, root, state, materials)


def decorate_payload(root, state, payload, *, local_number):
    """Called before materials identity/render; all unrelated payloads stay exact."""
    return _synthesis_materials.decorate_payload(_OWNER, root, state, payload, local_number=local_number)


def preview_payload(root, state, payload, *, local_number=3):
    """Exact data-only preview; actual bound-material validation never uses this."""
    return _synthesis_materials.preview_payload(_OWNER, root, state, payload, local_number=local_number)
_later_native_proposal = _bind_child(_successor_proof._later_native_proposal, _OWNER)

def path_preflight(root):
    """Conservative Windows legacy path bound; does not access the filesystem."""
    return _successor_proof.path_preflight(_OWNER, root)


def prepare(
    root, run_dir, *, original_source_root, current_commit, prior_source_root, prior_commit,
    expected_run_digest, expected_append_digest, root_terminal_observation,
):
    """Explicit CAS preparation, never a run restart or direct model invocation."""
    return _synthesis_recovery_entry.prepare(_OWNER, root, run_dir, original_source_root=original_source_root, current_commit=current_commit, prior_source_root=prior_source_root, prior_commit=prior_commit, expected_run_digest=expected_run_digest, expected_append_digest=expected_append_digest, root_terminal_observation=root_terminal_observation)
