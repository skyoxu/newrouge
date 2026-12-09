"""Prepare and compile independent extraction evidence."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _compile_obligations(m, results, blocks, errors):
    inventory: list[dict[str, Any]] = []
    accounting: list[dict[str, Any]] = []
    obligation_ids: set[str] = set()
    for row in results:
        block_id = str(row.get("block_id") or "")
        block = blocks.get(block_id)
        if block is None:
            continue
        row_errors: list[str] = []
        if str(row.get("block_content_hash") or "") != str(block.get("content_hash") or ""):
            row_errors.append("stale_block_content_hash")
        if row.get("delivery_potential") not in {True, False}:
            row_errors.append("delivery_potential_not_reviewed")
        obligations = row.get("obligations")
        if not isinstance(obligations, list):
            obligations = []
            row_errors.append("invalid_obligations_shape")
        disposition = str(row.get("disposition") or "").strip()
        if row.get("delivery_potential") is True and not obligations:
            row_errors.append("delivery_block_missing_obligation")
        if row.get("delivery_potential") is False and not obligations and disposition not in m.ALLOWED_DISPOSITIONS:
            row_errors.append("non_delivery_block_missing_disposition")
        emitted: list[str] = []
        for obligation in obligations:
            if not isinstance(obligation, dict):
                row_errors.append("invalid_obligation_shape")
                continue
            statement = str(obligation.get("statement") or "").strip()
            source_ids = [str(value) for value in obligation.get("source_block_ids", [block_id])]
            if not statement:
                row_errors.append("obligation_missing_statement")
                continue
            if not source_ids or any(value not in blocks for value in source_ids):
                row_errors.append("obligation_invalid_source_refs")
                continue
            oid = str(obligation.get("obligation_id") or "").strip()
            if not oid:
                oid = "OB-" + m._canonical_sha({
                    "source_block_ids": sorted(set(source_ids)),
                    "statement": " ".join(statement.split()).casefold(),
                })[:16].upper()
            if oid in obligation_ids:
                row_errors.append(f"duplicate_obligation_id:{oid}")
                continue
            obligation_ids.add(oid)
            emitted.append(oid)
            inventory.append({
                "obligation_id": oid,
                "statement": statement,
                "kind": str(obligation.get("kind") or "functional"),
                "priority": str(obligation.get("priority") or "P2").upper(),
                "delivery_relevant": bool(obligation.get("delivery_relevant", True)),
                "source_block_ids": sorted(set(source_ids)),
                "authority_refs": sorted(set(str(x) for x in obligation.get("authority_refs", []) if str(x).strip())),
            })
        if row_errors:
            errors.extend(f"{block_id}:{value}" for value in row_errors)
        accounting.append({
            "block_id": block_id,
            "block_content_hash": block.get("content_hash"),
            "delivery_potential": row.get("delivery_potential"),
            "disposition": disposition,
            "obligation_ids": emitted,
        })
    return inventory, accounting


def source_scope(
    m,
    root: Path,
    manifest: dict[str, Any],
    ledger: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, str], list[str]]:
    errors: list[str] = []
    if manifest.get("schema_version") != "chapter3.source-manifest.v1":
        errors.append("invalid_source_manifest_schema")
    if ledger.get("schema_version") != "newrouge.source-blocks.v1":
        errors.append("invalid_source_ledger_schema")
    if str(manifest.get("source_revision") or "") != str(ledger.get("source_revision") or ""):
        errors.append("source_revision_mismatch")
    if str(manifest.get("manifest_sha256") or "") != str(ledger.get("source_manifest_sha256") or ""):
        errors.append("source_manifest_binding_mismatch")

    manifest_sources = {
        str(row.get("path") or ""): row
        for row in manifest.get("sources", [])
        if isinstance(row, dict) and str(row.get("path") or "").strip()
    }
    texts: dict[str, str] = {}
    scope: list[dict[str, Any]] = []
    for path, row in sorted(manifest_sources.items()):
        source_path = root / path
        if not source_path.is_file():
            errors.append(f"source_missing:{path}")
            continue
        text = source_path.read_text(encoding="utf-8")
        texts[path] = text
        actual = m._sha_text(text)
        expected = str(row.get("sha256") or "").removeprefix("sha256:")
        if not expected or actual != expected:
            errors.append(f"source_hash_mismatch:{path}")
        scope.append({
            "path": path,
            "source_type": row.get("source_type"),
            "sha256": "sha256:" + actual,
            "block_count": int(row.get("block_count") or 0),
        })

    blocks = [row for row in ledger.get("blocks", []) if isinstance(row, dict)]
    if int(manifest.get("block_count") or len(blocks)) != len(blocks):
        errors.append("source_block_count_mismatch")
    seen_ids: set[str] = set()
    by_path_count: dict[str, int] = {}
    for block in blocks:
        block_id = str(block.get("block_id") or "")
        path = str(block.get("source_path") or "")
        if not block_id or block_id in seen_ids:
            errors.append(f"invalid_or_duplicate_block_id:{block_id or 'missing'}")
            continue
        seen_ids.add(block_id)
        by_path_count[path] = by_path_count.get(path, 0) + 1
        text = texts.get(path)
        if text is None:
            errors.append(f"block_source_unavailable:{block_id}")
            continue
        try:
            raw = m._source_slice(text, block)
        except ValueError:
            errors.append(f"block_source_range_invalid:{block_id}")
            continue
        expected_raw = str(block.get("raw_text") or "").rstrip()
        if raw != expected_raw:
            errors.append(f"block_raw_source_mismatch:{block_id}")
        expected_hash = str(block.get("content_hash") or "").removeprefix("sha256:")
        if not expected_hash or m._sha_text(expected_raw) != expected_hash:
            errors.append(f"block_content_hash_mismatch:{block_id}")
        expected_source = str(block.get("source_sha256") or "").removeprefix("sha256:")
        if expected_source and m._sha_text(text) != expected_source:
            errors.append(f"block_source_hash_mismatch:{block_id}")

    for row in scope:
        expected = int(row.get("block_count") or 0)
        actual = by_path_count.get(str(row["path"]), 0)
        if expected != actual:
            errors.append(f"source_scope_block_count_mismatch:{row['path']}")
    return scope, texts, sorted(set(errors))


def build_cache_key(
    m,
    manifest_path: Path,
    ledger_path: Path,
    manifest: dict[str, Any],
    *,
    parser_revision: str,
    extractor_revision: str,
) -> dict[str, str]:
    return {
        "source_manifest_sha": str(manifest.get("manifest_sha256") or ("sha256:" + m._sha_file(manifest_path))),
        "source_block_ledger_sha": "sha256:" + m._sha_file(ledger_path),
        "parser_revision": parser_revision,
        "extractor_revision": extractor_revision,
    }


def prepare_extraction_b(
    m,
    root: Path,
    *,
    manifest_path: Path,
    ledger_path: Path,
    candidate_path: Path,
    snapshot_path: Path,
    parser_revision: str,
    extractor_revision: str,
) -> dict[str, Any]:
    manifest = m._load_json(manifest_path, {})
    ledger = m._load_json(ledger_path, {})
    scope, texts, errors = m.source_scope(root, manifest, ledger)
    cache_key = m.build_cache_key(
        manifest_path, ledger_path, manifest,
        parser_revision=parser_revision,
        extractor_revision=extractor_revision,
    )
    snapshot_id = "EXB-" + m._canonical_sha(cache_key)[:20].upper()
    prior = m._load_json(snapshot_path, {})
    if (
        not errors
        and prior.get("schema_version") == m.SNAPSHOT_SCHEMA
        and prior.get("status") == "complete"
        and prior.get("cache_key") == cache_key
        and prior.get("extraction_b_snapshot_id") == snapshot_id
    ):
        return {
            "status": "cache_hit",
            "extraction_b_snapshot_id": snapshot_id,
            "cache_key": cache_key,
            "snapshot_path": snapshot_path.as_posix(),
            "candidate_path": candidate_path.as_posix(),
            "source_scope_errors": [],
        }

    block_results: list[dict[str, Any]] = []
    for block in ledger.get("blocks", []):
        if not isinstance(block, dict):
            continue
        path = str(block.get("source_path") or "")
        text = texts.get(path, "")
        raw = m._source_slice(text, block) if text else str(block.get("raw_text") or "").rstrip()
        block_results.append({
            "block_id": str(block.get("block_id") or ""),
            "source_path": path,
            "heading_path": list(block.get("heading_path") or []),
            "line_start": block.get("line_start"),
            "line_end": block.get("line_end"),
            "block_content_hash": block.get("content_hash"),
            "raw_source": raw,
            "review_status": "review_required",
            "delivery_potential": None,
            "disposition": "",
            "obligations": [],
        })
    candidate = {
        "schema_version": "newrouge.independent-extraction-b.candidate.v1",
        "generated_at_utc": m.dt.datetime.now(m.dt.timezone.utc).isoformat(),
        "source_revision": ledger.get("source_revision"),
        "extraction_b_snapshot_id": snapshot_id,
        "cache_key": cache_key,
        "source_scope": scope,
        "source_scope_errors": errors,
        "block_results": block_results,
        "instructions": {
            "independence": "Review every raw_source directly. Do not use Chapter 3 task mappings to select or omit blocks.",
            "completion": "Every block must set delivery_potential and either obligations or a valid non-delivery disposition.",
        },
    }
    m._write_json(candidate_path, candidate)
    return {
        "status": "blocked" if errors else "review_required",
        "extraction_b_snapshot_id": snapshot_id,
        "cache_key": cache_key,
        "candidate_path": candidate_path.as_posix(),
        "snapshot_path": snapshot_path.as_posix(),
        "source_scope_errors": errors,
    }


def compile_extraction_b(
    m,
    root: Path,
    *,
    manifest_path: Path,
    ledger_path: Path,
    candidate_path: Path,
    snapshot_path: Path,
    parser_revision: str,
    extractor_revision: str,
) -> dict[str, Any]:
    manifest = m._load_json(manifest_path, {})
    ledger = m._load_json(ledger_path, {})
    candidate = m._load_json(candidate_path, {})
    scope, _texts, scope_errors = m.source_scope(root, manifest, ledger)
    cache_key = m.build_cache_key(
        manifest_path, ledger_path, manifest,
        parser_revision=parser_revision,
        extractor_revision=extractor_revision,
    )
    snapshot_id = "EXB-" + m._canonical_sha(cache_key)[:20].upper()
    errors = list(scope_errors)
    if candidate.get("schema_version") != "newrouge.independent-extraction-b.candidate.v1":
        errors.append("invalid_extraction_candidate_schema")
    if candidate.get("cache_key") != cache_key:
        errors.append("extraction_candidate_cache_key_mismatch")
    if candidate.get("extraction_b_snapshot_id") != snapshot_id:
        errors.append("extraction_candidate_snapshot_id_mismatch")

    blocks = {
        str(row.get("block_id") or ""): row
        for row in ledger.get("blocks", [])
        if isinstance(row, dict) and row.get("block_id")
    }
    results = [
        row for row in candidate.get("block_results", [])
        if isinstance(row, dict)
    ]
    ids = [str(row.get("block_id") or "") for row in results]
    if set(ids) != set(blocks) or len(ids) != len(set(ids)):
        errors.append("extraction_candidate_block_coverage_invalid")

    inventory, accounting = _compile_obligations(m, results, blocks, errors)
    snapshot = {
        "schema_version": m.SNAPSHOT_SCHEMA,
        "generated_at_utc": m.dt.datetime.now(m.dt.timezone.utc).isoformat(),
        "status": "blocked" if errors else "complete",
        "source_revision": ledger.get("source_revision"),
        "extraction_b_snapshot_id": snapshot_id,
        "cache_key": cache_key,
        "source_scope": scope,
        "source_scope_errors": sorted(set(scope_errors)),
        "source_accounting": accounting,
        "semantic_inventory": inventory,
        "errors": sorted(set(errors)),
    }
    m._write_json(snapshot_path, snapshot)
    return snapshot
