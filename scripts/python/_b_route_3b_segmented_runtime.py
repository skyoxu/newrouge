"""Deterministic <=70k UTF-8 byte 3B segmented runtime driver across Stages 1-6a.

Implements bounded rolling batch generation (Stage 1/2), tree-reduce and final
candidate synthesis (Stage 3), bounded single-delta repair without draft_chain
snowballing (Stage 4), deterministic segmented indexed independent admission
review with host full-denominator aggregation (Stage 5), and compact/segmented
anonymous candidate selection (Stage 6a).
"""
from __future__ import annotations

import concurrent.futures
from contextlib import contextmanager
from contextvars import ContextVar
from copy import deepcopy
import json
import os
from pathlib import Path
import threading
from typing import Any

from functools import partial as _bind_segmented
import _b_route_3b_segmented_runtime_review_codec as _review_codec
import _b_route_3b_segmented_runtime_generation_materials as _generation_materials
import _b_route_3b_segmented_runtime_generation_entry as _generation_entry
import _b_route_3b_segmented_runtime_generation_review as _generation_review
import _b_route_3b_segmented_runtime_repair_materials as _repair_materials
import _b_route_3b_segmented_runtime_review_projection as _review_projection
import _b_route_3b_segmented_runtime_review_segments as _review_segments
import _b_route_3b_segmented_runtime_selector_materials as _selector_materials
import _b_route_3b_segmented_runtime_selector_verify as _selector_verify
import _b_route_3b_segmented_runtime_selector_pairwise as _selector_pairwise
import _b_route_3b_segmented_runtime_selector_factory as _selector_factory
import _b_route_3b_segmented_runtime_materials_verify as _materials_verify
import _b_route_3b_segmented_runtime_dispatch as _dispatch
import _b_route_3b_segmented_runtime_reservation as _reservation
import _b_route_3b_segmented_runtime_selector_reservation as _selector_reservation
import _b_route_3b_segmented_runtime_proof_generation as _proof_generation
import _b_route_3b_segmented_runtime_proof_replay as _proof_replay
from _plan_mvg_runtime import _LiveModuleProxy
import _b_route_3b_segmented_input as seg_input
import _b_route_candidate as candidate
import _b_route_codec as codec
import _b_route_compact_literal as compact
import _b_route_planning_input as planning
import _b_route_planning_wire as wire
import _b_route_sources as sources
from _mvg_capability_selection import resolve_3b_max_workers
from _planning_skill_common import atomic_json, canonical_sha, file_sha, load_json

_ACTIVE_SHOULD_PAUSE: ContextVar[Any] = ContextVar("_ACTIVE_SHOULD_PAUSE", default=None)
_STAGE5_WORKER_CAP: ContextVar[Any] = ContextVar("_STAGE5_WORKER_CAP", default=None)
# Guards every module-level verification cache against concurrent Stage-5/candidate threads.
_CACHE_LOCK = threading.RLock()


@contextmanager
def stage5_worker_cap(limit: int | None):
    """Bound nested Stage-5 segment concurrency inside an already-concurrent candidate thread."""
    if limit is not None and (type(limit) is not int or limit < 1 or limit > 8):
        raise ValueError("invalid_max_workers")
    token = _STAGE5_WORKER_CAP.set(limit)
    try:
        yield
    finally:
        _STAGE5_WORKER_CAP.reset(token)


def _cache_get(cache: dict, key):
    with _CACHE_LOCK:
        return cache.get(key)


@contextmanager
def slice_pause_guard(should_pause: Any):
    """Bind an inter-dispatch pause predicate across worker/inline call stacks."""
    token = _ACTIVE_SHOULD_PAUSE.set(should_pause)
    try:
        yield
    finally:
        _ACTIVE_SHOULD_PAUSE.reset(token)

_M = _LiveModuleProxy()
_M.bind(globals())

SEGMENTED_RUNTIME_POLICY = "newrouge.b-route-3b-segmented-runtime.v1"
SEGMENTED_SELECTOR_POLICY = "newrouge.b-route-3b-segmented-selector.v1"
MAX_WORKSPACE_PAYLOAD_BYTES = seg_input.MAX_WORKSPACE_PAYLOAD_BYTES
CONTEXT_TOKEN_LIMIT = seg_input.CONTEXT_TOKEN_LIMIT
MAX_ROLLING_DRAFT_BYTES = 6_500
MAX_INTERMEDIATE_DRAFT_BYTES = 18_000
MAX_STAGE3_SHARD_BYTES = 24_000


def is_segmented_state(state: dict | None) -> bool:
    return isinstance(state, dict) and state.get("b_route_segmented_runtime_policy") == SEGMENTED_RUNTIME_POLICY


