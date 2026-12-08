"""Segmented control journal using the original registry, mutexes and run ledger.

No packet journal is a payment/admission authority. Reservations live in the
original run capability_selection.calls; auxiliary claims/journals only bind that
ledger to one exact request and conservatively retain uncertain publication.
"""
from contextlib import contextmanager, nullcontext
from copy import deepcopy
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
from datetime import datetime, timezone

import _b_route_codec as codec
import _b_route_sources as sources
from _mvg_capability_checkpoint import coordinator_lock
import _mvg_capability_recovery as recovery
from _planning_apply_journal import create_journal, resume_journal
from _planning_skill_common import atomic_json, file_sha
from functools import partial as _bind_child
from _plan_mvg_runtime import _LiveModuleProxy
import _b_route_segmented_journal_journal_primitives as _journal_primitives
import _b_route_segmented_journal_birth_publication as _birth_publication
import _b_route_segmented_journal_ledger_accounting as _ledger_accounting
import _b_route_segmented_journal_native_history as _native_history
import _b_route_segmented_journal_workflow_session as _workflow_session
import _b_route_segmented_journal_session_ledger_observations as _session_ledger_observations
import _b_route_segmented_journal_session_transaction_recovery as _session_transaction_recovery
import _b_route_segmented_journal_session_request_authority as _session_request_authority
import _b_route_segmented_journal_session_result_transitions as _session_result_transitions

_OWNER = _LiveModuleProxy()
_OWNER.bind(globals())

SCHEMA = "newrouge.b-route-segmented-journal.v1"
CLAIM = "newrouge.b-route-segmented-claim.v1"
HEAD = "newrouge.b-route-segmented-active.v1"
TX = "newrouge.b-route-segmented-publication.v1"
_SEAL = object()
_REQUEST_FIELDS = {"protocol", "request_sha256", "plan_digest", "node_id", "phase", "input_measurement",
                   "output_reserve", "source_hashes", "schema_digest", "request_ref", "schema_ref", "timeout_sec",
                   "input_archive_ref"}
_JOURNAL_NAME = r"[0-9a-f]{24}-[0-9]{3}-(born|init|reserve|complete|fail|finalize)\.json"

class JournalBlocked(ValueError):
    pass


def require(value, reason):
    return _journal_primitives.require(_OWNER, value, reason)
_core = _bind_child(_journal_primitives._core, _OWNER)
_same = _bind_child(_journal_primitives._same, _OWNER)
_integer = _bind_child(_journal_primitives._integer, _OWNER)
_number = _bind_child(_journal_primitives._number, _OWNER)
_now = _bind_child(_journal_primitives._now, _OWNER)
_json_bytes = _bind_child(_journal_primitives._json_bytes, _OWNER)
_safe = _bind_child(_journal_primitives._safe, _OWNER)
_read = _bind_child(_journal_primitives._read, _OWNER)
_relative = _bind_child(_journal_primitives._relative, _OWNER)
_original_writer = _bind_child(_journal_primitives._original_writer, _OWNER)

def publish_born(root, run_dir, *, files, registry_after):
    """JSON-only metadata primitive for the qualified runtime under original locks.

    This creates a new namespace; it cannot retrofit an existing run, produce
    native qualification or authorize a model. The runtime owns qualification and
    original operation/run/store locking before entering this primitive.
    """
    return _birth_publication.publish_born(_OWNER, root, run_dir, files=files, registry_after=registry_after)


def resume_born(root, run_dir, *, journal_ref):
    """Same original known birth transaction under runtime-owned original locks."""
    return _birth_publication.resume_born(_OWNER, root, run_dir, journal_ref=journal_ref)
_ledger_budget = _bind_child(_ledger_accounting._ledger_budget, _OWNER)

def inspect_native_history(root, run_dir, state):
    """Original journal/claim to native-row linkage, not qualification.

    Runtime funding may call this pure reader without core/session recursion.
    A pending original transaction may be before or after its native write; it is
    reported as an encumbrance and never dispatch permission or a refunded slot.
    """
    return _native_history.inspect_native_history(_OWNER, root, run_dir, state)


def inspect_reservation_metadata(root, run_dir, *, plan, node, reservation):
    """Pure paid-row linkage for the runtime gate; never result replay/dispatch.

    The runtime still owns actual birth/current source/epoch/index qualification.
    A reserved/unknown row is an encumbrance, not a completed model result.
    """
    return _native_history.inspect_reservation_metadata(_OWNER, root, run_dir, plan=plan, node=node, reservation=reservation)


