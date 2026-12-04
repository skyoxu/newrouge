#!/usr/bin/env python3
"""Post-Chapter-5 Capability planning with three isolated candidates and independent review."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import random
import re
import shutil
import subprocess
import sys
import time
from copy import deepcopy
from pathlib import Path
from typing import Any

from _capability_alignment import (
    apply_alignment_override as _apply_alignment_override,
    build_alignment, slug, validate_alignment, validate_formal_projection,
    normalize_alignment_override,
)
from _capability_input_integrity import REPORT_NAME
from _planning_skill_common import (
    atomic_json,
    build_blinded_analysis_bundle,
    canonical_sha,
    file_sha,
    inspect_isolated_runner,
    load_json,
    parse_model_json,
    relative,
    repo_path,
    run_isolated_model,
    normalized_file_sha,
    text_sha,
)

RUN_SCHEMA = "newrouge.capability-planning-run.v1"
CANDIDATE_SCHEMA = "newrouge.capability-candidate.v1"
REVIEW_SCHEMA = "newrouge.capability-review.v2"
DEFAULT_RUN_ROOT = Path("logs/ci/capability-planning")
FORMAL_CAPABILITIES = Path("docs/planning/semantic-topology/capabilities.v1.json")
FORMAL_SELECTION = Path("docs/planning/semantic-topology/capability-selection.v1.json")
FORMAL_EDGES = Path("docs/planning/semantic-topology/topology-edges.v1.json")
FORMAL_MANIFEST = Path("docs/planning/semantic-topology/topology-manifest.v1.json")
TASK_VIEWS = (
    Path(".taskmaster/tasks/tasks_back.json"),
    Path(".taskmaster/tasks/tasks_gameplay.json"),
)


def _manifest_artifact_sha(path: Path) -> str:
    """Return a Git-newline-stable identity for text topology artifacts."""
    return normalized_file_sha(path)


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def _run_dir(root: Path, run_id: str) -> Path:
    return root / DEFAULT_RUN_ROOT / run_id


def _load_run(root: Path, run_id: str) -> tuple[Path, dict[str, Any]]:
    path = _run_dir(root, run_id) / "run.json"
    payload = load_json(path, {})
    if payload.get("schema_version") != RUN_SCHEMA:
        raise ValueError(f"missing or invalid Capability planning run: {run_id}")
    return path, payload


def _repository_identity(root: Path) -> dict[str, Any]:
    try:
        revision = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "HEAD"],
            capture_output=True, text=True, check=True, timeout=15,
        ).stdout.strip()
        status = subprocess.run(
            ["git", "-C", str(root), "status", "--porcelain", "--untracked-files=normal"],
            capture_output=True, text=True, check=True, timeout=15,
        ).stdout
        return {
            "revision": revision,
            "workspace_dirty": bool(status.strip()),
            "workspace_status_sha256": text_sha(status),
        }
    except (OSError, subprocess.SubprocessError):
        return {
            "revision": None,
            "workspace_dirty": None,
            "workspace_status_sha256": None,
        }


def _readiness_summary(root: Path, task_ids: list[str], *, allow_unready: bool,
                       scope: dict[str, Any]) -> dict[str, Any]:
    from chapter5_semantic_reconciliation import load_task_readiness, readiness_path_for_task

    rows = []
    all_ready = not scope["errors"]
    for task_id in sorted(set(task_ids + ([scope["global_chapter5_witness"]] if scope.get("global_chapter5_witness") else []))):
        ok, payload, reason = load_task_readiness(root, task_id)
        readiness_path = readiness_path_for_task(root, task_id)
        rows.append({
            "task_id": str(task_id),
            "ready": bool(ok),
            "reason": reason,
            "readiness": payload.get("readiness") if isinstance(payload, dict) else None,
            "readiness_path": relative(root, readiness_path) if readiness_path.is_file() else None,
            "readiness_sha256": file_sha(readiness_path) if readiness_path.is_file() else None,
            "input_fingerprint_sha256": (
                (payload.get("input_fingerprint") or {}).get("sha256")
                if isinstance(payload, dict) else None
            ),
        })
        all_ready = all_ready and ok
    if not all_ready and not allow_unready:
        reasons = ", ".join(scope["errors"] + [str(row["reason"]) for row in rows if not row["ready"]])
        raise ValueError(f"Chapter 5 scope is not ready: {reasons}")
    return {
        "schema_version": "newrouge.capability-planning-readiness-summary.v1",
        "formal_ready": all_ready,
        "allow_unready_draft": bool(allow_unready),
        "tasks": rows,
        "round_scope": scope,
    }


def _build_incumbent_candidate(
    formal: dict[str, Any],
    ledger: dict[str, Any],
    semantics: dict[str, Any],
    analysis_identity_sha256: str,
) -> dict[str, Any]:
    """Project the published Capability baseline into the review candidate schema.

    The projection is deliberately isolated from candidate generation.  It gives the
    reviewer a complete, hash-bound comparison option without teaching new candidate
    sessions to copy the current grouping.
    """
    capabilities: list[dict[str, Any]] = []
    stable_ids: dict[str, str] = {}
    for index, row in enumerate(formal.get("capabilities", []), 1):
        if not isinstance(row, dict):
            continue
        stable = str(row.get("capability_id") or "").strip()
        if not stable:
            continue
        temporary = f"TMP-CAP-CURRENT-{slug(stable)}-{index}"
        stable_ids[temporary] = stable
        capabilities.append({
            "capability_id": temporary,
            "title": str(row.get("title") or stable),
            "description": str(row.get("description") or "Published Capability baseline."),
            "boundary_rationale": str(row.get("boundary_rationale") or "Preserved from the current published Capability baseline."),
            "requirement_ids": sorted({str(value) for value in row.get("requirement_ids", [])}),
            "source_block_ids": sorted({str(value) for value in row.get("source_block_ids", [])}),
        })

    known_blocks = {
        str(row.get("block_id")) for row in ledger.get("blocks", [])
        if isinstance(row, dict) and str(row.get("block_id") or "").strip()
    }
    by_block: dict[str, list[str]] = {}
    for capability in capabilities:
        for block_id in capability["source_block_ids"]:
            by_block.setdefault(block_id, []).append(capability["capability_id"])
    source_accounting = []
    for block_id in sorted(known_blocks):
        owners = sorted(set(by_block.get(block_id, [])))
        source_accounting.append({
            "block_id": block_id,
            "disposition": "grouped" if owners else "unmapped_in_published_baseline",
            "capability_ids": owners,
            "rationale": (
                "Preserved source ownership from the current published Capability baseline."
                if owners else
                "The current published baseline does not assign this source block to a Capability."
            ),
        })

    requirement_rows = {
        str(row.get("requirement_id")): row
        for row in semantics.get("requirements", [])
        if isinstance(row, dict) and str(row.get("requirement_id") or "").strip()
    }
    active_delivery = {
        rid for rid, row in requirement_rows.items()
        if str(row.get("status") or "active").casefold() == "active"
        and row.get("delivery_relevant") is True
    }
    grouped = {rid for capability in capabilities for rid in capability["requirement_ids"]}
    ungrouped = [
        {"requirement_id": rid, "reason": "Not assigned by the current published Capability baseline."}
        for rid in sorted(active_delivery - grouped)
    ]
    membership: dict[str, set[str]] = {}
    for capability in capabilities:
        for requirement_id in capability["requirement_ids"]:
            membership.setdefault(requirement_id, set()).add(capability["capability_id"])
    rationales = {
        requirement_id: "Preserved multi-membership from the current published Capability baseline."
        for requirement_id, owners in membership.items() if len(owners) > 1
    }
    mapping_status = (
        "complete" if known_blocks and known_blocks.issubset(by_block)
        else "partial" if by_block else "missing"
    )
    return {
        "schema_version": CANDIDATE_SCHEMA,
        "analysis_identity_sha256": analysis_identity_sha256,
        "candidate_kind": "incumbent",
        "incumbent_source_mapping": mapping_status,
        "incumbent_stable_ids": stable_ids,
        "capabilities": capabilities,
        "ungrouped_requirements": ungrouped,
        "multi_membership_rationales": rationales,
        "source_accounting": source_accounting,
        "questions": [],
        "generation_notes": [
            "This candidate is the frozen current published Capability baseline, projected for comparison only.",
            "New candidate generation did not receive this projection as input.",
        ],
    }


def _prepare_incumbent(root: Path, run_dir: Path, analysis_dir: Path, analysis_sha: str) -> dict[str, Any]:
    """Capture a valid formal Capability file without making it a generation input."""
    formal_path = root / FORMAL_CAPABILITIES
    try:
        formal = load_json(formal_path, {}) if formal_path.is_file() else {}
    except (OSError, UnicodeError, json.JSONDecodeError):
        return {"incumbent_present": False, "incumbent_rejected": ["incumbent_unreadable"]}
    if formal.get("schema_version") != "newrouge.capabilities.v1" or not isinstance(formal.get("capabilities"), list) or not formal["capabilities"]:
        return {"incumbent_present": False}
    # A legacy/partial derived file with no source ownership is not a safe
    # comparison baseline. Treat it as absent so old three-candidate runs keep
    # their original review identity and evidence contract.
    if not any(isinstance(row, dict) and row.get("source_block_ids") for row in formal["capabilities"]):
        return {"incumbent_present": False, "incumbent_rejected": ["incumbent_source_mapping_missing"]}
    ledger = load_json(analysis_dir / "source-blocks.v1.json", {})
    semantics = load_json(analysis_dir / "semantic-requirements.v1.json", {})
    try:
        candidate = _build_incumbent_candidate(formal, ledger, semantics, analysis_sha)
    except (KeyError, TypeError, ValueError):
        return {"incumbent_present": False, "incumbent_rejected": ["incumbent_projection_failed"]}
    errors = validate_candidate(candidate, ledger, semantics, analysis_sha)
    if errors:
        return {"incumbent_present": False, "incumbent_rejected": errors}
    snapshot = run_dir / "incumbent/current-capabilities.v1.json"
    snapshot.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(formal_path, snapshot)
    candidate_path = run_dir / "candidates/__incumbent__.json"
    candidate_path.parent.mkdir(parents=True, exist_ok=True)
    atomic_json(candidate_path, candidate)
    return {
        "incumbent_present": True,
        "incumbent_path": relative(root, snapshot),
        "incumbent_sha256": file_sha(snapshot),
        "incumbent_candidate_path": relative(root, candidate_path),
        "incumbent_candidate_sha256": file_sha(candidate_path),
    }


def prepare(
    root: Path,
    *,
    run_id: str,
    task_ids: list[str],
    allow_unready: bool,
    source_manifest: Path,
    ledger: Path,
    semantics: Path,
    model_batch_char_budget: int,
    candidate_retry_limit: int,
    review_retry_limit: int,
    candidate_budget_sec: int,
    synthesis_budget_sec: int = 1200,
    total_budget_sec: int,
    request_limit: int,
) -> dict[str, Any]:
    run_dir = _run_dir(root, run_id)
    run_dir.mkdir(parents=True, exist_ok=True)
    if (run_dir / "run.json").is_file():
        raise ValueError("Capability run already exists; resume its incomplete stage or use a new run ID")
    from _planning_scope import round_scope
    scope = round_scope(root, task_ids, ledger, semantics)
    readiness = _readiness_summary(root, task_ids, allow_unready=allow_unready, scope=scope)
    analysis_dir = run_dir / "analysis-input"
    index = build_blinded_analysis_bundle(
        root,
        analysis_dir,
        source_manifest_path=source_manifest,
        ledger_path=ledger,
        semantics_path=semantics,
        task_view_paths=[root / value for value in TASK_VIEWS],
        readiness_summary=readiness,
        model_batch_char_budget=model_batch_char_budget,
        repository_identity=_repository_identity(root),
    )
    # Persist the number of auxiliary task-view chunks alongside source
    # batches.  The isolated runner may retry each chunk, so this is part of
    # the frozen request-budget input rather than a best-effort estimate.
    from _capability_input_integrity import task_view_payload_chunks
    # Keep prepare accounting byte-for-byte aligned with the isolated runners.
    # A different default here can reserve phantom requests at chunk boundaries.
    task_view_chunk_count = len(task_view_payload_chunks(run_dir))
    state = {
        "schema_version": RUN_SCHEMA,
        "run_id": run_id,
        "phase": "prepared",
        "created_at_utc": now(),
        "formal_ready": readiness["formal_ready"],
        "analysis_identity_sha256": index["analysis_identity_sha256"],
        "analysis_index_path": relative(root, analysis_dir / "analysis-index.json"),
        "task_scope": [str(value) for value in task_ids],
        "candidate_attempts": {},
        "review_attempts": [],
        "alignment_attempts": [],
        "selected_candidate": None,
        "final_candidate_path": None,
        "budget": {
            "candidate_retry_limit": int(candidate_retry_limit),
            "candidate_batch_retry_limit": 2,
            "review_retry_limit": int(review_retry_limit),
            "alignment_retry_limit": 1,
            "candidate_budget_sec": int(candidate_budget_sec),
            "synthesis_budget_sec": int(synthesis_budget_sec),
            "total_budget_sec": int(total_budget_sec),
            "request_limit": int(request_limit),
            "activity_sec": 0.0,
            "runner_invocations": 0,
            "model_requests_observed": 0,
            "request_count_complete": True,
            "candidate_activity_sec": {},
            "review_activity_sec": 0.0,
        },
        "model_batch_count": int((index.get("model_batch_index") or {}).get("batch_count") or 0),
        "task_view_chunk_count": task_view_chunk_count,
        "applied": False,
    }
    state.update(_prepare_incumbent(root, run_dir, analysis_dir, state["analysis_identity_sha256"]))
    atomic_json(run_dir / "run.json", state)
    return state


CANDIDATE_PROMPT = """You are producing one independent cumulative Capability proposal for a game repository.

Use the complete prepared analysis-input. The runner sends authoritative Source Block raw text and reviewed Requirements in ordered batches from analysis-input/model-batches. Each batch analysis is an independent fresh request; no batch may rely on a previous response and no block may be truncated. Synthesis receives bounded batch analyses in one request or ordered cumulative stages, each with the complete prior draft and non-source workspace context. Sanitized task views and readiness context are also part of the allowed input. Do not infer or search for any prior Capability answer. Preserve any capability/module organization written in the authoritative GDD itself; that source organization is evidence, not a derived answer to hide.

The prepared workspace may include capability-reference.v1.json. It is an optional cross-project diagnostic only, never a template, authority, target shape, or ID source. Do not copy its count, titles, membership, or boundaries. Start from current user-visible outcomes and end-to-end journey handoffs, then use current Source Blocks and Requirements as authoritative. Split when there is a distinct user outcome, owner, lifecycle, or independently reviewable journey handoff; merge when several requirements are only implementation steps of one outcome. Do not optimize for a fixed Capability count, historical count, Requirement count, or symmetry. Avoid oversized buckets that combine unrelated lifecycle, runtime, persistence, UI, or governance responsibilities, and avoid one-Requirement atoms unless that Requirement has a genuinely independent outcome or boundary. A Capability should normally represent one cohesive responsibility that a human can understand and that MVG can use as a meaningful journey stage or handoff. Explain any use of the diagnostic and all major split/merge decisions in generation_notes.

