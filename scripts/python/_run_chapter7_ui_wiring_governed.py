"""Run B-route UI slices and record governed change proposals."""

from __future__ import annotations

from typing import Any


def _report_detection_failure(m, run, exc):
    run.out_dir.mkdir(parents=True, exist_ok=True)
    err_slice = {
        'schema_version': 'newrouge.b-route-chapter7-slice.v1',
        'ok': False,
        'route': 'blocked',
        'reason_code': 'read_error',
        'reason': f'b_route_detection_error:{type(exc).__name__}',
        'error': str(exc),
        'global_knowledge_refresh': 'not_performed',
        'runtime_verified': False,
        'default_b_enabled': False,
    }
    slice_out_path = run.out_dir / 'b-route-chapter7-slice.json'
    slice_out_path.write_text(m.json.dumps(err_slice, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')
    summary_path = run.out_dir / 'summary.json'
    manifest_path = run.out_dir / 'artifact-manifest.json'
    run.artifact_entries.append(
        m._artifact_entry(
            repo_root=run.repo_root,
            path=slice_out_path,
            artifact_type='b-route-chapter7-slice',
            producer_step='b-route-slice',
        )
    )
    run.artifact_entries.append(
        {
            'artifact_type': 'summary',
            'producer_step': 'summary',
            'path': str(summary_path.resolve()).replace('\\', '/'),
            'relative_path': str(summary_path.resolve().relative_to(run.repo_root.resolve())).replace('\\', '/'),
            'sha256': 'non-idempotent-summary',
        }
    )
    return 2, {
        'ts': m.dt.datetime.now(m.dt.timezone.utc).isoformat(),
        'action': 'run-chapter7-ui-wiring',
        'status': 'blocked',
        'reason': f'b_route_detection_error:{type(exc).__name__}',
        'error': str(exc),
        'delivery_profile': run.delivery_profile,
        'write_doc': run.write_doc,
        'create_tasks': run.create_tasks,
        'b_route_slice_only': True,
        'task_triplet_written': False,
        'global_knowledge_refresh': 'not_performed',
        'runtime_verified': False,
        'default_b_enabled': False,
        'out_dir': str(run.out_dir).replace('\\', '/'),
        'steps': [{'name': 'b-route-detection', 'rc': 2, 'cmd': ['detect_b_route_presence'], 'log': str(slice_out_path).replace('\\', '/')}],
        'b_route_chapter7_slice': err_slice,
        'b_route_chapter7_slice_path': str(slice_out_path.resolve()).replace('\\', '/'),
        'input_contract': run.input_contract,
        'artifact_manifest': str(manifest_path.resolve()).replace('\\', '/'),
        '_artifact_manifest_entries': run.artifact_entries,
    }



def _run_b_route_slices(m, run):
    import _b_route_chapter7_slice as ch7_slice

    slice_targets: list[str | None] = list(run.norm_slices)
    if not slice_targets and not run.norm_flow_id:
        avail = m.bucket_names(run.profile)
        slice_targets = [avail[0]] if avail else [None]
    elif not slice_targets:
        slice_targets = [None]

    per_slice_results: list[dict[str, Any]] = []
    for s_arg in slice_targets:

        per_slice_results.append(m._evaluate_governed_slice(run.repo_root, run.norm_flow_id, s_arg,
                                                            run.chapter7_profile_path, run.delivery_profile))
    slice_res = m._aggregate_b_route_slice_results(
        slice_results=per_slice_results,
        norm_slices=run.norm_slices,
        norm_flow_id=run.norm_flow_id,
    )
    run.out_dir.mkdir(parents=True, exist_ok=True)
    slice_out_path = run.out_dir / 'b-route-chapter7-slice.json'
    slice_out_path.write_text(
        m.json.dumps(slice_res, ensure_ascii=False, indent=2) + '\n',
        encoding='utf-8',
        newline='\n',
    )
    run.artifact_entries.append(
        m._artifact_entry(
            repo_root=run.repo_root,
            path=slice_out_path,
            artifact_type='b-route-chapter7-slice',
            producer_step='b-route-slice',
        )
    )
    summary_path = run.out_dir / 'summary.json'
    manifest_path = run.out_dir / 'artifact-manifest.json'

    if run.create_tasks:
        return _report_forbidden_task_creation(m, run, slice_res, slice_out_path, summary_path, manifest_path, ch7_slice)
    return _report_slice_result(m, run, slice_res, slice_out_path, summary_path, manifest_path)


def _report_forbidden_task_creation(m, run, slice_res, slice_out_path, summary_path, manifest_path, ch7_slice):
    delta_candidate = slice_res.get('proposed_governed_deltas') or {
        'schema_version': ch7_slice.DELTA_CANDIDATE_SCHEMA,
        'compatible_with': ['b-route-task-preview', 'b-route-task-compile'],
        'task_triplet_written': False,
        'permanent_ids_allocated': False,
        'mature_done_status_preserved': True,
        'target_slice': run.norm_slices[0] if run.norm_slices else None,
        'target_slices': list(run.norm_slices),
        'target_flow_id': run.norm_flow_id or slice_res.get('target_flow_id'),
        'operations': [],
        'route_via': 'py -3 -B scripts/python/dev_cli.py b-route-task-preview',
    }
    delta_path = run.out_dir / 'governed-task-delta-candidate.json'
    delta_path.write_text(
        m.json.dumps(delta_candidate, ensure_ascii=False, indent=2) + '\n',
        encoding='utf-8',
        newline='\n',
    )
    run.artifact_entries.append(
        m._artifact_entry(
            repo_root=run.repo_root,
            path=delta_path,
            artifact_type='governed-task-delta-candidate',
            producer_step='governed-handoff',
        )
    )
    run.artifact_entries.append(
        {
            'artifact_type': 'summary',
            'producer_step': 'summary',
            'path': str(summary_path.resolve()).replace('\\', '/'),
            'relative_path': str(summary_path.resolve().relative_to(run.repo_root.resolve())).replace('\\', '/'),
            'sha256': 'non-idempotent-summary',
        }
    )
    run.steps.append(
        {
            'name': 'create-tasks-governed-handoff',
            'rc': 2,
            'cmd': ['b-route-chapter7-slice', '--governed-handoff'],
            'log': str(delta_path).replace('\\', '/'),
        }
    )
    payload = {
        'ts': m.dt.datetime.now(m.dt.timezone.utc).isoformat(),
        'action': 'run-chapter7-ui-wiring',
        'status': 'blocked',
        'reason': 'b_route_direct_task_creation_forbidden_use_3_1_3_2',
        'delivery_profile': run.delivery_profile,
        'write_doc': run.write_doc,
        'create_tasks': run.create_tasks,
        'b_route_slice_only': True,
        'task_triplet_written': False,
        'global_knowledge_refresh': 'not_performed',
        'runtime_verified': False,
        'default_b_enabled': False,
        'out_dir': str(run.out_dir).replace('\\', '/'),
        'steps': run.steps,
        'b_route_chapter7_slice': slice_res,
        'b_route_chapter7_slice_path': str(slice_out_path.resolve()).replace('\\', '/'),
        'governed_task_delta_candidate': str(delta_path.resolve()).replace('\\', '/'),
        'governed_handoff': slice_res.get('handoff'),
        'input_contract': run.input_contract,
        'artifact_manifest': str(manifest_path.resolve()).replace('\\', '/'),
        '_artifact_manifest_entries': run.artifact_entries,
    }
    return 2, payload



def _report_slice_result(m, run, slice_res, slice_out_path, summary_path, manifest_path):
    slice_rc = 0 if slice_res.get('ok') else 1
    slice_cmd_flags: list[str] = []
    for s_arg in run.norm_slices:
        slice_cmd_flags.extend(['--slice', s_arg])
    if run.norm_flow_id:
        slice_cmd_flags.extend(['--flow-id', run.norm_flow_id])
    run.steps.append(
        {
            'name': 'b-route-chapter7-slice',
            'rc': slice_rc,
            'cmd': ['b-route-chapter7-slice', *slice_cmd_flags],
            'log': str(slice_out_path).replace('\\', '/'),
        }
    )
    run.artifact_entries.append(
        {
            'artifact_type': 'summary',
            'producer_step': 'summary',
            'path': str(summary_path.resolve()).replace('\\', '/'),
            'relative_path': str(summary_path.resolve().relative_to(run.repo_root.resolve())).replace('\\', '/'),
            'sha256': 'non-idempotent-summary',
        }
    )
    payload = {
        'ts': m.dt.datetime.now(m.dt.timezone.utc).isoformat(),
        'action': 'run-chapter7-ui-wiring',
        'status': 'ok' if slice_rc == 0 else 'fail',
        'delivery_profile': run.delivery_profile,
        'write_doc': run.write_doc,
        'create_tasks': run.create_tasks,
        'b_route_slice_only': True,
        'task_triplet_written': False,
        'global_knowledge_refresh': 'not_performed',
        'runtime_verified': False,
        'default_b_enabled': False,
        'out_dir': str(run.out_dir).replace('\\', '/'),
        'steps': run.steps,
        'b_route_chapter7_slice': slice_res,
        'b_route_chapter7_slice_path': str(slice_out_path.resolve()).replace('\\', '/'),
        'governed_handoff': slice_res.get('handoff'),
        'input_contract': run.input_contract,
        'artifact_manifest': str(manifest_path.resolve()).replace('\\', '/'),
        '_artifact_manifest_entries': run.artifact_entries,
    }
    return slice_rc, payload
