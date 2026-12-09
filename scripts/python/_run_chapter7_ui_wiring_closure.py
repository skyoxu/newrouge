"""Build evidence and write-back recommendations by UI slice."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _closure_bucket(m, repo_root, profile, candidates_by_bucket, audit_text, bucket):
    config = m.bucket_profile(profile, bucket)
    candidate = candidates_by_bucket.get(bucket, {})
    section_text = m._extract_section(audit_text, m._bucket_to_section_heading(profile, bucket)) if audit_text else ''
    section_rows = m._extract_all_table_rows(section_text) if section_text else []
    closure_task_ids = [int(item) for item in config.get('closure_task_ids', []) if isinstance(item, int)]
    task_rows = [m._extract_table_row(section_text, task_id) for task_id in closure_task_ids]
    task_rows = [row for row in task_rows if row]
    evidence_statuses = [row['evidence_status'] for row in section_rows if row.get('evidence_status')]
    evidence_status = m._pick_evidence_status(evidence_statuses)
    suggested_surfaces = list(candidate.get('suggested_standalone_surfaces') or [])
    implemented_surfaces: list[str] = []
    pending_surfaces = list(suggested_surfaces)
    primary_surface_paths = m._dedupe_keep_order(
        [path for row in section_rows for path in m._split_path_list(row.get('primary_surface_code', ''))]
    )
    scene_rel = str(config.get('scene_rel_path') or '').strip()
    if scene_rel:
        implemented_surfaces = m._scene_has_surface_nodes(
            repo_root=repo_root,
            scene_rel_path=scene_rel,
            surfaces=suggested_surfaces,
            profile=profile,
        )
    implemented_surfaces = m._dedupe_keep_order(
        implemented_surfaces
        + [surface for surface in suggested_surfaces if m._surface_present_in_paths(surface, primary_surface_paths, profile=profile)]
    )
    if suggested_surfaces:
        pending_surfaces = [item for item in suggested_surfaces if item not in implemented_surfaces]
    gap_to_close = [row['gap_to_close'] for row in task_rows if row.get('gap_to_close') and row.get('gap_to_close') != 'None']
    epic_usable = evidence_status == 'runtime' and len(pending_surfaces) == 0 and not gap_to_close
    if evidence_status in {'docs-only', 'test-only'}:
        write_back_recommendation = 'keep-open'
    elif evidence_status == 'partial' or pending_surfaces or gap_to_close:
        write_back_recommendation = 'partial-closure'
    else:
        write_back_recommendation = 'done-ready'

    status, write_back_contract, primary_test_paths, governance_paths = _collect_closure_links(
        m, profile, config, candidate, section_rows, task_rows, suggested_surfaces, implemented_surfaces,
        pending_surfaces, evidence_status, gap_to_close, write_back_recommendation,
    )
    return {
        'bucket': bucket,
        'screen_group': candidate.get('screen_group') or '',
        'ui_entry': candidate.get('ui_entry') or '',
        'surface_status': {
            'suggested_surfaces': suggested_surfaces,
            'implemented_surfaces': implemented_surfaces,
            'pending_surfaces': pending_surfaces,
        },
        'evidence_status': evidence_status,
        'gap_to_close': gap_to_close,
        'epic_usable': epic_usable,
        'write_back_recommendation': write_back_recommendation,
        'standalone_surface_status': status,
        'evidence_paths': {
            'primary_surface_code': primary_surface_paths,
            'primary_test_evidence': primary_test_paths,
            'governance_path': governance_paths,
            'candidate_test_refs': list(candidate.get('test_refs') or []),
            'candidate_validation_artifact_targets': list(candidate.get('validation_artifact_targets') or []),
        },
        'write_back_contract': write_back_contract,
        'task_rows': task_rows,
    }


def _collect_closure_links(m, profile, config, candidate, section_rows, task_rows, suggested_surfaces,
                           implemented_surfaces, pending_surfaces, evidence_status, gap_to_close,
                           write_back_recommendation):
    standalone_surface_status = [
        {
            'surface': surface,
            'status': m._surface_closure_status(surface, implemented_surfaces, profile=profile),
        }
        for surface in suggested_surfaces
    ]
    primary_test_paths = m._dedupe_keep_order(
        [path for row in section_rows for path in m._split_path_list(row.get('primary_test_evidence', ''))]
    )
    governance_paths = m._dedupe_keep_order(
        [path for row in section_rows for path in m._split_path_list(row.get('governance_path', ''))]
    )
    scope_task_ids = list(candidate.get('scope_task_ids') or [])
    raw_wiring_task_id = config.get('wiring_task_id')
    wiring_task_id = int(raw_wiring_task_id) if isinstance(raw_wiring_task_id, int) and int(raw_wiring_task_id) > 0 else None
    related_wiring_row = next((row for row in task_rows if wiring_task_id is not None and row.get('task') == f'T{wiring_task_id:02d}'), {})
    blocker_class = 'surface-missing' if pending_surfaces else ('evidence-missing' if evidence_status != 'runtime' else 'none')
    ready_for_done = evidence_status == 'runtime' and len(pending_surfaces) == 0 and not gap_to_close
    write_back_contract = {
        'task_id': wiring_task_id,
        'task_ref': f'T{wiring_task_id:02d}' if wiring_task_id is not None else '',
        'current_recommendation': write_back_recommendation,
        'ready_for_done': ready_for_done,
        'blocker_class': blocker_class,
        'must_keep_open_reasons': m._dedupe_keep_order(
            pending_surfaces + gap_to_close + ([] if evidence_status == 'runtime' else [f'evidence_status={evidence_status}'])
        ),
        'done_when': {
            'required_evidence_status': 'runtime',
            'required_pending_surfaces_count': 0,
            'required_gap_count': 0,
        },
        'missing_surface_owners': pending_surfaces,
        'related_scope_task_ids': scope_task_ids,
        'wiring_task_gap': related_wiring_row.get('gap_to_close', ''),
    }
    return standalone_surface_status, write_back_contract, primary_test_paths, governance_paths


def _extract_table_row(m, section_text: str, task_id: int) -> dict[str, str]:
    marker = f'| T{task_id:02d} |'
    for line in section_text.splitlines():
        if not line.strip().startswith(marker):
            continue
        cells = [m._normalize_table_cell(cell) for cell in line.strip().strip('|').split('|')]
        if len(cells) < 7:
            continue
        return {
            'task': cells[0],
            'title': cells[1],
            'primary_surface_code': cells[2],
            'primary_test_evidence': cells[3],
            'governance_path': cells[4],
            'evidence_status': cells[5],
            'gap_to_close': cells[6],
        }
    return {}


def _extract_all_table_rows(m, section_text: str) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for line in section_text.splitlines():
        stripped = line.strip()
        if not stripped.startswith('| T'):
            continue
        cells = [m._normalize_table_cell(cell) for cell in stripped.strip('|').split('|')]
        if len(cells) < 7:
            continue
        rows.append(
            {
                'task': cells[0],
                'title': cells[1],
                'primary_surface_code': cells[2],
                'primary_test_evidence': cells[3],
                'governance_path': cells[4],
                'evidence_status': cells[5],
                'gap_to_close': cells[6],
            }
        )
    return rows


def _candidate_by_bucket(m, candidate_payload: dict[str, Any]) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for item in candidate_payload.get('candidates', []) if isinstance(candidate_payload, dict) else []:
        if not isinstance(item, dict):
            continue
        bucket = str(item.get('bucket') or '').strip()
        if bucket:
            result[bucket] = item
    return result


def _bucket_to_section_heading(m, profile: dict[str, Any], bucket: str) -> list[str]:
    values = list(m.bucket_profile(profile, bucket).get('section_headings') or [])
    return [str(item) for item in values if str(item).strip()]


def _build_closure_summary(
    m,
    *,
    repo_root: Path,
    source_payload: dict[str, Any],
    ui_candidates_path: Path,
    wiring_audit_path: Path | None,
    profile: dict[str, Any],
    target_slices: list[str] | None,
) -> dict[str, Any]:
    candidate_payload = m._load_json_if_exists(ui_candidates_path)
    candidates_by_bucket = m._candidate_by_bucket(candidate_payload)
    audit_text = m._read_text_if_exists(wiring_audit_path) if wiring_audit_path and wiring_audit_path.exists() else ''
    bucket_order = m.bucket_names(profile)
    if target_slices:
        requested = {str(s).strip() for s in target_slices if str(s).strip()}
        bucket_order = [b for b in bucket_order if b in requested]
    slices: list[dict[str, Any]] = []
    for bucket in bucket_order:
        slices.append(_closure_bucket(m, repo_root, profile, candidates_by_bucket, audit_text, bucket))
    return {
        'slice_count': len(slices),
        'epic_usable_count': sum(1 for item in slices if item['epic_usable']),
        'done_ready_count': sum(1 for item in slices if item['write_back_contract']['ready_for_done']),
        'partial_closure_count': sum(1 for item in slices if item['write_back_recommendation'] == 'partial-closure'),
        'keep_open_count': sum(1 for item in slices if item['write_back_recommendation'] == 'keep-open'),
        'slices': slices,
    }


def _artifact_entry(m, *, repo_root: Path, path: Path, artifact_type: str, producer_step: str) -> dict[str, str]:
    return {
        'artifact_type': artifact_type,
        'producer_step': producer_step,
        'path': str(path.resolve()).replace('\\', '/'),
        'relative_path': str(path.resolve().relative_to(repo_root.resolve())).replace('\\', '/'),
        'sha256': m._sha256_file(path),
    }


def _is_skipped_input_summary(m, source_payload: dict[str, Any]) -> bool:
    return str(source_payload.get('status') or '').lower() == 'skipped' and str(source_payload.get('reason') or '') == 'missing_task_triplet'
