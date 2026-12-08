"""Pure Capability candidate and review-report structural validation helpers."""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any

from _planning_skill_common import load_json

CANDIDATE_SCHEMA = "newrouge.capability-candidate.v1"
REVIEW_SCHEMA = "newrouge.capability-review.v2"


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


def _validate_capability_rows(
    capabilities: list[Any], requirements: dict[str, Any], blocks: set[str],
) -> tuple[list[str], dict[str, set[str]]]:
    errors: list[str] = []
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
    return errors, membership


def validate_candidate(
    candidate: dict[str, Any], ledger: dict[str, Any], semantics: dict[str, Any], analysis_sha: str,
) -> list[str]:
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
    cap_errors, membership = _validate_capability_rows(capabilities, requirements, blocks)
    errors.extend(cap_errors)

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


def _review_evidence_scope(
    run_dir: Path, *, allow_incumbent: bool,
) -> tuple[set[str], dict[str, str], dict[str, set[str]]]:
    index = load_json(run_dir / "analysis-input/analysis-index.json", {})
    known_paths = {"analysis-input/" + p for p in index.get("files", {})}
    source_aliases: dict[str, str] = {}
    for analysis_path in index.get("files", {}):
        prefix = "sources/"
        if isinstance(analysis_path, str) and analysis_path.startswith(prefix):
            original = analysis_path[len(prefix):]
            prepared = "analysis-input/" + analysis_path
            source_aliases[original] = prepared
            known_paths.add(original)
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
    return known_paths, source_aliases, ids_by_path


def _validate_review_evidence_refs(
    refs: list[Any], run_dir: Path, *, allow_incumbent: bool,
) -> list[str]:
    known_paths, source_aliases, ids_by_path = _review_evidence_scope(run_dir, allow_incumbent=allow_incumbent)
    source_ids = set().union(*ids_by_path.values())
    errors: list[str] = []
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
            resolved = False
        if not resolved:
            errors.append(f"review_evidence_ref_unresolvable:{value}")
        else:
            has_source |= (prepared_base.startswith("analysis-input/sources/")
                or prepared_base in ids_by_path)
    if not has_source:
        errors.append("review_authoritative_source_evidence_missing")
    return errors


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
    all_refs = list(refs)
    for correction in result.get("corrections") if isinstance(result.get("corrections"), list) else []:
        if isinstance(correction, dict) and isinstance(correction.get("evidence_refs"), list):
            all_refs.extend(correction["evidence_refs"])
    errors.extend(_validate_review_evidence_refs(all_refs, run_dir, allow_incumbent=bool(allow_incumbent)))
    return errors
