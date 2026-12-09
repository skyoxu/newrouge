"""Fresh segmented host authority; never a retrofit or formal-adoption proof.

The complete original 3A input is verified and frozen on the host. Only the
shared per-request renderer applies model capacity limits. Source contracts
must themselves be original independently audited material, not model-extracted
or caller-approved substitutes. No function dispatches a model here.
"""
from __future__ import annotations

import base64
from collections.abc import Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from copy import deepcopy
from dataclasses import dataclass
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import sysconfig
import weakref

import _b_route_codec as codec
import _b_route_sources as sources
import _b_route_planning_input as planning
import _mvg_capability_recovery as recovery
from functools import partial as _bind_child
from _plan_mvg_runtime import _LiveModuleProxy
import _b_route_segmented_runtime_primitives as _primitives
import _b_route_segmented_runtime_runtime_installation as _runtime_installation
import _b_route_segmented_runtime_segmented_policy_identity as _segmented_policy_identity
import _b_route_segmented_runtime_original_source_bridge as _original_source_bridge
import _b_route_segmented_runtime_source_contracts as _source_contracts
import _b_route_segmented_runtime_source_capture as _source_capture
import _b_route_segmented_runtime_host_store_reads as _host_store_reads
import _b_route_segmented_runtime_catalog_projection as _catalog_projection
import _b_route_segmented_runtime_campaign_inventory as _campaign_inventory
import _b_route_segmented_runtime_published_history as _published_history
import _b_route_segmented_runtime_campaign_accounting as _campaign_accounting
import _b_route_segmented_runtime_plan_evidence as _plan_evidence
import _b_route_segmented_runtime_plan_authority_inspection as _plan_authority_inspection
import _b_route_segmented_runtime_runner_transport_checks as _runner_transport_checks
import _b_route_segmented_runtime_segmented_run_birth as _segmented_run_birth
import _b_route_segmented_runtime_live_run_authority as _live_run_authority
import _b_route_segmented_runtime_paid_reservation_checks as _paid_reservation_checks
import _b_route_segmented_runtime_segmented_contract as _segmented_contract

_OWNER = _LiveModuleProxy()
_OWNER.bind(globals())

RUN = 'newrouge.b-route-segmented-planning-run.v1'
HOST = 'newrouge.b-route-segmented-host-input.v1'
CATALOG = 'newrouge.b-route-segmented-source-contract.v1'
SOURCE = 'newrouge.b-route-segmented-source-authority.v1'
PLAN_AUTHORITY = 'newrouge.b-route-segmented-plan-authority.v1'
CAMPAIGN = 'story25'
PROFILE = {'capability': ('3b-capabilities-v1', 96, 2), 'mvg': ('3b-mvg-v1', 192, 3)}
_SEAL = object()
_ACTIVE = ContextVar('segmented_runtime_action', default=None)
_SOURCES = weakref.WeakKeyDictionary()
_TRANSPORTS = weakref.WeakKeyDictionary()
_PLAN_AUTHORITIES = weakref.WeakKeyDictionary()


_core = _bind_child(_primitives._core, _OWNER)

def require(value, reason):
    return _primitives.require(_OWNER, value, reason)


def closed(value, keys, reason):
    return _primitives.closed(_OWNER, value, keys, reason)


def role(path):
    return _primitives.role(_OWNER, path)


def reference(value):
    return _primitives.reference(_OWNER, value)


def path(root, name, *, missing=False):
    return _primitives.path(_OWNER, root, name, missing=missing)


def raw(root, name):
    return _primitives.raw(_OWNER, root, name)


def value(root, name):
    return _primitives.value(_OWNER, root, name)


def wire(value):
    return _primitives.wire(_OWNER, value)


def ref_for(name, schema, data):
    return _primitives.ref_for(_OWNER, name, schema, data)


def read_ref(obs, ref):
    return _primitives.read_ref(_OWNER, obs, ref)
_configured_segmented_runner_script = _bind_child(_runtime_installation._configured_segmented_runner_script, _OWNER)
_is_official_runner_script = _bind_child(_runtime_installation._is_official_runner_script, _OWNER)
_site_package_paths = _bind_child(_runtime_installation._site_package_paths, _OWNER)

def policy_identity():
    return _segmented_policy_identity.policy_identity(_OWNER)
_configured_store = _bind_child(_segmented_policy_identity._configured_store, _OWNER)

from _b_route_segmented_runtime_bridge_source import (
    _PRESERVED_COMMIT, _DESCRIBE_NAMES, _MODEL_SOURCE_NAMES, _SOURCE_BOOT, _BRIDGE,
)
_preserved_owner = _bind_child(_original_source_bridge._preserved_owner, _OWNER)

def _original_assemble(root, planning_contract, owner, *, mode='assemble'):
    return _original_source_bridge._original_assemble(_OWNER, root, planning_contract, owner, mode=mode)
_block_span = _bind_child(_source_contracts._block_span, _OWNER)
_turns = _bind_child(_source_contracts._turns, _OWNER)
_catalog = _bind_child(_source_contracts._catalog, _OWNER)

