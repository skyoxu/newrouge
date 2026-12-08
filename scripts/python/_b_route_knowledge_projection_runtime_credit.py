"""Knowledge projection runtime credit."""

from __future__ import annotations

from typing import Any


def _verify_runtime_receipt_coverage(_owner, receipt, manifest, other_runtime, link):
    receipt_levels = _owner._receipt_levels(receipt) if receipt else []
    if receipt is None:
        credited = list(manifest["flow_ids"])
        cumulative = manifest.get("coverage_mode") == "full"
        per_flow_levels = {fid: receipt_levels for fid in credited}
    else:
        passed_tests: dict[str, dict[str, Any]] = {}
        failed_tests: set[str] = set()
        explicit = set(_owner._ids(receipt.get("executed_flow_ids")))
        for item in _owner._as_list(receipt.get("executed_tests")):
            if not isinstance(item, dict):
                continue
            test_id = _owner._id(item.get("test_id")) or _owner._id(item.get("id"))
            if test_id is None:
                continue
            if item.get("status") == "passed":
                passed_tests[test_id] = item
            else:
                failed_tests.add(test_id)
        credited = []
        per_flow_levels = {}
        for fid in manifest["flow_ids"]:
            required = manifest["flow_tests"].get(fid) or []
            if any(t in failed_tests for t in required):
                continue
            by_tests = bool(required) and all(t in passed_tests for t in required)
            if by_tests or (fid in explicit and not required):
                credited.append(fid)
                levels = {_owner.normalize_evidence_level(passed_tests[t].get("evidence_level")) for t in required
                          if t in passed_tests}
                levels.discard("unverified")
                per_flow_levels[fid] = sorted(levels, key=_owner.EVIDENCE_LEVELS.index) or receipt_levels
        cumulative = (_owner._receipt_scope_kind(receipt) == "cumulative" and manifest.get("coverage_mode") == "full"
                      and set(credited) >= set(manifest["flow_ids"]))
        for item in passed_tests.values():
            if item.get("kind") == "other_verification" \
                    or _owner.normalize_evidence_level(item.get("evidence_level")) == "other_verification":
                for rid in _owner._ids(item.get("requirement_ids")):
                    other_runtime[rid] = ("passed_other_verification", link["path"])
        for item in _owner._as_list(receipt.get("other_verification_results")):
            if isinstance(item, dict) and item.get("status") == "passed":
                for rid in _owner._ids(item.get("requirement_ids")) + _owner._ids([item.get("requirement_id")]):
                    other_runtime[rid] = ("passed_other_verification", link["path"])
    return credited, cumulative, per_flow_levels


def _credit_one_runtime_summary(_owner, ctx, link, manifest_by_path, bound_revision, main_fact, offer, other_runtime):
    if link.get("kind") != "mvg_summary" or link.get("manifest") not in manifest_by_path:
        return
    manifest = manifest_by_path[link["manifest"]]
    if manifest.get("schema_version") != _owner.MVG_SCHEMA:
        link["credit_rejected"] = "manifest_schema_unsupported"
        return
    receipt = ctx.values.get("receipt:" + link["path"])
    same_manifest = link.get("manifest_sha256") == manifest["sha256"]
    same_revision = bool(bound_revision) and link.get("source_revision") == bound_revision
    passed = link.get("status") == "passed" and link.get("runtime_verified") is True
    if link.get("receipt_state") == "invalid":
        state, reason = "failed", "coverage_receipt_invalid_or_unsealed"
    elif not same_manifest or not same_revision:
        state, reason = "stale_revision", "identity_mismatch"
    elif link.get("protocol_fixture_only") or link.get("mode") != "run" or not passed:
        state, reason = "failed", "not_a_passing_real_run"
    elif link.get("workspace_dirty"):
        state, reason = "workspace_only", "workspace_dirty_run"
    elif not main_fact:
        state, reason = "workspace_only", "not_main_fact"
    else:
        state, reason = "passed", None
    link["credit_state"] = state if state != "passed" else "credited"
    if reason:
        link["credit_rejected"] = reason
    if state != "passed":
        manifest.setdefault("runtime_state", state)
        if _owner._RANK[state] > _owner._RANK.get(manifest["runtime_state"], 0):
            manifest["runtime_state"] = state
        for fid in manifest["flow_ids"]:
            offer(fid, state, [], link["path"])
        return
    credited, cumulative, per_flow_levels = _verify_runtime_receipt_coverage(_owner,
        receipt, manifest, other_runtime, link,
    )
    flow_state = "passed_cumulative_mvg" if cumulative else "passed_flow_scope"
    link["credited"] = bool(credited) or bool(other_runtime)
    link["credited_flow_ids"] = sorted(credited)
    link["attribution"] = "cumulative_mvg" if cumulative else "flow_scope"
    manifest_state = flow_state if credited else "failed"
    manifest.setdefault("runtime_state", manifest_state)
    if _owner._RANK[manifest_state] > _owner._RANK.get(manifest["runtime_state"], 0):
        manifest["runtime_state"] = manifest_state
    for fid in credited:
        offer(fid, flow_state, per_flow_levels.get(fid) or [], link["path"])


