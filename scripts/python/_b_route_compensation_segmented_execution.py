"""Finite compensation review consumer; CLI alone owns order and continuation.

Every node is replayed from exact inputs and runtime protocol. Explicit logical
call limits never prove funding entitlement or campaign reconciliation. This is distinct from both the old single-turn proof and the
offline capacity archive. No arbitrary caller plan issues semantic authority.
"""
from copy import deepcopy
import os
from pathlib import Path

import _b_route_codec as codec
import _b_route_compensation_segmented_execution_segmented_completion as _segmented_completion
import _b_route_compensation_segmented_execution_segmented_execution as _segmented_execution
import _b_route_compensation_segmented_execution_segmented_preparation as _segmented_preparation
import _b_route_compensation_segmented_execution_segmented_provider_contract as _segmented_provider_contract
import _b_route_compensation_segmented_execution_segmented_replay as _segmented_replay
import _b_route_compensation_segmented_execution_segmented_request as _segmented_request
import _b_route_compensation_segmented_execution_segmented_saved_plan as _segmented_saved_plan
import _b_route_compensation_segmented_execution_segmented_selection as _segmented_selection
import _b_route_compensation_segmented_execution_segmented_storage as _segmented_storage
from functools import partial as _bind_child
from _plan_mvg_runtime import _LiveModuleProxy

_OWNER = _LiveModuleProxy()
_OWNER.bind(globals())
import _b_route_adoption_review as review
import _b_route_qualified_compensation_review_v2 as qualified
import _b_route_qualified_compensation_materials_v2 as materials
from _b_route_compensation_review_profiles import PUBLISHED
from _b_route_segmented_requests import _measurement, MAX_REQUEST_BYTES, CONTEXT_TOKEN_LIMIT
from _capability_input_integrity import request_measurement
from _planning_execution_binding import receipt_from, validate_execution
from _planning_skill_common import run_isolated_model, _runner_prefix
from _mvg_capability_checkpoint import coordinator_lock

DELIVERY='newrouge.b-route-compensation-segmented-delivery.v1'
PROOF='newrouge.b-route-compensation-segmented-proof.v1'
REPAIR_PROOF='newrouge.b-route-compensation-segmented-proof.v2'
PROOFS=(PROOF,REPAIR_PROOF)
PLAN='newrouge.b-route-compensation-segmented-execution-plan.v1'
VERDICT='newrouge.b-route-compensation-segmented-verdict.v1'
CLAIM='complete_owner_dependency_closures_with_independent_sequential_runtime_reviews'
RESERVE=2000
TIMEOUT=1800
MARKER='segmented/plan.json'
ADMISSION='segmented/call-limit.json'
BUDGET_CLAIM='operation_lifetime_logical_calls_only;not_funding_or_campaign_reconciliation'
STATIC=('subject.json','materials.json','roles.json','presentation.json','historical-auth.json','segmented/source-pins.json',MARKER)

def need(ok,expected,actual='segmented compensation mismatch'):
    return _segmented_selection.need(_OWNER, ok, expected, actual)

def selected(root,operation_id):
    return _segmented_selection.selected(_OWNER, root, operation_id)

_spec = _bind_child(_segmented_selection._spec, _OWNER)

_plan = _bind_child(_segmented_selection._plan, _OWNER)

_home = _bind_child(_segmented_storage._home, _OWNER)
_dir = _bind_child(_segmented_storage._dir, _OWNER)
_read = _bind_child(_segmented_storage._read, _OWNER)
_json = _bind_child(_segmented_storage._json, _OWNER)
_write = _bind_child(_segmented_storage._write, _OWNER)
_exists = _bind_child(_segmented_storage._exists, _OWNER)
_ref = _bind_child(_segmented_storage._ref, _OWNER)
_prefix = _bind_child(_segmented_storage._prefix, _OWNER)
_schema_bytes = _bind_child(_segmented_storage._schema_bytes, _OWNER)
_frame = _bind_child(_segmented_storage._frame, _OWNER)

_schema = _bind_child(_segmented_storage._schema, _OWNER)

def _node_context(plan, node, prefix, parents):
    return {'plan_digest':plan['plan_digest'],'node_id':node['node_id'],'prefix_digest':prefix,
        'parents':parents,
        'rule':'Each check once with a substantive rationale; findings must exactly equal blocked check rationales. '
            'Verdict is blocked iff any check is blocked. Parent verdicts do not replace originals. CLI owns continuation.'}


_request = _bind_child(_segmented_request._request, _OWNER)

def _official_runner(runner=None, *, root=None):
    return _segmented_provider_contract._official_runner(_OWNER, runner, root=root)

_provider_ok = _bind_child(_segmented_provider_contract._provider_ok, _OWNER)

def _expected_node_model(runner_name, root=None):
    return _segmented_provider_contract._expected_node_model(_OWNER, runner_name, root)

def _command(workspace, runner=None, *, root=None):
    return _segmented_provider_contract._command(_OWNER, workspace, runner, root=root)

_verdict = _bind_child(_segmented_provider_contract._verdict, _OWNER)

def prepare(root,derived):
    """Freeze a fresh explicit execution plan; never a budget/model action."""
    return _segmented_preparation.prepare(_OWNER, root, derived)

def _saved(root,subject, *, work=None,packet=None):
    return _segmented_saved_plan._saved(_OWNER, root, subject, work=work, packet=packet)

_identity = _bind_child(_segmented_saved_plan._identity, _OWNER)

_replay = _bind_child(_segmented_replay._replay, _OWNER)

def verify_current_plan(root,derived):
    return _segmented_replay.verify_current_plan(_OWNER, root, derived)

_saved_admission = _bind_child(_segmented_replay._saved_admission, _OWNER)


def execute(root,operation_id, *, publication_only=False,derived=None,model_request_budget=None):
    """CLI quota is an operator ceiling, never proof of external paid authority."""
    return _segmented_execution.execute(
        _OWNER, root, operation_id, publication_only=publication_only, derived=derived,
        model_request_budget=model_request_budget,
    )
_buffers = _bind_child(_segmented_completion._buffers, _OWNER)

def labels(buffers):
    return _segmented_completion.labels(_OWNER, buffers)

def inputs(root,subject, *, proof=None):
    return _segmented_completion.inputs(_OWNER, root, subject, proof=proof)

def complete_inputs(saved):
    return _segmented_completion.complete_inputs(_OWNER, saved)

_proof_value = _bind_child(_segmented_completion._proof_value, _OWNER)

def produce_proof(root,operation_id, *, proof=None):
    return _segmented_completion.produce_proof(_OWNER, root, operation_id, proof=proof)

def verify_saved_private(root,request):
    return _segmented_completion.verify_saved_private(_OWNER, root, request)
