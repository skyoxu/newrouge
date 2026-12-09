"""Reviewed existing-semantics compensation producer, using the shared commit.

No native candidate is fabricated and no model is dispatched here. A selection
must come from a receipt-proven formal revision; changing planning meaning
beyond those bytes belongs to the original adoption entry point.
"""
from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path
import base64

import _b_route_codec as codec
import _b_route_compensation_compensation_claim_relations as _compensation_claim_relations
import _b_route_compensation_compensation_context_and_verification as _compensation_context_and_verification
import _b_route_compensation_compensation_execution_body as _compensation_execution_body
import _b_route_compensation_compensation_original_review as _compensation_original_review
import _b_route_compensation_compensation_pending_recovery as _compensation_pending_recovery
import _b_route_compensation_compensation_plan_selection as _compensation_plan_selection
import _b_route_compensation_compensation_prepare_preview as _compensation_prepare_preview
import _b_route_compensation_compensation_preview_build as _compensation_preview_build
import _b_route_compensation_compensation_public_api as _compensation_public_api
import _b_route_compensation_compensation_subject_persistence as _compensation_subject_persistence
from functools import partial as _bind_child
from _plan_mvg_runtime import _LiveModuleProxy

_OWNER = _LiveModuleProxy()
_OWNER.bind(globals())
import _b_route_adoption as adoption
import _b_route_adoption_review as review
import _b_route_commit_projection as projection
import _b_route_records as records
import _planning_apply_journal as journal
import _b_route_compensation_review_profiles as profiles

REQUEST = journal.COMPENSATION_REQUEST
SUBJECT = 'newrouge.b-route-compensation-review-subject.v2'
SEMANTICS = review.SHARED
FLAGS = {**adoption.FLAGS, 'default_b_enabled': False}


def require(condition, expected, actual, code=codec.ReasonCode.CONFLICT):
    return _compensation_claim_relations.require(_OWNER, condition, expected, actual, code)


def is_request(request):
    return _compensation_claim_relations.is_request(_OWNER, request)


def relation_for(operation):
    return _compensation_claim_relations.relation_for(_OWNER, operation)


def validate_relation(frozen, inventory):
    """Check exact original claim and full old scope, without active recursion."""
    return _compensation_claim_relations.validate_relation(_OWNER, frozen, inventory)
_authorized_claim = _bind_child(_compensation_claim_relations._authorized_claim, _OWNER)


def authorize_claim(root, operation_id, frozen):
    """Preserve the original direct-claim API; no global terminal is changed."""
    return _compensation_claim_relations.authorize_claim(_OWNER, root, operation_id, frozen)


def authorize_pending_claims(root, operation_id, frozen, *, pending_operations=()):
    """Scoped recovery permission, never a terminal or inventory rewrite.

    An exact owned after-image can temporarily make the old catalog unreadable.
    Only this reviewed operation's intact before-view and real publication chain
    can retain its published ancestor/resolved claims while it finishes.
    """
    return _compensation_pending_recovery.authorize_pending_claims(
        _OWNER, root, operation_id, frozen, pending_operations=pending_operations,
    )
_unique_refs = _bind_child(_compensation_original_review._unique_refs, _OWNER)


def _original_review(snapshot, operation, *, profile=profiles.ORIGINAL):
    """Bind immutable original review bytes, without replaying stale authority.

    The new review is independent of both the original native producer and
    host review. Mutable original run/source freshness is not an exemption or
    a prerequisite for compensating the exact stale claim.
    """
    return _compensation_original_review._original_review(_OWNER, snapshot, operation, profile=profile)
_formal = _bind_child(_compensation_plan_selection._formal, _OWNER)
_proven_selection = _bind_child(_compensation_plan_selection._proven_selection, _OWNER)
_preserve_plan = _bind_child(_compensation_plan_selection._preserve_plan, _OWNER)


def build(root, request, *, allocations=None, review_profile=profiles.ORIGINAL):
    """Read actual current formal bytes and derive the whole preview and scope."""
    return _compensation_preview_build.build(
        _OWNER, root, request, allocations=allocations, review_profile=review_profile,
    )


def make_subject(snapshot, request, frozen):
    return _compensation_subject_persistence.make_subject(_OWNER, snapshot, request, frozen)
_persist_review = _bind_child(_compensation_subject_persistence._persist_review, _OWNER)


def _review_preview_body(root, request, *, seal=False, delivery=None, segmented_preflight=False,segmented_action=None,model_request_budget=None):
    return _compensation_prepare_preview._review_preview_body(
        _OWNER, root, request, seal=seal, delivery=delivery, segmented_preflight=segmented_preflight,
        segmented_action=segmented_action, model_request_budget=model_request_budget,
    )


def _run_body(root, operation_id, request_raw, *, reserve_only=False):
    return _compensation_execution_body._run_body(
        _OWNER, root, operation_id, request_raw, reserve_only=reserve_only,
    )


@contextmanager
def _commit_context_body(root, *, operation_id):
    yield from _compensation_context_and_verification._commit_context_body(
        _OWNER, root, operation_id=operation_id,
    )


def verify_observations(root, envelope, intent, *, facts, published=False):
    """Replay saved current-before and permit only this owner's exact effects."""
    return _compensation_context_and_verification.verify_observations(
        _OWNER, root, envelope, intent, facts=facts, published=published,
    )


def prove_resolution(root, successor, original, graph):
    """Actual terminal evidence alone releases this exact immutable old claim."""
    return _compensation_context_and_verification.prove_resolution(_OWNER, root, successor, original, graph)


def review_preview(root, request, *, seal=False, delivery=None, segmented_preflight=False,segmented_action=None,model_request_budget=None):
    return _compensation_public_api.review_preview(
        _OWNER, root, request, seal=seal, delivery=delivery, segmented_preflight=segmented_preflight,
        segmented_action=segmented_action, model_request_budget=model_request_budget,
    )


def repair_segmented_review(root,*,operation_id,stage,original_source_root=None,
                            model_request_budget=None,authorization_source=None):
    """Explicit one-review continuation, under the existing business/coordination locks."""
    return _compensation_public_api.repair_segmented_review(
        _OWNER, root, operation_id=operation_id, stage=stage, original_source_root=original_source_root,
        model_request_budget=model_request_budget, authorization_source=authorization_source,
    )


def run(root, operation_id, request_raw, *, reserve_only=False):
    return _compensation_public_api.run(_OWNER, root, operation_id, request_raw, reserve_only=reserve_only)


@contextmanager
def commit_context(root, *, operation_id):
    yield from _compensation_public_api.commit_context(_OWNER, root, operation_id=operation_id)
