"""Project task and source identity used by Capability inputs."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def task_master_rows(m, payload: Any) -> list[dict[str, Any]]:
    """Return canonical Taskmaster rows from either supported snapshot shape."""
    if not isinstance(payload, dict):
        raise ValueError("capability_input_integrity_invalid_task_master")
    nested = payload.get("master")
    if "master" in payload:
        if not isinstance(nested, dict) or "tasks" not in nested:
            raise ValueError("capability_input_integrity_invalid_task_master")
        rows = nested["tasks"]
    elif "tasks" in payload:
        rows = payload.get("tasks")
    else:
        raise ValueError("capability_input_integrity_invalid_task_master")
    if not isinstance(rows, list):
        raise ValueError("capability_input_integrity_invalid_task_master")
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("capability_input_integrity_invalid_task_master_row")
        if m.task_master_identity(row) is None:
            raise ValueError("capability_input_integrity_task_master_id_missing")
    return rows


def task_master_identity(m, row: dict[str, Any]) -> str | None:
    value = row.get("taskmaster_id", row.get("id"))
    return None if value is None else str(value)


def task_master_status(m, row: dict[str, Any]) -> str:
    return str(row.get("status", "active")).strip().casefold()


def configured_input_limit(m) -> int:
    """Operator input allowance; never infer capacity from a default model name."""
    return int(m.os.environ.get('SC_CAPABILITY_MAX_INPUT_TOKENS') or m.DEFAULT_MAX_INPUT_TOKENS)


def _rows_by_id(m, rows: Any, key: str) -> dict[str, dict]:
    if not isinstance(rows, list):
        raise ValueError('capability_input_integrity_invalid_rows:' + key)
    result = {}
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get(key), str) or not row[key]:
            raise ValueError('capability_input_integrity_invalid_id:' + key)
        if row[key] in result:
            raise ValueError('capability_input_integrity_duplicate_authority_id:' + row[key])
        result[row[key]] = row
    return result


def retired_source_blocks(m, workspace: Path) -> list[dict[str, Any]]:
    """Exclude only unreferenced task rows with authoritative retired owners.

    Structured task_ids are preferred. The frozen task-baseline GDD also has
    a strict table-row identity (the first cell is exactly T<id>); prose and
    references elsewhere in a row are never interpreted as ownership.
    """
    statuses = m._load_master_task_statuses(workspace)
    if statuses is None:
        return []
    analysis = workspace / 'analysis-input'
    requirements = m.load_json(analysis / 'semantic-requirements.v1.json', {}).get('requirements', [])
    protected = {str(ref) for row in requirements
                 if row.get('status', 'active') not in {'cancelled', 'retired', 'superseded'}
                 for ref in row.get('source_block_ids', [])}
    result = []
    for block in m.load_json(analysis / 'source-blocks.v1.json', {}).get('blocks', []):
        if block['block_id'] in protected:
            continue
        task_ids = block.get('task_ids')
        basis = 'structured_task_ids'
        if task_ids is None:
            match = (m.re.match(r'^\s*\|\s*T([0-9]+)\s*\|', block.get('raw_text', ''))
                     if block.get('block_type') == 'table_row' else None)
            task_ids = [match.group(1)] if match else []
            basis = 'task_baseline_table_identity'
        if not isinstance(task_ids, list) or not task_ids:
            continue
        ids = [str(value) for value in task_ids]
        if all(statuses.get(value) in {'cancelled', 'retired', 'superseded'} for value in ids):
            result.append({'block_id': block['block_id'], 'task_id': ids[0],
                'task_ids': ids, 'master_statuses': {key: statuses[key] for key in ids},
                'identity_basis': basis, 'reason': 'retired_task_without_active_requirement',
                'content_sha256': m.canonical_sha(block)})
    return result


def project_source_batch(m, workspace: Path, batch: dict) -> dict:
    excluded = {row['block_id'] for row in m.retired_source_blocks(workspace)}
    return {**batch, 'blocks': [row for row in batch.get('blocks', [])
                               if row['block_id'] not in excluded]}