class _Session:
    def __init__(self, seal, root, run_dir, plan, witness):
        require(seal is _SEAL, "original_lock_session_required")
        self._seal, self.root, self.run, self.plan = seal, root, run_dir, deepcopy(plan)
        self.store = Path(witness["registry_store"])
        self.activity = self.store / "activity"
        self.journals = self.activity / "segmented-journals"
        self.head = self.activity / "segmented-active.json"
        self.aux = self.run / "q/state.json"
        self.plan_path = self.run / "q/plan.json"
        self._closed = False
        self._read_only = False
        self._prefixes = {}

    def _live(self):
        require(self._seal is _SEAL and not self._closed, "closed_session")

    def _writable(self):
        self._live()
        require(not self._read_only, "read_only_session")

    def _fresh(self):
        self._live()
        state = _read(self.root, self.run / "run.json")
        witness = _core().require_segmented_run(self.root, self.run, state, self.plan)
        require(Path(witness["registry_store"]) == self.store, "original_registry_store_changed")
        require(recovery.store_root(self.root, state) == self.store, "parallel_registry_forbidden")
        with (nullcontext() if self._read_only else coordinator_lock(self.store)):
            actual = recovery.registry(self.root, state)
            recovery.assert_epoch(self.root, state, value=actual)
            require(actual["epoch"] == witness["registry_epoch"], "original_registry_epoch_changed")
        return state, witness, _ledger_budget(state, self.plan, witness)

    def _node(self, node):
        require(type(node) is dict and type(node.get("ordinal")) is int
                and 0 <= node["ordinal"] < len(self.plan["nodes"]), "node_ordinal")
        exact = self.plan["nodes"][node["ordinal"]]
        require(_same(node, exact), "node_identity_or_order_changed")
        return exact

    def _workspace(self, node):
        return _safe(self.root, self.run / "q" / ("n" + str(node["ordinal"])) / "m")

    def _pending(self):
        return _session_ledger_observations._session_pending(_OWNER, self)

    def _head(self):
        return _session_ledger_observations._session_head(_OWNER, self)

    def _auxiliary(self):
        return _session_ledger_observations._session_auxiliary(_OWNER, self)

    def _publication_path(self, verb, node):
        return _session_ledger_observations._session_publication_path(_OWNER, self, verb, node)

    def _transaction(self, verb, node, targets, result, *, witness):
        return _session_transaction_recovery._session_transaction(_OWNER, self, verb, node, targets, result, witness=witness)

    def _journal_targets(self, verb, node):
        return _session_transaction_recovery._session_journal_targets(_OWNER, self, verb, node)

    def _resume_one(self, path):
        return _session_transaction_recovery._session_resume_one(_OWNER, self, path)

    def resume(self):
        return _session_transaction_recovery._session_resume(_OWNER, self)

    def _initialize(self):
        return _session_transaction_recovery._session_initialize(_OWNER, self)

    def workspace(self, node):
        return _session_transaction_recovery._session_workspace(_OWNER, self, node)

    def _ready_metadata(self, state, node):
        return _session_ledger_observations._session_ready_metadata(_OWNER, self, state, node)

    def timeout(self, node):
        return _session_request_authority._session_timeout(_OWNER, self, node)

    def snapshot(self):
        return _session_ledger_observations._session_snapshot(_OWNER, self)

    def reserve(self, node, request_identity, *, rendered_request, completed_prefix):
        return _session_request_authority._session_reserve(_OWNER, self, node, request_identity, rendered_request=rendered_request, completed_prefix=completed_prefix)

    def _reservation(self, reservation):
        return _session_request_authority._session_reservation(_OWNER, self, reservation)

    def complete(self, reservation, verified_result):
        return _session_result_transitions._session_complete(_OWNER, self, reservation, verified_result)

    def fail(self, reservation, diagnostic):
        return _session_result_transitions._session_fail(_OWNER, self, reservation, diagnostic)

    def finalize(self, completion_token):
        return _session_result_transitions._session_finalize(_OWNER, self, completion_token)


@contextmanager
def open_workflow(root, *, run_dir, plan, read_only=False):
    """Opt-in born/source validation precedes even lock-file/directory writes."""
    yield from _workflow_session.open_workflow(_OWNER, root, run_dir=run_dir, plan=plan, read_only=read_only)
