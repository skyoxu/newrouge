"""Validate durable candidate and recovery evidence."""

from __future__ import annotations

from pathlib import Path


def _legacy_candidate_paths(m, run_dir, checkout_root, state, run_state, label, record, validate_envelope):
    if label not in {'candidate-1', 'candidate-2', 'candidate-3'} or not isinstance(record, dict):
        return None
    # MVG candidate proposals are stored in their isolated candidate
    # workspace. Keep the historical flat path readable for older runs.
    admission = (state.get('candidate_admissions') or {}).get(label)
    if not isinstance(admission, dict) or admission.get('status') != 'admitted':
        return None
    workspace_path = str(admission.get('workspace') or '')
    if workspace_path:
        try:
            candidate_root = m.repo_path(run_dir, workspace_path)
        except ValueError:
            return None
        if not candidate_root.is_relative_to(run_dir.resolve()):
            return None
        paths = (candidate_root / 'proposal.json',)
    else:
        candidate_root = None
        paths = (run_dir / 'candidates' / label / 'proposal.json',
                 run_dir / 'candidates' / f'{label}.json')
    path = next((candidate_path for candidate_path in paths if candidate_path.is_file()), paths[0])
    if validate_envelope is not None:
        candidate_input = candidate_root / 'analysis-input' if candidate_root is not None else None
        if candidate_input is None or not candidate_input.is_dir():
            return None
        try:
            validate_envelope(checkout_root, candidate_input, run_state)
        except (OSError, ValueError, TypeError, KeyError, AttributeError, UnicodeError):
            return None
    return path, candidate_root, admission


def _legacy_candidate_is_valid(m, run_dir, checkout_root, state, record, path, candidate_root, admission):
    validation = record.get('validation') or {}
    if not isinstance(admission, dict):
        admission = {}
    proof = admission.get('review_path')
    execution = admission.get('review_execution_path')
    if not proof or not execution:
        return False
    try:
        proof_path = m.repo_path(checkout_root, str(proof))
        execution_path = m.repo_path(checkout_root, str(execution))
    except ValueError:
        return False
    if candidate_root is not None and (
            not proof_path.is_relative_to(candidate_root.resolve())
            or not execution_path.is_relative_to(candidate_root.resolve())):
        return False
    if not proof_path.is_file() or not execution_path.is_file():
        return False
    proof_sha = str(admission.get('proof_sha256') or '')
    execution_sha = str(admission.get('execution_sha256') or '')
    if (not proof_sha or not execution_sha
            or m.file_sha(proof_path) != proof_sha
            or m.file_sha(execution_path) != execution_sha):
        return False
    try:
        candidate_payload = m.load_json(path, {})
        proof_payload = m.load_json(proof_path, {})
        execution_payload = m.load_json(execution_path, {})
        if (proof_payload.get('schema_version') not in {
                    'newrouge.mvg-semantic-review.v1', 'newrouge.mvg-capability-admission.v1'}
                or proof_payload.get('analysis_identity_sha256') != state.get('analysis_identity_sha256')
                or proof_payload.get('proposal_sha256') != m.canonical_sha(candidate_payload)
                or proof_payload.get('verdict') != 'approved'
                or proof_payload.get('findings') != []):
            return False
        semantics = m.load_json(run_dir / 'analysis-input/semantic-requirements.v1.json', None)
        if not isinstance(semantics, dict) or not isinstance(semantics.get('requirements'), list):
            return False
        from _mvg_planning_review import review_execution_errors, semantic_review_errors
        scope = state.get('planning_scope') if isinstance(state.get('planning_scope'), dict) else None
        allowed = set(scope.get('requirement_ids', [])) if scope else None
        if semantic_review_errors(state, candidate_payload, proof_payload, semantics, allowed):
            return False
        if review_execution_errors(state, candidate_payload, execution_payload, proof_payload):
            return False
    except (OSError, ValueError, TypeError, KeyError, m.json.JSONDecodeError):
        return False
    if (record.get('status') == 'valid' and path.is_file()
            and record.get('proposal_sha256') == m.file_sha(path)
            and validation.get('status') == 'passed'
            and validation.get('formal_applicable') is True):
        expected_identity = str(state.get('analysis_identity_sha256') or '')
        if not expected_identity:
            return False
        try:
            candidate = m.load_json(path, {})
        except (OSError, ValueError, m.json.JSONDecodeError):
            return False
        if str(candidate.get('analysis_identity_sha256') or '') != expected_identity:
            return False
        return True
    return False


