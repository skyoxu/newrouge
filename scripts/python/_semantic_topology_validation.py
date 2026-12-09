"""Validate source shapes and snapshot artifact hashes."""

from __future__ import annotations

from typing import Any


def _validate_minimum_shapes(m, documents: dict[str, Any], problems: list[dict[str, Any]]) -> None:
    expected = {
        "manifest": "newrouge.semantic-topology-manifest.v1",
        "source_blocks": "newrouge.source-blocks.v1",
        "requirements": "newrouge.semantic-requirements.v1",
        "capabilities": "newrouge.capabilities.v1",
        "edges": "newrouge.topology-edges.v1",
    }
    for key, schema_version in expected.items():
        document = documents.get(key)
        if not isinstance(document, dict):
            problems.append({"kind": "invalid_artifact_shape", "artifact": key})
            continue
        if document.get("schema_version") != schema_version:
            problems.append({"kind": "schema_version_mismatch", "artifact": key,
                             "expected": schema_version,
                             "actual": document.get("schema_version")})

    manifest = documents.get("manifest") if isinstance(documents.get("manifest"), dict) else {}
    for field in ("source_revision", "schema_revision", "generator_revision"):
        if not isinstance(manifest.get(field), str) or not manifest.get(field):
            problems.append({"kind": "manifest_missing_field", "field": field})
    if not m._sha_field(manifest.get("source_manifest_sha256")):
        problems.append({"kind": "manifest_invalid_source_manifest_hash"})

    for row in m._rows(documents.get("source_blocks"), "blocks", "source_blocks"):
        block_id = m._node_id("source_block", row)
        for field in ("source_path", "content_hash", "source_sha256"):
            if not isinstance(row.get(field), str) or not row.get(field):
                problems.append({"kind": "source_block_missing_field",
                                 "source_block_id": block_id, "field": field})
        if not isinstance(row.get("line_start"), int) or not isinstance(row.get("line_end"), int):
            problems.append({"kind": "source_block_invalid_line_range",
                             "source_block_id": block_id})
        elif row["line_start"] < 1 or row["line_end"] < row["line_start"]:
            problems.append({"kind": "source_block_invalid_line_range",
                             "source_block_id": block_id})
        if not m._sha_field(row.get("content_hash")):
            problems.append({"kind": "source_block_invalid_content_hash",
                             "source_block_id": block_id})

    valid_kinds = {
        "functional", "non_functional", "invariant", "failure", "scope",
        "metric", "constraint", "risk", "context", "rationale",
    }
    for row in m._rows(documents.get("requirements"), "requirements", "semantic_requirements", "atoms"):
        rid = m._node_id("requirement", row)
        if row.get("kind") not in valid_kinds:
            problems.append({"kind": "invalid_requirement_kind",
                             "requirement_id": rid, "value": row.get("kind")})
        if not isinstance(row.get("statement"), str) or not row.get("statement").strip():
            problems.append({"kind": "requirement_missing_statement", "requirement_id": rid})
        refs = row.get("source_block_ids")
        if not isinstance(refs, list) or not refs:
            problems.append({"kind": "requirement_missing_source_blocks", "requirement_id": rid})
        if not isinstance(row.get("delivery_relevant"), bool):
            problems.append({"kind": "requirement_invalid_delivery_relevance", "requirement_id": rid})
        for field in ("sink_policy", "status"):
            if not isinstance(row.get(field), str) or not row.get(field):
                problems.append({"kind": "requirement_missing_field",
                                 "requirement_id": rid, "field": field})

    for row in m._rows(documents.get("capabilities"), "capabilities"):
        cid = m._node_id("capability", row)
        if not isinstance(row.get("title"), str) or not row.get("title").strip():
            problems.append({"kind": "capability_missing_title", "capability_id": cid})
        refs = row.get("requirement_ids")
        if not isinstance(refs, list) or not refs:
            problems.append({"kind": "capability_missing_requirements", "capability_id": cid})

    for edge in m._rows(documents.get("edges"), "edges"):
        missing = [
            field for field in ("source_type", "source_id", "target_type", "target_id", "relation")
            if not isinstance(edge.get(field), str) or not edge.get(field)
        ]
        if missing:
            problems.append({"kind": "invalid_edge_shape", "missing_fields": missing})


def _validate_artifact_hashes(m, snapshot: Any, manifest: dict[str, Any], problems: list[dict[str, Any]]) -> None:
    bindings = manifest.get("artifacts")
    expected_paths = {
        m.TOPOLOGY_ARTIFACTS["source_blocks"],
        m.TOPOLOGY_ARTIFACTS["requirements"],
        m.TOPOLOGY_ARTIFACTS["capabilities"],
        m.TOPOLOGY_ARTIFACTS["edges"],
    }
    if not isinstance(bindings, dict):
        problems.append({"kind": "missing_artifact_bindings"})
        return
    for required_path in sorted(expected_paths):
        if required_path not in bindings:
            problems.append({"kind": "missing_artifact_binding", "path": required_path})
    for path, expected in bindings.items():
        if not isinstance(path, str) or not isinstance(expected, str):
            problems.append({"kind": "invalid_manifest_binding", "path": str(path)})
            continue
        if path not in getattr(snapshot, "paths", ()):
            problems.append({"kind": "missing_artifact", "path": path})
            continue
        data = snapshot.read_bytes(path)
        if path.lower().endswith(".json"):
            data = data.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
        actual = m._sha256(data)
        if expected.removeprefix("sha256:") != actual:
            problems.append({"kind": "artifact_hash_mismatch", "path": path,
                             "expected": expected, "actual": actual})


def _validate_source_hashes(m, snapshot: Any, source_blocks: list[dict[str, Any]], problems: list[dict[str, Any]]) -> None:
    paths = set(getattr(snapshot, "paths", ()))
    for row in source_blocks:
        block_id = m._node_id("source_block", row)
        path = row.get("source_path")
        expected = row.get("source_sha256") or row.get("source_file_sha256")
        if not isinstance(path, str) or not path:
            problems.append({"kind": "source_block_missing_path", "source_block_id": block_id})
            continue
        if path not in paths:
            problems.append({"kind": "source_file_missing", "source_block_id": block_id, "path": path})
            continue
        if not isinstance(expected, str) or not expected:
            problems.append({"kind": "source_block_missing_source_hash",
                             "source_block_id": block_id, "path": path})
            continue
        # Source ledgers hash UTF-8 text read with universal newlines. Artifact
        # bindings above remain byte-exact; only source text follows this contract.
        text = snapshot.read_bytes(path).decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
        actual = m._sha256(text.encode("utf-8"))
        if expected.removeprefix("sha256:") != actual:
            problems.append({"kind": "source_hash_mismatch", "source_block_id": block_id,
                             "path": path, "expected": expected, "actual": actual})
