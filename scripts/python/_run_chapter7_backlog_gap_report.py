"""Map Chapter 7 scope and assemble backlog evidence."""

from __future__ import annotations

from typing import Any


def _report(m, io, scored_tasks, slice_scope_tokens, reused_obligation_matchers, b_route_reuse_summary):
    design_text = m._read_text(m._resolve_path(io.repo_root, io.design_doc_path))
    epics_text = m._read_text(m._resolve_path(io.repo_root, io.epics_doc_path))
    duplicate_text = m._read_text(m._resolve_path(io.repo_root, io.duplicate_audit_path))

    epic_stories = m._parse_epic_stories(epics_text)
    if slice_scope_tokens:
        epic_stories = [
            item
            for item in epic_stories
            if m._tokenize(f"{item['epic']} {item['story']}") & slice_scope_tokens
        ]
    story_mappings, prevented_count = _map_stories(m, epic_stories, scored_tasks, reused_obligation_matchers)
    gap_signals = m._extract_gap_signals(design_text)
    if slice_scope_tokens:
        gap_signals = [sig for sig in gap_signals if m._tokenize(sig) & slice_scope_tokens]
    design_gap_mappings, gap_prevented = _map_design_gaps(m, gap_signals, scored_tasks, reused_obligation_matchers)
    prevented_count += gap_prevented
    if b_route_reuse_summary is not None:
        b_route_reuse_summary["synonymous_duplicates_prevented"] = prevented_count
    return _render_result(m, io, epic_stories, duplicate_text, story_mappings, gap_signals,
                          design_gap_mappings, b_route_reuse_summary)


def _map_stories(m, epic_stories, scored_tasks, reused_obligation_matchers):
    story_mappings: list[dict[str, Any]] = []
    prevented_count = 0
    for item in epic_stories:
        query_text = f"{item['epic']} {item['story']}"
        matches = m._top_matches(query_text, scored_tasks)
        bucket = m._bucket_for_match(matches)
        if bucket == "not-clearly-covered" and m._matches_reused_obligation(query_text, reused_obligation_matchers):
            bucket = "covered-by-verified-b-route-ui"
            prevented_count += 1
        story_mappings.append(
            {
                "epic": item["epic"],
                "story": item["story"],
                "bucket": bucket,
                "top_matches": matches,
            }
        )
    return story_mappings, prevented_count



def _map_design_gaps(m, gap_signals, scored_tasks, reused_obligation_matchers):
    prevented_count = 0
    design_gap_mappings: list[dict[str, Any]] = []
    for signal in gap_signals:
        matches = m._top_matches(signal, scored_tasks)
        bucket = m._bucket_for_match(matches)
        if bucket == "not-clearly-covered" and m._matches_reused_obligation(signal, reused_obligation_matchers):
            bucket = "covered-by-verified-b-route-ui"
            prevented_count += 1
        design_gap_mappings.append(
            {
                "signal": signal,
                "bucket": bucket,
                "top_matches": matches,
            }
        )
    return design_gap_mappings, prevented_count


def _render_result(m, io, epic_stories, duplicate_text, story_mappings, gap_signals,
                   design_gap_mappings, b_route_reuse_summary):
    candidate_task_gaps = [
        item for item in design_gap_mappings
        if item["bucket"] == "not-clearly-covered"
    ]

    counts = {
        "covered_by_t1_t40": sum(1 for item in story_mappings if item["bucket"] == "covered-by-t1-t40"),
        "covered_by_t41_t46": sum(1 for item in story_mappings if item["bucket"] == "covered-by-t41-t46"),
        "covered_by_verified_b_route_ui": sum(
            1 for item in story_mappings if item["bucket"] == "covered-by-verified-b-route-ui"
        )
        + sum(1 for item in design_gap_mappings if item["bucket"] == "covered-by-verified-b-route-ui"),
        "not_clearly_covered": sum(1 for item in story_mappings if item["bucket"] == "not-clearly-covered"),
        "candidate_task_gaps": len(candidate_task_gaps),
    }

    should_create_tasks = len(candidate_task_gaps) > 0 or counts["not_clearly_covered"] > 0
    if should_create_tasks:
        why = "Some BMAD stories or design gap signals are not clearly covered by T1-T46 and may justify T47+ after review."
    else:
        why = "BMAD epic stories are already absorbed by T1-T46 or verified B-route UI obligations; current signals look like wiring/readout closure rather than new backlog ownership."

    result = {
        "ts": m.dt.datetime.now(m.dt.timezone.utc).isoformat(),
        "action": "run-chapter7-backlog-gap",
        "status": "ok",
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
        "story_count": len(epic_stories),
        "story_bucket_counts": counts,
        "duplicate_risk_clusters": m._extract_duplicate_clusters(duplicate_text),
        "story_mappings": story_mappings,
        "design_gap_signal_count": len(gap_signals),
        "design_gap_mappings": design_gap_mappings,
        "candidate_task_gaps": candidate_task_gaps,
        "recommendation": {
            "should_create_tasks": should_create_tasks,
            "why": why,
            "next_action": "review-candidate-gaps" if should_create_tasks else "do-not-create-tasks-yet",
        },
    }
    if b_route_reuse_summary is not None:
        result["b_route_reuse_summary"] = b_route_reuse_summary
    return result