def segmented_call_root(workspace: Path, number: int) -> Path:
    """Short deterministic call directory keeping Windows paths well below 259 chars."""
    return workspace / "seg" / f"{number:03d}"


def _compact_bytes_len(value) -> int:
    return len(json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8"))
_authoritative_core_summary = _bind_segmented(_generation_materials._authoritative_core_summary, _M)
_slim_authoritative_projections = _bind_segmented(_generation_materials._slim_authoritative_projections, _M)
_compact_candidate_projection = _bind_segmented(_generation_materials._compact_candidate_projection, _M)


def segmented_generation_carrier_schema(
    frozen: dict, *, stage: str, ordinal: int, parent_draft_identities: list[str]
) -> dict:
    return _review_codec.segmented_generation_carrier_schema(_M, frozen, stage=stage, ordinal=ordinal, parent_draft_identities=parent_draft_identities)


_COMPILED_BASE_SCHEMA_CACHE: dict[str, dict] = {}


def segmented_provider_generation_schema(
    frozen: dict, *, stage: str, ordinal: int, parent_draft_identities: list[str]
) -> dict:
    return _review_codec.segmented_provider_generation_schema(_M, frozen, stage=stage, ordinal=ordinal, parent_draft_identities=parent_draft_identities)


def segmented_indexed_review_schema(
    state: dict, frozen: dict, *, proposal_sha256: str, seg_obligations: list[dict], seg_sources: list[dict], directive: dict | None=None
) -> dict:
    """Build compact provider schema for a deterministic slice of obligations/sources."""
    return _review_codec.segmented_indexed_review_schema(_M, state, frozen, proposal_sha256=proposal_sha256, seg_obligations=seg_obligations, seg_sources=seg_sources, directive=directive)


def decode_segmented_review_slice(
    state: dict, frozen: dict, raw_value: dict, seg_obligations: list[dict], seg_sources: list[dict], *, proposal_sha256: str, directive: dict | None=None
) -> dict:
    """Validate and decode one indexed review segment into canonical obligation checks."""
    return _review_codec.decode_segmented_review_slice(_M, state, frozen, raw_value, seg_obligations, seg_sources, proposal_sha256=proposal_sha256, directive=directive)
_finalize_materials_and_measure = _bind_segmented(_generation_materials._finalize_materials_and_measure, _M)


def _bounded_put(cache: dict, key, value, maxsize: int) -> None:
    with _CACHE_LOCK:
        if key in cache:
            cache.pop(key, None)
        elif len(cache) >= maxsize:
            cache.pop(next(iter(cache)), None)
        cache[key] = value


_GEN_SCHEMAS_CACHE: dict | None = None
_GEN_TARGET_CACHE: dict | None = None


_cached_generation_schemas = _bind_segmented(_generation_materials._cached_generation_schemas, _M)
_cached_generation_target = _bind_segmented(_generation_materials._cached_generation_target, _M)
_select_parallel_segment_error = _bind_segmented(_generation_review._select_parallel_segment_error, _M)
_run_parallel_review_segment = _bind_segmented(_generation_review._run_parallel_review_segment, _M)
_execute_review_segments_parallel = _bind_segmented(_generation_review._execute_review_segments_parallel, _M)
_fits_turn_budget = _bind_segmented(_generation_materials._fits_turn_budget, _M)
_assert_under_70k = _bind_segmented(_generation_materials._assert_under_70k, _M)
_is_def_item_in_repair_domain = _bind_segmented(_repair_materials._is_def_item_in_repair_domain, _M)
_slim_repair_prior_projection = _bind_segmented(_repair_materials._slim_repair_prior_projection, _M)
_rehydrate_slim_repair_content = _bind_segmented(_repair_materials._rehydrate_slim_repair_content, _M)


_REPAIR_ITEM_STUB_KEYS = ("flow_sha256", "command_sha256", "state_sha256")
_contains_subfield_stub = _bind_segmented(_repair_materials._contains_subfield_stub, _M)
_contains_repair_stub = _bind_segmented(_repair_materials._contains_repair_stub, _M)
_expected_repair_draft = _bind_segmented(_repair_materials._expected_repair_draft, _M)
_validated_review_projection_level = _bind_segmented(_repair_materials._validated_review_projection_level, _M)
_validate_generation_request_flags = _bind_segmented(_repair_materials._validate_generation_request_flags, _M)



_collect_directive_strings = _bind_segmented(_review_projection._collect_directive_strings, _M)
_generation_contract_for_request = _bind_segmented(_generation_materials._generation_contract_for_request, _M)
_build_generation_materials = _bind_segmented(_generation_materials._build_generation_materials, _M)
_scoped_review_prior = _bind_segmented(_review_projection._scoped_review_prior, _M)
_trim_graph_to_budget = _bind_segmented(_review_projection._trim_graph_to_budget, _M)
_scoped_review_proposal = _bind_segmented(_review_projection._scoped_review_proposal, _M)
_plan_review_segments = _bind_segmented(_review_segments._plan_review_segments, _M)


def generate_segmented_append(
    root: Path, state: dict, workspace: Path, *, invoke_factory, before_call, checkpoint, scope_index=None, accepted_seed=None, selected_records=None, cost_budget=None, replacement=None, should_pause=None
) -> dict:
    """Execute <=70k segmented Stages 1-5 inside run_capability_append."""
    return _generation_entry.generate_segmented_append(_M, root, state, workspace, invoke_factory=invoke_factory, before_call=before_call, checkpoint=checkpoint, scope_index=scope_index, accepted_seed=accepted_seed, selected_records=selected_records, cost_budget=cost_budget, replacement=replacement, should_pause=should_pause)


# ---------------------------------------------------------------------------
# Stage 6a: Compact / Segmented Anonymous Selection
# ---------------------------------------------------------------------------


_selector_authority_denominator = _bind_segmented(_selector_materials._selector_authority_denominator, _M)
_candidate_selector_projection = _bind_segmented(_selector_materials._candidate_selector_projection, _M)
_candidate_tournament_digest = _bind_segmented(_selector_materials._candidate_tournament_digest, _M)


def complete_segmented_context(frozen: dict, scope: dict, base: dict, proposal: dict | None=None) -> dict:
    """Build compact lossless authoritative comparison context without 359 KB 3A logs."""
    return _selector_materials.complete_segmented_context(_M, frozen, scope, base, proposal)
_segmented_selector_files = _bind_segmented(_selector_materials._segmented_selector_files, _M)


PAIRWISE_TOURNAMENT_SCHEMA = "newrouge.b-route-3b-pairwise-tournament.v1"
SELECTOR_FULL_SIDECAR_NAME = "segmented-selector-materials.json"
PAIRWISE_TOURNAMENT_MANIFEST_NAME = "pairwise-tournament-manifest.json"


_slim_comparison_denominator = _bind_segmented(_selector_materials._slim_comparison_denominator, _M)
_segmented_selector_full_and_effective = _bind_segmented(_selector_materials._segmented_selector_full_and_effective, _M)


def segmented_selector_materials(
    state: dict, frozen: dict, scope: dict, public: dict, base: dict, proposals: dict, aliases: dict, workspace: Path, *, work=None, persist_sidecar: bool=True
) -> dict:
    return _selector_materials.segmented_selector_materials(_M, state, frozen, scope, public, base, proposals, aliases, workspace, work=work, persist_sidecar=persist_sidecar)


_SELECTOR_MATERIALS_CACHE: dict[tuple, dict] = {}
_SELECTOR_PROMPT_CACHE: dict[str, str] = {}


def segmented_selector_prompt(materials: dict, *, work=None) -> str:
    return _selector_verify.segmented_selector_prompt(_M, materials, work=work)


_CHECKED_SELECTOR_MATERIALS_CACHE: dict[tuple, dict] = {}


_reconstruct_selector_expected_and_full = _bind_segmented(_selector_verify._reconstruct_selector_expected_and_full, _M)
_build_tournament_synthesis_materials = _bind_segmented(_selector_verify._build_tournament_synthesis_materials, _M)


def check_segmented_selector_materials(
    root: Path, run_dir: Path, state: dict, materials: dict, workspace: Path, *, check_originals: bool=True
) -> dict:
    return _selector_verify.check_segmented_selector_materials(_M, root, run_dir, state, materials, workspace, check_originals=check_originals)
_pairwise_selection_schema = _bind_segmented(_selector_pairwise._pairwise_selection_schema, _M)
_pairwise_selection_errors = _bind_segmented(_selector_pairwise._pairwise_selection_errors, _M)
_pairwise_diff_projection = _bind_segmented(_selector_pairwise._pairwise_diff_projection, _M)
_render_pair_prompt = _bind_segmented(_selector_pairwise._render_pair_prompt, _M)
_build_pair_materials_and_prompt = _bind_segmented(_selector_pairwise._build_pair_materials_and_prompt, _M)


def make_segmented_selector_factory(root: Path, run_dir: Path, state: dict, config: dict, *, should_pause=None):
    """Return selector_factory dispatching single <=70k call or 3-turn pairwise + synthesis tournament."""
    return _selector_factory.make_segmented_selector_factory(_M, root, run_dir, state, config, should_pause=should_pause)



# ---------------------------------------------------------------------------
# Coordinator Dispatch Preflight & Proof Replay Verifiers
# ---------------------------------------------------------------------------


_VERIFIED_MATERIALS_CACHE: dict[tuple, dict] = {}
_VERIFIED_CALL_CACHE: dict[tuple, dict] = {}
_DISK_JSON_SHA_CACHE: dict[tuple[str, str], tuple[dict, str]] = {}
_WIRE_PROMPT_CACHE: dict[tuple[str, str], dict] = {}
_PROOF_ERRORS_CACHE: dict[tuple, list[str]] = {}
_DECODED_CARRIER_CACHE: dict[str, dict] = {}
_VERIFIED_RESERVED_CALL_CACHE: dict[tuple, bool] = {}
_ADMISSION_MACHINE_CACHE: dict[tuple, list[dict]] = {}


def cached_admission_machine(root: Path, state: dict, proposal: dict, *, check_originals: bool=True) -> list[dict]:
    """Cache deterministic candidate.check while always running live frozen_input checks."""
    return _materials_verify.cached_admission_machine(_M, root, state, proposal, check_originals=check_originals)
_segmented_append_machine = _bind_segmented(_materials_verify._segmented_append_machine, _M)
_segmented_append_repairability = _bind_segmented(_materials_verify._segmented_append_repairability, _M)
_segmented_repair_scope_errors = _bind_segmented(_materials_verify._segmented_repair_scope_errors, _M)
_segmented_machine_repair_errors = _bind_segmented(_materials_verify._segmented_machine_repair_errors, _M)
_cached_decode_generation_carrier = _bind_segmented(_materials_verify._cached_decode_generation_carrier, _M)
_cached_json_and_sha = _bind_segmented(_materials_verify._cached_json_and_sha, _M)
_cached_read_prompt = _bind_segmented(_materials_verify._cached_read_prompt, _M)
_verified_call_output = _bind_segmented(_materials_verify._verified_call_output, _M)


def verify_segmented_materials(binding: dict, state: dict, frozen: dict, *, readonly: bool=False) -> dict:
    """Verify wire-rendered segmented materials from a captured binding."""
    return _materials_verify.verify_segmented_materials(_M, binding, state, frozen, readonly=readonly)
_governed_gemini_model_for_root = _bind_segmented(_reservation._governed_gemini_model_for_root, _M)
_binding_session_and_model = _bind_segmented(_reservation._binding_session_and_model, _M)
_enforce_disjoint_sessions = _bind_segmented(_reservation._enforce_disjoint_sessions, _M)


def prepare_segmented_dispatch(
    root: Path, run_dir: Path, state: dict, runner: Path, workspace: Path, prompt_path: Path, schema_path: Path, output_path: Path, attempt: int, binding_path: Path, *, timeout_sec: int
) -> tuple[dict, str, dict]:
    """Enforce <= 70,000 UTF-8 bytes and <= 96,000 tokens on EVERY model dispatch."""
    return _dispatch.prepare_segmented_dispatch(_M, root, run_dir, state, runner, workspace, prompt_path, schema_path, output_path, attempt, binding_path, timeout_sec=timeout_sec)


def verify_segmented_reserved_call(run_dir: Path, row: dict, *, state: dict | None=None, check_originals: bool=True):
    return _reservation.verify_segmented_reserved_call(_M, run_dir, row, state=state, check_originals=check_originals)


def verify_segmented_selector_reservation(
    run_dir: Path, state: dict, scope: dict, index: int, step: dict, receipt: dict, comparison_workspace: Path, output: Path, *, check_originals: bool=True
) -> None:
    return _selector_reservation.verify_segmented_selector_reservation(_M, run_dir, state, scope, index, step, receipt, comparison_workspace, output, check_originals=check_originals)


def verify_segmented_proof_reservations(
    root: Path, state: dict, proof: dict, *, admission: dict | None=None, check_originals: bool=True
) -> None:
    return _selector_reservation.verify_segmented_proof_reservations(_M, root, state, proof, admission=admission, check_originals=check_originals)
_proposal_from_draft_prefix = _bind_segmented(_proof_generation._proposal_from_draft_prefix, _M)
_verify_segmented_repair_origin = _bind_segmented(_proof_generation._verify_segmented_repair_origin, _M)


def segmented_proof_errors(
    root: Path, state: dict, proposal: dict, proof: dict, *, check_originals: bool=True
) -> list[str]:
    """Replay segmented admission proof, draft chain, repairs, session disjointness, and full review denominator."""
    return _proof_replay.segmented_proof_errors(_M, root, state, proposal, proof, check_originals=check_originals)
