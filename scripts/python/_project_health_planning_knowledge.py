"""Refresh derived evidence and assemble local planning results."""

from __future__ import annotations

from pathlib import Path


def _copy_workspace_evidence(shutil, root, checkout):
    runtime = checkout / 'logs/ci/project-health-knowledge/topology'
    target = root / 'logs/ci/project-health-knowledge/topology'
    copied: list[str] = []
    for name in (
        'workspace-last-attempt.json', 'workspace-latest.json',
        'workspace-latest-successful.json', 'workspace-latest-stabilized.json',
    ):
        source = runtime / name
        if not source.is_file():
            continue
        target_path = target / name
        target_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = target_path.with_name(target_path.name + '.tmp')
        shutil.copyfile(source, temporary)
        temporary.replace(target_path)
        copied.append((target_path.relative_to(root)).as_posix())
    return copied



def _refresh_readiness_inputs(checkout, changed_task_ids):
    # Validate every re-bound task, but build the expensive workspace topology
    # once.  All task-scoped readiness files share the same source/ledger and
    # Capability projection; one current pair is sufficient for the view after
    # the complete set has passed its freshness gate.
    if changed_task_ids:
        from chapter5_semantic_reconciliation import load_task_readiness
        for task_id in changed_task_ids:
            ready, _payload, reason = load_task_readiness(checkout, task_id)
            if not ready:
                raise ValueError(f'Capability Knowledge refresh readiness blocked:{task_id}:{reason}')
    task_id = changed_task_ids[0] if changed_task_ids else None
    reconciliation = checkout / 'logs/ci/chapter5/reconciliation' / (
        f'task-{task_id}.json' if task_id else 'latest.json'
    )
    readiness = checkout / 'logs/ci/chapter5/readiness' / (
        f'task-{task_id}.json' if task_id else 'latest.json'
    )
    return task_id, reconciliation, readiness


def _refresh_capability_knowledge(m, root: Path, checkout: Path, job: dict) -> dict:
    """Refresh the workspace Chapter 5 topology after a Capability apply.

    Capability planning runs in an isolated worktree.  The planner's result is
    therefore not visible to the Knowledge workspace until the registered
    Chapter Knowledge refresh hook consumes that same worktree.  Refreshing the
    worktree first keeps the source/Requirement/Capability hashes coherent; the
    runtime snapshots are copied back only after a successful, closed refresh.
    This never publishes main or changes task authority.
    """
    import shutil
    from refresh_chapter_knowledge import run as refresh_knowledge

    topology = checkout / m.TOPOLOGY_ROOT
    evidence = checkout / 'logs/ci/task-generation'
    # Capability apply rebinds the Chapter 5 fingerprint for every task whose
    # capability_refs changed.  The global ``latest.json`` pointer may still
    # refer to an older task, so close the refresh against a re-bound pair.
    apply_summary = m.load_json(
        checkout / 'logs/ci/capability-planning' / job['job_id'] / 'apply-summary.json', {}
    )
    changed_task_ids = [str(value) for value in apply_summary.get('changed_task_ids', [])]
    candidates = evidence / 'task-candidates.enriched.json'
    # Chapter 5 closure does not inspect the Chapter 3 candidate body, but the
    # refresh contract requires the path to exist.  Hydrate it from the parent
    # workspace when available; otherwise use an explicit empty source5 view.
    if not candidates.is_file():
        source_candidates = root / 'logs/ci/task-generation/task-candidates.enriched.json'
        candidates.parent.mkdir(parents=True, exist_ok=True)
        if source_candidates.is_file():
            shutil.copyfile(source_candidates, candidates)
        else:
            m.atomic_json(candidates, {'schema_version': 'task-generation.candidates.v1', 'candidates': []})

    task_id, reconciliation, readiness = _refresh_readiness_inputs(checkout, changed_task_ids)
    summary = refresh_knowledge(
        checkout,
        source='chapter5',
        trigger_run_id=f'{job["job_id"]}:chapter5-knowledge-refresh:{task_id or "latest"}',
        refresh_local=True,
        write_planning=False,
        publish_if_eligible=False,
        triplet_status='unknown',
        source_manifest_path=evidence / 'source-manifest.v1.json',
        ledger_path=evidence / 'source-blocks.v1.json',
        semantics_path=evidence / 'semantic-requirements.v1.json',
        capabilities_path=topology / 'capabilities.v1.json',
        edges_path=topology / 'topology-edges.v1.json',
        candidates_path=candidates,
        report_path=evidence / 'semantic-conservation-report.json',
        reconciliation_path=reconciliation,
        readiness_path=readiness,
    )
    if summary.get('closure_passed') is not True or summary.get('local_refresh_status') not in {
        'stable_refreshed', 'stable_reused'
    }:
        raise ValueError(
            'Capability Knowledge refresh did not produce a stable workspace topology: '
            + m.compact_error(m.json.dumps(summary, ensure_ascii=False))
        )

    copied = _copy_workspace_evidence(shutil, root, checkout)
    if not copied:
        raise ValueError('Capability Knowledge refresh produced no workspace topology snapshot')
    return {
        'status': 'refreshed',
        'source': 'chapter5',
        'local_refresh_status': summary.get('local_refresh_status'),
        'closure_passed': summary.get('closure_passed'),
        'topology_revision': summary.get('topology_revision'),
        'trigger_run_id': summary.get('trigger_run_id'),
        'task_ids': changed_task_ids,
        'paths': copied,
    }