def _capability_valid_candidates(m, run_dir: Path, state: dict) -> list[str]:
    """Return candidate labels whose persisted artifacts passed validation.

    This deliberately checks the durable final metadata and byte identity rather
    than merely counting attempt records.  A recoverable HTTP job must never
    skip back to review on the strength of a partial or stale model output.
    """
    valid: list[str] = []
    for label, record in (state.get('candidate_attempts') or {}).items():
        if not isinstance(record, dict):
            continue
        meta = record.get('final_meta')
        path = run_dir / 'candidates' / f'{label}.json'
        if not isinstance(meta, dict) or meta.get('validation_errors') or not path.is_file():
            continue
        if meta.get('output_sha256') != m.file_sha(path):
            continue
        try:
            candidate_payload = m.load_json(path, None)
        except (OSError, ValueError, m.json.JSONDecodeError):
            continue
        if not isinstance(candidate_payload, dict):
            continue
        expected_identity = str(state.get('analysis_identity_sha256') or '')
        if expected_identity and str(candidate_payload.get('analysis_identity_sha256') or '') != expected_identity:
            continue
        valid.append(str(label))
    return sorted(valid)


def _mvg_valid_candidates(m, run_dir: Path, state: dict) -> list[str]:
    """Return MVG candidates whose durable file and formal validation agree."""
    # A prepared MVG run must be checked against the frozen envelope before
    # any admitted candidate can be reused. Older synthetic recovery fixtures
    # have no envelope and intentionally continue through the legacy checks.
    prepared = run_dir / 'analysis-input'
    run_index = m.load_json(prepared / 'analysis-index.json', {}) if prepared.is_dir() else {}
    run_state = m.load_json(run_dir / 'run.json', state) if (run_dir / 'run.json').is_file() else state
    if not isinstance(run_state, dict):
        return []
    state = run_state
    run_has_envelope = ('input_envelope_sha256' in state or 'input_envelope' in run_index)
    checkout_root = run_dir.parents[3] if len(run_dir.parents) > 3 else run_dir
    if run_has_envelope:
        try:
            from _mvg_input_envelope import validate_envelope
            validate_envelope(checkout_root, prepared, run_state)
        except (OSError, ValueError, TypeError, KeyError, AttributeError, UnicodeError):
            return []
    if state.get('generation_strategy') == 'capability-local-selection.v1':
        try:
            from _mvg_capability_selection import valid_current_candidates
            return valid_current_candidates(checkout_root, run_dir, state)
        except (OSError, ValueError, TypeError, KeyError, AttributeError, UnicodeError):
            return []
    valid: list[str] = []
    for label, record in (state.get('candidate_attempts') or {}).items():
        paths = _legacy_candidate_paths(m, run_dir, checkout_root, state, run_state,
                                        label, record, validate_envelope if run_has_envelope else None)
        if paths is None:
            continue
        path, candidate_root, admission = paths
        if _legacy_candidate_is_valid(m, run_dir, checkout_root, state, record, path, candidate_root, admission):
            valid.append(label)
    return sorted(valid)


