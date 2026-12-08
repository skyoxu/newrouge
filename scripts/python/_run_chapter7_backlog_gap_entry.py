"""Load backlog evidence and choose the established authority path."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any


def analyze(
    m,
    *,
    repo_root: Path,
    tasks_json_path: Path,
    tasks_back_path: Path,
    tasks_gameplay_path: Path,
    design_doc_path: Path,
    epics_doc_path: Path,
    duplicate_audit_path: Path,
    delivery_profile: str,
    slices: list[str] | None,
    flow_id: str,
    chapter7_profile_path: Path | None,
    ui_evidence: str | None,
) -> dict[str, Any]:

    scored_tasks = _score_existing_tasks(m, repo_root, tasks_json_path)
    norm_slices = [str(s).strip() for s in (slices or []) if str(s).strip()]
    norm_flow_id = str(flow_id or "").strip()
    io = SimpleNamespace(
        repo_root=repo_root, tasks_json_path=tasks_json_path, tasks_back_path=tasks_back_path,
        tasks_gameplay_path=tasks_gameplay_path, design_doc_path=design_doc_path,
        epics_doc_path=epics_doc_path, duplicate_audit_path=duplicate_audit_path,
        delivery_profile=delivery_profile, norm_slices=norm_slices, norm_flow_id=norm_flow_id,
    )
    tokens = _scope_tokens(m, repo_root, norm_slices, norm_flow_id, chapter7_profile_path)
    gate, slice_api = m._backlog_route_contracts()
    is_b_repo, error = _presence(m, gate, repo_root)
    if error is not None:
        return m._blocked._blocked_result(
            m, io, error, "Blocked due to B-route detection error; fail closed instead of falling back.",
        )
    reused, summary = [], None
    if is_b_repo and (norm_slices or norm_flow_id):
        evaluations, error = m._reuse._evaluate_slices(m, slice_api, io, chapter7_profile_path, ui_evidence)
        if error is not None:
            return m._blocked._blocked_result(
                m, io, error, "Blocked due to B-route Chapter 7 slice evaluation error; fail closed.",
            )
        reused, summary = m._reuse._build_reuse(m, evaluations, norm_slices)
    return m._report._report(m, io, scored_tasks, tokens, reused, summary)


def _score_existing_tasks(m, repo_root, tasks_json_path):
    tasks = m._load_tasks(repo_root, tasks_json_path)
    scored_tasks: list[dict[str, Any]] = []
    for task in tasks:
        task_id = int(task.get("id") or 0)
        title = str(task.get("title") or "")
        task_text = m._task_text(task)
        scored_tasks.append(
            {
                "task_id": task_id,
                "title": title,
                "status": str(task.get("status") or ""),
                "tokens": m._tokenize(task_text),
                "title_tokens": m._tokenize(title),
            }
        )
    return scored_tasks



def _scope_tokens(m, repo_root, norm_slices, norm_flow_id, chapter7_profile_path):
    slice_scope_tokens: set[str] = set()
    if norm_slices or norm_flow_id:
        import _chapter7_profile as ch7_profile

        prof = ch7_profile.load_chapter7_profile(repo_root=repo_root, profile_path=chapter7_profile_path)
        for sname in norm_slices:
            cfg = ch7_profile.bucket_profile(prof, sname)
            slice_scope_tokens |= m._tokenize(
                " ".join(
                    [
                        sname,
                        sname.replace("_", " ").replace("-", " "),
                        str(cfg.get("slice_title") or ""),
                        str(cfg.get("screen_group") or ""),
                        str(cfg.get("ui_entry") or ""),
                        " ".join(str(x) for x in (cfg.get("suggested_surfaces") or [])),
                    ]
                )
            )
        if norm_flow_id:
            slice_scope_tokens |= m._tokenize(norm_flow_id)
            slice_scope_tokens |= m._tokenize(norm_flow_id.replace("-", " ").replace("_", " "))
    return slice_scope_tokens


def _presence(m, gate, repo_root):
    b_route_error: str | None = None
    try:
        presence = m._backlog_route_presence(gate, repo_root)
        is_b_repo = bool(
            presence.get("has_b_traces")
            or presence.get("capability_apply_pending")
            or presence.get("pending_journals")
            or presence.get("na_labels")
        )
    except Exception as exc:
        is_b_repo = True
        b_route_error = f"b_route_detection_error:{type(exc).__name__}:{exc}"
    return is_b_repo, b_route_error
