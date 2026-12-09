"""Record and snapshot native light-lane artifacts."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _write_json(m, path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(m.json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _extract_inner_out_dir(m, stdout: str, stderr: str) -> Path | None:
    lines: list[str] = []
    for blob in (stdout, stderr):
        lines.extend(str(blob or "").splitlines())
    for line in reversed(lines):
        if "out=" not in line:
            continue
        raw = line.split("out=", 1)[1].strip().strip("\"'")
        if raw:
            return m.Path(raw)
    return None


def _copy_file_set(m, source_dir: Path, artifact_dir: Path) -> list[str]:
    copied: list[str] = []
    for pattern in m._SNAPSHOT_PATTERNS:
        for path in sorted(source_dir.glob(pattern)):
            if not path.is_file():
                continue
            target = artifact_dir / path.name
            target.parent.mkdir(parents=True, exist_ok=True)
            m.shutil.copy2(path, target)
            copied.append(str(target.name))
    return copied


def _summarize_inner_summary(m, step_name: str, payload: dict[str, Any]) -> dict[str, Any]:
    summary: dict[str, Any] = {}
    for key in ("cmd", "status", "error", "schema_version"):
        value = payload.get(key)
        if value is not None:
            summary[key] = value
    if step_name == "semantic_gate":
        batch_meta = payload.get("batch_meta")
        if isinstance(batch_meta, list) and batch_meta:
            first = batch_meta[0]
            if isinstance(first, dict):
                for key in ("prompt_chars", "prompt_trimmed", "task_brief_budget", "task_count"):
                    value = first.get(key)
                    if value is not None:
                        summary[key] = value
    elif step_name == "coverage":
        summary["uncovered_subtask_ids"] = list(payload.get("uncovered_subtask_ids") or [])
        votes = payload.get("consensus_votes")
        if isinstance(votes, dict):
            summary["consensus_votes"] = votes
    elif step_name == "extract":
        for key in ("hard_uncovered_count", "advisory_uncovered_count", "excerpt_prefix_stripped_matches", "schema_error_count"):
            value = payload.get(key)
            if value is not None:
                summary[key] = value
        auto_escalate = payload.get("auto_escalate")
        if isinstance(auto_escalate, dict):
            summary["auto_escalate"] = {
                "triggered": bool(auto_escalate.get("triggered")),
                "reasons": list(auto_escalate.get("reasons") or []),
            }
    elif step_name == "preflight_extract_guard":
        for key in ("issue_count", "issue_ids", "acceptance_item_counts", "views_present"):
            value = payload.get(key)
            if value is not None:
                summary[key] = value
    elif step_name.startswith("fill_refs"):
        for key in ("task_count", "changed_tasks", "written_tasks", "skipped_tasks"):
            value = payload.get(key)
            if value is not None:
                summary[key] = value
    return summary