def validate_mvg_capability_binding(m, root: Path, checkout: Path, job: dict) -> None:
    """Verify the prepared MVG run still consumes its bound Capability.

    ``create_job`` binds the selected parent, but the durable prepared bundle
    is the runtime authority.  Check both identities before invoking any stage
    so stale or tampered run inputs cannot be resumed under a newer Capability.
    """
    if job.get('action') != 'mvg':
        return
    run_dir = checkout / 'logs/ci/mvg-planning' / str(job.get('job_id'))
    index = m.load_json(run_dir / 'analysis-input' / 'analysis-index.json', {})
    actual = str(index.get('capabilities_sha256') or '')
    expected = str(job.get('capabilities_sha256') or '')
    normalized_actual = m.normalized_file_sha(capability_path) if (
        (capability_path := run_dir / 'analysis-input' / 'capabilities.v1.json').is_file()
    ) else ''
    exact_actual = m.file_sha(capability_path) if capability_path.is_file() else ''
    if not expected or not actual or actual not in {exact_actual, normalized_actual}:
        raise ValueError(
            f'Capability identity mismatch: job={expected or "missing"} prepared={actual or "missing"}'
        )
    if not capability_path.is_file() or expected not in {exact_actual, normalized_actual}:
        raise ValueError('Capability identity mismatch: prepared Capability bytes do not match bound hash')
    run_state = m.load_json(run_dir / 'run.json', {})
    if run_state:
        state_hash = str(run_state.get('capabilities_sha256') or '')
        if state_hash != actual:
            raise ValueError('Capability identity mismatch: planner run state differs from selected job')
    parent_id = str(job.get('checkout_job_id') or '')
    if parent_id:
        parent = m.read_job(root, parent_id)
        parent_hash = str((parent.get('output_hashes') or {}).get(
            'docs/planning/semantic-topology/capabilities.v1.json') or '')
        if parent_hash != expected:
            raise ValueError('Capability identity mismatch: selected parent output hash changed')


def _capability_review_artifacts_available(m, run_dir: Path, state: dict) -> bool:
    """Return whether an independent selected review is durably readable."""
    if state.get('review_status') != 'selected' or not state.get('selected_candidate'):
        return False
    review = run_dir / 'review'
    candidate = run_dir / 'candidates' / f"{state['selected_candidate']}.json"
    report = review / 'review.json'
    try:
        report_payload = m.load_json(report, None)
        metadata = m.load_json(review / 'review.meta.json', {})
    except (OSError, ValueError, m.json.JSONDecodeError):
        return False
    return (
        report.is_file()
        and isinstance(report_payload, dict)
        and isinstance(metadata, dict)
        and metadata.get('output_sha256') == m.file_sha(report)
        and candidate.is_file()
    )


def _capability_recovery_stage(m, root: Path, checkout: Path, job: dict, failed_stage: str) -> str | None:
    """Find the earliest durable Capability stage that can be resumed.

    The planner writes evidence before each stage returns.  If the outer worker
    is interrupted after that write (or an Apply journal is left pending), the
    HTTP layer must expose a resumable job instead of converting the completed
    prefix into a terminal failure.  Main revision drift remains a hard stop.
    """
    if job.get('action') != 'capability':
        return None
    try:
        # Recovery is bound to the prepared authoritative input hashes. A new
        # local commit with unchanged inputs is safe and must not discard the
        # durable candidate/review prefix.
        if not m._planning_input_fresh(root, job):
            return None
    except (OSError, ValueError):
        return None
    run_state = checkout / 'logs/ci/capability-planning' / job['job_id'] / 'run.json'
    try:
        state = m.load_json(run_state, {})
    except (OSError, ValueError, m.json.JSONDecodeError):
        return None
    if not state:
        return None
    run_dir = run_state.parent
    valid_candidates = m._capability_valid_candidates(run_dir, state)
    review_available = m._capability_review_artifacts_available(run_dir, state)

    if failed_stage in {'generate', 'review'}:
        # `no_valid_winner` is an intentional independent-review verdict, not
        # a transport or persistence interruption. Preserve it as terminal
        # evidence instead of silently paying for another review.
        if failed_stage == 'review' and state.get('review_status') == 'no_valid_winner':
            return None
        if review_available:
            return 'align'
        if len(valid_candidates) >= 2:
            return 'review'
    if failed_stage == 'align' and review_available:
        return 'align'
    if failed_stage == 'apply' and review_available:
        try:
            journal = m.load_json(run_dir / 'apply-journal.json', {})
            alignment = m.load_json(run_dir / 'alignment-preview.json', {})
        except (OSError, ValueError, m.json.JSONDecodeError):
            return None
        if journal and journal.get('status') != 'complete':
            return 'apply'
        if alignment.get('resolved') is True:
            return 'apply'
        # Apply can fail before alignment is resolved (for example when an
        # older manually supplied override was rejected). Resume the missing
        # LLM alignment stage instead of invoking Apply repeatedly.
        return 'align'
    return None
