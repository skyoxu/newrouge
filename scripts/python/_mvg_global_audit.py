"""Audit declared source conflicts and reopen immutable selected chains locally."""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path

from _planning_skill_common import atomic_json, canonical_sha, file_sha, load_json, repo_path
from _mvg_capability_checkpoint import coordinator_lock, enabled, load_checkpoint, recover_commit_outcome
from _mvg_evidence_transport import resolve_citations
from _mvg_requirement_accounting import source_path, verification_rows

import _mvg_global_audit_evidence as _evidence
import _mvg_global_audit_history as _history
import _mvg_global_audit_conflicts as _conflicts
import _mvg_global_audit_reopen as _reopen
from _plan_mvg_runtime import _LiveModuleProxy

_M = _LiveModuleProxy()
_M.bind(globals())

AUDIT_SCHEMA = "newrouge.mvg-global-audit.v1"
REPORT_SCHEMA = "newrouge.mvg-source-conflicts.v1"
PLAN_SCHEMA = "newrouge.mvg-reopen-plan.v1"


def _nonempty(value):
    return _evidence._nonempty(_M, value)


def _artifact(run_dir, path, digest):
    return _evidence._artifact(_M, run_dir, path, digest)


def _immutable(path, value):
    return _evidence._immutable(_M, path, value)


def _flows(proposal, projection=None):
    return _evidence._flows(_M, proposal, projection)


def _step_flows(step, projection=None):
    return _evidence._step_flows(_M, step, projection)


def _verification(proposal):
    return _evidence._verification(_M, proposal)


def _scope_entities(scope, kind):
    return _evidence._scope_entities(_M, scope, kind)


def _audit_projection(root, run_dir, proposal):
    """Action-local view of an already verified prefix; never scan catalogs."""
    return _evidence._audit_projection(_M, root, run_dir, proposal)


def _affected_units(state, affected, flow_ids=(), projection=None):
    return _evidence._affected_units(_M, state, affected, flow_ids, projection)


def chain_identity(run_dir, state):
    return _evidence.chain_identity(_M, run_dir, state)


def _source(run_dir, reference, state=None):
    return _evidence._source(_M, run_dir, reference, state)


def validate_report(run_dir, state, scopes, proposal, report, *, projection=None):
    """An explicit reviewed declaration supplies semantics; hashes prove its scope."""
    return _evidence.validate_report(_M, run_dir, state, scopes, proposal, report, projection=projection)


def _overlaps(proposal, projection=None):
    return _history._overlaps(_M, proposal, projection)


def reopen_context(state, scope, attempt=None):
    return _history.reopen_context(_M, state, scope, attempt)


def valid_context(context, *, projected=False):
    return _history.valid_context(_M, context, projected=projected)


def record_generation(state, index):
    return _history.record_generation(_M, state, index)


def verify_reopen_history(root, run_dir, state, *, check_originals=True):
    """Bind generations, immutable authority and the nonrefundable call prefix."""
    return _history.verify_reopen_history(_M, root, run_dir, state, check_originals=check_originals)


def historical_states(run_dir, state):
    return _history.historical_states(_M, run_dir, state)


def reopen_review_errors(context, review):
    return _history.reopen_review_errors(_M, context, review)


def _reopen_resolutions(run_dir, state):
    return _history._reopen_resolutions(_M, run_dir, state)


def audit(root, run_dir, state, *, conflict_report=None, conflict_report_sha256=None):
    return _conflicts.audit(
        _M, root, run_dir, state, conflict_report=conflict_report, conflict_report_sha256=conflict_report_sha256,
    )


def verified_audit(root, run_dir, state, path=None, digest=None, *, prefix=None, projection=None):
    return _conflicts.verified_audit(
        _M, root, run_dir, state, path, digest, prefix=prefix, projection=projection,
    )


def closure(state, proposal, conflicts, *, projection=None):
    """No deterministic rebase proof exists: invalidate every cumulative successor."""
    return _conflicts.closure(_M, state, proposal, conflicts, projection=projection)


def resolution_boundaries(state, proposal, conflicts, *, projection=None):
    return _conflicts.resolution_boundaries(_M, state, proposal, conflicts, projection=projection)


def plan_reopen(root, run_dir, state, *, audit_path, audit_sha256):
    return _reopen.plan_reopen(_M, root, run_dir, state, audit_path=audit_path, audit_sha256=audit_sha256)


def _verify_reopen_plan(root, run_dir, state, plan, *, historical=False):
    return _reopen._verify_reopen_plan(_M, root, run_dir, state, plan, historical=historical)


def _reopen_projection(run_dir, state, plan, plan_path, plan_sha256, proposal):
    return _reopen._reopen_projection(_M, run_dir, state, plan, plan_path, plan_sha256, proposal)


def _transaction_path(run_dir, plan_path, plan_sha256):
    return _reopen._transaction_path(_M, run_dir, plan_path, plan_sha256)


def _transaction_result(transaction):
    return _reopen._transaction_result(_M, transaction)


def _commit_marker(path, transaction):
    return _reopen._commit_marker(_M, path, transaction)


def assert_no_pending_reopen(run_dir):
    return _reopen.assert_no_pending_reopen(_M, run_dir)


def execute_reopen(root, run_dir, state, *, plan_path, plan_sha256, writer=atomic_json):
    """Only an explicit same-plan retry may finish a write-ahead revocation."""
    return _reopen.execute_reopen(
        _M, root, run_dir, state, plan_path=plan_path, plan_sha256=plan_sha256, writer=writer,
    )


def operate(root, *, run_id, operation, **kwargs):
    return _reopen.operate(_M, root, run_id=run_id, operation=operation, **kwargs)
