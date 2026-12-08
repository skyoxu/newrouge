#!/usr/bin/env python3
"""Prompts, JSON schema builders, and retry guidance helpers for Capability planning."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any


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
    "candidates/A.json, B.json, C.json",
    "candidates/A.json, B.json, C.json, D.json",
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


def candidate_output_schema(cap: Any, ledger: dict[str, Any], semantics: dict[str, Any]) -> dict[str, Any]:
    """Build the structural candidate schema from the prepared authority.

    JSON Schema cannot prove cross-capability set equality, so validate_candidate
    remains authoritative for semantic checks. Required object keys force one
    accounting entry for every authoritative Source Block ID.
    """
    block_ids = sorted({
        str(row.get("block_id")) for row in ledger.get("blocks", [])
        if isinstance(row, dict) and str(row.get("block_id") or "").strip()
    })
    requirement_ids = sorted({
        str(row.get("requirement_id")) for row in semantics.get("requirements", [])
        if isinstance(row, dict) and str(row.get("requirement_id") or "").strip()
    })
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
            "schema_version": {"type": "string", "enum": [cap.CANDIDATE_SCHEMA]},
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
            "source_accounting": {
                "type": "object",
                "properties": {
                    str(index): {"$ref": "#/$defs/accountingRow"}
                    for index, _block_id in enumerate(block_ids)
                },
                "required": [str(index) for index, _block_id in enumerate(block_ids)],
                "additionalProperties": False,
            },
            "questions": string_array,
            "generation_notes": string_array,
        },
        "$defs": {
            "accountingRow": accounting_row,
            "requirementId": {"type": "string", "enum": requirement_ids},
            "sourceBlockId": {"type": "string", "enum": [str(index) for index in range(len(block_ids))]},
        },
    }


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
            details.append(
                "Missing source_accounting.block_id values (include each exactly once): "
                + ",".join(missing)
            )
        if duplicates:
            details.append(
                "Duplicate source_accounting.block_id values (retain one row each): "
                + ",".join(sorted(set(duplicates)))
            )
    for error in errors:
        if error.startswith("multi_membership_rationale_missing:"):
            details.append(
                "Add non-empty multi_membership_rationales entries for: "
                + error.split(":", 1)[1]
            )
    unknown = [
        error.split(":", 1)[1] for error in errors
        if error.startswith("unknown_requirement:")
    ]
    if unknown:
        details.append(
            "Replace unknown requirement IDs with the exact authoritative IDs: "
            + ",".join(unknown)
        )
    return details


def _review_prompt(cap: Any, state: dict[str, Any]) -> str:
    return cap.REVIEW_PROMPT_WITH_INCUMBENT if state.get("incumbent_present") is True else cap.REVIEW_PROMPT


def _format_retry_guidance(
    retry_mode: str,
    previous: list[str],
    coverage_details: list[str],
    repair_seed_path: Path | None,
    missing_requirements: str,
) -> str:
    if retry_mode == "repair":
        guidance = (
            "\n\nRETRY CORRECTION REQUIRED:\n"
            "The previous candidate was rejected by deterministic validation. "
            "Preserve all valid content, but correct every listed issue before returning JSON. "
            "Do not omit any Requirement or Source Block while repairing.\n"
        )
    else:
        guidance = (
            "\n\nRETRY CLEAN GENERATION REQUIRED:\n"
            "The previous invocation did not establish a trustworthy candidate artifact. "
            "Regenerate the complete candidate from analysis-input in this fresh session.\n"
        )
    guidance += "\n".join(f"- {item}" for item in previous[:20]) + "\n"
    if coverage_details:
        guidance += "\nEXACT COVERAGE REPAIR TARGETS:\n"
        guidance += "\n".join(f"- {item}" for item in coverage_details) + "\n"
    if retry_mode == "repair" and repair_seed_path is not None:
        guidance += (
            "A parsed copy of the previous candidate is available at "
            "previous-candidate.json. Use it as the repair seed in this new isolated "
            "session: preserve correct content and change only what is required by the "
            "deterministic errors above. Return the complete candidate JSON to the "
            "normal output path; do not change schema, analysis identity, or capability IDs.\n"
        )
    elif retry_mode == "clean":
        guidance += (
            "This is a clean retry. Do not rely on any prior candidate output; regenerate "
            "the complete candidate from analysis-input.\n"
        )
    if missing_requirements:
        guidance += (
            "The following active delivery Requirement IDs were not covered. "
            "You MUST assign each one exactly once before returning JSON: "
            + missing_requirements + "\n"
        )
    return guidance


def _build_candidate_retry_context(
    cap: Any, run_dir: Path, workspace: Path, label: str, attempts: list[dict[str, Any]],
) -> tuple[str, str, Path | None, str | None]:
    retry_guidance = ""
    retry_mode = "clean"
    repair_seed_path: Path | None = None
    repair_seed_sha256: str | None = None
    if not attempts:
        return retry_guidance, retry_mode, repair_seed_path, repair_seed_sha256
    previous = attempts[-1].get("validation_errors") or []
    if not previous:
        return retry_guidance, retry_mode, repair_seed_path, repair_seed_sha256
    retry_mode = cap._candidate_retry_mode(previous)
    if retry_mode == "repair":
        repair_seed_path = cap._latest_candidate_attempt_path(run_dir, label, attempts)
        if repair_seed_path is not None:
            seed_target = workspace / "previous-candidate.json"
            shutil.copyfile(repair_seed_path, seed_target)
            repair_seed_sha256 = cap.file_sha(seed_target)
        else:
            # A deterministic error without a durable parsed
            # artifact cannot be repaired safely; start clean.
            retry_mode = "clean"
    missing = [
        item.split(":", 1)[1] for item in previous
        if item.startswith("delivery_requirements_unaccounted:")
    ]
    repair_candidate = None
    if repair_seed_path is not None and repair_seed_path.is_file():
        try:
            repair_candidate = cap.load_json(repair_seed_path, None)
        except (OSError, UnicodeError, json.JSONDecodeError):
            repair_candidate = None
    coverage_details = cap._candidate_retry_coverage_details(
        previous,
        cap.load_json(run_dir / "analysis-input/source-blocks.v1.json", {}),
        repair_candidate,
    )
    retry_guidance = _format_retry_guidance(
        retry_mode, previous, coverage_details, repair_seed_path, ",".join(missing),
    )
    return retry_guidance, retry_mode, repair_seed_path, repair_seed_sha256