Return JSON only with schema_version = "newrouge.capability-candidate.v1".
Required top-level fields:
- schema_version
- analysis_identity_sha256 (copy from analysis-input/analysis-index.json)
- capabilities
- ungrouped_requirements
- multi_membership_rationales (array of {requirement_id, rationale} objects; include one for each Requirement assigned to multiple capabilities)
- source_accounting
- questions
- generation_notes

Each capability needs temporary capability_id beginning TMP-CAP-, title, description, boundary_rationale, requirement_ids, and source_block_ids. In the structured response, source_block_ids use the zero-based string indexes from SOURCE_ACCOUNTING_INDEX; the local runner restores authoritative Block IDs before validation and publication.
source_accounting is an object keyed by the zero-based string index in SOURCE_ACCOUNTING_INDEX. Include every index exactly once; its value contains disposition, capability_ids, and rationale. The index maps to the exact authoritative Source Block ID.
Every active delivery-relevant Requirement must either belong to one or more capabilities or appear in ungrouped_requirements with a reason.
If a Requirement belongs to multiple capabilities, add a multi_membership_rationales row with its exact Requirement ID and a non-empty rationale.
Do not modify or invent Requirements, Tasks, Acceptance, contracts, or source text. Report upstream gaps in questions instead.

Mandatory completion procedure (do this before writing the final JSON):
1. Copy the complete active delivery-relevant Requirement ID set from semantic-requirements.v1.json into a private checklist.
2. Assign each checklist ID to a capability, or put it in ungrouped_requirements with a concrete reason. Never drop an ID because it appears difficult, redundant, or UI-related.
3. Compare the checklist against the union of every capability.requirement_ids and every ungrouped_requirements entry; repeat until the difference is empty.
4. Perform the same exact-once comparison for source_accounting.block_id against source-blocks.v1.json. The final answer is invalid if either comparison is incomplete or duplicated.
"""


def candidate_output_schema(ledger: dict[str, Any], semantics: dict[str, Any]) -> dict[str, Any]:
    """Build the structural candidate schema from the prepared authority.

    JSON Schema cannot prove cross-capability set equality, so validate_candidate
    remains authoritative for semantic checks. Required object keys force one
    accounting entry for every authoritative Source Block ID.
    """
    block_ids = sorted({str(row.get("block_id")) for row in ledger.get("blocks", [])
                       if isinstance(row, dict) and str(row.get("block_id") or "").strip()})
    requirement_ids = sorted({str(row.get("requirement_id")) for row in semantics.get("requirements", [])
                              if isinstance(row, dict) and str(row.get("requirement_id") or "").strip()})
    string_array = {"type": "array", "items": {"type": "string"}}
    requirement_ref = {"$ref": "#/$defs/requirementId"}
    block_ref = {"$ref": "#/$defs/sourceBlockId"}
    capability = {
        "type": "object", "additionalProperties": False,
        "required": ["capability_id", "title", "description", "boundary_rationale",
                      "requirement_ids", "source_block_ids"],
        "properties": {
            "capability_id": {"type": "string"},
            "title": {"type": "string"},
            "description": {"type": "string"},
            "boundary_rationale": {"type": "string"},
            "requirement_ids": {"type": "array", "items": requirement_ref},
            "source_block_ids": {"type": "array", "items": block_ref},
        },
    }
    accounting_row = {
        "type": "object", "additionalProperties": False,
        "required": ["disposition", "capability_ids", "rationale"],
        "properties": {
            "disposition": {"type": "string"},
            "capability_ids": string_array,
            "rationale": {"type": "string"},
        },
    }
    return {
        "type": "object", "additionalProperties": False,
        "required": ["schema_version", "analysis_identity_sha256", "capabilities",
                      "ungrouped_requirements", "multi_membership_rationales",
                      "source_accounting", "questions", "generation_notes"],
        "properties": {
            "schema_version": {"type": "string", "enum": [CANDIDATE_SCHEMA]},
            "analysis_identity_sha256": {"type": "string"},
            "capabilities": {"type": "array", "items": capability},
            "ungrouped_requirements": {"type": "array", "items": {
                "type": "object", "additionalProperties": False,
                "required": ["requirement_id", "reason"],
                "properties": {"requirement_id": requirement_ref,
                               "reason": {"type": "string"}},
            }},
            "multi_membership_rationales": {"type": "array", "items": {
                "type": "object", "additionalProperties": False,
                "required": ["requirement_id", "rationale"],
                "properties": {"requirement_id": requirement_ref,
                               "rationale": {"type": "string"}},
            }},
            "source_accounting": {"type": "object",
                "properties": {str(index): {"$ref": "#/$defs/accountingRow"}
                               for index, _block_id in enumerate(block_ids)},
                "required": [str(index) for index, _block_id in enumerate(block_ids)],
                "additionalProperties": False},
            "questions": string_array,
            "generation_notes": string_array,
        },
        "$defs": {"accountingRow": accounting_row,
                   "requirementId": {"type": "string", "enum": requirement_ids},
                   "sourceBlockId": {"type": "string", "enum": [str(index) for index in range(len(block_ids))]}},
    }


def normalize_candidate_output(candidate: dict[str, Any], ledger: dict[str, Any]) -> dict[str, Any]:
    """Convert strict-schema transport objects into stable candidate fields."""
    result = deepcopy(candidate)
    accounting = result.get("source_accounting")
    block_ids = sorted({str(row.get("block_id")) for row in ledger.get("blocks", [])
                       if isinstance(row, dict) and str(row.get("block_id") or "").strip()})
    for capability in result.get("capabilities", []):
        if not isinstance(capability, dict) or not isinstance(capability.get("source_block_ids"), list):
            continue
        source_indexes = capability["source_block_ids"]
        if any(not str(index).isdigit() or int(index) >= len(block_ids) for index in source_indexes):
            raise ValueError("capability_source_block_index_invalid")
        capability["source_block_ids"] = [block_ids[int(index)] for index in source_indexes]
    if isinstance(accounting, dict):
        expected_keys = {str(index) for index in range(len(block_ids))}
        if set(accounting) != expected_keys:
            raise ValueError("source_accounting_index_coverage_mismatch")
        result["source_accounting"] = [
            {"block_id": block_ids[index], **accounting[str(index)]}
            for index in range(len(block_ids))
        ]
    rows = result.get("multi_membership_rationales")
    if not isinstance(rows, list):
        return result
    rationales: dict[str, str] = {}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("multi_membership_rationales_invalid_row")
        requirement_id = str(row.get("requirement_id") or "").strip()
        rationale = str(row.get("rationale") or "").strip()
        if not requirement_id or not rationale or requirement_id in rationales:
            raise ValueError("multi_membership_rationales_invalid_or_duplicate")
        rationales[requirement_id] = rationale
    result["multi_membership_rationales"] = rationales
    return result


REVIEW_PROMPT = """You are the independent Capability proposal reviewer.

Read the complete analysis-input/ and all candidate files under candidates/. Candidate names are anonymous A/B/C and reveal no generation order. Reject structurally invalid or source-unfaithful options rather than averaging them. Select one complete candidate; do not merge the three by default. Evaluate candidates in this order: (1) user-visible outcomes and coherent end-to-end journey stages, (2) clear ownership, lifecycle, and handoff boundaries, (3) source/Requirement fidelity and complete accounting, and (4) human/MVG navigation cost. Requirement density, historical similarity, and raw Capability count are diagnostics only and must never be used as an optimization target or tie-breaker. Penalize both oversized mixed-responsibility buckets and fragmented one-Requirement atoms without independent outcomes. The selected candidate must be explainable for a new project whose domain and scale differ from this repository.

Return JSON only with schema_version = "newrouge.capability-review.v2" and:
- selected: "A" | "B" | "C" | null
- status: "selected" | "no_valid_winner"
- source_fidelity_findings
- cohesion_findings
- boundary_findings
- multi_membership_findings
- navigation_findings
- tradeoffs
- evidence_refs
- corrections (empty unless a small explicit correction is required)
- rationale

All five findings fields must be arrays; use [] when there are no findings in that category. Provide nonempty comparative tradeoffs and a concrete selection/no-winner rationale. evidence_refs must be resolvable identifiers, preferably exact prepared file paths (analysis-input/... or candidates/A.json, B.json, C.json) without prose. Standalone Source Block/Requirement IDs are also supported. A ledger/semantic/model-batch file may qualify IDs as "file#ID" or "file: ID, ID" only when every ID belongs to that file. Put explanations in findings/rationale, not in the reference string. Include authoritative source/ledger/Requirement evidence, not only candidate refs. The same rules apply to correction evidence_refs.