def capability_runner_path(m) -> Path:
    import shutil
    explicit_plane_b = str(m.os.environ.get('NEWROGUE_PLANE_B_RUNNER') or '').strip()
    if explicit_plane_b in {'gemini', 'gemini-cli', 'gemini_isolated_model_runner.py', 'scripts/python/gemini_isolated_model_runner.py'}:
        from _gemini_cli_protocol import find_gemini_executable
        find_gemini_executable()
        return m.Path(m.__file__).with_name('gemini_isolated_model_runner.py')
    if not (shutil.which('codex') or shutil.which('codex.cmd') or m.os.environ.get('CODEX_MANAGED_PACKAGE_ROOT')):
        raise ValueError('Codex CLI is required for Capability planning; authenticate Codex CLI or configure it on PATH')
    return m.Path(m.__file__).with_name('codex_isolated_model_runner.py')


def runner_path(m) -> Path:
    """Resolve the configurable runner used by non-Capability planning jobs."""
    configured = m.os.environ.get('SC_KNOWLEDGE_PLANNING_RUNNER')
    if configured:
        return m.Path(configured).resolve()
    explicit_plane_b = str(m.os.environ.get('NEWROGUE_PLANE_B_RUNNER') or '').strip()
    if explicit_plane_b:
        from _isolated_runner_registry import resolve_plane_b_runner
        alias = {'auto': None, 'codex-cli': 'codex', 'gemini-cli': 'gemini'}.get(explicit_plane_b, explicit_plane_b)
        return resolve_plane_b_runner(m.Path(m.__file__).resolve().parents[2], alias)
    import shutil
    if shutil.which('codex') or shutil.which('codex.cmd') or m.os.environ.get('CODEX_MANAGED_PACKAGE_ROOT'):
        return m.Path(m.__file__).with_name('codex_isolated_model_runner.py')
    if shutil.which('gemini') or shutil.which('gemini.cmd') or m.os.environ.get('NEWROGUE_GEMINI_BIN'):
        return m.Path(m.__file__).with_name('gemini_isolated_model_runner.py')
    if shutil.which('copilot'):
        return m.Path(m.__file__).with_name('copilot_isolated_model_runner.py')
    paid_api_allowed = (
        str(m.os.environ.get('NEWROGUE_ALLOW_PAID_API') or m.os.environ.get('SC_ALLOW_PAID_API') or '')
        .strip()
        .lower()
        in {'1', 'true', 'yes'}
    )
    if m.os.environ.get('OPENAI_API_KEY') and paid_api_allowed:
        return m.Path(m.__file__).with_name('openai_isolated_model_runner.py')
    raise ValueError('Configure an authenticated Codex/Gemini/Copilot CLI or explicit OpenAI API runner for planning')