def _credit_flow_and_nonflow_nodes(_owner, layers, flow_runtime, other_runtime):
    for node in layers["flows"]:
        if node.get("planned_only"):
            continue
        if node["id"] in flow_runtime:
            state, levels, path = flow_runtime[node["id"]]
            node["runtime_state"] = state
            node["runtime_backlink"] = path
            if state.startswith("passed_"):
                node["evidence_levels"] = list(levels)
                node["evidence_level"] = sorted(levels, key=_owner.EVIDENCE_LEVELS.index)[0] if levels else "unverified"
    for kind in ("requirements", "obligations"):
        for node in layers[kind]:
            if node.get("planning_state") != "non_flow_governed":
                continue
            rids = [node["id"]] if kind == "requirements" else list(node.get("requirement_ids") or [])
            hit = next((other_runtime[rid] for rid in rids if rid in other_runtime), None)
            if hit is not None and (kind == "requirements" or node.get("obligation_class") == "other_verification"):
                node["runtime_state"] = hit[0]
                node["runtime_backlink"] = hit[1]
                node["evidence_level"] = "other_verification"
                node["evidence_levels"] = ["other_verification"]


def _credit_task_runtime_backlinks(_owner, backlinks, task_index, bound_revision, main_fact):
    for link in backlinks:
        if link.get("kind") not in ("runtime_latest", "runtime_workspace_latest"):
            continue
        for row in link.get("tasks") or []:
            entry = task_index.get(row["task_id"])
            if entry is None:
                continue
            node = entry["node"]
            if link["kind"] == "runtime_workspace_latest" or row.get("verification_mode") == "workspace":
                if node["runtime_state"] == "unverified":
                    node["runtime_state"] = "workspace_only"
                continue
            if link.get("verification_mode") != "main":
                node["runtime_state"] = "workspace_only"
            elif row.get("source_revision") != bound_revision or link.get("source_revision") != bound_revision:
                node["runtime_state"] = "stale_revision"
            elif row.get("status") != "passed" or not row.get("integrity"):
                node["runtime_state"] = "failed"
            elif main_fact:
                node["runtime_state"] = "passed_local_task"
                level = row.get("evidence_level") or "unverified"
                node["evidence_level"] = level
                node["evidence_levels"] = [level] if level != "unverified" else []
                link["credited"] = True
            else:
                node["runtime_state"] = "workspace_only"
            node["runtime_backlink"] = link["path"]


def _credit_runtime(
    _owner, ctx: _Context, layers: dict[str, list[dict[str, Any]]],
    manifests: list[dict[str, Any]], backlinks: list[dict[str, Any]], provenance: dict[str, Any],
    task_index: dict[str, dict[str, Any]],
) -> None:
    """Runtime crediting from explicit backlinks: exact identity, sealed receipts, scoped attribution."""
    bound_revision = provenance.get("snapshot_commit")
    main_fact = bool(provenance.get("is_main_fact"))
    manifest_by_path = {m["path"]: m for m in manifests}
    flow_runtime: dict[str, tuple[str, list[str], str]] = {}
    other_runtime: dict[str, tuple[str, str]] = {}

    def offer(fid: str, state: str, levels: list[str], path: str) -> None:
        previous = flow_runtime.get(fid)
        if previous is None or _owner._RANK[state] > _owner._RANK[previous[0]]:
            flow_runtime[fid] = (state, levels, path)

    for link in backlinks:
        _credit_one_runtime_summary(_owner,
            ctx, link, manifest_by_path, bound_revision, main_fact, offer, other_runtime,
        )
    _credit_flow_and_nonflow_nodes(_owner, layers, flow_runtime, other_runtime)
    _credit_task_runtime_backlinks(_owner, backlinks, task_index, bound_revision, main_fact)
