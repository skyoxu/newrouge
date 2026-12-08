"""Collect and validate legacy UI wiring input evidence."""

from __future__ import annotations

import _run_chapter7_ui_wiring_artifacts as _artifacts


def _run_legacy_wiring(m, run):
    commands = _legacy_commands(m, run)
    overall_rc = _execute_legacy_commands(m, run, commands)
    payload = _legacy_payload(m, run, overall_rc)
    audit_references = _legacy_audit_refs(m, run, payload)
    if overall_rc == 0:
        _artifacts._write_legacy_closure(m, run, payload, audit_references)
    return _finish_legacy(m, run, overall_rc, payload)


def _legacy_commands(m, run):
    commands = [
        (
            'collect',
            [
                'py',
                '-3',
                '-B',
                m._script_path('collect_ui_wiring_inputs.py'),
                '--repo-root',
                str(run.repo_root),
                '--tasks-json-path',
                str(run.tasks_json_path),
                '--tasks-back-path',
                str(run.tasks_back_path),
                '--tasks-gameplay-path',
                str(run.tasks_gameplay_path),
                '--overlay-root-path',
                str(run.overlay_root_path),
            ],
        ),
    ]
    if run.chapter7_profile_path:
        commands[0][1].extend(['--chapter7-profile-path', str(run.chapter7_profile_path)])
    if run.write_doc:
        commands.append(
            (
                'write-doc',
                [
                    'py',
                    '-3',
                    '-B',
                    m._script_path('chapter7_ui_gdd_writer.py'),
                    '--repo-root',
                    str(run.repo_root),
                    '--ui-gdd-flow-path',
                    str(run.ui_gdd_flow_path),
                    '--tasks-json-path',
                    str(run.tasks_json_path),
                    '--tasks-back-path',
                    str(run.tasks_back_path),
                    '--tasks-gameplay-path',
                    str(run.tasks_gameplay_path),
                    '--overlay-root-path',
                    str(run.overlay_root_path),
                ],
            )
        )
        if run.chapter7_profile_path:
            commands[-1][1].extend(['--chapter7-profile-path', str(run.chapter7_profile_path)])

    _append_validate_command(m, run, commands)
    if run.create_tasks:
        _append_create_command(m, run, commands)
    return commands


def _append_validate_command(m, run, commands):
    commands.append(
        (
            'validate',
            [
                'py',
                '-3',
                '-B',
                m._script_path('validate_chapter7_ui_wiring.py'),
                '--repo-root',
                str(run.repo_root),
                '--ui-gdd-flow-path',
                str(run.ui_gdd_flow_path),
                '--tasks-json-path',
                str(run.tasks_json_path),
                '--tasks-back-path',
                str(run.tasks_back_path),
                '--tasks-gameplay-path',
                str(run.tasks_gameplay_path),
                '--overlay-root-path',
                str(run.overlay_root_path),
            ],
        )
    )
    if run.chapter7_profile_path:
        commands[-1][1].extend(['--chapter7-profile-path', str(run.chapter7_profile_path)])



def _append_create_command(m, run, commands):
    commands.append(
        (
            'create-tasks',
            [
                'py',
                '-3',
                '-B',
                m._script_path('create_chapter7_tasks_from_ui_candidates.py'),
                '--repo-root',
                str(run.repo_root),
                '--tasks-json-path',
                str(run.tasks_json_path),
                '--tasks-back-path',
                str(run.tasks_back_path),
                '--tasks-gameplay-path',
                str(run.tasks_gameplay_path),
                '--ui-candidates-path',
                str(run.ui_candidates_path),
                '--overlay-root-path',
                str(run.overlay_root_path),
            ],
        )
    )
    if run.chapter7_profile_path:
        commands[-1][1].extend(['--chapter7-profile-path', str(run.chapter7_profile_path)])
    if run.repo_label:
        commands[-1][1].extend(['--repo-label', run.repo_label])
    if run.back_story_id:
        commands[-1][1].extend(['--back-story-id', run.back_story_id])
    if run.gameplay_story_id:
        commands[-1][1].extend(['--gameplay-story-id', run.gameplay_story_id])



def _execute_legacy_commands(m, run, commands):
    overall_rc = 0
    for name, cmd in commands:
        rc, output = m._run(cmd, cwd=run.repo_root)
        m._write(run.out_dir / f'{name}.log', output)
        run.steps.append({'name': name, 'rc': rc, 'cmd': cmd, 'log': str((run.out_dir / f'{name}.log')).replace('\\', '/')})
        if rc != 0 and overall_rc == 0:
            overall_rc = rc
            break
    return overall_rc



