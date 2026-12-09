#!/usr/bin/env python3
"""Read-only semantic delivery topology projection helpers.

Repository source remains authority. This module never invents semantic nodes and
never mutates Taskmaster. It validates and projects registered topology artifacts
when they exist, otherwise it returns an explicit legacy/unavailable view.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

# Package imports from the repository root also need the flat codec dependencies.
_MODULE_DIR = str(Path(__file__).resolve().parent)
if _MODULE_DIR not in sys.path:
    sys.path.insert(0, _MODULE_DIR)

import _semantic_topology_model as _model
import _semantic_topology_validation as _validation
import _semantic_topology_relations as _relations
import _semantic_topology_projection as _projection
import _semantic_topology_loading as _loading
import _semantic_topology_design as _design
from _plan_mvg_runtime import _LiveModuleProxy
import _b_route_codec as codec

_M = _LiveModuleProxy()
_M.bind(globals())

TOPOLOGY_DIR = "docs/planning/semantic-topology"
TOPOLOGY_ARTIFACTS = {
    "manifest": f"{TOPOLOGY_DIR}/topology-manifest.v1.json",
    "source_blocks": f"{TOPOLOGY_DIR}/source-blocks.v1.json",
    "requirements": f"{TOPOLOGY_DIR}/semantic-requirements.v1.json",
    "capabilities": f"{TOPOLOGY_DIR}/capabilities.v1.json",
    "edges": f"{TOPOLOGY_DIR}/topology-edges.v1.json",
}
WORKSPACE_TOPOLOGY = Path("logs/ci/project-health-knowledge/topology/workspace-latest.json")
WORKSPACE_TOPOLOGY_ATTEMPT = Path("logs/ci/project-health-knowledge/topology/workspace-last-attempt.json")
WORKSPACE_TOPOLOGY_STABLE = Path("logs/ci/project-health-knowledge/topology/workspace-latest-successful.json")
WORKSPACE_TOPOLOGY_STABILIZED = Path("logs/ci/project-health-knowledge/topology/workspace-latest-stabilized.json")


def _sha256(data: bytes) -> str:
    return _model._sha256(_M, data)


def _rows(value: Any, *keys: str) -> list[dict[str, Any]]:
    return _model._rows(_M, value, *keys)


def _identity(kind: str, revision: str | None, authority_ref: str | None = None) -> dict[str, Any]:
    return _model._identity(_M, kind, revision, authority_ref)


def unavailable_topology(kind: str, revision: str | None, reason: str,
                         authority_ref: str | None = None) -> dict[str, Any]:
    return _model.unavailable_topology(_M, kind, revision, reason, authority_ref)


def _node_id(kind: str, row: dict[str, Any]) -> str | None:
    return _model._node_id(_M, kind, row)


def _edge_endpoint(edge: dict[str, Any], side: str) -> tuple[str | None, str | None]:
    return _model._edge_endpoint(_M, edge, side)


def _task_rows(task_details: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    return _model._task_rows(_M, task_details)


def _acceptance_rows(task_details: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """Project existing task-view acceptance authority into stable read-only nodes."""
    return _model._acceptance_rows(_M, task_details)


def _sha_field(value: Any) -> bool:
    return _model._sha_field(_M, value)


def _validate_minimum_shapes(documents: dict[str, Any],
                             problems: list[dict[str, Any]]) -> None:
    return _validation._validate_minimum_shapes(_M, documents, problems)


def _validate_artifact_hashes(snapshot: Any, manifest: dict[str, Any],
                              problems: list[dict[str, Any]]) -> None:
    return _validation._validate_artifact_hashes(_M, snapshot, manifest, problems)


def _validate_source_hashes(snapshot: Any, source_blocks: list[dict[str, Any]],
                            problems: list[dict[str, Any]]) -> None:
    return _validation._validate_source_hashes(_M, snapshot, source_blocks, problems)


CAPABILITY_EVIDENCE_RELATIONS = frozenset({
    ("capability", "grouped_by", "requirement", "reverse"),
    ("capability", "implemented_by", "task", "forward"),
    ("requirement", "implemented_by", "task", "forward"),
    ("requirement", "projects_to", "source_block", "reverse"),
})


def resolve_relation_closure(*, source_blocks: Any, requirements: Any,
                             capabilities: Any, edges: Any,
                             seed_nodes: list[tuple[str, str]],
                             tasks: Any = None,
                             allowed_node_types: set[str] | None = None,
                             traversal_rules: frozenset[tuple[str, str, str, str]] | None = None,
                             acceptance: Any = None) -> dict[str, Any]:
    """Resolve a deterministic, read-only closure over registered topology edges."""
    return _relations.resolve_relation_closure(
        _M, source_blocks=source_blocks, requirements=requirements, capabilities=capabilities, edges=edges, seed_nodes=seed_nodes, tasks=tasks, allowed_node_types=allowed_node_types, traversal_rules=traversal_rules, acceptance=acceptance,
    )


def build_topology_view(identity: dict[str, Any], manifest: dict[str, Any],
                        source_blocks_doc: Any, requirements_doc: Any,
                        capabilities_doc: Any, edges_doc: Any,
                        task_details: list[dict[str, Any]] | None = None,
                        problems: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return _projection.build_topology_view(
        _M, identity, manifest, source_blocks_doc, requirements_doc, capabilities_doc, edges_doc, task_details, problems,
    )


def load_topology_from_snapshot(snapshot: Any,
                                task_details: list[dict[str, Any]] | None = None,
                                identity_kind: str = "main") -> dict[str, Any]:
    return _loading.load_topology_from_snapshot(_M, snapshot, task_details, identity_kind)


def load_workspace_topology(root: Path, view: str = "attempt") -> dict[str, Any]:
    return _loading.load_workspace_topology(_M, root, view)


def attach_scene_design_trace(scene_graph: dict[str, Any], topology: dict[str, Any],
                              task_details: list[dict[str, Any]]) -> None:
    return _design.attach_scene_design_trace(_M, scene_graph, topology, task_details)
