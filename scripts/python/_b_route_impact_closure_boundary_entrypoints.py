"""Governed impact closure boundary entrypoints."""

from __future__ import annotations

from typing import Any


def build_governed_reverse_graph(_owner, root: Any, *, manifest_paths: list[str] | None, plan_ids: list[str] | None) -> dict[str, Any]:
    """Return the governed reverse impact graph (typed nodes, edges, gaps) without any disk writes."""
    started = _owner.time.monotonic()
    try:
        root_path = _owner._validate_root(root)
        manifests, plans = _owner._validate_lists(root_path, manifest_paths, plan_ids)
        graph = _owner._build(root_path, manifests, plans or None)
    except _owner.codec.CodecError as err:
        return _owner._blocked(err.diagnostic.to_dict(), "build_graph", started)
    except (ValueError, OSError) as exc:
        return _owner._blocked(_owner._io_diag(exc), "build_graph", started)
    nodes = [{"key": key, "entity_kind": rec["kind"], "entity_id": rec["id"], "availability": rec["availability"],
              "immediate_regression_required": rec["regression"], "semantic_owner": rec["semantic_owner"],
              "partition_keys": sorted(rec["partitions"]), "source_refs": sorted(rec["authorities"])}
             for key, rec in sorted(graph.nodes.items())]
    edges = [{"from": upstream, "to": downstream, "edge_kind": kind, "authority": authority, "partition_key": part,
              "accounting_only": kind in _owner.ACCOUNTING_EDGES}
             for upstream in sorted(graph.adj) for downstream in sorted(graph.adj[upstream])
             for kind, authority, part in sorted(graph.adj[upstream][downstream])]
    return {
        "schema_version": _owner.GRAPH_SCHEMA,
        "ok": True,
        "nodes": nodes,
        "edges": edges,
        "gaps": [dict(g) for g in graph.gaps],
        "plans": sorted(graph.plans),
        "manifests": dict(sorted(graph.manifests.items())),
        "entity_kinds": list(_owner.ENTITY_KINDS),
        "metrics": {"active_elapsed_seconds": _owner._elapsed(started), "node_count": len(nodes), "edge_count": len(edges)},
        **_owner.INVARIANT_FLAGS,
    }


def compute_impact_closure(
    _owner, root: Any, *, change_roots: Any, manifest_paths: list[str] | None,
    plan_ids: list[str] | None, operation: str, report_path: str | None,
    events_log_path: str | None,
) -> dict[str, Any]:
    """Compute the governed transitive reverse impact closure for explicit change roots."""
    started = _owner.time.monotonic()
    root_path = None
    report = events = None
    try:
        root_path = _owner._validate_root(root)
        operation = _owner._validate_operation(operation)
        report, events = _owner._validate_outputs(root_path, report_path, events_log_path)
        if type(change_roots) not in (list, tuple) or not change_roots:
            raise _owner._err(_owner.codec.ReasonCode.INVALID_ARGUMENT, "nonempty change_roots list", change_roots)
        parsed = []
        for raw in change_roots:
            item = _owner._parse_root(root_path, raw)
            if item not in parsed:
                parsed.append(item)
        manifests, plans = _owner._validate_lists(root_path, manifest_paths, plan_ids)
        graph = _owner._build(root_path, manifests, plans or None)
        payload = _owner._compute(graph, root_path, parsed, plan_ids=plans, manifest_paths=manifests, operation=operation)
        return _owner._finish(root_path, payload, report, events, started)
    except _owner.codec.CodecError as err:
        payload = _owner._blocked(err.diagnostic.to_dict(), operation, started)
    except (ValueError, OSError) as exc:
        payload = _owner._blocked(_owner._io_diag(exc), operation, started)
    return _owner._finish_blocked(root_path, payload, events, started)