@dataclass(frozen=True, eq=False)
class _SourceCapture(Mapping):
    _seal: object
    # Mapping supplies value equality and disables hashing. Issued authority
    # tokens must instead remain distinct identities in the weak issuer table.
    __hash__ = object.__hash__
    __eq__ = object.__eq__

    def _facts(self):
        require(self in _SOURCES, 'source_capture_was_not_issued_by_actual_owner')
        return _SOURCES[self]

    @property
    def _root(self):
        return self._facts()['root']

    @property
    def _files(self):
        return dict(self._facts()['files'])

    @property
    def _globs(self):
        return codec.strict_json_loads(self._facts()['globs'])

    @property
    def _policy(self):
        return codec.strict_json_loads(self._facts()['policy'])

    def __getitem__(self, key):
        if key == 'byte_store':
            return {name: data for name, data in self._facts()['files'] if data is not None}
        return codec.strict_json_loads(self._facts()['data'])[key]

    def __iter__(self):
        return iter([*codec.strict_json_loads(self._facts()['data']), 'byte_store'])

    def __len__(self):
        return len(codec.strict_json_loads(self._facts()['data'])) + 1


def capture_source(root, *, run_id, planner, planning_contract, semantic_catalog_ref=None):
    """Actual full host qualification; no monolithic final-input measurement."""
    return _source_capture.capture_source(_OWNER, root, run_id=run_id, planner=planner, planning_contract=planning_contract, semantic_catalog_ref=semantic_catalog_ref)


def verify_candidate_context(root, token):
    return _source_capture.verify_candidate_context(_OWNER, root, token)
_validate_plan_source = _bind_child(_source_capture._validate_plan_source, _OWNER)
_homes = _bind_child(_source_capture._homes, _OWNER)
_write_new = _bind_child(_host_store_reads._write_new, _OWNER)

# Funding, birth publication, current epoch and the original native time pools
# are implemented below; all public witness construction stays in this owner.

INDEX = 'newrouge.b-route-segmented-run-index.v1'
_index = _bind_child(_host_store_reads._index, _OWNER)
_head = _bind_child(_host_store_reads._head, _OWNER)

def with_ledger_head(root, registry, run_dir, plan, witness, *, journal_ref, claim_ref, claim_raw_digest, run_after_digest):
    """Pure original-registry metadata update, never fee authority or IO.

    B's original journal must independently verify the permanent claim and
    actual after-image. Its raw digest deliberately does not hash the journal
    that contains the registry after-image, avoiding a self-reference cycle.
    """
    return _host_store_reads.with_ledger_head(_OWNER, root, registry, run_dir, plan, witness, journal_ref=journal_ref, claim_ref=claim_ref, claim_raw_digest=claim_raw_digest, run_after_digest=run_after_digest)
_derived_catalog = _bind_child(_catalog_projection._derived_catalog, _OWNER)

_OLD_CAP = 'logs/ci/capability-planning/c4'
_OLD_MVG = 'logs/ci/mvg-planning/m4'
_V9 = 'logs/ci/2026-11-06/story25-path-recovery'
_CAP_ANCHOR = _V9 + '/host-resume-v11/post-capability-v16/cap-anchor.json'
_CAP_ANCHOR_SHA = 'sha256:68e3575be5edce9b595299442d869daab01b9aeb1e70705d643b37f46d550a37'
_tree_pins = _bind_child(_campaign_inventory._tree_pins, _OWNER)

@dataclass(frozen=True, eq=False)
class _CampaignCapture:
    root: Path
    obs: object
    cap_rows: tuple
    mvg_rows: tuple
    mvg_capture: object
    task_pins: dict
    cap_manifest: dict
    cap_directories: tuple
    base_global: int
    seal: object
_capture_campaign = _bind_child(_campaign_inventory._capture_campaign, _OWNER)
_close_campaign = _bind_child(_campaign_inventory._close_campaign, _OWNER)
_registry_entries = _bind_child(_published_history._registry_entries, _OWNER)
_fixed_recovery_store = _bind_child(_published_history._fixed_recovery_store, _OWNER)
_history = _bind_child(_published_history._history, _OWNER)
_rows_lineages = _bind_child(_published_history._rows_lineages, _OWNER)
_funding = _bind_child(_campaign_accounting._funding, _OWNER)
_activity = _bind_child(_campaign_accounting._activity, _OWNER)
_retained_time = _bind_child(_campaign_accounting._retained_time, _OWNER)
_metadata_members = _bind_child(_campaign_accounting._metadata_members, _OWNER)
_plan_authority_observations = _bind_child(_plan_evidence._plan_authority_observations, _OWNER)
_verify_plan_pins = _bind_child(_plan_evidence._verify_plan_pins, _OWNER)
_plan_authority_facts = _bind_child(_plan_evidence._plan_authority_facts, _OWNER)

