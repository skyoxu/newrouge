"""New segmented candidate products, never legacy model_draft/admission proofs.

Generation emits complete business objects. Synthesis resolves dependency-closed
object slots. The host assembles once and uses the original complete business
schema/source/owner/graph/accounting predicates, without fabricating old receipt
provenance. Only the common engine can supply completed-prefix authority.
"""
from __future__ import annotations

from copy import deepcopy
import json

import _b_route_codec as codec
import _b_route_candidate as candidate
import _b_route_schema_resources as schemas
import _b_route_records as records
from functools import partial as _bind_child
from _plan_mvg_runtime import _LiveModuleProxy
import _b_route_segmented_candidates_candidate_schema as _candidate_schema
import _b_route_segmented_candidates_candidate_use_edges as _candidate_use_edges
import _b_route_segmented_candidates_candidate_interactions as _candidate_interactions
import _b_route_segmented_candidates_candidate_content as _candidate_content
import _b_route_segmented_candidates_candidate_source_validation as _candidate_source_validation
import _b_route_segmented_candidates_candidate_materials as _candidate_materials
import _b_route_segmented_candidates_candidate_completion as _candidate_completion

_OWNER = _LiveModuleProxy()
_OWNER.bind(globals())

CONTRACT = "newrouge.b-route-segmented-candidate-contract.v1"
PRODUCT = "newrouge.b-route-segmented-candidate-product.v1"
PROOF = "newrouge.b-route-segmented-candidate-proof.v1"
TARGETS = ("source_identity", "requirements", "out_of_scope_requirement_ids", "selected_dependencies",
           "definitions.flows", "definitions.commands", "definitions.states", "logical_references",
           "requirement_verification", "requirement_route_memberships", "requirement_evidence",
           "evidence_source_refs", "coverage_table", "applicability", "unresolved", "implementation_objects")


_core = _bind_child(_candidate_schema._core, _OWNER)

def validate_contract(plan):
    return _candidate_schema.validate_contract(_OWNER, plan)


def expected_slots(plan, node):
    return _candidate_schema.expected_slots(_OWNER, plan, node)
_target_schema = _bind_child(_candidate_schema._target_schema, _OWNER)

def verify_pieces(plan, node, pieces):
    return _candidate_schema.verify_pieces(_OWNER, plan, node, pieces)
_values = _bind_child(_candidate_schema._values, _OWNER)

def _edges(values, *, include_declared=True):
    """Derive actual logical/graph use closure, not a caller-provided mask."""
    return _candidate_use_edges._edges(_OWNER, values, include_declared=include_declared)
_closed_slots = _bind_child(_candidate_use_edges._closed_slots, _OWNER)

def derive_review_domains(plan, values, *, context=None):
    """Actual semantic-use components; this pure product is not admission.

    Reverse use edges are essential: F1 -> C <- F2 is one interaction domain,
    even when each outgoing closure alone looks complete. Unrelated definitions
    remain in separate components. Declaration-only acquisition dependencies do
    not create spurious reverse co-consumption edges.
    """
    return _candidate_interactions.derive_review_domains(_OWNER, plan, values, context=context)


def review_interaction_closure(values, seeds, domains):
    """Complete each touched joint domain, then its forward prerequisites."""
    return _candidate_interactions.review_interaction_closure(_OWNER, values, seeds, domains)
_content = _bind_child(_candidate_content._content, _OWNER)
_business_check = _bind_child(_candidate_content._business_check, _OWNER)

def request_contract(root, run_dir, plan, node):
    """Publish the actual business format and source identity, not guesswork."""
    return _candidate_content.request_contract(_OWNER, root, run_dir, plan, node)


def verify_piece_source_scope(plan, node, pieces, source_frame):
    """A slot label cannot conceal a body's actual declared source uses.

    Without a qualified finer byte-region mapping, the referenced original file
    is the conservative closure. Existing external Requirement namespaces cannot
    be guessed from a matching unqualified block ID; they retain the full source
    denominator until the qualified original owner supplies a narrower mapping.
    """
    return _candidate_source_validation.verify_piece_source_scope(_OWNER, plan, node, pieces, source_frame)
_reviewed = _bind_child(_candidate_source_validation._reviewed, _OWNER)

def materials_for_node(root, run_dir, plan, node, prefix):
    return _candidate_materials.materials_for_node(_OWNER, root, run_dir, plan, node, prefix)


def verify_product_checks(plan, node, response, products):
    return _candidate_completion.verify_product_checks(_OWNER, plan, node, response, products)


def verify_joint_checks(plan, node, response, products):
    return _candidate_completion.verify_joint_checks(_OWNER, plan, node, response, products)


def verify_piece_parents(plan, node, response, products):
    return _candidate_completion.verify_piece_parents(_OWNER, plan, node, response, products)


def completion_proof(root, run_dir, plan, prefix):
    return _candidate_completion.completion_proof(_OWNER, root, run_dir, plan, prefix)


def verify_proof(root, *, run_dir, plan, proof):
    """Fresh own-protocol verification, outside any consumer locks.

    The journal's read-only mode cannot repair counters or continue publication.
    All paid protocols are replayed once in that original-owner snapshot, then
    genuine in-memory tokens are reused for local closure and host checks.
    """
    return _candidate_completion.verify_proof(_OWNER, root, run_dir=run_dir, plan=plan, proof=proof)