If corrections are needed, use at most 12 JSON-Pointer operations. Each item must contain op (add|replace|remove), path, reason, evidence_refs, and value when required. Corrections apply only to the selected candidate; never change schema_version, analysis_identity_sha256, capability_id, add/remove an entire Capability, or merge candidates into a fourth design.
"""

REVIEW_PROMPT_WITH_INCUMBENT = REVIEW_PROMPT.replace(
    "Candidate names are anonymous A/B/C and reveal no generation order.",
    "A/B/C are independent new proposals and reveal no generation order. When candidates/D.json is present, D is the current published Capability baseline, not a new proposal. Compare it explicitly with A/B/C and allow D to win; never assume a newly generated proposal is better merely because it is new. If D is absent, use the original three-proposal review and select only A/B/C.",
).replace(
    '- selected: "A" | "B" | "C" | null',
    '- selected: "A" | "B" | "C" | "D" | null',
).replace(
    'candidates/A.json, B.json, C.json',
    'candidates/A.json, B.json, C.json, D.json',
)

ALIGNMENT_PROMPT = """You are the Capability identity alignment reviewer.
Return JSON only with one top-level field `decisions`, containing exactly the
same candidate and historical rows as alignment-preview.json. Decide each
temporary Capability as add, reuse, rename, split, or merge, and each old
stable Capability as retain or retire. Use requirement membership, title,
description, and boundary rationale as evidence. Reuse/rename must point to
an existing stable ID; add must use a new stable CAP-* ID. Every decision must
set resolved=true and include a concrete reason. Do not change Capability
content or invent requirements. Stable IDs across all candidate decisions
must be unique. Historical IDs must each appear exactly once as retain or
retire. A historical ID mapped by a candidate cannot also appear in a
historical disposition. For split/merge, use one existing stable ID as the
surviving anchor when applicable and retire every superseded historical ID;
never retain an ID unless a candidate maps to it or preserves its distinct
requirement membership. The decisions array MUST contain every row from
BASE_ALIGNMENT, including every candidate_id=null historical row; omitting
historical rows is invalid even when all candidate rows are present.
"""


def validate_candidate(candidate: dict[str, Any], ledger: dict[str, Any], semantics: dict[str, Any], analysis_sha: str) -> list[str]:
    errors: list[str] = []
    if candidate.get("schema_version") != CANDIDATE_SCHEMA:
        errors.append("invalid_candidate_schema")
    if candidate.get("analysis_identity_sha256") != analysis_sha:
        errors.append("analysis_identity_mismatch")
    blocks = {
        str(row.get("block_id"))
        for row in ledger.get("blocks", [])
        if isinstance(row, dict) and str(row.get("block_id") or "").strip()
    }
    requirements = {
        str(row.get("requirement_id")): row
        for row in semantics.get("requirements", [])
        if isinstance(row, dict) and str(row.get("requirement_id") or "").strip()
    }
    active_delivery = {
        rid for rid, row in requirements.items()
        if str(row.get("status") or "active").casefold() == "active"
        and row.get("delivery_relevant") is True
    }

    capabilities = candidate.get("capabilities")
    if not isinstance(capabilities, list):
        return errors + ["capabilities_not_array"]
    cap_ids: set[str] = set()
    membership: dict[str, set[str]] = {}
    for cap in capabilities:
        if not isinstance(cap, dict):
            errors.append("invalid_capability_row")
            continue
        cid = str(cap.get("capability_id") or "").strip()
        if not cid.startswith("TMP-CAP-") or cid in cap_ids:
            errors.append(f"invalid_or_duplicate_capability_id:{cid}")
        cap_ids.add(cid)
        if not str(cap.get("title") or "").strip() or not str(cap.get("boundary_rationale") or "").strip():
            errors.append(f"capability_missing_text:{cid}")
        reqs = [str(value) for value in cap.get("requirement_ids", [])]
        if not reqs:
            errors.append(f"capability_missing_requirements:{cid}")
        for rid in reqs:
            if rid not in requirements:
                errors.append(f"unknown_requirement:{rid}")
            membership.setdefault(rid, set()).add(cid)
        for block_id in cap.get("source_block_ids", []):
            if str(block_id) not in blocks:
                errors.append(f"unknown_source_block:{block_id}")

    accounting = candidate.get("source_accounting")
    if not isinstance(accounting, list):
        errors.append("source_accounting_not_array")
        accounting = []
    accounted = [str(row.get("block_id")) for row in accounting if isinstance(row, dict)]
    if set(accounted) != blocks or len(accounted) != len(blocks):
        errors.append("source_accounting_incomplete_or_duplicate")

    ungrouped_rows = candidate.get("ungrouped_requirements")
    if not isinstance(ungrouped_rows, list):
        errors.append("ungrouped_requirements_not_array")
        ungrouped_rows = []
    ungrouped = set()
    for row in ungrouped_rows:
        if not isinstance(row, dict):
            errors.append("invalid_ungrouped_requirement")
            continue
        rid = str(row.get("requirement_id") or "")
        if rid not in requirements:
            errors.append(f"unknown_ungrouped_requirement:{rid}")
        if not str(row.get("reason") or "").strip():
            errors.append(f"ungrouped_reason_missing:{rid}")
        ungrouped.add(rid)
    missing = sorted(active_delivery - set(membership) - ungrouped)
    if missing:
        errors.append("delivery_requirements_unaccounted:" + ",".join(missing))
    overlap = sorted(set(membership) & ungrouped)
    if overlap:
        errors.append("requirement_both_grouped_and_ungrouped:" + ",".join(overlap))
    rationales = candidate.get("multi_membership_rationales")
    if not isinstance(rationales, dict):
        rationales = {}
    for rid, values in membership.items():
        if len(values) > 1 and not str(rationales.get(rid) or "").strip():
            errors.append(f"multi_membership_rationale_missing:{rid}")
    return sorted(set(errors))


def _candidate_retry_coverage_details(
    errors: list[str], ledger: dict[str, Any], candidate: dict[str, Any] | None,
) -> list[str]:
    """Expand aggregate validation failures into exact repair targets."""
    if not isinstance(candidate, dict):
        return []
    details: list[str] = []
    if "source_accounting_incomplete_or_duplicate" in errors:
        expected = {
            str(row.get("block_id")) for row in ledger.get("blocks", [])
            if isinstance(row, dict) and str(row.get("block_id") or "").strip()
        }
        actual_rows = candidate.get("source_accounting")
        actual = {
            str(row.get("block_id")) for row in actual_rows
            if isinstance(row, dict) and str(row.get("block_id") or "").strip()
        } if isinstance(actual_rows, list) else set()
        missing = sorted(expected - actual)
        duplicates: list[str] = []
        if isinstance(actual_rows, list):
            seen: set[str] = set()
            for row in actual_rows:
                if not isinstance(row, dict):
                    continue
                block_id = str(row.get("block_id") or "").strip()
                if block_id in seen and block_id:
                    duplicates.append(block_id)
                seen.add(block_id)
        if missing:
            details.append("Missing source_accounting.block_id values (include each exactly once): "
                           + ",".join(missing))
        if duplicates:
            details.append("Duplicate source_accounting.block_id values (retain one row each): "
                           + ",".join(sorted(set(duplicates))))
    for error in errors:
        if error.startswith("multi_membership_rationale_missing:"):
            details.append("Add non-empty multi_membership_rationales entries for: "
                           + error.split(":", 1)[1])
    unknown = [error.split(":", 1)[1] for error in errors
               if error.startswith("unknown_requirement:")]
    if unknown:
        details.append("Replace unknown requirement IDs with the exact authoritative IDs: "
                       + ",".join(unknown))
    return details


def _copy_analysis(run_dir: Path, workspace: Path) -> None:
    target = workspace / "analysis-input"
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(run_dir / "analysis-input", target)


def _budget(state: dict[str, Any]) -> dict[str, Any]:
    value = state.get("budget")
    if not isinstance(value, dict):
        raise ValueError("Capability planning budget state is missing")
    return value


def _candidate_record(state: dict[str, Any], label: str) -> dict[str, Any]:
    records = state.setdefault("candidate_attempts", {})
    row = records.get(label)
    if not isinstance(row, dict) or "attempts" not in row:
        row = {"attempts": [], "valid_attempt": None, "final_meta": None}
        records[label] = row
    return row


def _candidate_retry_mode(errors: list[str]) -> str:
    """Choose whether a failed candidate can be repaired from its parsed JSON.

    Transport, parsing, and model-identity failures do not establish a trustworthy
    candidate artifact. Deterministic schema/accounting failures do, so the next
    isolated session may use that artifact as a narrowly scoped repair seed.
    """
    clean_markers = (
        "runner_or_output_failure:",
        "analysis_identity_mismatch",
        "actual_model_identity_missing",
        "actual_model_mismatch:",
    )
    if any(any(str(error).startswith(marker) for marker in clean_markers) for error in errors):
        return "clean"
    return "repair"


def _classify_runner_error(errors: list[str]) -> str | None:
    """Return a stable machine category without replacing human diagnostics."""
    text = " ".join(str(value) for value in errors).casefold()
    if 'synthesis-time budget exhausted' in text:
        return 'runner_synthesis_timeout'
    if "runner_input_too_large" in text:
        return "runner_input_too_large"
    if "runner_context_budget_exceeded" in text:
        return "runner_context_budget_exceeded"
    if "timed out" in text or "timeout" in text:
        return "runner_timeout"
    if "not valid json" in text or "invalid_json" in text:
        return "invalid_model_json"
    if "actual_model_identity_missing" in text:
        return "model_identity_missing"
    if "actual_model_mismatch" in text:
        return "model_identity_mismatch"
    if any(str(value).startswith("runner_or_output_failure:") for value in errors):
        return "runner_transport_or_output"
    return None


def _latest_candidate_attempt_path(run_dir: Path, label: str, attempts: list[dict[str, Any]]) -> Path | None:
    """Return the most recent parsed candidate artifact for a failed attempt."""
    for row in reversed(attempts):
        attempt_no = row.get("attempt")
        if isinstance(attempt_no, int):
            path = run_dir / "candidates" / "attempts" / f"{label}-attempt-{attempt_no}.json"
            if path.is_file():
                return path
    return None


def _estimated_requests(state: dict[str, Any], runner_info: dict[str, Any], *, label: str | None = None) -> int | None:
    if runner_info.get("request_accounting") != "exact_per_runner_invocation":
        return None
    # One invocation-level reservation. Batched runners receive the remaining
    # allowance and enforce it immediately before every transport dispatch.
    return 1


def _attempt_request_allowance(
    state: dict[str, Any], runner_info: dict[str, Any], *, max_requests: int | None = None,
) -> int | None:
    if runner_info.get("request_accounting") != "exact_per_runner_invocation":
        return None
    # A runner without the per-dispatch budget contract cannot safely spend
    # the whole remaining allowance. Reserve one invocation conservatively;
    # an unknown outcome remains reserved after interruption.
    if runner_info.get("supports_request_budget") is not True:
        budget = _budget(state)
        remaining = int(budget["request_limit"]) - int(budget.get("model_requests_observed") or 0) \
            - int(budget.get("model_requests_reserved") or 0)
        if remaining < 1:
            raise ValueError(
                f"Capability planning model request budget exhausted: "
                f"{budget.get('model_requests_observed', 0)}+{budget.get('model_requests_reserved', 0)}"
                f">={budget['request_limit']}"
            )
        return 1
    budget = _budget(state)
    remaining = int(budget["request_limit"]) - int(budget.get("model_requests_observed") or 0) \
        - int(budget.get("model_requests_reserved") or 0)
    if remaining < 1:
        raise ValueError(
            f"Capability planning model request budget exhausted: "
            f"{budget.get('model_requests_observed', 0)}+{budget.get('model_requests_reserved', 0)}"
            f">={budget['request_limit']}"
        )
    return min(remaining, max_requests) if max_requests is not None else remaining


def _remaining_attempt_budget(
    state: dict[str, Any],
    *,
    label: str | None,
    timeout_sec: int,
    runner_info: dict[str, Any],
    synthesis_timeout_sec: int = 0,
) -> int:
    budget = _budget(state)
    total_remaining = (float(budget["total_budget_sec"]) - float(budget.get("activity_sec") or 0.0)
        - float(budget.get("activity_reserved_sec") or 0.0))
    if total_remaining <= 0:
        raise ValueError("Capability planning total active-time budget exhausted")
    remaining = total_remaining
    if label is not None:
        by_candidate = budget.setdefault("candidate_activity_sec", {})
        candidate_remaining = (float(budget["candidate_budget_sec"]) + float(synthesis_timeout_sec) - float(by_candidate.get(label) or 0.0)
            - float((budget.get("candidate_reserved_sec") or {}).get(label) or 0.0))
        if candidate_remaining <= 0:
            raise ValueError(f"{label} active-time budget exhausted")
        remaining = min(remaining, candidate_remaining)
    _attempt_request_allowance(state, runner_info)
    if int(remaining) < 1 or int(timeout_sec) < 1:
        raise ValueError("Capability planning active-time budget cannot fund another invocation")
    return min(int(timeout_sec) + int(synthesis_timeout_sec), int(remaining))


def _record_runner_activity(
    state: dict[str, Any],
    *,
    label: str | None,
    elapsed_sec: float,
    receipt: dict[str, Any] | None,
    activity_key: str | None = None,
    request_count: int | None = None,
) -> None:
    budget = _budget(state)
    budget["activity_sec"] = float(budget.get("activity_sec") or 0.0) + float(elapsed_sec)
    if label is not None:
        by_candidate = budget.setdefault("candidate_activity_sec", {})
        by_candidate[label] = float(by_candidate.get(label) or 0.0) + float(elapsed_sec)
    else:
        key = f"{activity_key or 'review'}_activity_sec"
        budget[key] = float(budget.get(key) or 0.0) + float(elapsed_sec)
    if request_count is not None:
        budget["model_requests_observed"] = int(budget.get("model_requests_observed") or 0) + max(0, request_count)
    elif isinstance(receipt, dict) and receipt.get("request_count_observable") is True:
        budget["model_requests_observed"] = (
            int(budget.get("model_requests_observed") or 0)
            + int(receipt.get("model_request_count") or 0)
        )
    else:
        budget["request_count_complete"] = False


def _begin_attempt(run_path: Path, state: dict[str, Any], attempts: list[dict[str, Any]],
                   *, label: str | None, timeout_sec: int, runner_info: dict[str, Any],
                   metadata: dict[str, Any] | None = None,
                   activity_key: str | None = None,
                   request_reservation: int | None = None) -> dict[str, Any]:
    """Reserve before starting: process loss cannot erase an invocation or its cap."""
    reserved = float(timeout_sec)
    requests = request_reservation if request_reservation is not None else _estimated_requests(state, runner_info, label=label)
    row = {"attempt": len(attempts) + 1, "status": "running", "started_at_utc": now(),
        "reserved_active_sec": reserved, "reserved_requests": requests,
        "candidate": label, "runner_contract_model": runner_info.get("model")}
    if activity_key:
        row["activity_key"] = activity_key
    row.update(metadata or {})
    attempts.append(row)
    budget = _budget(state)
    budget["activity_reserved_sec"] = float(budget.get("activity_reserved_sec") or 0.0) + reserved
    if label is not None:
        by_candidate = budget.setdefault("candidate_reserved_sec", {})
        by_candidate[label] = float(by_candidate.get(label) or 0.0) + reserved
    budget["model_requests_reserved"] = int(budget.get("model_requests_reserved") or 0) + int(requests or 0)
    budget["runner_invocations"] = int(budget.get("runner_invocations") or 0) + 1
    atomic_json(run_path, state)
    return row


def _finish_attempt(state: dict[str, Any], row: dict[str, Any], *, elapsed_sec: float,
                    receipt: dict[str, Any] | None, request_count: int | None = None) -> None:
    budget = _budget(state)
    reserved = float(row["reserved_active_sec"])
    budget["activity_reserved_sec"] = max(0.0, float(budget.get("activity_reserved_sec") or 0.0) - reserved)
    label = row.get("candidate")
    if label is not None:
        by_candidate = budget.setdefault("candidate_reserved_sec", {})
        by_candidate[label] = max(0.0, float(by_candidate.get(label) or 0.0) - reserved)
    if request_count is not None or (isinstance(receipt, dict) and receipt.get("request_count_observable") is True):
        budget["model_requests_reserved"] = max(0, int(budget.get("model_requests_reserved") or 0) - int(row.get("reserved_requests") or 0))
    else:
        # No receipt means the child may have dispatched one or more requests.
        # Keep the reservation outstanding: it is the conservative cap for an
        # unobservable dispatch, not an observed request count.
        budget["request_count_complete"] = False
    # A killed/hung child can outlive the runner timeout while process-tree
    # cleanup completes. Never charge wall-clock cleanup time against the
    # persisted active-time budget; the reservation is the authoritative cap.
    accounted = min(max(0.0, float(elapsed_sec)), reserved)
    _record_runner_activity(state, label=label, elapsed_sec=accounted, receipt=receipt,
                            activity_key=row.get("activity_key"), request_count=request_count)
    row.update(finished_at_utc=now(), elapsed_active_sec=accounted, reservation_settled=True)


def _runner_request_count(workspace: Path, receipt: dict[str, Any] | None,
                          runner_info: dict[str, Any],
                          request_budget: int | None = None) -> int | None:
    if runner_info.get("supports_request_budget") is True:
        report = load_json(workspace / REPORT_NAME, None)
        if (isinstance(report, dict)
                and report.get("request_count_complete") is True
                and isinstance(report.get("model_request_count"), int)):
            count = int(report["model_request_count"])
            if count >= 0 and (request_budget is None or count <= request_budget):
                return count
    if isinstance(receipt, dict) and receipt.get("request_count_observable") is True:
        return max(0, int(receipt.get("model_request_count") or 0))
    return None


def _recover_interrupted_attempts(run_path: Path, state: dict[str, Any]) -> None:
    attempts = list(state.get("review_attempts") or [])
    attempts.extend(a for r in (state.get("candidate_attempts") or {}).values() for a in r.get("attempts", []))
    attempts.extend(state.get("alignment_attempts") or [])
    changed = False
    for row in attempts:
        if row.get("status") == "running":
            runner = state.get("runner") if isinstance(state.get("runner"), dict) else {}
            workspace = row.get("request_budget_report_workspace")
            if runner.get("supports_request_budget") is True and workspace:
                report = load_json(Path(workspace) / "runner-input-integrity.json", None)
                if isinstance(report, dict) and report.get("request_count_complete") is True:
                    count = int(report.get("model_request_count") or 0)
                    reserved = int(row.get("reserved_requests") or 0)
                    if 0 <= count <= reserved:
                        budget = _budget(state)
                        budget["model_requests_reserved"] = max(0,
                            int(budget.get("model_requests_reserved") or 0) - reserved)
                        budget["model_requests_observed"] = int(
                            budget.get("model_requests_observed") or 0) + count
                        row["settled_request_count"] = count
                        row["request_count_recovered_from_runner_report"] = True
                    else:
                        _budget(state)["request_count_complete"] = False
                else:
                    _budget(state)["request_count_complete"] = False
            else:
                _budget(state)["request_count_complete"] = False
            row.update(status="interrupted", error="process_lost_before_settlement",
                reservation_note="Unknown active time remains reserved; it is not observed cost or paused wall time.")
            changed = True
    if changed:
        atomic_json(run_path, state)


def _valid_candidate_reusable(
    run_dir: Path,
    state: dict[str, Any],
    label: str,
    *,
    prompt_sha: str,
    runner_info: dict[str, Any],
) -> bool:
    record = _candidate_record(state, label)
    meta = record.get("final_meta")
    path = run_dir / "candidates" / f"{label}.json"
    return (
        isinstance(meta, dict)
        and not meta.get("validation_errors")
        and meta.get("analysis_identity_sha256") == state.get("analysis_identity_sha256")
        and meta.get("prompt_sha256") == prompt_sha
        and meta.get("runner_contract_model") == runner_info.get("model")
        and path.is_file()
        and meta.get("output_sha256") == file_sha(path)
    )


def _preflight_model_input(run_path: Path, state: dict, *, runner: Path, runner_info: dict,
                           workspace: Path, prompt_path: Path, output: Path, stage: str,
                           output_schema: Path | None = None) -> None:
    """Deterministic input errors spend no model attempt or activity reservation."""
    if runner_info.get('supports_input_preflight') is not True:
        return
    prefix = [sys.executable, str(runner)] if runner.suffix.lower() == '.py' else [str(runner)]
    command = [*prefix, '--preflight', '--workspace', str(workspace),
        '--prompt-file', str(prompt_path), '--output', str(output)]
    if output_schema is not None:
        command.extend(['--output-schema', str(output_schema)])
    result = subprocess.run(command,
        capture_output=True, text=True, encoding='utf-8', timeout=60)
    if result.returncode:
        detail = (result.stdout or result.stderr).strip()
        error_type = next((kind for kind in ('runner_input_too_large',
            'runner_context_budget_exceeded', 'capability_input_integrity_') if kind in detail), 'input_preflight_failed')
        state.update(phase=stage + '-blocked', error_type=error_type,
                     stop_reason='Capability input preflight failed: ' + detail)
        atomic_json(run_path, state)
        raise ValueError(state['stop_reason'])


def generate(root: Path, *, run_id: str, runner: Path, timeout_sec: int) -> dict[str, Any]:
    run_path, state = _load_run(root, run_id)
    _recover_interrupted_attempts(run_path, state)
    if state.get("formal_ready") is not True:
        raise ValueError("formal generation is blocked until the explicit Chapter 5 scope is ready")
    runner_info = inspect_isolated_runner(runner)
    if (int(state.get("model_batch_count") or 0)
            + int(state.get("task_view_chunk_count") or 0)) > 1 \
            and runner_info.get("supports_batched_session") is not True:
        raise ValueError(
            "formal Capability generation with multiple model batches requires "
            "supports_batched_session=true"
        )
    run_dir = run_path.parent
    prompt_sha = text_sha(CANDIDATE_PROMPT)
    state["runner"] = runner_info
    outputs = []
    blocked: list[str] = []
    max_attempts = 1 + int(_budget(state).get("candidate_retry_limit") or 0)
    budget = _budget(state)
    for index in range(1, 4):
        label = f"candidate-{index}"
        if _valid_candidate_reusable(
            run_dir, state, label, prompt_sha=prompt_sha, runner_info=runner_info
        ):
            outputs.append({"candidate": label, "valid": True, "reused": True, "errors": []})
            continue
        record = _candidate_record(state, label)
        attempts = record.setdefault("attempts", [])
        valid = False
        last_errors: list[str] = []
        while len(attempts) < max_attempts and not valid:
            attempt_no = len(attempts) + 1
            try:
                synthesis_budget_sec = (int(_budget(state).get("synthesis_budget_sec") or 1200)
                    if runner_info.get('supports_synthesis_budget') is True else 0)
                attempt_timeout = _remaining_attempt_budget(
                    state,
                    label=label,
                    timeout_sec=timeout_sec,
                    runner_info=runner_info,
                    synthesis_timeout_sec=synthesis_budget_sec,
                )
                synthesis_budget_sec = min(synthesis_budget_sec, max(0, attempt_timeout - 1))
            except ValueError as exc:
                last_errors = [str(exc)]
                break
            workspace = run_dir / "isolated-workspaces" / label / f"attempt-{attempt_no}"
            if workspace.exists():
                shutil.rmtree(workspace)
            workspace.mkdir(parents=True)
            _copy_analysis(run_dir, workspace)
            prompt_path = workspace / "prompt.txt"
            retry_guidance = ""
            retry_mode = "clean"
            repair_seed_path: Path | None = None
            repair_seed_sha256: str | None = None
            if attempts:
                previous = attempts[-1].get("validation_errors") or []
                if previous:
                    retry_mode = _candidate_retry_mode(previous)
                    if retry_mode == "repair":
                        repair_seed_path = _latest_candidate_attempt_path(run_dir, label, attempts)
                        if repair_seed_path is not None:
                            seed_target = workspace / "previous-candidate.json"
                            shutil.copyfile(repair_seed_path, seed_target)
                            repair_seed_sha256 = file_sha(seed_target)
                        else:
                            # A deterministic error without a durable parsed
                            # artifact cannot be repaired safely; start clean.
                            retry_mode = "clean"
                    missing = [
                        item.split(":", 1)[1]
                        for item in previous
                        if item.startswith("delivery_requirements_unaccounted:")
                    ]
                    missing_requirements = ",".join(missing)
                    repair_candidate = None
                    if repair_seed_path is not None and repair_seed_path.is_file():
                        try:
                            repair_candidate = load_json(repair_seed_path, None)
                        except (OSError, UnicodeError, json.JSONDecodeError):
                            repair_candidate = None
                    coverage_details = _candidate_retry_coverage_details(
                        previous,
                        load_json(run_dir / "analysis-input/source-blocks.v1.json", {}),
                        repair_candidate,
                    )
                    if retry_mode == "repair":
                        retry_guidance = (
                            "\n\nRETRY CORRECTION REQUIRED:\n"
                            "The previous candidate was rejected by deterministic validation. "
                            "Preserve all valid content, but correct every listed issue before returning JSON. "
                            "Do not omit any Requirement or Source Block while repairing.\n"
                        )
                    else:
                        retry_guidance = (
                            "\n\nRETRY CLEAN GENERATION REQUIRED:\n"
                            "The previous invocation did not establish a trustworthy candidate artifact. "
                            "Regenerate the complete candidate from analysis-input in this fresh session.\n"
                        )
                    retry_guidance += "\n".join(f"- {item}" for item in previous[:20]) + "\n"
                    if coverage_details:
                        retry_guidance += "\nEXACT COVERAGE REPAIR TARGETS:\n"
                        retry_guidance += "\n".join(f"- {item}" for item in coverage_details) + "\n"
                    if retry_mode == "repair" and repair_seed_path is not None:
                        retry_guidance += (
                            "A parsed copy of the previous candidate is available at "
                            "previous-candidate.json. Use it as the repair seed in this new isolated "
                            "session: preserve correct content and change only what is required by the "
                            "deterministic errors above. Return the complete candidate JSON to the "
                            "normal output path; do not change schema, analysis identity, or capability IDs.\n"
                        )
                    elif retry_mode == "clean":
                        retry_guidance += (
                            "This is a clean retry. Do not rely on any prior candidate output; regenerate "
                            "the complete candidate from analysis-input.\n"
                        )
                    if missing_requirements:
                        retry_guidance += (
                            "The following active delivery Requirement IDs were not covered. "
                            "You MUST assign each one exactly once before returning JSON: "
                            + missing_requirements + "\n"
                        )
            prompt_path.write_text(CANDIDATE_PROMPT + retry_guidance, encoding="utf-8", newline="\n")
            output = workspace / "candidate.json"
            schema_path = workspace / "candidate-schema.json"
            ledger = load_json(workspace / "analysis-input/source-blocks.v1.json", {})
            semantics = load_json(workspace / "analysis-input/semantic-requirements.v1.json", {})
            atomic_json(schema_path, candidate_output_schema(ledger, semantics))
            _preflight_model_input(run_path, state, runner=runner, runner_info=runner_info,
                workspace=workspace, prompt_path=prompt_path, output=output, stage='generation',
                output_schema=schema_path)
            receipt: dict[str, Any] | None = None
            candidate: dict[str, Any] | None = None
            errors: list[str] = []
            request_allowance = _attempt_request_allowance(state, runner_info)
            attempt_record = _begin_attempt(run_path, state, attempts, label=label,
                    timeout_sec=attempt_timeout, runner_info=runner_info, metadata={
                    "synthesis_budget_sec": synthesis_budget_sec,
                    "retry_mode": retry_mode,
                    "repair_seed_path": relative(root, repair_seed_path) if repair_seed_path is not None else None,
                    "repair_seed_sha256": repair_seed_sha256,
                    "request_budget_report_workspace": str(workspace),
                }, request_reservation=request_allowance)
            started = time.monotonic()
            try:
                receipt = run_isolated_model(
                    runner,
                    workspace=workspace,
                    prompt_path=prompt_path,
                    output_path=output,
                    timeout_sec=attempt_timeout - synthesis_budget_sec,
                    output_schema=schema_path,
                    model_request_budget=request_allowance if runner_info.get("supports_request_budget") is True else None,
                    synthesis_timeout_sec=synthesis_budget_sec or None,
                )
                candidate = parse_model_json(output)
                candidate = normalize_candidate_output(candidate, ledger)
                errors = validate_candidate(
                    candidate, ledger, semantics, str(state["analysis_identity_sha256"])
                )
            except (OSError, RuntimeError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
                errors = [f"runner_or_output_failure:{exc}"]
            except BaseException as exc:
                request_count = _runner_request_count(workspace, receipt, runner_info, request_allowance)
                _finish_attempt(state, attempt_record, elapsed_sec=time.monotonic() - started, receipt=receipt,
                                request_count=request_count)
                attempt_record.update(status="interrupted", error=type(exc).__name__)
                atomic_json(run_path, state)
                raise
            elapsed = time.monotonic() - started
            request_count = _runner_request_count(workspace, receipt, runner_info, request_allowance)
            _finish_attempt(state, attempt_record, elapsed_sec=elapsed, receipt=receipt,
                            request_count=request_count)
            actual_model = str((receipt or {}).get("model") or "").strip()
            if actual_model.lower() in {"auto", "automatic"}:
                actual_model = ""
            # A transport/runner exception leaves no receipt at all.  In that
            # case the primary runner_or_output_failure is the actionable
            # error; do not append a misleading model-identity failure.  An
            # explicit empty receipt still fails closed because a successful
            # model invocation must identify the model that produced it.
            if receipt is not None and not actual_model:
                errors.append("actual_model_identity_missing")
            expected_actual_model = str(state.get("actual_model") or "").strip()
            if actual_model and expected_actual_model and actual_model != expected_actual_model:
                errors.append(
                    f"actual_model_mismatch:{actual_model}!={expected_actual_model}"
                )
            elif actual_model:
                # Bind the run to the first observed runtime model even when
                # this attempt has a candidate/structure error.  A failed
                # candidate must not leave the run unbound so that a later
                # retry can silently switch models.
                state["actual_model"] = actual_model
            meta = {
                "candidate": label,
                "attempt": attempt_no,
                "retry_mode": retry_mode,
                "repair_seed_path": relative(root, repair_seed_path) if repair_seed_path is not None else None,
                "repair_seed_sha256": repair_seed_sha256,
                "model": actual_model,
                "runner_contract_model": runner_info.get("model"),
                "runner": runner_info,
                "prompt_sha256": prompt_sha,
                "analysis_identity_sha256": state["analysis_identity_sha256"],
                "elapsed_active_sec": elapsed,
                "validation_errors": errors,
                "error_type": _classify_runner_error(errors),
                "receipt": receipt or {},
                "output_sha256": file_sha(output) if output.is_file() else None,
            }
            attempt_record.update(meta, status="completed" if not errors else "failed")
            atomic_json(
                run_dir / "candidates" / "attempts" / f"{label}-attempt-{attempt_no}.meta.json",
                meta,
            )
            if candidate is not None:
                atomic_json(
                    run_dir / "candidates" / "attempts" / f"{label}-attempt-{attempt_no}.json",
                    candidate,
                )
            elif output.is_file():
                raw_target = run_dir / "candidates" / "attempts" / f"{label}-attempt-{attempt_no}.raw.txt"
                raw_target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(output, raw_target)
            if not errors and candidate is not None:
                persisted = run_dir / "candidates" / f"{label}.json"
                atomic_json(persisted, candidate)
                final_meta = dict(meta)
                final_meta["output_sha256"] = file_sha(persisted)
                record["valid_attempt"] = attempt_no
                record["final_meta"] = final_meta
                atomic_json(run_dir / "candidates" / f"{label}.meta.json", final_meta)
                valid = True
                last_errors = []
            else:
                last_errors = errors
            atomic_json(run_path, state)
            input_error = next((kind for kind in (
                'runner_input_too_large', 'runner_context_budget_exceeded', 'capability_input_integrity_',
                'capability_batch_analysis_output_budget_exceeded',
                'capability_synthesis_draft_invalid',
                'capability_synthesis_analysis_conservation_mismatch',
                'model_request_budget_exhausted',
            ) if any(kind in error for error in errors)), None)
            if input_error:
                reason_prefix = ('Capability model request budget exhausted: '
                    if input_error == 'model_request_budget_exhausted'
                    else 'Capability analysis output rejected: '
                    if input_error == 'capability_batch_analysis_output_budget_exceeded'
                    else 'Capability input rejected before generation: ')
                state.update(phase='generation-blocked', error_type=(
                        'request_budget_exhausted' if input_error == 'model_request_budget_exhausted' else input_error),
                    stop_reason=reason_prefix + ';'.join(errors))
                atomic_json(run_path, state)
                raise ValueError(state['stop_reason'])
        outputs.append({
            "candidate": label,
            "valid": valid,
            "reused": False,
            "attempt_count": len(record.get("attempts", [])),
            "errors": last_errors,
        })
        if not valid:
            blocked.append(label)
    valid_labels = [str(row.get("candidate")) for row in outputs if row.get("valid")]
    # Independent LLM review only needs two structurally valid alternatives.
    # A single stubborn candidate must not discard otherwise valid LLM work.
    if blocked and len(valid_labels) < 2:
        state["phase"] = "generation-blocked"
        details = []
        by_label = {str(row.get("candidate")): row for row in outputs if isinstance(row, dict)}
        for label in blocked:
            errors = by_label.get(label, {}).get("errors", [])
            first = str(errors[0])[:1200] if isinstance(errors, list) and errors else "no_error_detail"
            details.append(f"{label}={first}")
        state["stop_reason"] = (
            "invalid_or_budget_exhausted_candidates:"
            + ",".join(blocked)
            + "; "
            + " | ".join(details)
        )
        atomic_json(run_path, state)
        raise ValueError(state["stop_reason"])
    state["phase"] = "candidates-generated"
    state["stop_reason"] = None
    atomic_json(run_path, state)
    return {"run_id": run_id, "status": "complete", "candidates": outputs, "budget": state["budget"]}


def _decode_json_pointer(path: str) -> list[str]:
    if not path.startswith("/") or path == "/":
        raise ValueError(f"invalid correction JSON pointer: {path}")
    return [
        token.replace("~1", "/").replace("~0", "~")
        for token in path[1:].split("/")
    ]


def _validate_correction_path(tokens: list[str]) -> None:
    if not tokens:
        raise ValueError("empty correction path")
    if tokens[0] in {"schema_version", "analysis_identity_sha256"}:
        raise ValueError("correction cannot change candidate identity")
    if tokens[0] == "capabilities":
        if len(tokens) < 3 or not tokens[1].isdigit():
            raise ValueError("correction cannot add/remove an entire Capability")
        if tokens[2] == "capability_id":
            raise ValueError("correction cannot change capability_id")
        if tokens[2] not in {
            "title", "description", "boundary_rationale",
            "requirement_ids", "source_block_ids",
        }:
            raise ValueError(f"unsupported Capability correction field: {tokens[2]}")
        return
    if tokens[0] not in {
        "ungrouped_requirements",
        "multi_membership_rationales",
        "source_accounting",
        "questions",
        "generation_notes",
    }:
        raise ValueError(f"unsupported correction root: {tokens[0]}")


def normalize_candidate_for_validation(candidate: dict[str, Any], ledger: dict[str, Any]) -> dict[str, Any]:
    """Accept canonical candidates or decode the strict-schema transport once."""
    if isinstance(candidate.get("source_accounting"), dict):
        return normalize_candidate_output(candidate, ledger)
    return deepcopy(candidate)


def apply_review_corrections(
    candidate: dict[str, Any],
    corrections: Any,
) -> dict[str, Any]:
    if corrections in (None, []):
        return deepcopy(candidate)
    if not isinstance(corrections, list) or len(corrections) > 12:
        raise ValueError("review corrections must be an array of at most 12 operations")
    result: Any = deepcopy(candidate)
    for index, row in enumerate(corrections, 1):
        if not isinstance(row, dict):
            raise ValueError(f"correction {index} must be an object")
        op = str(row.get("op") or "").strip().lower()
        path = str(row.get("path") or "").strip()
        reason = str(row.get("reason") or "").strip()
        refs = row.get("evidence_refs")
        if op not in {"add", "replace", "remove"} or not reason:
            raise ValueError(f"invalid correction operation {index}")
        if not isinstance(refs, list) or not refs:
            raise ValueError(f"correction {index} requires evidence_refs")
        tokens = _decode_json_pointer(path)
        _validate_correction_path(tokens)
        parent = result
        for token in tokens[:-1]:
            if isinstance(parent, list):
                if not token.isdigit() or int(token) >= len(parent):
                    raise ValueError(f"correction path not found: {path}")
                parent = parent[int(token)]
            elif isinstance(parent, dict):
                if token not in parent:
                    if op == "add":
                        parent[token] = {}
                    else:
                        raise ValueError(f"correction path not found: {path}")
                parent = parent[token]
            else:
                raise ValueError(f"correction path is not traversable: {path}")
        leaf = tokens[-1]
        if isinstance(parent, list):
            if op == "add" and leaf == "-":
                parent.append(deepcopy(row.get("value")))
            elif leaf.isdigit() and int(leaf) < len(parent):
                pos = int(leaf)
                if op == "remove":
                    parent.pop(pos)
                else:
                    parent[pos] = deepcopy(row.get("value"))
            else:
                raise ValueError(f"correction list path invalid: {path}")
        elif isinstance(parent, dict):
            if op == "remove":
                if leaf not in parent:
                    raise ValueError(f"correction remove path not found: {path}")
                del parent[leaf]
            elif op == "replace":
                if leaf not in parent:
                    raise ValueError(f"correction replace path not found: {path}")
                parent[leaf] = deepcopy(row.get("value"))
            else:
                parent[leaf] = deepcopy(row.get("value"))
        else:
            raise ValueError(f"correction parent is not editable: {path}")
    if not isinstance(result, dict):
        raise ValueError("corrected candidate must remain an object")
    return result


def validate_review_report(
    result: dict[str, Any], run_dir: Path, *, allow_incumbent: bool | None = None,
) -> list[str]:
    if not isinstance(result, dict):
        return ["review_report_not_object"]
    errors = []
    if result.get("schema_version") != REVIEW_SCHEMA:
        errors.append("invalid_review_schema")
    status = result.get("status")
    if not isinstance(status, str) or status not in {"selected", "no_valid_winner"}:
        errors.append("invalid_review_status")
    selected = result.get("selected")
    if allow_incumbent is None:
        allow_incumbent = (run_dir / "candidates/__incumbent__.json").is_file()
    allowed_labels = {"A", "B", "C"} | ({"D"} if allow_incumbent else set())
    if selected is not None and (not isinstance(selected, str) or selected not in allowed_labels):
        errors.append("unknown_selected_candidate")
    if status == "selected" and selected is None:
        errors.append("selected_review_missing_candidate")
    if status == "no_valid_winner" and selected is not None:
        errors.append("no_valid_winner_cannot_select_candidate")
    for key in ("source_fidelity_findings", "cohesion_findings", "boundary_findings",
                "multi_membership_findings", "navigation_findings", "tradeoffs"):
        rows = result.get(key)
        if not isinstance(rows, list) or any(not isinstance(r, (str, dict)) or not r
            or (isinstance(r, str) and not r.strip()) for r in rows):
            errors.append(f"review_report_invalid:{key}")
    if not isinstance(result.get("corrections"), list):
        errors.append("review_report_invalid:corrections")
    if result.get("status") == "no_valid_winner" and result.get("corrections"):
        errors.append("review_no_valid_winner_has_corrections")
    if not result.get("tradeoffs") or not isinstance(result.get("rationale"), str) or not result["rationale"].strip():
        errors.append("review_report_missing_comparison_or_rationale")
    refs = result.get("evidence_refs")
    if not isinstance(refs, list) or not refs:
        return errors + ["review_evidence_refs_missing"]
    refs = list(refs)
    for correction in result.get("corrections") if isinstance(result.get("corrections"), list) else []:
        if isinstance(correction, dict) and isinstance(correction.get("evidence_refs"), list):
            refs.extend(correction["evidence_refs"])
    index = load_json(run_dir / "analysis-input/analysis-index.json", {})
    known_paths = {"analysis-input/" + p for p in index.get("files", {})}
    # The model can quote an authoritative source using its repository path
    # (for example ``docs/gdd/...``) even though the blinded workspace exposes
    # it below ``analysis-input/sources/``.  Keep both spellings bound to the
    # prepared file; do not accept arbitrary repository paths.
    source_aliases: dict[str, str] = {}
    for analysis_path in index.get("files", {}):
        prefix = "sources/"
        if isinstance(analysis_path, str) and analysis_path.startswith(prefix):
            original = analysis_path[len(prefix):]
            prepared = "analysis-input/" + analysis_path
            source_aliases[original] = prepared
            known_paths.add(original)
    # The analysis index is itself authoritative provenance and is explicitly
    # permitted by REVIEW_PROMPT. Keep it resolvable as an evidence reference.
    known_paths.add("analysis-input/analysis-index.json")
    known_paths.update(f"candidates/{a}.json" for a in ("A", "B", "C"))
    if allow_incumbent:
        known_paths.add("candidates/D.json")
    ledger = load_json(run_dir / "analysis-input/source-blocks.v1.json", {})
    semantics = load_json(run_dir / "analysis-input/semantic-requirements.v1.json", {})
    ids_by_path = {
        "analysis-input/source-blocks.v1.json": {str(b["block_id"]) for b in ledger.get("blocks", [])},
        "analysis-input/semantic-requirements.v1.json": {str(r["requirement_id"]) for r in semantics.get("requirements", [])},
    }
    for path in sorted(known_paths):
        if path.startswith("analysis-input/model-batches/batch-") and path != "analysis-input/model-batches/batch-index.json":
            batch = load_json(run_dir / path, {})
            ids_by_path[path] = {str(b["block_id"]) for b in batch.get("blocks", [])}
            ids_by_path[path].update(str(r["requirement_id"]) for r in batch.get("requirements", []))
    source_ids = set().union(*ids_by_path.values())
    has_source = False
    for ref in refs:
        if not isinstance(ref, str) or not ref.strip():
            errors.append("review_evidence_ref_invalid")
            continue
        value = ref.strip()
        if value in source_ids:
            has_source = True
            continue
        separator = "#" if "#" in value else ":" if ":" in value else None
        base, locator = value.split(separator, 1) if separator else (value, None)
        base = base.strip()
        prepared_base = source_aliases.get(base, base)
        resolved = base in known_paths
        if locator is not None and prepared_base in ids_by_path:
            requested = [token.strip() for token in locator.split(",")]
            resolved &= bool(requested) and all(token in ids_by_path[prepared_base] for token in requested)
        elif separator == ":":
            resolved = False  # Only typed ledger/Requirement ID qualification is supported.
        if not resolved:
            errors.append(f"review_evidence_ref_unresolvable:{value}")
        else:
            has_source |= (prepared_base.startswith("analysis-input/sources/")
                or prepared_base in ids_by_path)
    if not has_source:
        errors.append("review_authoritative_source_evidence_missing")
    return errors


def _anonymous_candidates(state: dict[str, Any]) -> tuple[str, dict[str, str]]:
    seed = hashlib.sha256((str(state["analysis_identity_sha256"]) + ":" + state["run_id"]).encode("utf-8")).hexdigest()
    records = state.get("candidate_attempts") or {}
    labels = [
        f"candidate-{i}" for i in (1, 2, 3)
        if not records
        or (isinstance(records.get(f"candidate-{i}"), dict)
            and isinstance(records.get(f"candidate-{i}", {}).get("final_meta"), dict)
            and not records.get(f"candidate-{i}", {}).get("final_meta", {}).get("validation_errors"))
    ]
    if state.get("incumbent_present") is True:
        # Keep the incumbent's identity explicit so the reviewer can make an
        # informed retain/rebuild decision.  Only the fresh proposals are
        # shuffled; D is always the current published baseline.
        random.Random(int(seed[:16], 16)).shuffle(labels)
        return seed, dict(zip(("A", "B", "C"), labels)) | {"D": "__incumbent__"}
    random.Random(int(seed[:16], 16)).shuffle(labels)
    return seed, dict(zip(("A", "B", "C"), labels))


def _review_prompt(state: dict[str, Any]) -> str:
    return REVIEW_PROMPT_WITH_INCUMBENT if state.get("incumbent_present") is True else REVIEW_PROMPT


def _read_valid_review(run_dir: Path, state: dict[str, Any]) -> tuple[dict[str, Any], str | None]:
    path = run_dir / "review/review.json"
    result = load_json(path, {})
    meta = load_json(run_dir / "review/review.meta.json", {})
    if not isinstance(result, dict) or not isinstance(meta, dict):
        raise ValueError("persisted Capability review must contain report and metadata objects")
    _, anonymous = _anonymous_candidates(state)
    hashes = {label: file_sha(run_dir / "candidates" / f"{label}.json") for label in anonymous.values()}
    errors = validate_review_report(result, run_dir, allow_incumbent=state.get("incumbent_present") is True)
    index = load_json(run_dir / "analysis-input/analysis-index.json", {})
    declared = index.get("analysis_identity_sha256")
    content = {
        key: value for key, value in index.items()
        if key not in {"analysis_identity_sha256", "repository_identity"}
    }
    if declared != state["analysis_identity_sha256"] or canonical_sha(content) != declared:
        errors.append("review_analysis_index_identity_invalid")
    for rel, expected in index.get("files", {}).items():
        copied = repo_path(run_dir / "analysis-input", rel)
        if not copied.is_file() or file_sha(copied) != expected:
            errors.append(f"review_prepared_input_drift:{rel}")
    receipt = meta.get("receipt") or {}
    if not isinstance(receipt, dict):
        receipt = {}
    if (meta.get("output_sha256") != (file_sha(path) if path.is_file() else None)
        or meta.get("analysis_identity_sha256") != state["analysis_identity_sha256"]
        or meta.get("prompt_sha256") != text_sha(_review_prompt(state))
        or meta.get("candidate_sha256") != hashes
        or meta.get("anonymous_mapping_sha256") != canonical_sha(anonymous)
        or meta.get("runner_contract_model") != (state.get("runner") or {}).get("model")
        or meta.get("runner") != state.get("runner")
        or not receipt.get("model") or str(receipt.get("model")).lower() in {"auto", "automatic"}
        or receipt.get("model") != state.get("actual_model")
        or meta.get("model") != receipt.get("model") or receipt.get("model_tools") != []):
        errors.append("review_execution_or_input_identity_invalid")
    if errors:
        raise ValueError("persisted Capability review invalid: " + ";".join(errors))
    selected = anonymous.get(str(result.get("selected")))
    if selected and result.get("corrections"):
        expected = apply_review_corrections(load_json(run_dir / "candidates" / f"{selected}.json", {}), result["corrections"])
        expected = normalize_candidate_for_validation(expected, load_json(run_dir / "analysis-input/source-blocks.v1.json", {}))
        if canonical_sha(load_json(run_dir / "review/corrected-candidate.json", {})) != canonical_sha(expected):
            raise ValueError("persisted corrected Capability candidate identity changed")
    return result, selected


def review(root: Path, *, run_id: str, runner: Path, timeout_sec: int) -> dict[str, Any]:
    run_path, state = _load_run(root, run_id)
    _recover_interrupted_attempts(run_path, state)
    run_dir = run_path.parent
    labels = [
        f"candidate-{index}" for index in range(1, 4)
        if isinstance(_candidate_record(state, f"candidate-{index}").get("final_meta"), dict)
        and not _candidate_record(state, f"candidate-{index}").get("final_meta", {}).get("validation_errors")
    ]
    if len(labels) < 2:
        raise ValueError("at least two structurally valid candidates are required before review")
    for label in labels:
        record = _candidate_record(state, label)
        meta = record.get("final_meta")
        if not isinstance(meta, dict) or meta.get("validation_errors"):
            raise ValueError("all three candidates must be structurally valid before review")
        if not (run_dir / "candidates" / f"{label}.json").is_file():
            raise ValueError(f"missing candidate: {label}")
        if file_sha(run_dir / "candidates" / f"{label}.json") != meta.get("output_sha256"):
            raise ValueError(f"candidate execution identity changed:{label}")
    runner_info = inspect_isolated_runner(runner)
    if state.get("runner") != runner_info:
        raise ValueError("review must use the same runner identity as candidate generation")
    seed_hex, anonymous = _anonymous_candidates(state)
    candidate_hashes = {label: file_sha(run_dir / "candidates" / f"{label}.json") for label in anonymous.values()}
    review_prompt = _review_prompt(state)
    from _planning_review_publication import completed_output, prepare_publication, resume_publication, serialized_sha
    publication = run_dir / "review/publication.json"
    publication_identity = {"analysis_identity_sha256": state["analysis_identity_sha256"],
        "candidate_sha256": candidate_hashes, "prompt_sha256": text_sha(review_prompt), "runner": runner_info}
    resume_publication(publication, publication_identity, atomic_json)
    if any((run_dir / "review" / name).is_file() for name in ("review.json", "review.meta.json")):
        result, selected = _read_valid_review(run_dir, state)
        state.update(review_status=result["status"], selected_candidate=selected,
            final_candidate_path="review/corrected-candidate.json" if result.get("corrections") else None)
        if state.get("phase") != "applied":
            state["phase"] = "reviewed"
        atomic_json(run_path, state)
        return {"run_id": run_id, "status": result["status"], "selected_candidate": selected,
            "corrected": bool(result.get("corrections")), "reused": True, "budget": state["budget"]}

    attempts = state.setdefault("review_attempts", [])
    max_attempts = 1 + int(_budget(state).get("review_retry_limit") or 0)
    # A review can fail deterministically after all candidates are already
    # valid (for example an evidence reference emitted by the model is not
    # resolvable).  The per-call retry limit must not turn that durable
    # candidate prefix into a permanently dead run.  An explicit next review
    # invocation gets one fresh isolated attempt, still charged to the same
    # cumulative active-time/request budget; no budget is reset.
    if state.get("phase") == "review-blocked" and attempts:
        max_attempts = len(attempts) + 1
    final_result: dict[str, Any] | None = None
    final_meta: dict[str, Any] | None = None
    corrected_candidate: dict[str, Any] | None = None
    last_error = ""
    restored = completed_output(attempts, run_dir / "isolated-workspaces/review" / f"attempt-{len(attempts)}" / "review.json")
    if restored:
        record, final_result = restored
        final_meta = load_json(run_dir / "review/attempts" / f"review-attempt-{len(attempts)}.meta.json", {})
        if (not final_meta or final_meta.get("validation_errors") != []
            or any(record.get(key) != value for key, value in final_meta.items())
            or validate_review_report(final_result, run_dir, allow_incumbent=state.get("incumbent_present") is True)):
            raise ValueError("Completed Capability review metadata identity changed or result invalid")
        if final_result.get("status") == "selected":
            corrected_candidate = apply_review_corrections(load_json(run_dir / "candidates" /
                f"{anonymous[str(final_result['selected'])]}.json", {}), final_result.get("corrections", []))
            corrected_candidate = normalize_candidate_for_validation(corrected_candidate,
                load_json(run_dir / "analysis-input/source-blocks.v1.json", {}))
            errors = validate_candidate(corrected_candidate,
                load_json(run_dir / "analysis-input/source-blocks.v1.json", {}),
                load_json(run_dir / "analysis-input/semantic-requirements.v1.json", {}), state["analysis_identity_sha256"])
            if errors:
                raise ValueError("Completed Capability review correction invalid: " + ";".join(errors))
    while len(attempts) < max_attempts and final_result is None:
        attempt_no = len(attempts) + 1
        attempt_timeout = _remaining_attempt_budget(
            state, label=None, timeout_sec=timeout_sec, runner_info=runner_info
        )
        workspace = run_dir / "isolated-workspaces" / "review" / f"attempt-{attempt_no}"
        if workspace.exists():
            shutil.rmtree(workspace)
        workspace.mkdir(parents=True)
        _copy_analysis(run_dir, workspace)
        (workspace / "candidates").mkdir()
        for alias, label in anonymous.items():
            shutil.copyfile(
                run_dir / "candidates" / f"{label}.json",
                workspace / "candidates" / f"{alias}.json",
            )
        prompt_path = workspace / "prompt.txt"
        prompt_path.write_text(review_prompt, encoding="utf-8", newline="\n")
        output = workspace / "review.json"
        _preflight_model_input(run_path, state, runner=runner, runner_info=runner_info,
            workspace=workspace, prompt_path=prompt_path, output=output, stage='review')
        receipt: dict[str, Any] | None = None
        result: dict[str, Any] | None = None
        errors: list[str] = []
        request_allowance = _attempt_request_allowance(state, runner_info)
        attempt_record = _begin_attempt(run_path, state, attempts, label=None,
            timeout_sec=attempt_timeout, runner_info=runner_info,
            metadata={"request_budget_report_workspace": str(workspace)},
            request_reservation=request_allowance)
        started = time.monotonic()
        try:
            receipt = run_isolated_model(
                runner, workspace=workspace, prompt_path=prompt_path,
                output_path=output, timeout_sec=attempt_timeout,
                model_request_budget=request_allowance if runner_info.get("supports_request_budget") is True else None,
            )
            result = parse_model_json(output)
            errors.extend(validate_review_report(result, run_dir, allow_incumbent=state.get("incumbent_present") is True))
            if not errors and result.get("status") == "selected":
                source_label = anonymous[str(result["selected"])]
                source_candidate = load_json(
                    run_dir / "candidates" / f"{source_label}.json", {}
                )
                corrected_candidate = apply_review_corrections(
                    source_candidate, result.get("corrections", [])
                )
                ledger = load_json(run_dir / "analysis-input/source-blocks.v1.json", {})
                semantics = load_json(run_dir / "analysis-input/semantic-requirements.v1.json", {})
                corrected_candidate = normalize_candidate_for_validation(corrected_candidate, ledger)
                correction_errors = validate_candidate(
                    corrected_candidate,
                    ledger,
                    semantics,
                    str(state["analysis_identity_sha256"]),
                )
                if correction_errors:
                    errors.extend(
                        f"corrected_candidate:{value}" for value in correction_errors
                    )
        except (OSError, RuntimeError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
            errors = [f"review_runner_or_output_failure:{exc}"]
        except BaseException as exc:
            request_count = _runner_request_count(workspace, receipt, runner_info, request_allowance)
            _finish_attempt(state, attempt_record, elapsed_sec=time.monotonic() - started, receipt=receipt,
                            request_count=request_count)
            attempt_record.update(status="interrupted", error=type(exc).__name__)
            atomic_json(run_path, state)
            raise
        elapsed = time.monotonic() - started
        request_count = _runner_request_count(workspace, receipt, runner_info, request_allowance)
        _finish_attempt(state, attempt_record, elapsed_sec=elapsed, receipt=receipt,
                        request_count=request_count)
        actual_model = str((receipt or {}).get("model") or "").strip()
        if (receipt is not None and not actual_model) or (
                receipt is not None and actual_model.lower() in {"auto", "automatic"}
        ) or (receipt is not None and (receipt or {}).get("model_tools") != []):
            errors.append("review_execution_identity_missing")
        if actual_model and actual_model != state.get("actual_model"):
            errors.append("review_actual_model_differs_from_candidates")
        meta = {
            "attempt": attempt_no,
            "model": actual_model,
            "runner_contract_model": runner_info.get("model"),
            "runner": runner_info,
            "prompt_sha256": text_sha(review_prompt),
            "analysis_identity_sha256": state["analysis_identity_sha256"],
            "elapsed_active_sec": elapsed,
            "validation_errors": errors,
            "error_type": _classify_runner_error(errors),
            "receipt": receipt or {},
            "output_sha256": file_sha(output) if output.is_file() else None,
            "candidate_sha256": candidate_hashes,
            "anonymous_mapping_sha256": canonical_sha(anonymous),
        }
        attempt_record.update(meta, status="completed" if not errors else "failed")
        atomic_json(
            run_dir / "review" / "attempts" / f"review-attempt-{attempt_no}.meta.json",
            meta,
        )
        if result is not None:
            atomic_json(
                run_dir / "review" / "attempts" / f"review-attempt-{attempt_no}.json",
                result,
            )
        if not errors and result is not None:
            final_result = result
            final_meta = meta
        else:
            last_error = ";".join(errors)
        atomic_json(run_path, state)

    if final_result is None or final_meta is None:
        state["phase"] = "review-blocked"
        state["stop_reason"] = last_error or "review_attempt_budget_exhausted"
        atomic_json(run_path, state)
        raise ValueError(state["stop_reason"])

    review_dir = run_dir / "review"
    review_dir.mkdir(parents=True, exist_ok=True)
    final_meta["output_sha256"] = serialized_sha(final_result)
    payloads = {"anonymous-map.json": {"seed_sha256": "sha256:" + seed_hex, "mapping": anonymous},
        "review.json": final_result, "review.meta.json": final_meta}
    selected = final_result.get("selected")
    selected_label = anonymous.get(str(selected)) if selected is not None else None
    final_candidate_path = None
    if final_result.get("status") == "selected":
        if corrected_candidate is None:
            raise ValueError("selected review did not materialize a final candidate")
        if final_result.get("corrections"):
            payloads["corrected-candidate.json"] = corrected_candidate
            final_candidate_path = "review/corrected-candidate.json"
    prepare_publication(publication, publication_identity, payloads, atomic_json)
    resume_publication(publication, publication_identity, atomic_json)
    _read_valid_review(run_dir, state)
    state["phase"] = "reviewed"
    state["selected_candidate"] = selected_label
    state["final_candidate_path"] = final_candidate_path
    state["review_status"] = final_result.get("status")
    state["stop_reason"] = (
        "no_valid_winner"
        if final_result.get("status") == "no_valid_winner"
        else None
    )
    atomic_json(run_path, state)
    return {
        "run_id": run_id,
        "status": final_result.get("status"),
        "selected_candidate": selected_label,
        "corrected": bool(final_result.get("corrections")),
        "reused": bool(restored),
        "budget": state["budget"],
    }


def _selected_candidate(run_dir: Path, state: dict[str, Any]) -> dict[str, Any]:
    label = str(state.get("selected_candidate") or "")
    if not label:
        raise ValueError("no selected Capability candidate")
    final_path = str(state.get("final_candidate_path") or "").strip()
    if final_path:
        path = (run_dir / final_path).resolve()
        if not path.is_relative_to(run_dir.resolve()) or not path.is_file():
            raise ValueError("corrected final candidate path is invalid")
        candidate = load_json(path, {})
    else:
        candidate = load_json(run_dir / "candidates" / f"{label}.json", {})
    return normalize_candidate_for_validation(candidate,
        load_json(run_dir / "analysis-input/source-blocks.v1.json", {}))


def _validate_snapshot_freshness(root: Path, run_dir: Path) -> dict[str, Any]:
    index = load_json(run_dir / "analysis-input" / "analysis-index.json", {})
    authority = index.get("authority_inputs")
    if not isinstance(authority, dict) or not authority:
        raise ValueError("Capability analysis input identity is incomplete")
    drift: list[dict[str, Any]] = []
    for rel_path, expected in sorted(authority.items()):
        path = repo_path(root, str(rel_path))
        actual = normalized_file_sha(path) if path.is_file() else None
        raw_actual = file_sha(path) if path.is_file() else None
        if actual != expected and raw_actual != expected:
            drift.append({
                "path": str(rel_path),
                "expected_sha256": expected,
                "actual_sha256": actual,
            })
    run_state = load_json(run_dir / "run.json", {})
    if run_state.get("incumbent_present") is True:
        current_path = root / FORMAL_CAPABILITIES
        expected = run_state.get("incumbent_sha256")
        actual = file_sha(current_path) if current_path.is_file() else None
        if actual != expected:
            drift.append({
                "path": str(FORMAL_CAPABILITIES),
                "expected_sha256": expected,
                "actual_sha256": actual,
                "reason": "incumbent_changed_after_prepare",
            })
    prepared_repo = index.get("repository_identity") or {}
    current_repo = _repository_identity(root)
    report = {
        "schema_version": "newrouge.capability-input-freshness.v1",
        "analysis_identity_sha256": index.get("analysis_identity_sha256"),
        "authority_input_drift": drift,
        "prepared_repository_identity": prepared_repo,
        "current_repository_identity": current_repo,
        "repository_revision_changed": (
            prepared_repo.get("revision") is not None
            and current_repo.get("revision") is not None
            and prepared_repo.get("revision") != current_repo.get("revision")
        ),
        "status": "blocked" if drift else "current",
    }
    atomic_json(run_dir / "input-freshness.json", report)
    if drift:
        raise ValueError(
            "Capability apply blocked by input drift: "
            + ",".join(str(row["path"]) for row in drift)
        )
    return report


def preview_alignment(root: Path, *, run_id: str) -> dict[str, Any]:
    run_path, state = _load_run(root, run_id)
    run_dir = _run_dir(root, run_id)
    started = time.monotonic()
    candidate = _selected_candidate(run_dir, state)
    existing = load_json(root / FORMAL_CAPABILITIES, {"capabilities": []})
    result = build_alignment(candidate, existing)
    # Alignment is an LLM-reviewed comparison, not a manual-only gate. The
    # durable HTTP orchestrator supplies the isolated runner and applies its
    # reviewed decisions before the apply stage.
    elapsed = time.monotonic() - started
    budget = _budget(state)
    budget["activity_sec"] = float(budget.get("activity_sec") or 0.0) + elapsed
    budget["alignment_activity_sec"] = float(budget.get("alignment_activity_sec") or 0.0) + elapsed
    if float(budget["activity_sec"]) + float(budget.get("activity_reserved_sec") or 0.0) > float(budget["total_budget_sec"]):
        state["phase"] = "alignment-blocked"
        state["stop_reason"] = "Capability planning total active-time budget exhausted"
        atomic_json(run_path, state)
        raise ValueError(state["stop_reason"])
    atomic_json(run_dir / "alignment-preview.json", result)
    atomic_json(run_path, state)
    return result


def align_with_llm(root: Path, *, run_id: str, runner: Path, timeout_sec: int) -> dict[str, Any]:
    run_path, state = _load_run(root, run_id)
    run_dir = _run_dir(root, run_id)
    _recover_interrupted_attempts(run_path, state)
    candidate = _selected_candidate(run_dir, state)
    existing = load_json(root / FORMAL_CAPABILITIES, {"capabilities": []})
    base = build_alignment(candidate, existing)
    runner_info = inspect_isolated_runner(runner)
    if state.get("runner") != runner_info:
        raise ValueError("alignment must use the same runner identity as candidate generation")

    prompt = ALIGNMENT_PROMPT + "\nBASE_ALIGNMENT=" + json.dumps(base, ensure_ascii=False)
    prompt += "\nCANDIDATE=" + json.dumps(candidate, ensure_ascii=False)
    prompt += "\nEXISTING=" + json.dumps(existing, ensure_ascii=False) + "\n"
    candidate_sha = canonical_sha(candidate)
    existing_sha = canonical_sha(existing)
    base_sha = canonical_sha(base)
    prompt_sha = text_sha(prompt)
    alignment_dir = run_dir / "alignment"
    attempts_dir = alignment_dir / "attempts"
    attempts_dir.mkdir(parents=True, exist_ok=True)
    attempts = state.setdefault("alignment_attempts", [])

    # A successful alignment is a durable checkpoint.  Reusing it makes a
    # later apply retry idempotent and avoids another model invocation.
    persisted = load_json(run_dir / "alignment-preview.json", {})
    persisted_meta = load_json(run_dir / "alignment.meta.json", {})
    if (
        persisted_meta.get("status") == "completed"
        and persisted_meta.get("candidate_sha256") == candidate_sha
        and persisted_meta.get("existing_sha256") == existing_sha
        and persisted_meta.get("base_sha256") == base_sha
        and persisted_meta.get("prompt_sha256") == prompt_sha
        and persisted_meta.get("runner_contract_model") == runner_info.get("model")
        and persisted_meta.get("alignment_sha256") == canonical_sha(persisted)
    ):
        validate_alignment(candidate, existing, persisted)
        state["phase"] = "aligned"
        state["stop_reason"] = None
        atomic_json(run_path, state)
        return persisted

    max_attempts = 1 + int(_budget(state).get("alignment_retry_limit") or 0)
    last_error: Exception | None = None
    final_alignment: dict[str, Any] | None = None
    final_meta: dict[str, Any] | None = None
    attempts_this_call = 0
    while attempts_this_call < max_attempts and final_alignment is None:
        attempt_no = len(attempts) + 1
        attempts_this_call += 1
        attempt_timeout = _remaining_attempt_budget(
            state, label=None, timeout_sec=timeout_sec, runner_info=runner_info,
        )
        workspace = run_dir / "alignment-workspace" / f"attempt-{attempt_no}"
        if workspace.exists():
            shutil.rmtree(workspace)
        workspace.mkdir(parents=True)
        correction = ""
        if last_error is not None:
            correction = (
                "\n\nALIGNMENT CORRECTION REQUIRED:\n"
                "The previous alignment was rejected. Re-evaluate every decision and return a complete JSON object. "
                "Candidate stable IDs must be globally unique. Historical retain/retire rows must also be globally unique, "
                "and no historical ID may duplicate a candidate stable_id. A split or merge decision must use an existing "
                "stable ID as the surviving anchor and explicitly retire superseded historical identities; it cannot leave "
                "an identity as retain when no candidate maps to it.\n"
                f"Deterministic validation error: {last_error}\n"
            )
            previous_outputs = sorted(attempts_dir.glob("alignment-attempt-*.json"))
            if previous_outputs:
                seed_target = workspace / "previous-alignment.json"
                shutil.copyfile(previous_outputs[-1], seed_target)
                correction += (
                    "A parsed copy of the previous alignment is available at "
                    "previous-alignment.json. Preserve valid decisions and correct only the rejected "
                    "identity or completeness issues before returning the complete override.\n"
                )
        (workspace / "prompt.txt").write_text(prompt + correction, encoding="utf-8", newline="\n")
        output = workspace / "alignment.json"
        receipt: dict[str, Any] | None = None
        override: dict[str, Any] | None = None
        alignment: dict[str, Any] | None = None
        normalization: dict[str, Any] = {"ignored_unknown_historical_ids": [], "admitted_existing_historical_ids": []}
        errors: list[str] = []
        attempt_record = _begin_attempt(
            run_path, state, attempts, label=None, timeout_sec=attempt_timeout,
            runner_info=runner_info, activity_key="alignment",
            metadata={"request_budget_report_workspace": str(workspace)},
            request_reservation=_attempt_request_allowance(state, runner_info, max_requests=1),
        )
        request_allowance = int(attempt_record["reserved_requests"] or 0)
        started = time.monotonic()
        try:
            receipt = run_isolated_model(
                runner, workspace=workspace, prompt_path=workspace / "prompt.txt",
                output_path=output, timeout_sec=attempt_timeout,
                model_request_budget=request_allowance if runner_info.get("supports_request_budget") is True else None,
            )
            override = parse_model_json(output)
            normalized_base, normalized_override, normalization = normalize_alignment_override(
                base, override, existing,
            )
            alignment = _apply_alignment_override(normalized_base, normalized_override)
            validate_alignment(candidate, existing, alignment)
        except (OSError, RuntimeError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
            errors = [f"alignment_runner_or_output_failure:{exc}"]
            last_error = exc
        except BaseException as exc:
            request_count = _runner_request_count(workspace, receipt, runner_info, request_allowance)
            _finish_attempt(state, attempt_record, elapsed_sec=time.monotonic() - started, receipt=receipt,
                            request_count=request_count)
            attempt_record.update(status="interrupted", error=type(exc).__name__)
            atomic_json(run_path, state)
            raise
        elapsed = time.monotonic() - started
        request_count = _runner_request_count(workspace, receipt, runner_info, request_allowance)
        _finish_attempt(state, attempt_record, elapsed_sec=elapsed, receipt=receipt,
                        request_count=request_count)
        actual_model = str((receipt or {}).get("model") or "").strip()
        if actual_model.lower() in {"auto", "automatic"}:
            actual_model = ""
        if receipt is not None and not actual_model:
            errors.append("alignment_execution_identity_missing")
        expected_actual_model = str(state.get("actual_model") or "").strip()
        if actual_model and expected_actual_model and actual_model != expected_actual_model:
            errors.append(f"alignment_actual_model_differs:{actual_model}!={expected_actual_model}")
        elif actual_model and not errors:
            state["actual_model"] = actual_model
        if errors and last_error is None:
            last_error = ValueError(";".join(errors))
        meta = {
            "attempt": attempt_no,
            "model": actual_model,
            "runner_contract_model": runner_info.get("model"),
            "runner": runner_info,
            "prompt_sha256": text_sha(prompt + correction),
            "candidate_sha256": candidate_sha,
            "existing_sha256": existing_sha,
            "base_sha256": base_sha,
            "elapsed_active_sec": min(max(0.0, elapsed), float(attempt_record["reserved_active_sec"])),
            "validation_errors": errors,
            "error_type": _classify_runner_error(errors),
            "receipt": receipt or {},
            "output_sha256": file_sha(output) if output.is_file() else None,
        }
        attempt_record.update(meta, status="completed" if not errors and alignment is not None else "failed")
        atomic_json(attempts_dir / f"alignment-attempt-{attempt_no}.meta.json", meta)
        if override is not None:
            atomic_json(attempts_dir / f"alignment-attempt-{attempt_no}.json", override)
        elif output.is_file():
            shutil.copyfile(output, attempts_dir / f"alignment-attempt-{attempt_no}.raw.txt")
        if not errors and alignment is not None:
            final_alignment = alignment
            final_meta = meta
            atomic_json(run_dir / "alignment-normalization.json", {
                "schema_version": "newrouge.capability-alignment-normalization.v1",
                "run_id": run_id,
                "ignored_unknown_historical_ids": normalization["ignored_unknown_historical_ids"],
                "admitted_existing_historical_ids": normalization.get("admitted_existing_historical_ids", []),
                "override_sha256": canonical_sha(override),
                "normalized_override_sha256": canonical_sha(normalized_override),
            })
        elif errors:
            last_error = ValueError(";".join(errors))
        atomic_json(run_path, state)

    if final_alignment is None or final_meta is None:
        state["phase"] = "alignment-blocked"
        state["stop_reason"] = str(last_error or "alignment_attempt_budget_exhausted")
        atomic_json(run_path, state)
        raise ValueError(state["stop_reason"])
    atomic_json(run_dir / "alignment-preview.json", final_alignment)
    final_meta["status"] = "completed"
    final_meta["alignment_sha256"] = canonical_sha(final_alignment)
    atomic_json(run_dir / "alignment.meta.json", final_meta)
    state["phase"] = "aligned"
    state["stop_reason"] = None
    atomic_json(run_path, state)
    return final_alignment


def _formal_payload(candidate: dict[str, Any], alignment: dict[str, Any], source_revision: str) -> tuple[dict[str, Any], dict[str, str]]:
    mapping = {
        str(row.get("candidate_id")): str(row.get("stable_id"))
        for row in alignment.get("decisions", [])
        if row.get("candidate_id") and row.get("stable_id") and row.get("action") != "retire"
    }
    rows = []
    for cap in candidate.get("capabilities", []):
        temp = str(cap.get("capability_id") or "")
        stable = mapping.get(temp)
        if not stable:
            raise ValueError(f"candidate Capability lacks resolved stable identity: {temp}")
        rows.append({
            "capability_id": stable,
            "title": str(cap.get("title") or ""),
            "description": str(cap.get("description") or ""),
            "requirement_ids": sorted({str(value) for value in cap.get("requirement_ids", [])}),
            "boundary_rationale": str(cap.get("boundary_rationale") or ""),
            "source_block_ids": sorted({str(value) for value in cap.get("source_block_ids", [])}),
        })
    return {
        "schema_version": "newrouge.capabilities.v1",
        "generated_at_utc": now(),
        "source_revision": source_revision,
        "capabilities": rows,
    }, mapping


def _task_capability_refs(task_rows: list[dict[str, Any]], cap_by_req: dict[str, set[str]]) -> tuple[list[dict[str, Any]], set[str]]:
    changed: set[str] = set()
    out = deepcopy(task_rows)
    for row in out:
        if not isinstance(row, dict):
            continue
        refs = [str(value) for value in row.get("semantic_refs", row.get("requirement_ids", []))]
        next_refs = sorted({cap for rid in refs for cap in cap_by_req.get(rid, set())})
        current = sorted({str(value) for value in row.get("capability_refs", [])})
        if current != next_refs:
            row["capability_refs"] = next_refs
            task_id = row.get("taskmaster_id")
            if task_id is not None:
                changed.add(str(task_id))
    return out, changed


def _rebind_readiness(root: Path, task_id: str, run_id: str, *,
                      task_rows: list[dict[str, Any]] | None = None,
                      pending_targets: dict[Path, Any] | None = None) -> dict[str, Any]:
    from chapter5_semantic_reconciliation import (
        DEFAULT_CH3_SEMANTICS,
        DEFAULT_EXTRACTION_SNAPSHOT,
        DEFAULT_SOURCE_LEDGER,
        DEFAULT_SOURCE_MANIFEST,
        _canonical_sha,
        _load_json,
        _load_task_rows,
        _task_bundle,
        augment_authority_scope_from_acceptance_links,
        build_chapter5_input_fingerprint,
        build_task_authority_scope,
        readiness_path_for_task,
        reconciliation_path_for_task,
    )

    readiness_path = readiness_path_for_task(root, task_id)
    reconciliation_path = reconciliation_path_for_task(root, task_id)
    if not readiness_path.is_file() or not reconciliation_path.is_file():
        return {"task_id": task_id, "status": "missing"}
    reconciliation = _load_json(reconciliation_path, {})
    readiness = _load_json(readiness_path, {})
    old = reconciliation.get("input_fingerprint")
    if not isinstance(old, dict):
        return {"task_id": task_id, "status": "blocked", "reason": "missing_old_fingerprint"}
    task = _task_bundle(task_rows if task_rows is not None else _load_task_rows(root), task_id)
    authority_scope, errors = build_task_authority_scope(root, task)
    if errors:
        return {"task_id": task_id, "status": "blocked", "reason": "authority_scope_invalid"}
    stored_scope = reconciliation.get("authority_scope", {})
    stored_refs = []
    if isinstance(stored_scope, dict):
        for kind in ("contracts", "adrs"):
            for item in stored_scope.get(kind, []):
                if isinstance(item, dict) and str(item.get("ref") or "").strip():
                    stored_refs.append(str(item.get("ref")))
    if stored_refs:
        authority_scope = augment_authority_scope_from_acceptance_links(
            root,
            authority_scope,
            {"acceptance_links": [{"authority_refs": sorted(set(stored_refs))}]},
        )
    snapshot = _load_json(root / DEFAULT_EXTRACTION_SNAPSHOT, {})
    new = build_chapter5_input_fingerprint(
        root,
        manifest_path=root / DEFAULT_SOURCE_MANIFEST,
        ledger_path=root / DEFAULT_SOURCE_LEDGER,
        snapshot=snapshot,
        semantics_path=root / DEFAULT_CH3_SEMANTICS,
        task=task,
        authority_scope=authority_scope,
        authority_reconciliation=(
            reconciliation.get("authority_reconciliation", [])
            if isinstance(reconciliation.get("authority_reconciliation"), list)
            else []
        ),
    )
    old_payload = deepcopy(old.get("payload") or {})
    new_payload = deepcopy(new.get("payload") or {})
    old_surface = deepcopy(old_payload.get("task_semantic_surface") or {})
    new_surface = deepcopy(new_payload.get("task_semantic_surface") or {})
    old_caps = old_surface.pop("capability_refs", [])
    new_caps = new_surface.pop("capability_refs", [])
    old_payload["task_semantic_surface"] = old_surface
    new_payload["task_semantic_surface"] = new_surface
    if canonical_sha(old_payload) != canonical_sha(new_payload):
        return {
            "task_id": task_id,
            "status": "blocked",
            "reason": "fingerprint_changed_beyond_capability_refs",
        }
    reconciliation["input_fingerprint"] = new
    reconciliation["capability_rebind"] = {
        "run_id": run_id,
        "previous_capability_refs": old_caps,
        "current_capability_refs": new_caps,
        "rebound_at_utc": now(),
    }
    readiness["input_fingerprint"] = new
    readiness["reconciliation_sha256"] = "sha256:" + _canonical_sha(reconciliation)
    readiness["capability_rebind"] = reconciliation["capability_rebind"]
    if pending_targets is None:
        atomic_json(reconciliation_path, reconciliation)
        atomic_json(readiness_path, readiness)
    else:
        pending_targets[reconciliation_path] = reconciliation
        pending_targets[readiness_path] = readiness
    return {"task_id": task_id, "status": "rebound", "capability_refs": new_caps}


def apply(root: Path, *, run_id: str, alignment_override: Path | None, confirm: bool) -> dict[str, Any]:
    if not confirm:
        raise ValueError("Capability apply requires --confirm")
    pol_path = Path(root) / "docs/planning/b-route/policy.v1.json"
    if pol_path.is_file():
        from _b_route_codec import strict_json_loads
        pol_doc = strict_json_loads(pol_path.read_bytes())
        if isinstance(pol_doc, dict) and (pol_doc.get("switch_boundary") or {}).get("a_write_allowed") is False:
            raise ValueError("Legacy A planning writes are revoked by policy.v1.json (a_write_allowed=false)")
    from _b_route_operation_scope import scope_guard
    owner = {"kind": "capabilities", "run_id": run_id,
        "journal_path": "logs/ci/capability-planning/" + run_id + "/apply-journal.json"}
    with scope_guard(root, (), prepare_under_lease=lambda: None, legacy_owner=owner):
        return _apply_impl(root, run_id=run_id, alignment_override=alignment_override)


def _apply_impl(root: Path, *, run_id: str, alignment_override: Path | None) -> dict[str, Any]:
    run_path, state = _load_run(root, run_id)
    run_dir = run_path.parent
    from _planning_apply_journal import create_journal, resume_journal
    journal_path = run_dir / "apply-journal.json"
    pending_path = root / "docs/planning/semantic-topology/capability-apply.pending.json"
    if pending_path.is_file() and load_json(pending_path, {}).get("run_id") != run_id:
        raise ValueError("another Capability apply is pending; recover its recorded run first")
    if journal_path.is_file():
        journal = load_json(journal_path, {})
        if journal.get("status") != "complete":
            atomic_json(pending_path, {"run_id": run_id, "journal_path": relative(root, journal_path)})
        result = resume_journal(root, journal_path, atomic_json)
        state.update(phase="applied", applied=True, changed_task_ids=result["changed_task_ids"],
                     readiness_rebind=result["readiness_rebind"], applied_capabilities_sha256=result["capabilities_sha256"])
        atomic_json(run_path, state)
        atomic_json(run_dir / "apply-summary.json", result)
        pending_path.unlink(missing_ok=True)
        return result
    if pending_path.is_file():
        raise ValueError("another Capability apply is pending; recover its recorded run first")
    if state.get("review_status") != "selected":
        raise ValueError("Capability apply requires a selected independent review winner")
    if state.get("formal_ready") is not True:
        raise ValueError("Capability draft run cannot be formally applied")
    review, reviewed_selected = _read_valid_review(run_dir, state)
    if reviewed_selected != state.get("selected_candidate"):
        raise ValueError("Capability selected candidate differs from the bound review")
    expected_final = "review/corrected-candidate.json" if review.get("corrections") else None
    if (state.get("final_candidate_path") or None) != expected_final:
        raise ValueError("Capability final candidate path differs from the bound review")
    freshness = _validate_snapshot_freshness(root, run_dir)
    candidate = _selected_candidate(run_dir, state)
    ledger = load_json(run_dir / "analysis-input/source-blocks.v1.json", {})
    semantics = load_json(run_dir / "analysis-input/semantic-requirements.v1.json", {})
    errors = validate_candidate(candidate, ledger, semantics, str(state["analysis_identity_sha256"]))
    if errors:
        raise ValueError("selected candidate is invalid: " + "; ".join(errors))
    existing = load_json(root / FORMAL_CAPABILITIES, {"capabilities": []})
    alignment = build_alignment(candidate, existing)
    if alignment_override is not None:
        override = load_json(alignment_override, {})
        normalized_base, normalized_override, normalization = normalize_alignment_override(
            alignment, override, existing,
        )
        if normalization.get("ignored_unknown_historical_ids"):
            raise ValueError(
                "Capability alignment override contains unknown historical IDs: "
                + ",".join(normalization["ignored_unknown_historical_ids"])
            )
        alignment = _apply_alignment_override(normalized_base, normalized_override)
    if not alignment.get("resolved"):
        atomic_json(run_dir / "alignment-preview.json", alignment)
        raise ValueError("Capability identity alignment is unresolved; review alignment-preview.json")
    validate_alignment(candidate, existing, alignment)
    formal, _mapping = _formal_payload(candidate, alignment, str(semantics.get("source_revision") or ""))
    cap_by_req: dict[str, set[str]] = {}
    for cap in formal["capabilities"]:
        for rid in cap["requirement_ids"]:
            cap_by_req.setdefault(rid, set()).add(cap["capability_id"])

    back_path = root / TASK_VIEWS[0]
    gameplay_path = root / TASK_VIEWS[1]
    back, changed_back = _task_capability_refs(load_json(back_path, []), cap_by_req)
    gameplay, changed_game = _task_capability_refs(load_json(gameplay_path, []), cap_by_req)
    changed_tasks = sorted(changed_back | changed_game, key=lambda value: int(value) if value.isdigit() else value)
    from chapter5_semantic_reconciliation import load_task_readiness
    for task_id in changed_tasks:
        ready, _, reason = load_task_readiness(root, task_id)
        if not ready:
            raise ValueError(f"Capability apply readiness preflight blocked:{task_id}:{reason}")

    edges_path = root / FORMAL_EDGES
    edges_doc = load_json(edges_path, {})
    kept = [
        row for row in edges_doc.get("edges", [])
        if isinstance(row, dict)
        and row.get("source_type") != "capability"
        and row.get("target_type") != "capability"
    ]
    for cap in formal["capabilities"]:
        for rid in cap["requirement_ids"]:
            kept.append({
                "source_type": "requirement",
                "source_id": rid,
                "target_type": "capability",
                "target_id": cap["capability_id"],
                "relation": "grouped_by",
            })
    task_caps: dict[str, set[str]] = {}
    for rows in (back, gameplay):
        for row in rows:
            if not isinstance(row, dict) or row.get("taskmaster_id") is None:
                continue
            tid = str(row["taskmaster_id"])
            task_caps.setdefault(tid, set()).update(str(value) for value in row.get("capability_refs", []))
    for tid, refs in sorted(task_caps.items()):
        for cid in sorted(refs):
            kept.append({
                "source_type": "capability",
                "source_id": cid,
                "target_type": "task",
                "target_id": tid,
                "relation": "implemented_by",
            })
    edges_doc = {
        "schema_version": "newrouge.topology-edges.v1",
        "generated_at_utc": now(),
        "source_revision": formal["source_revision"],
        "edges": kept,
    }

    projection = validate_formal_projection(root, formal, edges_doc, back, gameplay)
    atomic_json(run_dir / "formal-projection-validation.json", projection)

    selection = {
        "schema_version": "newrouge.capability-selection.v1",
        "run_id": run_id,
        "analysis_identity_sha256": state["analysis_identity_sha256"],
        "selected_candidate": state["selected_candidate"],
        "selected_candidate_sha256": canonical_sha(candidate),
        "review_sha256": canonical_sha(review),
        "final_candidate_sha256": canonical_sha(candidate),
        "corrections_applied": bool(review.get("corrections")),
        "alignment": alignment,
        "input_freshness": freshness,
        "generation_readiness_sha256": file_sha(run_dir / "analysis-input/readiness-summary.json"),
        "applied_at_utc": now(),
    }

    targets = {
        root / FORMAL_CAPABILITIES: formal,
        root / FORMAL_SELECTION: selection,
        back_path: back,
        gameplay_path: gameplay,
        edges_path: edges_doc,
    }
    log_capabilities = root / "logs/ci/task-generation/capabilities.v1.json"
    if log_capabilities.parent.exists():
        targets[log_capabilities] = formal
    # Compute the entire reviewed projection, including Chapter 5 evidence,
    # before the first formal write. Recovery never re-generates this projection.
    from chapter5_semantic_reconciliation import _load_task_rows
    projected_rows = _load_task_rows(root)
    by_view = {"tasks_back": back, "tasks_gameplay": gameplay}
    for item in projected_rows:
        rows = by_view[item["view"]]
        item["row"] = next(row for row in rows if str(row.get("taskmaster_id")) == item["task_id"])
    rebind = [_rebind_readiness(root, task_id, run_id, task_rows=projected_rows, pending_targets=targets)
              for task_id in changed_tasks]
    if any(row.get("status") != "rebound" for row in rebind):
        raise ValueError("Capability readiness rebind preflight blocked: " + str(rebind))
    manifest_path = root / FORMAL_MANIFEST
    manifest = load_json(manifest_path, {})
    # Bind the topology manifest to the logical Chapter 3 source-manifest
    # identity, not to the bytes of the source-manifest JSON file itself.
    # `source_manifest_sha256` is the stable producer identity consumed by
    # MVG topology validation; using file_sha here makes the field point at a
    # different hash domain and blocks every Capability-local candidate.
    source_manifest_path = run_dir / "analysis-input/source-manifest.v1.json"
    source_manifest = load_json(source_manifest_path, {})
    source_manifest_sha = source_manifest.get("manifest_sha256")
    if not isinstance(source_manifest_sha, str) or not source_manifest_sha:
        raise ValueError("Capability apply source-manifest identity is missing")
    manifest["source_manifest_sha256"] = source_manifest_sha
    artifacts = dict(manifest.get("artifacts") or {})
    for rel_path in (
        "docs/planning/semantic-topology/source-blocks.v1.json",
        "docs/planning/semantic-topology/semantic-requirements.v1.json",
        FORMAL_CAPABILITIES.as_posix(), FORMAL_EDGES.as_posix(),
    ):
        path = root / rel_path
        if path in targets:
            artifacts[rel_path] = text_sha(json.dumps(targets[path], ensure_ascii=False, indent=2) + "\n")
        elif path.is_file():
            artifacts[rel_path] = _manifest_artifact_sha(path)
        else:
            raise ValueError(f"missing topology artifact while updating manifest: {rel_path}")
    manifest["artifacts"] = artifacts
    manifest["generator_revision"] = "post-chapter5-capability-planning-v1"
    targets[manifest_path] = manifest
    result = {
        "run_id": run_id, "status": "applied", "changed_task_ids": changed_tasks,
        "readiness_rebind": rebind,
        "capabilities_sha256": text_sha(json.dumps(formal, ensure_ascii=False, indent=2) + "\n"),
        "generation_readiness_sha256": file_sha(run_dir / "analysis-input/readiness-summary.json"),
        "mvg_formal_planning_allowed": True,
    }
    authority = dict(load_json(run_dir / "analysis-input/analysis-index.json", {})["authority_inputs"])
    from chapter5_semantic_reconciliation import DEFAULT_EXTRACTION_SNAPSHOT
    extraction = root / DEFAULT_EXTRACTION_SNAPSHOT
    authority[relative(root, extraction)] = normalized_file_sha(extraction)
    for task_id in changed_tasks:
        from chapter5_semantic_reconciliation import reconciliation_path_for_task
        reconciliation = load_json(reconciliation_path_for_task(root, task_id), {})
        for kind in ("contracts", "adrs"):
            for row in (reconciliation.get("authority_scope") or {}).get(kind, []):
                path = repo_path(root, row["path"])
                authority[relative(root, path)] = normalized_file_sha(path)
    create_journal(root, journal_path, targets, authority, result)
    atomic_json(pending_path, {"run_id": run_id, "journal_path": relative(root, journal_path)})
    return _apply_impl(root, run_id=run_id, alignment_override=alignment_override)


def _resolve_cli_runner(raw_runner: str | None, root: Path, *, input_stage: str) -> str:
    aliases = {"auto": None, "codex": "codex", "gemini": "gemini", "codex-cli": "codex", "gemini-cli": "gemini"}
    default_codex = str(Path(__file__).resolve().with_name("codex_isolated_model_runner.py"))
    default_codex_set = {
        default_codex,
        "codex_isolated_model_runner.py",
        "scripts/python/codex_isolated_model_runner.py",
        str((root / "scripts/python/codex_isolated_model_runner.py").resolve()),
    }
    raw_str = str(raw_runner).strip() if raw_runner is not None else None
    lowered = raw_str.lower() if raw_str is not None else None
    if lowered in aliases or (
        input_stage == "3b"
        and (raw_str is None or raw_str in default_codex_set)
        and str(os.environ.get("NEWROGUE_PLANE_B_RUNNER") or "").strip()
    ):
        from _isolated_runner_registry import resolve_plane_b_runner
        tool_root = Path(__file__).resolve().parents[2]
        routing_env = dict(os.environ)
        if "NEWROGUE_LLM_ROUTING_PATH" not in routing_env and (root / "docs/workflows/llm-routing.json").is_file():
            routing_env["NEWROGUE_LLM_ROUTING_PATH"] = str((root / "docs/workflows/llm-routing.json").resolve())
        requested = aliases[lowered] if lowered in aliases else None
        return str(resolve_plane_b_runner(tool_root, requested, env=routing_env))
    if input_stage == "3b" and (raw_str is None or raw_str in default_codex_set):
        return default_codex
    return raw_str if raw_str else default_codex


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", default=".")
    parser.add_argument(
        "--allow-paid-api",
        action="store_true",
        help="explicitly authorize opt-in paid API backends (openai-api, gemini-api)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("prepare")
    p.add_argument("--run-id", required=True)
    p.add_argument("--input-stage", choices=("legacy", "3b"), default="legacy")
    p.add_argument("--planning-contract")
    p.add_argument("--task-id", action="append", default=[])
    p.add_argument("--allow-unready-draft", action="store_true")
    p.add_argument("--source-manifest", default="logs/ci/task-generation/source-manifest.v1.json")
    p.add_argument("--ledger", default="logs/ci/task-generation/source-blocks.v1.json")
    p.add_argument("--semantics", default="logs/ci/task-generation/semantic-requirements.v1.json")
    # Keep each evidence request below the practical context/latency ceiling
    # after the shared readiness context is added. No evidence is truncated;
    # this only increases the number of complete source batches.
    p.add_argument("--model-batch-char-budget", type=int, default=80000)
    p.add_argument("--candidate-retry-limit", type=int, default=2)
    p.add_argument("--review-retry-limit", type=int, default=1)
    p.add_argument("--candidate-budget-sec", type=int, default=2700)
    p.add_argument("--synthesis-budget-sec", type=int, default=1200)
    p.add_argument("--total-budget-sec", type=int, default=13500)
    p.add_argument("--request-limit", type=int, default=96)

    default_runner = str(Path(__file__).resolve().with_name("codex_isolated_model_runner.py"))
    for name in ("generate", "review"):
        p_stage = sub.add_parser(name)
        p_stage.add_argument("--run-id", required=True)
        p_stage.add_argument("--runner", default=default_runner)
        p_stage.add_argument("--timeout-sec", type=int, default=2700)
        if name == "generate":
            p_stage.add_argument("--max-new-dispatches", type=int, default=None)
            p_stage.add_argument("--pause-after-sec", type=int, default=None)
            p_stage.add_argument("--max-workers", type=int, default=None)

    p_preview = sub.add_parser("preview-alignment")
    p_preview.add_argument("--run-id", required=True)

    p_align = sub.add_parser("align")
    p_align.add_argument("--run-id", required=True)
    p_align.add_argument("--runner", default=default_runner)
    p_align.add_argument("--timeout-sec", type=int, default=2700)

    p_apply = sub.add_parser("apply")
    p_apply.add_argument("--run-id", required=True)
    p_apply.add_argument("--alignment-override", default="")
    p_apply.add_argument("--confirm", action="store_true")

    p_validate = sub.add_parser("validate-candidate")
    p_validate.add_argument("--run-id", required=True)
    p_validate.add_argument("--candidate", required=True)
    p_validate.add_argument("--input-stage", choices=("legacy", "3b"), default="legacy")
    p_validate.add_argument("--prepared-ref")

    p_status = sub.add_parser("status")
    p_status.add_argument("--run-id", required=True)

    p_verify = sub.add_parser("verify-selection")
    p_verify.add_argument("--run-id", required=True)
    for runtime_name in ("generate", "review", "status", "verify-selection"):
        runtime_parser = sub.choices[runtime_name]
        runtime_parser.add_argument("--input-stage", choices=("legacy", "3b"), default="legacy")
        runtime_parser.add_argument("--prepared-ref")
        runtime_parser.add_argument("--planning-profile")
    for sub_parser in sub.choices.values():
        sub_parser.add_argument(
            "--allow-paid-api",
            action="store_true",
            default=argparse.SUPPRESS,
            help="explicitly authorize opt-in paid API backends (openai-api, gemini-api)",
        )

    args = parser.parse_args(argv)
    if bool(getattr(args, "allow_paid_api", False)) or (
        str(os.environ.get("NEWROGUE_ALLOW_PAID_API") or os.environ.get("SC_ALLOW_PAID_API") or "")
        .strip()
        .lower()
        in {"1", "true", "yes"}
    ):
        os.environ["NEWROGUE_ALLOW_PAID_API"] = "1"
    root = Path(args.repo_root).absolute()
    try:
        max_workers = getattr(args, "max_workers", None)
        if max_workers is not None and (type(max_workers) is not int or max_workers < 1 or max_workers > 8):
            # Applies to legacy and 3b generate alike; never silently ignored.
            raise ValueError("invalid_max_workers")
        if hasattr(args, "runner"):
            args.runner = _resolve_cli_runner(
                args.runner,
                root,
                input_stage=str(getattr(args, "input_stage", "legacy") or "legacy"),
            )
        from _b_route_planning_runtime import cli_stage
        runtime_result = cli_stage(args, planner="capabilities")
        if runtime_result is not None:
            print(json.dumps(runtime_result, ensure_ascii=False, indent=2))
            return 0
        if args.command == "validate-candidate":
            from _b_route_candidate import from_cli
            stage_result = from_cli(args, planner="capabilities")
            if stage_result is not None:
                print(json.dumps(stage_result, ensure_ascii=False, indent=2))
                return stage_result["exit_code"]
        if args.command == "prepare":
            from _b_route_3b_segmented_input import prepare_from_cli
            stage_result = prepare_from_cli(root, args, planner="capabilities")
            if stage_result is not None:
                print(json.dumps(stage_result, ensure_ascii=False, indent=2))
                return stage_result["exit_code"]
        if args.command == "prepare":
            result = prepare(
                root,
                run_id=args.run_id,
                task_ids=[str(value) for value in args.task_id],
                allow_unready=bool(args.allow_unready_draft),
                source_manifest=repo_path(root, args.source_manifest),
                ledger=repo_path(root, args.ledger),
                semantics=repo_path(root, args.semantics),
                model_batch_char_budget=args.model_batch_char_budget,
                candidate_retry_limit=args.candidate_retry_limit,
                review_retry_limit=args.review_retry_limit,
                candidate_budget_sec=args.candidate_budget_sec,
                synthesis_budget_sec=args.synthesis_budget_sec,
                total_budget_sec=args.total_budget_sec,
                request_limit=args.request_limit,
            )
        elif args.command == "generate":
            result = generate(root, run_id=args.run_id, runner=Path(args.runner).resolve(), timeout_sec=args.timeout_sec)
        elif args.command == "review":
            result = review(root, run_id=args.run_id, runner=Path(args.runner).resolve(), timeout_sec=args.timeout_sec)
        elif args.command == "preview-alignment":
            result = preview_alignment(root, run_id=args.run_id)
        elif args.command == "align":
            result = align_with_llm(root, run_id=args.run_id, runner=Path(args.runner).resolve(), timeout_sec=args.timeout_sec)
        elif args.command == "apply":
            override = repo_path(root, args.alignment_override) if args.alignment_override else None
            result = apply(root, run_id=args.run_id, alignment_override=override, confirm=bool(args.confirm))
        elif args.command == "validate-candidate":
            _path, state = _load_run(root, args.run_id)
            run_dir = _run_dir(root, args.run_id)
            ledger = load_json(run_dir / "analysis-input/source-blocks.v1.json", {})
            candidate = normalize_candidate_for_validation(
                load_json(repo_path(root, args.candidate), {}), ledger
            )
            errors = validate_candidate(
                candidate,
                ledger,
                load_json(run_dir / "analysis-input/semantic-requirements.v1.json", {}),
                str(state["analysis_identity_sha256"]),
            )
            result = {"status": "passed" if not errors else "blocked", "errors": errors}
        else:
            _path, result = _load_run(root, args.run_id)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, RuntimeError, json.JSONDecodeError) as exc:
        print(json.dumps({"status": "blocked", "reason": str(exc)}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
