"""Stage5 obligations manifest coverage index."""

from __future__ import annotations

from typing import Any


def _index_manifest_coverage(_owner, all_manifests, bound_manifest_docs):
    bound_manifest_flows: dict[str, dict[str, Any]] = {}
    bound_manifest_tests: dict[str, dict[str, Any]] = {}
    bound_required_flow_ids: set[str] = set()
    for m_rel in sorted(bound_manifest_docs):
        m_doc = bound_manifest_docs[m_rel]
        bound_required_flow_ids.update(m_doc.get("coverage", {}).get("required_flow_ids", []))
        for flow in m_doc["flows"]:
            bound_manifest_flows[flow["id"]] = flow
        for test in m_doc["tests"]:
            bound_manifest_tests[test["id"]] = test

    # Index cumulative manifest flows and tests (for non-Flow impact matching / conservative expansion).
    cumulative_flows: dict[str, tuple[str, dict[str, Any]]] = {}
    cumulative_tests_by_flow: dict[str, set[str]] = {}
    cumulative_all_tests: set[str] = set()
    for m_rel in sorted(all_manifests):
        m_doc = all_manifests[m_rel]
        for flow in m_doc["flows"]:
            cumulative_flows[flow["id"]] = (m_rel, flow)
            cumulative_tests_by_flow.setdefault(flow["id"], set()).update(flow["test_ids"])
        for test in m_doc["tests"]:
            cumulative_all_tests.add(test["id"])
    return bound_manifest_flows, bound_manifest_tests, bound_required_flow_ids
