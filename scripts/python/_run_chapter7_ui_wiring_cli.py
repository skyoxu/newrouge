"""Parse the wiring CLI and verify its generated artifact manifest."""

from __future__ import annotations


def _self_check(m, args):
    planned_steps = ['collect']
    if args.write_doc:
        planned_steps.append('write-doc')
    planned_steps.append('validate')
    if args.create_tasks:
        planned_steps.append('create-tasks')
    payload = {
        'ts': m.dt.datetime.now(m.dt.timezone.utc).isoformat(),
        'action': 'run-chapter7-ui-wiring',
        'status': 'ok',
        'delivery_profile': args.delivery_profile,
        'write_doc': bool(args.write_doc),
        'create_tasks': bool(args.create_tasks),
        'chapter7_profile_path': args.chapter7_profile_path,
        'repo_label': args.repo_label,
        'back_story_id': args.back_story_id,
        'gameplay_story_id': args.gameplay_story_id,
        'target_slices': list(args.slice or []),
        'target_flow_id': args.flow_id,
        'planned_steps': planned_steps,
    }
    print(m.json.dumps(payload, ensure_ascii=False, indent=2))
    return 0



def _publish_cli_wiring(m, repo_root, args, rc, payload):
    out = m.Path(args.out_json) if args.out_json else (repo_root / 'logs' / 'ci' / m._today() / 'chapter7-ui-wiring' / 'summary.json')
    out.parent.mkdir(parents=True, exist_ok=True)
    manifest_path = m.Path(payload['artifact_manifest'])
    artifact_entries = list(payload.pop('_artifact_manifest_entries', []))
    for item in artifact_entries:
        if item.get('artifact_type') == 'summary':
            summary_path = out.resolve()
            item['path'] = str(summary_path).replace('\\', '/')
            try:
                rel_summary = str(summary_path.relative_to(repo_root.resolve())).replace('\\', '/')
            except ValueError:
                rel_summary = summary_path.name
            item['relative_path'] = rel_summary
    out.write_text(m.json.dumps(payload, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    manifest_payload = {
        'schema_version': 1,
        'run_profile': payload['delivery_profile'],
        'action': payload['action'],
        'status': payload['status'],
        'out_dir': payload['out_dir'],
        'artifacts': artifact_entries,
    }
    if payload.get('b_route_slice_only'):
        manifest_payload['b_route_slice_only'] = True
    if payload.get('skip_reason'):
        manifest_payload['skip_reason'] = payload['skip_reason']
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(m.json.dumps(manifest_payload, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')
    validation_out = manifest_path.with_name('artifact-manifest-validation.json')
    manifest_cmd = [
        'py',
        '-3',
        '-B',
        m._script_path('validate_chapter7_artifact_manifest.py'),
        '--repo-root',
        str(repo_root),
        '--manifest',
        str(manifest_path),
        '--out',
        str(validation_out),
    ]
    manifest_rc, manifest_output = m._run(manifest_cmd, cwd=repo_root)
    manifest_log = manifest_path.with_name('artifact-manifest.log')
    m._write(manifest_log, manifest_output)
    payload['steps'].append(
        {
            'name': 'artifact-manifest',
            'rc': manifest_rc,
            'cmd': manifest_cmd,
            'log': str(manifest_log).replace('\\', '/'),
        }
    )
    payload['artifact_manifest_validation'] = str(validation_out.resolve()).replace('\\', '/')
    if rc == 2 and manifest_rc == 0 and payload.get('status') == 'blocked':
        payload['status'] = 'blocked'
    else:
        payload['status'] = 'ok' if rc == 0 and manifest_rc == 0 else 'fail'
    out.write_text(m.json.dumps(payload, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f"CHAPTER7_UI_WIRING status={payload['status']} steps={len(payload['steps'])} out={str(out).replace('\\', '/')}")
    return rc if rc != 0 else manifest_rc


def main(m, argv: list[str] | None) -> int:
    parser = m.argparse.ArgumentParser(description='Top-level Chapter 7 UI wiring orchestrator.')
    parser.add_argument('--repo-root', default='.')
    parser.add_argument('--delivery-profile', default='fast-ship')
    parser.add_argument('--tasks-json-path', default='.taskmaster/tasks/tasks.json')
    parser.add_argument('--tasks-back-path', default='.taskmaster/tasks/tasks_back.json')
    parser.add_argument('--tasks-gameplay-path', default='.taskmaster/tasks/tasks_gameplay.json')
    parser.add_argument('--overlay-root-path', default='docs/architecture/overlays')
    parser.add_argument('--ui-gdd-flow-path', default='')
    parser.add_argument('--alignment-audit-path', default='')
    parser.add_argument('--wiring-audit-path', default='')
    parser.add_argument('--chapter7-profile-path', default='')
    parser.add_argument('--repo-label', default='')
    parser.add_argument('--back-story-id', default='')
    parser.add_argument('--gameplay-story-id', default='')
    parser.add_argument('--write-doc', action='store_true')
    parser.add_argument('--create-tasks', action='store_true')
    parser.add_argument('--slice', action='append', default=[])
    parser.add_argument('--flow-id', default='')
    parser.add_argument('--out-json', default='')
    parser.add_argument('--self-check', action='store_true')
    args = parser.parse_args(argv)

    repo_root = m.Path(args.repo_root).resolve()
    if m.load_scope(repo_root) is not None and args.create_tasks:
        raise SystemExit('Frozen task scope rejects Chapter 7 task creation')
    if not args.ui_gdd_flow_path:
        args.ui_gdd_flow_path = m.output_path(repo_root)
    if args.write_doc:
        m.validate_output(repo_root, m.Path(args.ui_gdd_flow_path))
    if args.self_check:
        return _self_check(m, args)

    effective_wiring_audit = m.Path(args.wiring_audit_path) if args.wiring_audit_path else None
    if effective_wiring_audit is not None and not (repo_root / effective_wiring_audit).exists() and not effective_wiring_audit.is_absolute():
        effective_wiring_audit = None

    rc, payload = m.orchestrate(
        repo_root=repo_root,
        delivery_profile=args.delivery_profile,
        write_doc=bool(args.write_doc),
        create_tasks=bool(args.create_tasks),
        tasks_json_path=m.Path(args.tasks_json_path),
        tasks_back_path=m.Path(args.tasks_back_path),
        tasks_gameplay_path=m.Path(args.tasks_gameplay_path),
        overlay_root_path=m.Path(args.overlay_root_path),
        ui_gdd_flow_path=m.Path(args.ui_gdd_flow_path),
        alignment_audit_path=m.Path(args.alignment_audit_path) if args.alignment_audit_path else None,
        wiring_audit_path=effective_wiring_audit,
        chapter7_profile_path=m.Path(args.chapter7_profile_path) if args.chapter7_profile_path else None,
        repo_label=args.repo_label,
        back_story_id=args.back_story_id,
        gameplay_story_id=args.gameplay_story_id,
        slices=list(args.slice or []),
        flow_id=args.flow_id,
    )

    return _publish_cli_wiring(m, repo_root, args, rc, payload)
