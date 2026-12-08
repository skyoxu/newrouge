"""Validate and repair the current task pointer."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _normalized_active_task_snapshot(m, active_task: dict[str, Any], *, inspection_latest: str) -> dict[str, Any]:
    paths = active_task.get("paths") if isinstance(active_task.get("paths"), dict) else {}
    reported_latest = str(paths.get("latest_json") or "").strip()
    resolved_latest = str(inspection_latest or "").strip() or reported_latest
    payload = {
        "path": str(active_task.get("_path") or ""),
        "status": str(active_task.get("status") or "").strip(),
        "recommended_action": str(active_task.get("recommended_action") or "").strip(),
        "recommended_action_why": str(active_task.get("recommended_action_why") or "").strip(),
        "latest_json": resolved_latest,
    }
    if reported_latest and reported_latest != resolved_latest:
        payload["reported_latest_json"] = reported_latest
        payload["latest_json_mismatch"] = True
    else:
        payload["reported_latest_json"] = reported_latest
        payload["latest_json_mismatch"] = False
    return payload


def _repair_active_task_latest_pointer(m, root: Path, *, task_id: str, resolved_latest: str) -> dict[str, Any]:
    if not task_id or not resolved_latest:
        return {"repaired": False}
    json_path = m._active_task_json_path(root, task_id)
    if not json_path.exists():
        return {"repaired": False}
    try:
        payload = m._read_json(json_path)
    except Exception:
        return {"repaired": False}
    paths = payload.get("paths") if isinstance(payload.get("paths"), dict) else {}
    reported_latest = str(paths.get("latest_json") or "").strip()
    if not reported_latest or reported_latest == resolved_latest:
        return {"repaired": False, "reported_latest_json": reported_latest, "latest_json": resolved_latest}
    latest_path = m._resolve_path(root, resolved_latest)
    rebuilt = False
    if latest_path.exists():
        try:
            latest_payload = m._read_json(latest_path)
        except Exception:
            latest_payload = {}
        rebuilt_out_dir = m._resolve_latest_out_dir(root, latest_payload)
        rebuilt_run_id = str(latest_payload.get("run_id") or "").strip()
        rebuilt_status = str(latest_payload.get("status") or "").strip() or "ok"
        if rebuilt_out_dir is not None and rebuilt_run_id:
            try:
                m.write_active_task_sidecar(
                    task_id=task_id,
                    run_id=rebuilt_run_id,
                    status=rebuilt_status,
                    out_dir=rebuilt_out_dir,
                    latest_json_path=latest_path,
                    root=root,
                )
                rebuilt = True
            except Exception:
                rebuilt = False
    if rebuilt:
        try:
            rebuilt_payload = m._read_json(json_path)
        except Exception:
            rebuilt_payload = {}
        if isinstance(rebuilt_payload, dict):
            rebuilt_payload["reported_latest_json"] = reported_latest
            rebuilt_payload["latest_json_mismatch"] = False
            rebuilt_payload["latest_json_repaired"] = True
            json_path.write_text(m.json.dumps(rebuilt_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        return {
            "repaired": True,
            "reported_latest_json": reported_latest,
            "latest_json": resolved_latest,
            "path": m._repo_rel(root, json_path),
            "rebuild_mode": "sidecar",
        }
    paths["latest_json"] = resolved_latest
    payload["paths"] = paths
    json_path.write_text(m.json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

    md_path = json_path.with_suffix(".md")
    if md_path.exists():
        lines = md_path.read_text(encoding="utf-8").splitlines()
        updated_lines: list[str] = []
        replaced = False
        for line in lines:
            if line.startswith("- Latest pointer:"):
                updated_lines.append(f"- Latest pointer: `{resolved_latest}`")
                replaced = True
            else:
                updated_lines.append(line)
        if replaced:
            md_path.write_text("\n".join(updated_lines) + "\n", encoding="utf-8", newline="\n")
    return {
        "repaired": True,
        "reported_latest_json": reported_latest,
        "latest_json": resolved_latest,
        "path": m._repo_rel(root, json_path),
    }