@dataclass(frozen=True, eq=False)
class _PlanAuthority(Mapping):
    seal: object
    __hash__ = object.__hash__
    __eq__ = object.__eq__

    def _facts(self):
        require(self in _PLAN_AUTHORITIES, 'plan_authority_not_issued_by_actual_owner')
        return _PLAN_AUTHORITIES[self]

    def __getitem__(self, key):
        return codec.strict_json_loads(self._facts()['data'])[key]

    def __iter__(self):
        return iter(codec.strict_json_loads(self._facts()['data']))

    def __len__(self):
        return len(codec.strict_json_loads(self._facts()['data']))


def capture_plan_authority(root, *, run_id, planner, planning_contract, semantic_catalog_ref=None):
    """Actual source and current campaign facts before any plan/born exists.

    The returned issued object is not execution/admission permission. A saved
    plan is data; prepare_run independently captures these authorities again.
    """
    return _plan_authority_inspection.capture_plan_authority(_OWNER, root, run_id=run_id, planner=planner, planning_contract=planning_contract, semantic_catalog_ref=semantic_catalog_ref)


def verify_plan_authority(root, authority):
    """Fresh close of issued source/raw/membership/epoch/fees; no dict approval."""
    return _plan_authority_inspection.verify_plan_authority(_OWNER, root, authority)


def _model_bootstrap(source, runner_script='codex_isolated_model_runner.py'):
    return _plan_authority_inspection._model_bootstrap(_OWNER, source, runner_script)


@dataclass(frozen=True, eq=False)
class _RunnerTransport(Mapping):
    seal: object
    __hash__ = object.__hash__
    __eq__ = object.__eq__

    def _data(self):
        require(self in _TRANSPORTS and _TRANSPORTS[self]['closed'], 'original_closed_runner_transport')
        return codec.strict_json_loads(_TRANSPORTS[self]['data'])

    def __getitem__(self, key):
        return self._data()[key]

    def __iter__(self):
        return iter(self._data())

    def __len__(self):
        return len(self._data())


@contextmanager
def _source_runner_scope(root, runner, source):
    yield from _runner_transport_checks._source_runner_scope(_OWNER, root, runner, source)


def source_only_runner(root, runner):
    return _runner_transport_checks.source_only_runner(_OWNER, root, runner)


def verify_runner_transport(root, token, *, logical_command):
    return _runner_transport_checks.verify_runner_transport(_OWNER, root, token, logical_command=logical_command)


def replay_runner_transport(root, provenance, *, logical_command):
    """Cold replay of the host-captured actual transport; never an OS0 factory."""
    return _runner_transport_checks.replay_runner_transport(_OWNER, root, provenance, logical_command=logical_command)
_run_identity = _bind_child(_runner_transport_checks._run_identity, _OWNER)
_describe = _bind_child(_segmented_run_birth._describe, _OWNER)

def prepare_run(root, *, run_id, planner, plan, planning_contract, semantic_catalog_ref=None):
    """Create one genuine fresh versioned run, not an old descriptor or opt-in flag.

    Qualification is complete before namespace creation. The initial immutable
    archive has zero calls and no born_ref; born hashes that archive; only then
    does run.json refer to born. This is a directed hash graph, not a fixed point.
    """
    return _segmented_run_birth.prepare_run(_OWNER, root, run_id=run_id, planner=planner, plan=plan, planning_contract=planning_contract, semantic_catalog_ref=semantic_catalog_ref)
_birth = _bind_child(_segmented_run_birth._birth, _OWNER)
_load_source_for_run = _bind_child(_live_run_authority._load_source_for_run, _OWNER)

@contextmanager
def verified_run(root, run_dir, plan):
    """Fresh full qualification before locks; action-local facts, never saved approval."""
    yield from _live_run_authority.verified_run(_OWNER, root, run_dir, plan)
_active = _bind_child(_live_run_authority._active, _OWNER)

def candidate_context(root, run_dir, plan):
    return _live_run_authority.candidate_context(_OWNER, root, run_dir, plan)


def excluded_turns(root, run_dir, plan):
    return _live_run_authority.excluded_turns(_OWNER, root, run_dir, plan)


def assert_paid_reservation(root, plan, node, reservation):
    """Observe one real permanent native charge, never a result/dispatch grant.

    This is a direct fresh assertion, not a verifier of a caller-provided paid
    witness. It intentionally uses only B's metadata reader plus original index
    and journal history, never session.snapshot or a core result replay.
    """
    return _paid_reservation_checks.assert_paid_reservation(_OWNER, root, plan, node, reservation)


def segmented_run_contract(root, state, run_dir, *, plan_digest, protocol):
    """Fresh native budget/source witness only for a genuinely born new run."""
    return _segmented_contract.segmented_run_contract(_OWNER, root, state, run_dir, plan_digest=plan_digest, protocol=protocol)


def request_timeout(root, run_dir, state, plan, node, witness):
    return _segmented_contract.request_timeout(_OWNER, root, run_dir, state, plan, node, witness)
