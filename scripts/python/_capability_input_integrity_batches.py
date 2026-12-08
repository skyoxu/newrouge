"""Validate Capability batch membership and related evidence."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def validate_batches(m, workspace: Path, index: dict) -> dict:
    """Compare entire rows, not just model-returned IDs or source file hashes."""
    analysis = workspace / 'analysis-input'
    ledger = m.load_json(analysis / 'source-blocks.v1.json', {})
    semantics = m.load_json(analysis / 'semantic-requirements.v1.json', {})
    blocks = m._rows_by_id(ledger.get('blocks'), 'block_id')
    requirements = m._rows_by_id(semantics.get('requirements'), 'requirement_id')
    rows = index.get('batches')
    if not isinstance(rows, list) or not rows or index.get('batch_count') != len(rows):
        raise ValueError('capability_input_integrity_batch_count_mismatch')
    seen_blocks, seen_requirements, seen_paths = set(), set(), set()
    for ordinal, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            raise ValueError('capability_input_integrity_invalid_batch_row')
        rel = str(row.get('path') or '')
        path = m.repo_path(analysis, rel)
        if (not path.is_relative_to((analysis / 'model-batches').resolve())
                or not path.is_file() or rel in seen_paths):
            raise ValueError('capability_input_integrity_invalid_batch_path:' + rel)
        seen_paths.add(rel)
        if m.file_sha(path) != row.get('sha256'):
            raise ValueError('capability_input_integrity_batch_hash_mismatch:' + rel)
        batch = m.load_json(path, {})
        if (batch.get('schema_version') != 'newrouge.capability-model-batch.v1'
                or batch.get('batch_index') != ordinal or batch.get('batch_count') != len(rows)):
            raise ValueError('capability_input_integrity_batch_sequence_mismatch:' + rel)
        batch_blocks = m._rows_by_id(batch.get('blocks'), 'block_id')
        batch_requirements = m._rows_by_id(batch.get('requirements'), 'requirement_id')
        if set(row.get('block_ids', [])) != set(batch_blocks):
            raise ValueError('capability_input_integrity_batch_block_index_mismatch:' + rel)
        if set(row.get('requirement_ids', [])) != set(batch_requirements):
            raise ValueError('capability_input_integrity_batch_requirement_index_mismatch:' + rel)
        for block_id, body in batch_blocks.items():
            if block_id in seen_blocks:
                raise ValueError('capability_input_integrity_duplicate_source_block:' + block_id)
            if m.canonical_sha(blocks.get(block_id)) != m.canonical_sha(body):
                raise ValueError('capability_input_integrity_source_block_body_mismatch:' + block_id)
            seen_blocks.add(block_id)
        for requirement_id, body in batch_requirements.items():
            if m.canonical_sha(requirements.get(requirement_id)) != m.canonical_sha(body):
                raise ValueError('capability_input_integrity_requirement_body_mismatch:' + requirement_id)
            seen_requirements.add(requirement_id)
    if seen_blocks != set(blocks) or index.get('block_count') != len(blocks):
        raise ValueError('capability_input_integrity_source_block_coverage_mismatch')
    if seen_requirements != set(requirements) or index.get('requirement_count') != len(requirements):
        raise ValueError('capability_input_integrity_requirement_coverage_mismatch')
    index_path = analysis / 'analysis-index.json'
    if not index_path.is_file():
        raise ValueError('capability_input_integrity_analysis_index_missing')
    prepared = m.load_json(index_path, {})
    if not prepared:
        raise ValueError('capability_input_integrity_analysis_index_invalid')
    if prepared:
        identity = {key: value for key, value in prepared.items()
                    if key not in {'analysis_identity_sha256', 'repository_identity'}}
        if m.canonical_sha(identity) != prepared.get('analysis_identity_sha256'):
            raise ValueError('capability_input_integrity_analysis_identity_mismatch')
        for rel, expected in prepared.get('files', {}).items():
            path = m.repo_path(analysis, rel)
            if not path.is_file() or m.file_sha(path) != expected:
                raise ValueError('capability_input_integrity_prepared_file_mismatch:' + rel)
    excluded = m.retired_source_blocks(workspace)
    excluded_ids = {row['block_id'] for row in excluded}
    return {'complete': True, 'source_block_ids': sorted(seen_blocks),
            'model_source_block_ids': sorted(seen_blocks - excluded_ids),
            'excluded_source_blocks': excluded,
            'requirement_ids': sorted(seen_requirements), 'batch_count': len(rows),
            'batch_index_sha256': m.file_sha(analysis / 'model-batches/batch-index.json'),
            'analysis_identity_sha256': prepared.get('analysis_identity_sha256')}


def compact_file_section(m, workspace: Path, path: Path) -> str:
    """Minify JSON whitespace without dropping any key, list item or string."""
    rel = path.resolve().relative_to(workspace.resolve()).as_posix()
    text = path.read_text(encoding='utf-8')
    if path.suffix.lower() == '.json':
        text = m.json.dumps(m.codec.strict_json_loads(text), ensure_ascii=False, separators=(',', ':'))
    return f'===== FILE: {rel} =====\n{text}\n===== END FILE: {rel} ====='


def task_related_evidence(m, workspace: Path, rows_by_path: dict[str, list[dict[str, Any]]]) -> dict:
    """Project complete evidence related to a task chunk without guessing refs.

    Task rows remain the primary payload. When they declare Requirement refs,
    include the exact Requirement objects and their Source Blocks so the model
    receives the same authoritative bodies without replaying the whole ledger.
    A task with no refs deliberately receives no inferred evidence.
    """
    analysis = workspace / "analysis-input"
    readiness = m.load_json(analysis / "readiness-summary.json", {})
    semantics = m.load_json(analysis / "semantic-requirements.v1.json", {})
    ledger = m.load_json(analysis / "source-blocks.v1.json", {})
    readiness_rows = readiness.get("tasks", []) if isinstance(readiness, dict) else []
    requirements = semantics.get("requirements", []) if isinstance(semantics, dict) else []
    blocks = ledger.get("blocks", []) if isinstance(ledger, dict) else []
    task_ids = {
        str(row.get("taskmaster_id", row.get("id")))
        for rows in rows_by_path.values() for row in rows
    }
    refs = {
        ref for rows in rows_by_path.values() for row in rows
        for ref in m._task_view_requirement_refs(row)
    }
    selected_requirements = [row for row in requirements
                             if isinstance(row, dict) and str(row.get("requirement_id")) in refs]
    selected_ids = {str(row.get("requirement_id")) for row in selected_requirements}
    unknown = refs - selected_ids
    if unknown:
        raise ValueError("capability_input_integrity_unknown_task_requirement_ref:" + ",".join(sorted(unknown)))
    block_ids: set[str] = set()
    for requirement in selected_requirements:
        source_refs = requirement.get("source_block_ids", [])
        if not isinstance(source_refs, list) or any(not isinstance(value, str) for value in source_refs):
            raise ValueError("capability_input_integrity_invalid_requirement_source_refs")
        block_ids.update(source_refs)
    selected_blocks = [row for row in blocks
                       if isinstance(row, dict) and str(row.get("block_id")) in block_ids]
    if block_ids != {str(row.get("block_id")) for row in selected_blocks}:
        missing = block_ids - {str(row.get("block_id")) for row in selected_blocks}
        raise ValueError("capability_input_integrity_missing_task_source_block:" + ",".join(sorted(missing)))
    selected_readiness = [row for row in readiness_rows
                          if isinstance(row, dict) and str(row.get("task_id")) in task_ids]
    master_path = analysis / "task-master.json"
    selected_master = ([row for row in m.task_master_rows(m.load_json(master_path, {}))
                        if m.task_master_identity(row) in task_ids]
                       if master_path.is_file() else [])
    payload = {
        "task_ids": sorted(task_ids),
        "master_tasks": selected_master,
        "readiness_scope": {key: value for key, value in readiness.items() if key != "tasks"},
        "readiness": selected_readiness,
        "requirements": selected_requirements,
        "source_blocks": selected_blocks,
    }
    return payload


def task_related_evidence_section(m, workspace: Path, rows_by_path: dict[str, list[dict[str, Any]]]) -> str:
    return "===== COMPLETE RELATED TASK EVIDENCE =====\n" + m.json.dumps(
        m.task_related_evidence(workspace, rows_by_path), ensure_ascii=False,
        separators=(",", ":")) + "\n===== END COMPLETE RELATED TASK EVIDENCE ====="
