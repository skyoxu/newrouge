"""Read-only B-route governed reverse impact closure (Story 4.1).

This module builds directed causal reverse impact edges from committed B-route
records (catalog, plans, Stage-3C/4/5 bindings, task origins), the Taskmaster
triplet, contract/scene/adapter/test-infrastructure paths, and cumulative MVG
manifests. It computes a cycle-safe, deduplicated transitive closure for
explicit change roots, expands conservatively on missing edges, unreadable
inputs, pending journals or unknown mappings, and seals a full typed impact
proof that can be selectively revalidated per partition.

Requirement and responsible-Task relations reached from a Flow are recorded as
accounting-only edges: they are reported as impacted but never feed back into
unrelated Flows that merely share a Requirement or Capability.

It only accounts for impact. It never runs tests, mutates Task status, moves a
publish pointer, retires Flows/tests, or enables the B route by default.
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import copy
import json
import os
import re
import time
from collections import deque
from pathlib import Path
from typing import Any, Iterable

import _b_route_codec as codec
import _b_route_inventory as inventory
from _b_route_flow_graph import components
from functools import partial as _bind_child
from _plan_mvg_runtime import _LiveModuleProxy
import _b_route_impact_closure_core_primitives as _core_primitives
import _b_route_impact_closure_safe_paths as _safe_paths
import _b_route_impact_closure_record_paths as _record_paths
import _b_route_impact_closure_ownership_uses as _ownership_uses
import _b_route_impact_closure_plan_ingestion as _plan_ingestion
import _b_route_impact_closure_manifest_ingestion as _manifest_ingestion
import _b_route_impact_closure_triplet_graph_edges as _triplet_graph_edges
import _b_route_impact_closure_catalog_ingestion as _catalog_ingestion
import _b_route_impact_closure_graph_finalize as _graph_finalize
import _b_route_impact_closure_root_resolution as _root_resolution
import _b_route_impact_closure_compute_payload as _compute_payload
import _b_route_impact_closure_proof_identities as _proof_identities
import _b_route_impact_closure_output_handling as _output_handling
import _b_route_impact_closure_boundary_entrypoints as _boundary_entrypoints
import _b_route_impact_closure_proof_integrity as _proof_integrity
import _b_route_impact_closure_proof_revalidation as _proof_revalidation

_OWNER = _LiveModuleProxy()
_OWNER.bind(globals())
from _b_route_impact_closure_constants import (
    SCHEMA, GRAPH_SCHEMA, MVG_SCHEMA, CATALOG_SCHEMA, CATALOG_PATH, ORIGINS_PATH, TASKS_PATH,
    VIEW_PATHS, MANIFEST_DIR, CONTRACTS_DIR, OPERATIONS_STORE, LEGACY_PLANNING_DIRS,
    PENDING_MARKERS, INVARIANT_FLAGS, ENTITY_KINDS, PATH_KINDS, DEFINITION_KINDS, LOCAL_ID_KINDS,
    OWNED_DEFINITION_KINDS, PART_KINDS, ROOT_ALIASES, REPORTED_LISTS, REPORTED_KINDS,
    NONEMPTY_LISTS, OBL_LINK_KINDS, TEST_INFRA_PREFIXES, SCENE_SUFFIXES, TASK_VOLATILE_FIELDS,
    KNOWN_PARTITION_PREFIXES, FILTER_PARTITION, IDENTITY_FIELDS, FILE_MODES, PROOF_VOLATILE_FIELDS,
    DIGEST_RE, IDENT_RE, LOOSE_IDENT_RE, TASK_ID_RE, RES_RE, NAMESPACE_RE, SYMBOL_RE,
    INVALID_ARGUMENT_CODES, IMPL_PART, STAGE4_OBL_PREFIX, STAGE5_OBL_PREFIX,
    TERMINAL_JOURNAL_STATES, MAX_IMPORT_SCAN, ACCOUNTING_EDGES, ACCOUNTING_FOLLOW,
)


def _err(
    code: codec.ReasonCode, expected: Any, actual: Any=None, entity: str | None=None,
    stage: codec.Stage=codec.Stage.CONTENT,
) -> codec.CodecError:
    return _core_primitives._err(_OWNER, code, expected, actual, entity, stage)
_dumps = _bind_child(_core_primitives._dumps, _OWNER)
_canonical_bytes = _bind_child(_core_primitives._canonical_bytes, _OWNER)
_elapsed = _bind_child(_core_primitives._elapsed, _OWNER)

# ---------------------------------------------------------------------------
# Path and argument validation
# ---------------------------------------------------------------------------

_validate_root = _bind_child(_safe_paths._validate_root, _OWNER)

def _normalize_rel(value: Any, *, allow_logs: bool=False) -> str:
    return _safe_paths._normalize_rel(_OWNER, value, allow_logs=allow_logs)


def _safe_target(root: Path, rel: str, *, allow_logs: bool=False) -> Path:
    return _safe_paths._safe_target(_OWNER, root, rel, allow_logs=allow_logs)


def validate_output_path(root: Path, value: Any, *, suffix: str) -> tuple[Path, str]:
    """Validate an optional report/events path: canonical, under logs/, no reparse ancestors."""
    return _safe_paths.validate_output_path(_OWNER, root, value, suffix=suffix)


def _read_bytes(root: Path, rel: str, *, allow_logs: bool=False) -> bytes | None:
    return _safe_paths._read_bytes(_OWNER, root, rel, allow_logs=allow_logs)


def _read_json(root: Path, rel: str, *, allow_logs: bool=False) -> tuple[Any, bytes] | None:
    return _safe_paths._read_json(_OWNER, root, rel, allow_logs=allow_logs)


def _file_exists(root: Path, rel: str, *, allow_logs: bool=False) -> bool:
    """Leaf and ancestor reparse-safe existence check (never a raw Path.is_file bypass)."""
    return _safe_paths._file_exists(_OWNER, root, rel, allow_logs=allow_logs)


def _safe_listdir(root: Path, rel: str, *, allow_logs: bool=False) -> tuple[list[str], list[str], bool]:
    """Return (files, dirs, safe) for one directory level without following reparse points."""
    return _safe_paths._safe_listdir(_OWNER, root, rel, allow_logs=allow_logs)
_classify_path = _bind_child(_record_paths._classify_path, _OWNER)
_try_path = _bind_child(_record_paths._try_path, _OWNER)
_owned_paths = _bind_child(_record_paths._owned_paths, _OWNER)
_walk_paths = _bind_child(_record_paths._walk_paths, _OWNER)
_strip_volatile = _bind_child(_record_paths._strip_volatile, _OWNER)
_str_ids = _bind_child(_record_paths._str_ids, _OWNER)
_task_ids = _bind_child(_record_paths._task_ids, _OWNER)
_tag_payload = _bind_child(_record_paths._tag_payload, _OWNER)
_meta_ids = _bind_child(_record_paths._meta_ids, _OWNER)

# ---------------------------------------------------------------------------
# Graph model
# ---------------------------------------------------------------------------

class _Graph:
    def __init__(self) -> None:
        self.nodes: dict[str, dict[str, Any]] = {}
        self.adj: dict[str, dict[str, list[tuple[str, str, str]]]] = {}
        self.gaps: list[dict[str, Any]] = []
        self.inputs: list[dict[str, Any]] = []
        self.path_index: dict[str, str] = {}
        self.local_index: dict[tuple[str, str], set[str]] = {}
        self.plans: dict[str, dict[str, Any]] = {}
        self.manifests: dict[str, str] = {}
        self.pending: list[tuple[str, str, str, str, str]] = []
        self.topo: dict[str, set[str]] = {}
        self.file_cat: dict[str, str] = {}
        self.def_owners: dict[tuple[str, str], tuple[str, Any]] = {}
        self.obl_links: dict[str, set[str]] = {}
        self.contract_index: dict[str, set[str]] | None = None

    def node(self, kind: str, entity_id: str, *, partition: str | None = None, authority: str | None = None) -> str:
        key = f"{kind}:{entity_id}"
        rec = self.nodes.get(key)
        if rec is None:
            rec = {"kind": kind, "id": entity_id, "availability": None, "semantic_owner": None, "regression": False,
                   "authorities": set(), "partitions": set(), "flags": set(), "links": set()}
            self.nodes[key] = rec
            self.adj[key] = {}
            if kind == "task":
                rec["partitions"].add(f"task:{entity_id}")
            elif kind == "plan":
                rec["partitions"].add(f"plan:{entity_id}")
            elif kind == "manifest":
                rec["partitions"].add(f"manifest:{entity_id}")
            elif kind in PATH_KINDS:
                rec["partitions"].add(f"path:{entity_id}")
                self.path_index.setdefault(entity_id, key)
            if kind in LOCAL_ID_KINDS or kind in DEFINITION_KINDS:
                local = entity_id.split(":", 1)[1] if ":" in entity_id else entity_id
                self.local_index.setdefault((kind, local), set()).add(key)
        if partition:
            rec["partitions"].add(partition)
        if authority:
            rec["authorities"].add(authority)
        return key

    def path_node(self, rel: str, *, partition: str | None = None, authority: str | None = None,
                  category: str | None = None) -> str:
        if category:
            self.file_cat.setdefault(rel, category)
        existing = self.path_index.get(rel)
        if existing is not None:
            rec = self.nodes[existing]
            if partition:
                rec["partitions"].add(partition)
            if authority:
                rec["authorities"].add(authority)
            return existing
        return self.node(_classify_path(rel), rel, partition=partition, authority=authority)

    def owner(self, key: str, owner_plan_id: str | None, kind: str, entity_id: str, revision: Any) -> None:
        rec = self.nodes[key]
        if rec["semantic_owner"] is None:
            rec["semantic_owner"] = {"owner_plan_id": owner_plan_id, "kind": kind, "id": entity_id,
                                     "revision": revision}

    def edge(self, upstream: str, downstream: str, kind: str, authority: str, partition: str) -> None:
        if upstream == downstream:
            return
        bucket = self.adj[upstream].setdefault(downstream, [])
        entry = (kind, authority, partition)
        if entry not in bucket:
            bucket.append(entry)
        for key in (upstream, downstream):
            self.nodes[key]["partitions"].add(partition)
            self.nodes[key]["authorities"].add(authority)
        up_kind, down_kind = self.nodes[upstream]["kind"], self.nodes[downstream]["kind"]
        if up_kind == "obligation" and down_kind in OBL_LINK_KINDS:
            self.obl_links.setdefault(downstream, set()).add(upstream)
        elif down_kind == "obligation" and up_kind in OBL_LINK_KINDS:
            self.obl_links.setdefault(upstream, set()).add(downstream)

    def topo_edge(self, upstream: str, downstream: str) -> None:
        """Directed flow/task/requirement topology edge used only for genuine cycle witnesses."""
        self.topo.setdefault(upstream, set()).add(downstream)
        self.topo.setdefault(downstream, set())

    def gap(self, entity: str, reason: str, owning_stage: str, authority: str, partition: str,
            *, trigger: str = "reach") -> None:
        item = {"entity": entity, "reason": reason, "owning_stage": owning_stage, "authority_ref": authority,
                "partition_key": partition, "trigger": trigger}
        if item not in self.gaps:
            self.gaps.append(item)

    def add_input(self, category: str, locator: str, partitions: Iterable[str], raw: bytes, normalized: Any,
                  mode: str) -> None:
        self.inputs.append({
            "category": category,
            "locator": locator,
            "partition_keys": sorted(set(partitions)),
            "raw_digest": codec.raw_digest(raw),
            "normalized_digest": codec.canonical_digest(normalized),
            "normalization_mode": mode,
            "codec_version": codec.CODEC_VERSION,
        })


def _use_key(graph: _Graph, use: Any, default_plan: str, partition: str, authority: str, default_kind: str | None=None) -> str | None:
    return _ownership_uses._use_key(_OWNER, graph, use, default_plan, partition, authority, default_kind)


def _link_owned(
    graph: _Graph, root: Path, ref: Any, downstream: str, kind: str, auth: str, part: str,
    stage: str, *, category: str | None=None, require_exists: bool=True,
) -> tuple[list[str], bool]:
    """Wire OwnedRef ``files[].path`` entries into the graph; invalid or missing refs expand conservatively."""
    return _ownership_uses._link_owned(_OWNER, graph, root, ref, downstream, kind, auth, part, stage, category=category, require_exists=require_exists)
_topo_flow_node = _bind_child(_ownership_uses._topo_flow_node, _OWNER)
_process_plan = _bind_child(_plan_ingestion._process_plan, _OWNER)
_flow_link = _bind_child(_plan_ingestion._flow_link, _OWNER)
_other_verification = _bind_child(_plan_ingestion._other_verification, _OWNER)
_process_binding = _bind_child(_plan_ingestion._process_binding, _OWNER)
_scan_test_imports = _bind_child(_manifest_ingestion._scan_test_imports, _OWNER)
_process_manifest = _bind_child(_manifest_ingestion._process_manifest, _OWNER)
_contract_index = _bind_child(_manifest_ingestion._contract_index, _OWNER)
_resolve_contract_symbol = _bind_child(_manifest_ingestion._resolve_contract_symbol, _OWNER)
_process_triplet = _bind_child(_triplet_graph_edges._process_triplet, _OWNER)
_process_origins = _bind_child(_triplet_graph_edges._process_origins, _OWNER)
_pending_journals = _bind_child(_catalog_ingestion._pending_journals, _OWNER)
_ref_sort_key = _bind_child(_catalog_ingestion._ref_sort_key, _OWNER)
_load_catalog = _bind_child(_catalog_ingestion._load_catalog, _OWNER)
_build = _bind_child(_catalog_ingestion._build, _OWNER)
_finalize = _bind_child(_graph_finalize._finalize, _OWNER)

# ---------------------------------------------------------------------------
# Change roots
# ---------------------------------------------------------------------------

_parse_root = _bind_child(_root_resolution._parse_root, _OWNER)
_resolve_root = _bind_child(_root_resolution._resolve_root, _OWNER)

# ---------------------------------------------------------------------------
# Closure
# ---------------------------------------------------------------------------

_bfs = _bind_child(_root_resolution._bfs, _OWNER)
_path_to = _bind_child(_root_resolution._path_to, _OWNER)
_expansion_seeds = _bind_child(_root_resolution._expansion_seeds, _OWNER)
_cycle_witnesses = _bind_child(_root_resolution._cycle_witnesses, _OWNER)

def _compute(
    graph: _Graph, root: Path, parsed_roots: list[dict[str, str]], *, plan_ids: list[str],
    manifest_paths: list[str], operation: str, extra_expansions: Iterable[tuple[str, str]]=(),
) -> dict[str, Any]:
    return _compute_payload._compute(_OWNER, graph, root, parsed_roots, plan_ids=plan_ids, manifest_paths=manifest_paths, operation=operation, extra_expansions=extra_expansions)


def _identities(graph: _Graph, root: Path, covered: set[str], extra_locators: Iterable[str]=()) -> list[dict[str, Any]]:
    """Typed input identities: records, every referenced file of covered partitions, and governance gaps."""
    return _proof_identities._identities(_OWNER, graph, root, covered, extra_locators)
_partition_digests = _bind_child(_proof_identities._partition_digests, _OWNER)
_attach_identities = _bind_child(_proof_identities._attach_identities, _OWNER)
_proof_body = _bind_child(_proof_identities._proof_body, _OWNER)
_seal = _bind_child(_proof_identities._seal, _OWNER)

# ---------------------------------------------------------------------------
# Output helpers
# ---------------------------------------------------------------------------

_blocked = _bind_child(_output_handling._blocked, _OWNER)
_io_diag = _bind_child(_output_handling._io_diag, _OWNER)
_write_report = _bind_child(_output_handling._write_report, _OWNER)
_append_event = _bind_child(_output_handling._append_event, _OWNER)
_finish = _bind_child(_output_handling._finish, _OWNER)
_finish_blocked = _bind_child(_output_handling._finish_blocked, _OWNER)
_validate_operation = _bind_child(_output_handling._validate_operation, _OWNER)
_validate_outputs = _bind_child(_output_handling._validate_outputs, _OWNER)
_validate_lists = _bind_child(_output_handling._validate_lists, _OWNER)

# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def build_governed_reverse_graph(root: Any, *, manifest_paths: list[str] | None=None, plan_ids: list[str] | None=None) -> dict[str, Any]:
    """Return the governed reverse impact graph (typed nodes, edges, gaps) without any disk writes."""
    return _boundary_entrypoints.build_governed_reverse_graph(_OWNER, root, manifest_paths=manifest_paths, plan_ids=plan_ids)


def compute_impact_closure(
    root: Any, *, change_roots: Any, manifest_paths: list[str] | None=None,
    plan_ids: list[str] | None=None, operation: str='impact_closure',
    report_path: str | None=None, events_log_path: str | None=None,
) -> dict[str, Any]:
    """Compute the governed transitive reverse impact closure for explicit change roots."""
    return _boundary_entrypoints.compute_impact_closure(_OWNER, root, change_roots=change_roots, manifest_paths=manifest_paths, plan_ids=plan_ids, operation=operation, report_path=report_path, events_log_path=events_log_path)


def _require(condition: bool, code: codec.ReasonCode, expected: Any, actual: Any=None) -> None:
    return _proof_integrity._require(_OWNER, condition, code, expected, actual)
_validate_proof = _bind_child(_proof_integrity._validate_proof, _OWNER)
_load_proof = _bind_child(_proof_integrity._load_proof, _OWNER)
_proof_keys = _bind_child(_proof_integrity._proof_keys, _OWNER)

def revalidate_impact_proof(
    root: Any, proof_or_path: Any, *, manifest_paths: list[str] | None=None,
    operation: str='impact_revalidation', report_path: str | None=None,
    events_log_path: str | None=None,
) -> dict[str, Any]:
    """Revalidate a sealed impact proof per partition; reuse it or recompute invalidated/joined partitions."""
    return _proof_revalidation.revalidate_impact_proof(_OWNER, root, proof_or_path, manifest_paths=manifest_paths, operation=operation, report_path=report_path, events_log_path=events_log_path)


def _binding_task_mappings(doc: dict) -> list:
    return doc.get("task_mappings") or []
