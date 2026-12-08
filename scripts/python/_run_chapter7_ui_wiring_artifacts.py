"""Publish bounded Chapter 7 closure and task status evidence."""

from __future__ import annotations


def _write_legacy_closure(m, run, payload, audit_references):
    input_source = run.repo_root / 'logs' / 'ci' / m._today() / 'chapter7-ui-wiring-inputs' / 'summary.json'
    input_snapshot = run.out_dir / 'inputs.snapshot.json'
    if input_source.exists():
        source_payload = m._load_json_if_exists(input_source)
        canonical_snapshot = m._canonical_input_snapshot(source_payload)
        if audit_references:
            canonical_snapshot['audit_references'] = audit_references
        input_snapshot.write_text(m.json.dumps(canonical_snapshot, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')
        input_snapshot_str = str(input_snapshot.resolve()).replace('\\', '/')
        payload['input_snapshot'] = input_snapshot_str
        run.artifact_entries.append(
            m._artifact_entry(repo_root=run.repo_root, path=input_snapshot, artifact_type='input-snapshot', producer_step='collect')
        )
        payload['input_snapshot_meta'] = {
            'completed_master_tasks_count': source_payload.get('completed_master_tasks_count'),
            'needed_wiring_features_count': source_payload.get('needed_wiring_features_count'),
            'feature_family_counts': source_payload.get('feature_family_counts', {}),
        }
        if m._is_skipped_input_summary(source_payload):
            payload['status'] = 'skipped'
            payload['skip_reason'] = 'missing_task_triplet'
            payload['missing_source_files'] = list(source_payload.get('missing_source_files') or [])
        else:
            _write_closure_summary(m, run, payload, source_payload)


def _write_closure_summary(m, run, payload, source_payload):
    closure_summary_path = run.out_dir / 'closure-summary.json'
    closure_summary = m._build_closure_summary(
        repo_root=run.repo_root,
        source_payload=source_payload,
        ui_candidates_path=run.ui_candidates_path if run.ui_candidates_path.is_absolute() else (run.repo_root / run.ui_candidates_path),
        wiring_audit_path=run.resolved_wiring_audit_path,
        profile=run.profile,
        target_slices=run.norm_slices or None,
    )
    closure_summary_path.write_text(
        m.json.dumps(closure_summary, ensure_ascii=False, indent=2) + '\n',
        encoding='utf-8',
        newline='\n',
    )
    payload['closure_summary'] = str(closure_summary_path.resolve()).replace('\\', '/')
    payload['closure_summary_meta'] = {
        'slice_count': closure_summary.get('slice_count', 0),
        'epic_usable_count': closure_summary.get('epic_usable_count', 0),
    }
    run.artifact_entries.append(
        m._artifact_entry(
            repo_root=run.repo_root,
            path=closure_summary_path,
            artifact_type='closure-summary',
            producer_step='collect',
        )
    )
    _write_status_artifacts(m, run, payload, closure_summary)


def _write_status_artifacts(m, run, payload, closure_summary):
    status_patch_preview_path = run.out_dir / 'task-status-patch-preview.json'
    status_patch_preview = m._build_status_patch_preview(
        repo_root=run.repo_root,
        closure_summary=closure_summary,
        tasks_json_path=run.tasks_json_path,
        tasks_back_path=run.tasks_back_path,
        tasks_gameplay_path=run.tasks_gameplay_path,
    )
    status_patch_preview_path.write_text(
        m.json.dumps(status_patch_preview, ensure_ascii=False, indent=2) + '\n',
        encoding='utf-8',
        newline='\n',
    )
    payload['task_status_patch_preview'] = str(status_patch_preview_path.resolve()).replace('\\', '/')
    payload['task_status_patch_preview_meta'] = {
        'mismatch_count': status_patch_preview.get('mismatch_count', 0),
    }
    run.artifact_entries.append(
        m._artifact_entry(
            repo_root=run.repo_root,
            path=status_patch_preview_path,
            artifact_type='task-status-patch-preview',
            producer_step='collect',
        )
    )
    status_patch_preview_md_path = run.out_dir / 'task-status-patch-preview.md'
    status_patch_preview_md_path.write_text(
        m._render_status_patch_preview_markdown(status_patch_preview),
        encoding='utf-8',
        newline='\n',
    )
    payload['task_status_patch_preview_md'] = str(status_patch_preview_md_path.resolve()).replace('\\', '/')
    run.artifact_entries.append(
        m._artifact_entry(
            repo_root=run.repo_root,
            path=status_patch_preview_md_path,
            artifact_type='task-status-patch-preview-md',
            producer_step='collect',
        )
    )
    status_patch_contract_path = run.out_dir / 'task-status-patch.json'
    status_patch_contract = m._build_status_patch_contract(status_patch_preview)
    status_patch_contract_path.write_text(
        m.json.dumps(status_patch_contract, ensure_ascii=False, indent=2) + '\n',
        encoding='utf-8',
        newline='\n',
    )
    payload['task_status_patch'] = str(status_patch_contract_path.resolve()).replace('\\', '/')
    payload['task_status_patch_meta'] = {
        'operation_count': status_patch_contract.get('operation_count', 0),
    }
    run.artifact_entries.append(
        m._artifact_entry(
            repo_root=run.repo_root,
            path=status_patch_contract_path,
            artifact_type='task-status-patch',
            producer_step='collect',
        )
    )
