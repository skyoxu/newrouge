"""Check source coverage, authority binding and unresolved delivery."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def projection_checks(m, root: Path, ledger: dict[str, Any], semantics: dict[str, Any], *, hash_reader) -> dict[str, Any]:
    binding_mismatches = []
    ledger_revision = str(ledger.get("source_revision") or "")
    semantic_revision = str(semantics.get("source_revision") or "")
    if not semantic_revision or semantic_revision != ledger_revision:
        binding_mismatches.append({
            "field": "source_revision",
            "ledger": ledger_revision,
            "semantics": semantic_revision,
        })
    ledger_manifest = str(ledger.get("source_manifest_sha256") or "")
    semantic_manifest = str(semantics.get("source_manifest_sha256") or "")
    if not semantic_manifest or semantic_manifest != ledger_manifest:
        binding_mismatches.append({
            "field": "source_manifest_sha256",
            "ledger": ledger_manifest,
            "semantics": semantic_manifest,
        })

    blocks = {
        str(row.get("block_id")): row
        for row in ledger.get("blocks", [])
        if isinstance(row, dict) and row.get("block_id")
    }
    accounting_rows = [
        row for row in semantics.get("source_accounting", [])
        if isinstance(row, dict) and row.get("block_id")
    ]
    accounting_ids = [str(row.get("block_id")) for row in accounting_rows]
    duplicate_accounting = sorted({
        block_id for block_id in accounting_ids if accounting_ids.count(block_id) > 1
    })
    accounting = {str(row.get("block_id")): row for row in accounting_rows}
    unaccounted = sorted(set(blocks) - set(accounting))
    unknown_accounting = sorted(set(accounting) - set(blocks))

    invalid_semantics, requirements = _validate_requirements(m, semantics, blocks)
    invalid_source_accounting = _validate_accounting(m, requirements, accounting_rows, blocks)
    source_hash_drift = _check_source_hashes(m, root, blocks, hash_reader)
    unresolved_delivery, unresolved_requirements = _find_unresolved(accounting, requirements)
    return {
        "binding_mismatches": binding_mismatches,
        "duplicate_accounting_blocks": duplicate_accounting,
        "unaccounted_source_blocks": unaccounted,
        "unknown_accounting_blocks": unknown_accounting,
        "invalid_semantics": invalid_semantics,
        "invalid_source_accounting": invalid_source_accounting,
        "source_hash_drift": source_hash_drift,
        "unresolved_delivery_potential": sorted(unresolved_delivery),
        "unresolved_delivery_requirements": sorted(unresolved_requirements),
        "source_block_count": len(blocks),
        "semantic_requirement_count": len(requirements),
    }


def _validate_requirements(m, semantics, blocks):
    invalid_semantics = []
    requirements = [row for row in semantics.get("requirements", []) if isinstance(row, dict)]
    ids = set()
    for row in requirements:
        rid = str(row.get("requirement_id") or "")
        issues = []
        if not rid or rid in ids:
            issues.append("missing_or_duplicate_id")
        ids.add(rid)
        if row.get("kind") not in m.VALID_KINDS:
            issues.append("invalid_kind")
        if not str(row.get("statement") or "").strip():
            issues.append("missing_statement")
        refs = row.get("source_block_ids")
        if not isinstance(refs, list) or not refs or any(str(ref) not in blocks for ref in refs):
            issues.append("invalid_source_block_ids")
        if not isinstance(row.get("delivery_relevant"), bool):
            issues.append("invalid_delivery_relevant")
        if not str(row.get("sink_policy") or "").strip():
            issues.append("missing_sink_policy")
        status = str(row.get("status") or "").strip().casefold()
        if not status:
            issues.append("missing_status")
        elif status not in m.VALID_REQUIREMENT_STATUSES:
            issues.append("invalid_status")
        if issues:
            invalid_semantics.append({"requirement_id": rid, "issues": issues})
    return invalid_semantics, requirements



def _validate_accounting(m, requirements, accounting_rows, blocks):
    requirements_by_id = {
        str(row.get("requirement_id")): row
        for row in requirements
        if row.get("requirement_id")
    }
    invalid_source_accounting = []
    for row in accounting_rows:
        block_id = str(row.get("block_id") or "")
        issues = []
        block = blocks.get(block_id)
        if block is None:
            continue
        if str(row.get("block_content_hash") or "") != str(block.get("content_hash") or ""):
            issues.append("stale_block_content_hash")
        disposition = str(row.get("disposition") or "").strip()
        if disposition not in m.VALID_SOURCE_DISPOSITIONS:
            issues.append("invalid_disposition")
        if not isinstance(row.get("delivery_potential"), bool):
            issues.append("invalid_delivery_potential")
        requirement_ids = row.get("requirement_ids")
        if not isinstance(requirement_ids, list):
            issues.append("invalid_requirement_ids")
        else:
            for rid_value in requirement_ids:
                rid = str(rid_value)
                requirement = requirements_by_id.get(rid)
                if requirement is None:
                    issues.append(f"unknown_requirement_id:{rid}")
                    continue
                if block_id not in {
                    str(value) for value in requirement.get("source_block_ids", [])
                }:
                    issues.append(f"requirement_source_mismatch:{rid}")
        if issues:
            invalid_source_accounting.append({
                "block_id": block_id,
                "issues": issues,
            })
    return invalid_source_accounting



def _check_source_hashes(m, root, blocks, hash_reader):
    source_hash_drift = []
    seen_paths = set()
    for block in blocks.values():
        source_path = str(block.get("source_path") or "")
        if not source_path or source_path in seen_paths:
            continue
        seen_paths.add(source_path)
        path = root / source_path
        if not path.is_file():
            source_hash_drift.append({"path": source_path, "reason": "missing"})
            continue
        actual = hash_reader(path) if hash_reader else m.sha256_file(path)
        expected = str(block.get("source_sha256") or "").removeprefix("sha256:")
        if actual != expected:
            source_hash_drift.append({
                "path": source_path,
                "reason": "hash_mismatch",
                "expected": expected,
                "actual": actual,
            })
    return source_hash_drift



def _find_unresolved(accounting, requirements):
    def resolved_decision(value: Any) -> bool:
        return (
            isinstance(value, dict)
            and str(value.get("owner") or "").strip()
            and str(value.get("reason") or "").strip()
            and str(value.get("resolved_disposition") or "") in {
                "deferred", "out_of_scope", "adr_owned", "context", "rationale",
            }
        )

    unresolved_delivery = []
    unresolved_requirements = []
    for block_id, row in accounting.items():
        if str(row.get("disposition")) != "unresolved" or not bool(row.get("delivery_potential")):
            continue
        if not resolved_decision(row.get("decision")):
            unresolved_delivery.append(block_id)

    for row in requirements:
        if row.get("delivery_relevant") is not True:
            continue
        if (
            str(row.get("status") or "").casefold() != "unresolved"
            and str(row.get("disposition") or "").casefold() != "unresolved"
        ):
            continue
        rid = str(row.get("requirement_id") or "")
        if not resolved_decision(row.get("decision")):
            unresolved_requirements.append(rid)
            unresolved_delivery.append(rid)
    return unresolved_delivery, unresolved_requirements
