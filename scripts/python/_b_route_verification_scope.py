"""Read-only B-route executable three-tier VerificationScope (Story 4.2).

This module synthesizes a comparable verification contract from:

* a live-revalidated (or freshly computed) Story 4.1 impact proof,
* the current delivery boundary (in-scope plans, tasks and Flows),
* committed catalog plans and Stage-5 bindings,
* cumulative baseline MVG manifests plus active manifests, never cropped by an
  older or smaller manifest or by the current runnable state, and
* the common Story 3.5 InputSet for every in-scope task.

Every obligation is classified item by item into ``existing_required``
(affected old regression, kept in full), ``current_new`` (new or incomplete
work of the current delivery, pending/blocked until real) and
``out_of_scope_future`` (impacted future responsibility, never claimed as
passed). A single Flow may carry several tiers. Reclassifying an active
baseline Flow or a failing regression as planned/future, or removing an
obligation because a test failed, cannot launch, is missing or is flaky, is
rejected. Executable tests, pending work, manual checks and legal non-Flow
verification are separated without fabricating tests, script entrypoints or
PASS claims.

The scope only authorizes verification responsibility. It never runs tests,
mutates Task status, moves publish pointers, or enables the B route.
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import copy
import datetime
import json
import os
import re
import time
from pathlib import Path
from typing import Any, Iterable

import _b_route_codec as codec
import _b_route_impact_closure as closure
import _b_route_input_set as input_set
import _b_route_schema_resources as schema_resources
import _mvg_manifest as mvg_manifest
from functools import partial as _bind_child
from _plan_mvg_runtime import _LiveModuleProxy
import _b_route_verification_scope_scope_record_loading as _scope_record_loading
import _b_route_verification_scope_manifest_index as _manifest_index
import _b_route_verification_scope_baseline_regressions as _baseline_regressions
import _b_route_verification_scope_flow_evidence_inputs as _flow_evidence_inputs
import _b_route_verification_scope_obligation_shape as _obligation_shape
import _b_route_verification_scope_delta_governance as _delta_governance
import _b_route_verification_scope_execution_plan_build as _execution_plan_build
import _b_route_verification_scope_scope_integrity as _scope_integrity
import _b_route_verification_scope_scope_filters as _scope_filters
import _b_route_verification_scope_scope_entry_build as _scope_entry_build
import _b_route_verification_scope_scope_output_files as _scope_output_files
import _b_route_verification_scope_scope_file_validation as _scope_file_validation
import _b_route_verification_scope_revalidation_entry as _revalidation_entry
import _b_route_verification_scope_test_classification as _test_classification
import _b_route_verification_scope_binding_obligations as _binding_obligations
import _b_route_verification_scope_nonflow_obligations as _nonflow_obligations
import _b_route_verification_scope_manual_obligations as _manual_obligations

_OWNER = _LiveModuleProxy()
_OWNER.bind(globals())
from _b_route_verification_scope_constants import (
    SCHEMA, REVALIDATION_SCHEMA, VALIDATION_SCHEMA, DELTA_SCHEMA, PLAN_SCHEMA, BINDING_SCHEMA,
    MANIFEST_DIR, CATALOG_PATH, TIERS, TIER_RANK, CURRENT_TIERS, OPEN_STATUSES,
    FORBIDDEN_REASON_TOKENS, FORBIDDEN_REASON_STEMS, FORBIDDEN_REASON_PHRASES,
    MIN_DELTA_REASON_CHARS, GD_LOAD_RE, DELTA_ACTIONS, WEAKENING_ACTIONS, DELTA_TARGET_TIERS,
    FUTURE_FOLLOW_UP, SCRIPT_SUFFIXES, TRIVIAL_RATIONALES, MIN_RATIONALE_LENGTH, EVIDENCE_LEVELS,
    DEFAULT_LEVEL, DEFINITION_FIELDS, REF_KEYS, VOLATILE_FIELDS, INVALID_ARGUMENT_CODES,
    INVARIANT_FLAGS,
)


def _err(
    code: codec.ReasonCode, expected: Any, actual: Any=None, entity: str | None=None,
    stage: codec.Stage=codec.Stage.CONTENT,
) -> codec.CodecError:
    return _scope_record_loading._err(_OWNER, code, expected, actual, entity, stage)
_elapsed = _bind_child(_scope_record_loading._elapsed, _OWNER)
_now = _bind_child(_scope_record_loading._now, _OWNER)
_impl = _bind_child(_scope_record_loading._impl, _OWNER)
_planned_flow = _bind_child(_scope_record_loading._planned_flow, _OWNER)
_int_or_none = _bind_child(_scope_record_loading._int_or_none, _OWNER)
_strings = _bind_child(_scope_record_loading._strings, _OWNER)
_disguised_reason = _bind_child(_scope_record_loading._disguised_reason, _OWNER)
_manual_checks = _bind_child(_scope_record_loading._manual_checks, _OWNER)

# ---------------------------------------------------------------------------
# Context and authoritative record loading
# ---------------------------------------------------------------------------

class _Ctx:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.gaps: list[dict[str, str]] = []
        self.plans: dict[str, dict[str, Any]] = {}
        self.bindings: dict[str, dict[str, Any]] = {}
        self.binding_docs: list[dict[str, Any]] = []
        self.plan_refs: list[dict[str, Any]] = []
        self.binding_refs: list[dict[str, Any]] = []
        self.manifests: dict[str, dict[str, Any]] = {}
        self.baseline_paths: list[str] = []
        self.active_paths: list[str] = []
        self.file_cache: dict[str, str] = {}
        self.flow_evidence_cache: dict[str, str] = {}

    def gap(self, entity: str, reason: str) -> None:
        item = {"entity": entity, "reason": reason}
        if item not in self.gaps:
            self.gaps.append(item)

    def read_json(self, rel: str, *, allow_logs: bool = False) -> Any:
        """Return (doc, raw), None when absent, or False when unreadable/unsafe."""
        try:
            return closure._read_json(self.root, rel, allow_logs=allow_logs)
        except codec.CodecError:
            return False

    def file_digest(self, rel: str) -> str:
        if rel not in self.file_cache:
            value = "absent"
            if closure._file_exists(self.root, rel):
                try:
                    raw = closure._read_bytes(self.root, rel)
                    value = codec.raw_digest(raw) if raw is not None else "absent"
                except codec.CodecError:
                    value = "unreadable"
            self.file_cache[rel] = value
        return self.file_cache[rel]

    def exists(self, rel: str) -> bool:
        return self.file_digest(rel) not in ("absent", "unreadable")

    def nonempty(self, rel: str) -> bool:
        """Live verification files must exist and carry non-whitespace content."""
        if not self.exists(rel):
            return False
        try:
            raw = closure._read_bytes(self.root, rel)
        except codec.CodecError:
            return False
        return bool(raw is not None and raw.strip())
_ref_ok = _bind_child(_scope_record_loading._ref_ok, _OWNER)
_load_records = _bind_child(_scope_record_loading._load_records, _OWNER)
_load_manifests = _bind_child(_scope_record_loading._load_manifests, _OWNER)

# ---------------------------------------------------------------------------
# Indexes
# ---------------------------------------------------------------------------

class _Index:
    def __init__(self) -> None:
        self.flows: dict[str, dict[str, Any]] = {}
        self.tests: dict[str, list[dict[str, Any]]] = {}
        self.test_flows: dict[str, set[str]] = {}
        self.baseline_active_flows: set[str] = set()
        self.baseline_impl_tests: set[str] = set()
        self.plan_flow_owner: dict[str, tuple[str, dict]] = {}
        self.plan_flows: dict[str, list[str]] = {}
        self.plan_requirements: dict[str, list[str]] = {}
        self.mapping_flows_by_task: dict[int, set[str]] = {}
        self.mapping_tasks_by_flow: dict[str, set[int]] = {}
        self.mapping_reqs_by_task: dict[int, set[str]] = {}
        self.binding_flows_by_plan: dict[str, set[str]] = {}
        self.flow_plans: dict[str, set[str]] = {}
        self.binding_obligations: list[dict[str, Any]] = []
        self.impl_objects: list[dict[str, Any]] = []
_flow_info = _bind_child(_manifest_index._flow_info, _OWNER)
_index_manifests = _bind_child(_manifest_index._index_manifests, _OWNER)
_index_records = _bind_child(_manifest_index._index_records, _OWNER)
_guard_reclassification = _bind_child(_baseline_regressions._guard_reclassification, _OWNER)

# ---------------------------------------------------------------------------
# Evidence fingerprints
# ---------------------------------------------------------------------------

_referenced_definitions = _bind_child(_flow_evidence_inputs._referenced_definitions, _OWNER)
_gd_helpers = _bind_child(_flow_evidence_inputs._gd_helpers, _OWNER)
_flow_evidence = _bind_child(_flow_evidence_inputs._flow_evidence, _OWNER)

# ---------------------------------------------------------------------------
# Obligation construction
# ---------------------------------------------------------------------------

_status_for = _bind_child(_obligation_shape._status_for, _OWNER)

def _make_obligation(
    *, oid: str, tier: str, evidence: str, kind: str, level: str, flow_ids: Iterable[str],
    requirement_ids: Iterable[str], task_ids: Iterable[int], test_ids: Iterable[str],
    ov_refs: Iterable[str], owner: dict, authority: dict, reasons: Iterable[str],
    missing: Iterable[str], evidence_digest: str, extra: dict | None=None,
) -> dict[str, Any]:
    return _obligation_shape._make_obligation(_OWNER, oid=oid, tier=tier, evidence=evidence, kind=kind, level=level, flow_ids=flow_ids, requirement_ids=requirement_ids, task_ids=task_ids, test_ids=test_ids, ov_refs=ov_refs, owner=owner, authority=authority, reasons=reasons, missing=missing, evidence_digest=evidence_digest, extra=extra)
_authority = _bind_child(_obligation_shape._authority, _OWNER)

class _Builder:
    def __init__(self, ctx: _Ctx, index: _Index, proof: dict, scope: dict[str, Any]) -> None:
        self.ctx = ctx
        self.index = index
        self.proof = proof
        self.scope = scope
        self.obligations: dict[str, dict[str, Any]] = {}
        self.impacted = {name: {i.get("entity_id") for i in proof.get(name) or [] if type(i) is dict}
                         for _, name in closure.REPORTED_LISTS}

    # -- shared helpers -------------------------------------------------
    def flow_tasks(self, fid: str) -> set[int]:
        info = self.index.flows.get(fid)
        return set(info["task_ids"] if info else ()) | self.index.mapping_tasks_by_flow.get(fid, set())

    def flow_requirements(self, fid: str) -> set[str]:
        info = self.index.flows.get(fid)
        owner = self.index.plan_flow_owner.get(fid)
        reqs = set(info["requirement_ids"] if info else ())
        if owner:
            reqs |= set(closure._str_ids(owner[1].get("requirement_ids")))
        return reqs

    def owner_plan(self, fids: Iterable[str]) -> str | None:
        for fid in sorted(fids):
            owner = self.index.plan_flow_owner.get(fid)
            if owner:
                return owner[0]
        for fid in sorted(fids):
            plans = sorted(self.index.flow_plans.get(fid, ()))
            if plans:
                return plans[0]
        return None

    def add(self, rec: dict[str, Any]) -> None:
        self.obligations[rec["obligation_id"]] = rec

    # -- candidate sets ---------------------------------------------------
    def candidate_flows(self) -> set[str]:
        flows = {f for f in self.impacted["impacted_flows"] if type(f) is str} | set(self.scope["flows"])
        if self.proof.get("conservative_expanded"):
            flows |= self.index.baseline_active_flows
        return flows

    def tests_of_flow(self, fid: str) -> set[str]:
        info = self.index.flows.get(fid)
        tests = set(info["test_ids"] if info else ())
        for obl in self.index.binding_obligations:
            if fid in obl["flow_ids"]:
                tests |= set(obl["test_ids"])
        return tests

    # -- tests --------------------------------------------------------------
    def build_tests(self, flows: set[str]) -> None:
        candidates: set[str] = set()
        for fid in flows:
            candidates |= self.tests_of_flow(fid)
        candidates |= {t for t in self.impacted["impacted_tests"] if type(t) is str}
        if self.proof.get("conservative_expanded"):
            candidates |= self.index.baseline_impl_tests
        for test_id in sorted(candidates):
            self.add(self.test_obligation(test_id))

    def linked_planned_impls(self, flows: set[str], tasks: set[int]) -> list[str]:
        plans = set()
        for fid in flows:
            plans |= self.index.flow_plans.get(fid, set())
        return sorted(f"implementation_object:{i['plan_id']}:{i['id']}" for i in self.index.impl_objects
                      if not i["existing"] and i["plan_id"] in plans and set(i["responsible"]) & tasks)

    def test_obligation(self, test_id: str) -> dict[str, Any]:
        return _test_classification._test_obligation(_OWNER, self, test_id)

    # -- flows without any declared test -----------------------------------
    def build_flows_without_tests(self, flows: set[str]) -> None:
        return _binding_obligations._build_flows_without_tests(_OWNER, self, flows)

    # -- binding obligations without tests ---------------------------------
    def build_binding_obligations(self, flows: set[str]) -> None:
        return _binding_obligations._build_binding_obligations(_OWNER, self, flows)

    # -- implementation objects -----------------------------------------------
    def build_impl_objects(self) -> None:
        return _binding_obligations._build_impl_objects(_OWNER, self)

    # -- legal non-Flow verification ---------------------------------------------
    def build_other_verification(self) -> None:
        return _nonflow_obligations._build_other_verification(_OWNER, self)

    def linked_mvg_flows(self) -> set[str]:
        """MVG Flows linked by legal non-Flow requirements; their real regression tests join the candidate set."""
        return {fid for rec in self.obligations.values() if rec["obligation_id"].startswith("other_verification:")
                for fid in rec["_extra"].get("links") or []}

    # -- manual checks ---------------------------------------------------------
    def flow_tier(self, fid: str) -> str:
        tiers = [o["tier"] for o in self.obligations.values() if fid in o["flow_ids"]]
        if tiers:
            return min(tiers, key=lambda t: TIER_RANK[t])
        if fid in self.index.baseline_active_flows:
            return "existing_required"
        return "current_new" if fid in self.scope["flows"] else "out_of_scope_future"

    def build_manual(self, flows: set[str]) -> None:
        return _manual_obligations._build_manual(_OWNER, self, flows)


# ---------------------------------------------------------------------------
# Governed scope delta
# ---------------------------------------------------------------------------

_load_delta = _bind_child(_delta_governance._load_delta, _OWNER)
_grounded_ref = _bind_child(_delta_governance._grounded_ref, _OWNER)

def _apply_delta(ctx: _Ctx, index: _Index, builder: _Builder, delta: dict[str, Any] | None, delta_path: str | None=None) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    return _delta_governance._apply_delta(_OWNER, ctx, index, builder, delta, delta_path)


# ---------------------------------------------------------------------------
# Scope assembly
# ---------------------------------------------------------------------------

_finalize_obligation = _bind_child(_execution_plan_build._finalize_obligation, _OWNER)
_pending_reason = _bind_child(_execution_plan_build._pending_reason, _OWNER)
_execution_plan = _bind_child(_execution_plan_build._execution_plan, _OWNER)
_flow_classifications = _bind_child(_execution_plan_build._flow_classifications, _OWNER)
_task_input_sets = _bind_child(_execution_plan_build._task_input_sets, _OWNER)
_scope_body = _bind_child(_execution_plan_build._scope_body, _OWNER)
_seal = _bind_child(_scope_integrity._seal, _OWNER)
_resolve_impact = _bind_child(_scope_integrity._resolve_impact, _OWNER)
_normalize_manifests = _bind_child(_scope_filters._normalize_manifests, _OWNER)
_normalize_ids = _bind_child(_scope_filters._normalize_ids, _OWNER)
_normalize_tasks = _bind_child(_scope_filters._normalize_tasks, _OWNER)
_delivery_scope = _bind_child(_scope_filters._delivery_scope, _OWNER)

def _build_scope(
    root_path: Path, *, change_roots: Any, impact_proof: Any,
    impact_manifest_paths: list[str] | None, tasks: list[int], plans: list[str], flows: list[str],
    manifests: list[str], cumulative: list[str], delta: dict[str, Any] | None, operation: str,
    delta_path: str | None=None,
) -> dict[str, Any]:
    return _scope_entry_build._build_scope(_OWNER, root_path, change_roots=change_roots, impact_proof=impact_proof, impact_manifest_paths=impact_manifest_paths, tasks=tasks, plans=plans, flows=flows, manifests=manifests, cumulative=cumulative, delta=delta, operation=operation, delta_path=delta_path)


# ---------------------------------------------------------------------------
# Output helpers
# ---------------------------------------------------------------------------

def _blocked(diag: dict[str, Any], operation: Any, started: float, schema: str=SCHEMA) -> dict[str, Any]:
    return _scope_output_files._blocked(_OWNER, diag, operation, started, schema)
_no_reparse_chain = _bind_child(_scope_output_files._no_reparse_chain, _OWNER)
_write_report = _bind_child(_scope_output_files._write_report, _OWNER)

def _append_event(target: Path, payload: dict[str, Any], rel: str='events') -> None:
    return _scope_output_files._append_event(_OWNER, target, payload, rel)
_finish = _bind_child(_scope_output_files._finish, _OWNER)
_load_scope = _bind_child(_scope_file_validation._load_scope, _OWNER)
_check_scope = _bind_child(_scope_file_validation._check_scope, _OWNER)
_bucket_mismatch = _bind_child(_scope_file_validation._bucket_mismatch, _OWNER)
_check_semantics = _bind_child(_scope_file_validation._check_semantics, _OWNER)

# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def build_verification_scope(
    root: Any, *, change_roots: Any=None, impact_proof: Any=None, in_scope_task_ids: Any=None,
    in_scope_plan_ids: Any=None, in_scope_flow_ids: Any=None, manifest_paths: Any=None,
    cumulative_baseline_manifests: Any=None, scope_delta: Any=None,
    operation: str='build_verification_scope', report_path: str | None=None,
    events_log_path: str | None=None,
) -> dict[str, Any]:
    """Build a sealed, schema-valid three-tier VerificationScope without mutating repository state."""
    return _scope_file_validation.build_verification_scope(_OWNER, root, change_roots=change_roots, impact_proof=impact_proof, in_scope_task_ids=in_scope_task_ids, in_scope_plan_ids=in_scope_plan_ids, in_scope_flow_ids=in_scope_flow_ids, manifest_paths=manifest_paths, cumulative_baseline_manifests=cumulative_baseline_manifests, scope_delta=scope_delta, operation=operation, report_path=report_path, events_log_path=events_log_path)


def validate_verification_scope(root: Any, scope_or_path: Any) -> dict[str, Any]:
    """Validate schema, invariants and the cryptographic scope_id of a generated or loaded scope."""
    return _scope_file_validation.validate_verification_scope(_OWNER, root, scope_or_path)
_normalize_conclusions = _bind_child(_revalidation_entry._normalize_conclusions, _OWNER)

def revalidate_verification_scope(
    root: Any, scope_or_path: Any, *, prior_conclusions: Any=None, report_path: str | None=None,
    events_log_path: str | None=None,
) -> dict[str, Any]:
    """Recompute live inputs; same effective inputs keep scope_id, relevant drift invalidates affected conclusions."""
    return _revalidation_entry.revalidate_verification_scope(_OWNER, root, scope_or_path, prior_conclusions=prior_conclusions, report_path=report_path, events_log_path=events_log_path)
