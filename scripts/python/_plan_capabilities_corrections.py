#!/usr/bin/env python3
"""JSON-Pointer review corrections, anonymous candidate mapping, and review validation helpers."""

from __future__ import annotations

import hashlib
import random
from copy import deepcopy
from pathlib import Path
from typing import Any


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


def normalize_candidate_for_validation(
    cap: Any, candidate: dict[str, Any], ledger: dict[str, Any],
) -> dict[str, Any]:
    """Accept canonical candidates or decode the strict-schema transport once."""
    if isinstance(candidate.get("source_accounting"), dict):
        return cap.normalize_candidate_output(candidate, ledger)
    return deepcopy(candidate)


def _apply_single_correction(cap: Any, result: Any, index: int, row: Any) -> None:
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
    tokens = cap._decode_json_pointer(path)
    cap._validate_correction_path(tokens)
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


def apply_review_corrections(cap: Any, candidate: dict[str, Any], corrections: Any) -> dict[str, Any]:
    if corrections in (None, []):
        return deepcopy(candidate)
    if not isinstance(corrections, list) or len(corrections) > 12:
        raise ValueError("review corrections must be an array of at most 12 operations")
    result: Any = deepcopy(candidate)
    for index, row in enumerate(corrections, 1):
        _apply_single_correction(cap, result, index, row)
    if not isinstance(result, dict):
        raise ValueError("corrected candidate must remain an object")
    return result


def _anonymous_candidates(state: dict[str, Any]) -> tuple[str, dict[str, str]]:
    seed = hashlib.sha256(
        (str(state["analysis_identity_sha256"]) + ":" + state["run_id"]).encode("utf-8")
    ).hexdigest()
    records = state.get("candidate_attempts") or {}
    labels = [
        f"candidate-{i}" for i in (1, 2, 3)
        if not records
        or (
            isinstance(records.get(f"candidate-{i}"), dict)
            and isinstance(records.get(f"candidate-{i}", {}).get("final_meta"), dict)
            and not records.get(f"candidate-{i}", {}).get("final_meta", {}).get("validation_errors")
        )
    ]
    if state.get("incumbent_present") is True:
        # Keep the incumbent's identity explicit so the reviewer can make an
        # informed retain/rebuild decision. Only the fresh proposals are
        # shuffled; D is always the current published baseline.
        random.Random(int(seed[:16], 16)).shuffle(labels)
        return seed, dict(zip(("A", "B", "C"), labels)) | {"D": "__incumbent__"}
    random.Random(int(seed[:16], 16)).shuffle(labels)
    return seed, dict(zip(("A", "B", "C"), labels))


def _read_valid_review(cap: Any, run_dir: Path, state: dict[str, Any]) -> tuple[dict[str, Any], str | None]:
    path = run_dir / "review/review.json"
    result = cap.load_json(path, {})
    meta = cap.load_json(run_dir / "review/review.meta.json", {})
    if not isinstance(result, dict) or not isinstance(meta, dict):
        raise ValueError("persisted Capability review must contain report and metadata objects")
    _, anonymous = cap._anonymous_candidates(state)
    hashes = {label: cap.file_sha(run_dir / "candidates" / f"{label}.json") for label in anonymous.values()}
    errors = cap.validate_review_report(result, run_dir, allow_incumbent=state.get("incumbent_present") is True)
    index = cap.load_json(run_dir / "analysis-input/analysis-index.json", {})
    declared = index.get("analysis_identity_sha256")
    content = {
        key: value for key, value in index.items()
        if key not in {"analysis_identity_sha256", "repository_identity"}
    }
    if declared != state["analysis_identity_sha256"] or cap.canonical_sha(content) != declared:
        errors.append("review_analysis_index_identity_invalid")
    for rel, expected in index.get("files", {}).items():
        copied = cap.repo_path(run_dir / "analysis-input", rel)
        if not copied.is_file() or cap.file_sha(copied) != expected:
            errors.append(f"review_prepared_input_drift:{rel}")
    receipt = meta.get("receipt") or {}
    if not isinstance(receipt, dict):
        receipt = {}
    if (
        meta.get("output_sha256") != (cap.file_sha(path) if path.is_file() else None)
        or meta.get("analysis_identity_sha256") != state["analysis_identity_sha256"]
        or meta.get("prompt_sha256") != cap.text_sha(cap._review_prompt(state))
        or meta.get("candidate_sha256") != hashes
        or meta.get("anonymous_mapping_sha256") != cap.canonical_sha(anonymous)
        or meta.get("runner_contract_model") != (state.get("runner") or {}).get("model")
        or meta.get("runner") != state.get("runner")
        or not receipt.get("model")
        or str(receipt.get("model")).lower() in {"auto", "automatic"}
        or receipt.get("model") != state.get("actual_model")
        or meta.get("model") != receipt.get("model")
        or receipt.get("model_tools") != []
    ):
        errors.append("review_execution_or_input_identity_invalid")
    if errors:
        raise ValueError("persisted Capability review invalid: " + ";".join(errors))
    selected = anonymous.get(str(result.get("selected")))
    if selected and result.get("corrections"):
        expected = cap.apply_review_corrections(
            cap.load_json(run_dir / "candidates" / f"{selected}.json", {}), result["corrections"]
        )
        expected = cap.normalize_candidate_for_validation(
            expected, cap.load_json(run_dir / "analysis-input/source-blocks.v1.json", {})
        )
        if cap.canonical_sha(cap.load_json(run_dir / "review/corrected-candidate.json", {})) != cap.canonical_sha(expected):
            raise ValueError("persisted corrected Capability candidate identity changed")
    return result, selected
