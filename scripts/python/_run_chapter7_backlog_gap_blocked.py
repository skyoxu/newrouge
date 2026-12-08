"""Render fail-closed backlog results."""

from __future__ import annotations


def _blocked_result(m, io, b_route_error, reason):
    return {
        "ts": m.dt.datetime.now(m.dt.timezone.utc).isoformat(),
        "action": "run-chapter7-backlog-gap",
        "status": "blocked",
        "error": b_route_error,
        "delivery_profile": io.delivery_profile,
        "input_contract": {
            "repo_root": str(io.repo_root.resolve()).replace("\\", "/"),
            "tasks_json_path": m._contract_path(io.repo_root, io.tasks_json_path),
            "tasks_back_path": m._contract_path(io.repo_root, io.tasks_back_path),
            "tasks_gameplay_path": m._contract_path(io.repo_root, io.tasks_gameplay_path),
            "design_doc_path": m._contract_path(io.repo_root, io.design_doc_path),
            "epics_doc_path": m._contract_path(io.repo_root, io.epics_doc_path),
            "duplicate_audit_path": m._contract_path(io.repo_root, io.duplicate_audit_path),
            "target_slices": io.norm_slices,
            "target_flow_id": io.norm_flow_id,
        },
        "story_count": 0,
        "story_bucket_counts": {},
        "duplicate_risk_clusters": [],
        "story_mappings": [],
        "design_gap_signal_count": 0,
        "design_gap_mappings": [],
        "candidate_task_gaps": [],
        "recommendation": {
            "should_create_tasks": False,
            "why": reason,
            "next_action": "inspect-b-route-error",
        },
        "b_route_reuse_summary": {
            "route": "blocked",
            "slice_ok": False,
            "error": b_route_error,
            "reused_obligation_count": 0,
            "synonymous_duplicates_prevented": 0,
            "global_knowledge_refresh": "not_performed",
            "runtime_verified": False,
            "default_b_enabled": False,
        },
    }