def _legacy_payload(m, run, overall_rc):
    payload = {
        'ts': m.dt.datetime.now(m.dt.timezone.utc).isoformat(),
        'action': 'run-chapter7-ui-wiring',
        'status': 'ok' if overall_rc == 0 else 'fail',
        'delivery_profile': run.delivery_profile,
        'write_doc': run.write_doc,
        'create_tasks': run.create_tasks,
        'out_dir': str(run.out_dir).replace('\\', '/'),
        'steps': run.steps,
        'input_contract': {
            'repo_root': str(run.repo_root.resolve()).replace('\\', '/'),
            'tasks_json_path': m._contract_path(run.repo_root, run.tasks_json_path),
            'tasks_back_path': m._contract_path(run.repo_root, run.tasks_back_path),
            'tasks_gameplay_path': m._contract_path(run.repo_root, run.tasks_gameplay_path),
            'overlay_root_path': m._contract_path(run.repo_root, run.overlay_root_path),
            'ui_gdd_flow_path': m._contract_path(run.repo_root, run.ui_gdd_flow_path),
            'ui_candidates_path': m._contract_path(run.repo_root, run.ui_candidates_path),
            'alignment_audit_path': m._contract_path(run.repo_root, run.alignment_audit_path),
            'wiring_audit_path': m._contract_path(run.repo_root, run.wiring_audit_path),
            'chapter7_profile_path': run.profile.get('_loaded_profile_path') or '',
            'repo_label': run.repo_label,
            'back_story_id': run.back_story_id,
            'gameplay_story_id': run.gameplay_story_id,
        },
    }
    return payload



def _legacy_audit_refs(m, run, payload):
    audit_references: list[dict[str, str]] = []
    if run.resolved_alignment_audit_path and run.resolved_alignment_audit_path.exists():
        payload['alignment_audit'] = str(run.resolved_alignment_audit_path.resolve()).replace('\\', '/')
        audit_references.append(
            {
                'kind': 'alignment-audit',
                'path': str(run.resolved_alignment_audit_path.resolve()).replace('\\', '/'),
                'relative_path': str(run.resolved_alignment_audit_path.resolve().relative_to(run.repo_root.resolve())).replace('\\', '/'),
            }
        )
        run.artifact_entries.append(
            m._artifact_entry(
                repo_root=run.repo_root,
                path=run.resolved_alignment_audit_path,
                artifact_type='alignment-audit-reference',
                producer_step='reference',
            )
        )
    if run.resolved_wiring_audit_path and run.resolved_wiring_audit_path.exists():
        payload['wiring_audit'] = str(run.resolved_wiring_audit_path.resolve()).replace('\\', '/')
        audit_references.append(
            {
                'kind': 'wiring-audit',
                'path': str(run.resolved_wiring_audit_path.resolve()).replace('\\', '/'),
                'relative_path': str(run.resolved_wiring_audit_path.resolve().relative_to(run.repo_root.resolve())).replace('\\', '/'),
            }
        )
        run.artifact_entries.append(
            m._artifact_entry(
                repo_root=run.repo_root,
                path=run.resolved_wiring_audit_path,
                artifact_type='wiring-audit-reference',
                producer_step='reference',
            )
        )
    if audit_references:
        payload['audit_references'] = audit_references
    return audit_references



def _finish_legacy(m, run, overall_rc, payload):
    if overall_rc == 0 and payload.get('status') == 'ok':
        candidate_sidecar_path = run.ui_candidates_path if run.ui_candidates_path.is_absolute() else (run.repo_root / run.ui_candidates_path)
        ui_gdd_path = run.ui_gdd_flow_path if run.ui_gdd_flow_path.is_absolute() else (run.repo_root / run.ui_gdd_flow_path)
        payload['ui_gdd'] = str(ui_gdd_path.resolve()).replace('\\', '/')
        payload['candidate_sidecar'] = str(candidate_sidecar_path.resolve()).replace('\\', '/')
        run.artifact_entries.extend(
            [
                m._artifact_entry(repo_root=run.repo_root, path=ui_gdd_path, artifact_type='ui-gdd', producer_step='collect'),
                m._artifact_entry(repo_root=run.repo_root, path=candidate_sidecar_path, artifact_type='candidate-sidecar', producer_step='collect'),
            ]
        )
    summary_path = run.out_dir / 'summary.json'
    manifest_path = run.out_dir / 'artifact-manifest.json'
    run.artifact_entries.append(
        {
            'artifact_type': 'summary',
            'producer_step': 'summary',
            'path': str(summary_path.resolve()).replace('\\', '/'),
            'relative_path': str(summary_path.resolve().relative_to(run.repo_root.resolve())).replace('\\', '/'),
            'sha256': 'non-idempotent-summary',
        }
    )
    payload['artifact_manifest'] = str(manifest_path.resolve()).replace('\\', '/')
    payload['_artifact_manifest_entries'] = run.artifact_entries
    return overall_rc, payload