def mvg_backend(m) -> str:
    backend = m.os.environ.get('SC_KNOWLEDGE_MVG_BACKEND')
    if not backend:
        backend = 'codex-cli'
    if backend not in ('codex-cli', 'gemini-cli', 'openai-api', 'copilot-cli'):
        raise ValueError('Unsupported MVG planning backend')
    return backend


def build_result(m, checkout: Path, job: dict) -> dict:
    from _project_health_tasks import task_details
    from _semantic_topology import build_topology_view
    from _project_health_mvg_versions import build_overview, attach_planning_routes
    from _mvg_requirement_routes import authority_ids
    extra = [job['manifest']] if job.get('manifest') else []
    reader = m.MainCheckout(checkout, job['revision'], extra)
    details = task_details(reader)
    documents = [m.load_json(checkout / m.TOPOLOGY_ROOT / name, {}) for name in (
        'topology-manifest.v1.json', 'source-blocks.v1.json', 'semantic-requirements.v1.json',
        'capabilities.v1.json', 'topology-edges.v1.json')]
    topology = build_topology_view({'kind': 'workspace', 'revision': job['revision'],
        'authority_ref': 'local-workspace'}, *documents, details, [])
    provenance = {'planning_result': True, 'planning_job_id': job['job_id'],
                  'publication_state': 'local_generated', 'runtime_verified': False}
    topology.update(provenance)
    topology['input_identity_sha256'] = job.get('input_identity_sha256')
    topology['status'] = 'generated_from_local_inputs'
    overview = build_overview(reader, details, topology, {'nodes': {}})
    overview.update(provenance)
    overview['revision'] = topology.get('identity', {}).get('revision')
    overview['input_identity_sha256'] = job.get('input_identity_sha256')
    for manifest in overview['manifests']:
        if manifest['path'] == job.get('manifest'):
            manifest.update(provenance)
            manifest['evidence'] = {'status': 'not_verified', 'reason': 'Generated planning scope; runtime not executed'}
            run_dir = checkout / 'logs/ci/mvg-planning' / job['job_id']
            state = m.load_json(run_dir / 'run.json', {})
            if (state.get('manifest_path') == manifest['path'] and state.get('applied') is True
                    and state.get('applied_manifest_sha256') == manifest['sha256']):
                proposal_path = run_dir / 'proposal.json'
                proposal = m.load_json(proposal_path, {})
                # The selected proposal must also be the published, manifest-bound trace.
                summary = m.load_json(run_dir / 'apply-summary.json', {})
                trace_ref = summary.get('trace_path')
                expected_trace = f'docs/testing/mvg/planning/{job["job_id"]}.json'
                trace = m.load_json(checkout / expected_trace, {}) if trace_ref == expected_trace else {}
                if (trace.get('applied_manifest_path') == manifest['path']
                        and trace.get('applied_manifest_sha256') == manifest['sha256']
                        and {key: value for key, value in trace.items() if key in proposal} == proposal
                        and trace.get('applied_manifest_candidate', trace.get('manifest_candidate'))
                            == m.load_json(m.repo_path(checkout, manifest['path']), {})):
                    attach_planning_routes(manifest, trace, {'kind': 'local_selected_proposal',
                        'path': proposal_path.relative_to(checkout).as_posix(), 'sha256': m.file_sha(proposal_path)},
                        requirement_ids=authority_ids(
                            m.load_json(run_dir / 'analysis-input/semantic-requirements.v1.json', {}),
                            m.load_json(run_dir / 'analysis-input/capabilities.v1.json', {})),
                        applied_manifest=m.load_json(m.repo_path(checkout, manifest['path']), {}),
                        read_source=lambda ref: m.repo_path(checkout, ref).read_bytes())
    return {'topology': topology, 'overview': overview}
