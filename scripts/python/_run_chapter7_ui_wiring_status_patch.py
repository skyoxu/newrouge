"""Preview task status reconciliation and generate its governed contract."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _build_status_patch_preview(
    m,
    *,
    repo_root: Path,
    closure_summary: dict[str, Any],
    tasks_json_path: Path,
    tasks_back_path: Path,
    tasks_gameplay_path: Path,
) -> dict[str, Any]:
    view_indexes = m._load_task_status_views(
        repo_root=repo_root,
        tasks_json_path=tasks_json_path,
        tasks_back_path=tasks_back_path,
        tasks_gameplay_path=tasks_gameplay_path,
    )
    recommended_status_by_recommendation = {
        'done-ready': 'done',
        'partial-closure': 'review',
        'keep-open': 'pending',
    }
    view_path_map = {
        'tasks_json': tasks_json_path,
        'tasks_back': tasks_back_path,
        'tasks_gameplay': tasks_gameplay_path,
    }
    mismatches: list[dict[str, Any]] = []
    for slice_item in closure_summary.get('slices', []):
        contract = slice_item.get('write_back_contract', {})
        task_id = contract.get('task_id')
        if not isinstance(task_id, int):
            continue
        recommendation = str(contract.get('current_recommendation') or '')
        recommended_status = recommended_status_by_recommendation.get(recommendation, 'review')
        for view_name, index in view_indexes.items():
            task_row = index.get(task_id)
            if not task_row:
                continue
            current_status = str(task_row.get('status') or '')
            if current_status == recommended_status:
                continue
            path_obj = view_path_map[view_name]
            resolved_path = path_obj if path_obj.is_absolute() else (repo_root / path_obj)
            mismatches.append(
                {
                    'view': view_name,
                    'path': str(resolved_path.resolve()).replace('\\', '/'),
                    'task_id': task_id,
                    'task_ref': contract.get('task_ref'),
                    'title': task_row.get('title', ''),
                    'bucket': slice_item.get('bucket', ''),
                    'current_status': current_status,
                    'recommended_status': recommended_status,
                    'write_back_recommendation': recommendation,
                    'ready_for_done': bool(contract.get('ready_for_done')),
                    'blocker_class': contract.get('blocker_class', ''),
                    'must_keep_open_reasons': list(contract.get('must_keep_open_reasons') or []),
                }
            )
    return {
        'schema_version': 1,
        'status': 'ok',
        'mismatch_count': len(mismatches),
        'views_checked': ['tasks_json', 'tasks_back', 'tasks_gameplay'],
        'status_mapping_policy': recommended_status_by_recommendation,
        'mismatches': mismatches,
    }


def _render_status_patch_preview_markdown(m, preview: dict[str, Any]) -> str:
    lines: list[str] = []
    lines.append('# Chapter 7 Task Status Patch Preview')
    lines.append('')
    lines.append(f"- mismatch_count: `{preview.get('mismatch_count', 0)}`")
    lines.append(f"- views_checked: `{', '.join(preview.get('views_checked', []))}`")
    policy = preview.get('status_mapping_policy', {})
    if policy:
        lines.append(
            "- status_mapping_policy: "
            + ", ".join(f"`{key} -> {value}`" for key, value in policy.items())
        )
    lines.append('')
    mismatches = preview.get('mismatches', [])
    if not mismatches:
        lines.append('No status mismatches detected.')
        lines.append('')
        return '\n'.join(lines)
    grouped: dict[str, list[dict[str, Any]]] = {}
    for item in mismatches:
        grouped.setdefault(str(item.get('path') or ''), []).append(item)
    for path, items in grouped.items():
        lines.append(f'## {path}')
        lines.append('')
        lines.append('| Task | Bucket | Current | Recommended | Closure | Blocker |')
        lines.append('| --- | --- | --- | --- | --- | --- |')
        for item in items:
            lines.append(
                f"| {item.get('task_ref', '')} | {item.get('bucket', '')} | "
                f"`{item.get('current_status', '')}` | `{item.get('recommended_status', '')}` | "
                f"`{item.get('write_back_recommendation', '')}` | `{item.get('blocker_class', '')}` |"
            )
        lines.append('')
        for item in items:
            lines.append(f"### {item.get('task_ref', '')} {item.get('title', '')}")
            lines.append('')
            lines.append(f"- current_status: `{item.get('current_status', '')}`")
            lines.append(f"- recommended_status: `{item.get('recommended_status', '')}`")
            lines.append(f"- write_back_recommendation: `{item.get('write_back_recommendation', '')}`")
            lines.append(f"- ready_for_done: `{str(bool(item.get('ready_for_done'))).lower()}`")
            lines.append(f"- blocker_class: `{item.get('blocker_class', '')}`")
            reasons = list(item.get('must_keep_open_reasons') or [])
            if reasons:
                lines.append('- reasons_to_keep_open:')
                for reason in reasons:
                    lines.append(f"  - {reason}")
            lines.append('')
    return '\n'.join(lines).rstrip() + '\n'


def _build_status_patch_contract(m, preview: dict[str, Any]) -> dict[str, Any]:
    operations: list[dict[str, Any]] = []
    for item in preview.get('mismatches', []):
        operations.append(
            {
                'op': 'replace-task-status',
                'path': item.get('path', ''),
                'view': item.get('view', ''),
                'task_id': item.get('task_id'),
                'task_ref': item.get('task_ref', ''),
                'title': item.get('title', ''),
                'from_status': item.get('current_status', ''),
                'to_status': item.get('recommended_status', ''),
                'bucket': item.get('bucket', ''),
                'closure_recommendation': item.get('write_back_recommendation', ''),
                'ready_for_done': bool(item.get('ready_for_done')),
                'blocker_class': item.get('blocker_class', ''),
                'reasons': list(item.get('must_keep_open_reasons') or []),
            }
        )
    return {
        'schema_version': 1,
        'contract_type': 'chapter7-task-status-patch',
        'status': 'ok',
        'operation_count': len(operations),
        'operations': operations,
    }
