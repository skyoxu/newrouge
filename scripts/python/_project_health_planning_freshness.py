"""Verify planning inputs and resolve the selected execution root."""

from __future__ import annotations

from pathlib import Path


def _applied_outputs(m, checkout, job, index_path, run_state):
    applied_outputs = {}
    if (job.get('action') == 'mvg' and job.get('status') == 'completed'
            and run_state.get('applied') is True):
        manifest = run_state.get('manifest_path')
        expected = (job.get('output_hashes') or {}).get(manifest)
        journal = m.load_json(index_path.parent.parent / 'apply-journal.json', {})
        entries = journal.get('entries', [])
        bound = next((row for row in entries if row.get('path') == manifest), {})
        if (journal.get('schema_version') != 'newrouge.planning-apply-journal.v1'
                or journal.get('status') != 'complete' or not expected
                or expected != run_state.get('applied_manifest_sha256')
                or expected != bound.get('after_sha256')):
            return None
        manifest_path = m.repo_path(checkout, manifest)
        if not manifest_path.is_file() or m.file_sha(manifest_path) != expected:
            return None
        applied_outputs[manifest] = expected
    return applied_outputs



def _job_envelope_is_current(m, checkout, job, index_path, index, run_state, applied_outputs):
    if job.get('action') == 'mvg' and (
            'input_envelope_sha256' in run_state or 'input_envelope' in index):
        try:
            from _mvg_input_envelope import validate_envelope
            try:
                validate_envelope(checkout, index_path.parent, run_state or job)
            except ValueError:
                # A completed apply may introduce/replace its manifest. The
                # full original-source and Chapter 5 gate has already run;
                # accept only that exact journal/output-bound predecessor drift.
                diagnostic = m.load_json(index_path.parent.parent / 'input-freshness.json', {})
                if (not applied_outputs or diagnostic.get('status') != 'blocked'
                        or diagnostic.get('drift') != sorted(applied_outputs)):
                    raise
                validate_envelope(checkout, index_path.parent, run_state or job, check_originals=False)
        except (OSError, ValueError, TypeError, KeyError, AttributeError, UnicodeError):
            return False
    return True



def _authority_inputs_are_current(m, root, checkout, job, index, applied_outputs):
    authority = index.get('authority_inputs')
    if not isinstance(authority, dict) or not authority:
        return False
    authority_root = root
    checkout_job_id = job.get('checkout_job_id')
    if checkout_job_id:
        try:
            parent = m.read_job(root, checkout_job_id)
            authority_root = m.execution_root(root, parent)
        except (OSError, ValueError, KeyError, TypeError):
            return False
    for relative, expected in authority.items():
        relative = str(relative).replace('\\', '/')
        if relative in applied_outputs:
            if m.file_sha(m.repo_path(checkout, relative)) != applied_outputs[relative]:
                return False
            continue
        if expected is None:
            # An initial MVG run may intentionally plan a manifest that is not
            # yet present in the local repository. Its absence is part of the
            # prepared identity until the generated result is promoted.
            continue
        # Only local derived Capability projections come from the selected
        # Capability checkout. All committed source/task evidence must match
        # the current MVG checkout revision, even when the parent Capability
        # was generated before a later local commit.
        is_capability_projection = relative in {
            f'{m.TOPOLOGY_ROOT}/{name}' for name in m.LOCAL_DERIVED_TOPOLOGY
        }
        primary_root = (
            authority_root
            if authority_root == root or is_capability_projection
            else checkout
        )
        path = m.repo_path(primary_root, relative)
        if not path.is_file():
            fallback_root = checkout if primary_root == authority_root else authority_root
            path = m.repo_path(fallback_root, relative)
        if not path.is_file() and primary_root != root and fallback_root != root:
            path = m.repo_path(root, relative)
        if not path.is_file() or (m.normalized_file_sha(path) != expected and m.file_sha(path) != expected):
            return False
    return True


def _planning_input_fresh(m, root: Path, job: dict) -> bool:
    """Check a result against local authoritative inputs, not a branch commit.

    Planning checkouts may be based on an older commit after a harmless local
    commit advances. The prepared input bundle records the exact source hashes;
    only changes to those inputs invalidate the result. Derived planning files
    needed by an MVG job are resolved from its owned checkout when they are not
    present in the local worktree.
    """
    checkout = m.execution_root(root, job)
    family = 'capability-planning' if job.get('action') == 'capability' else 'mvg-planning'
    index_path = checkout / 'logs/ci' / family / job['job_id'] / 'analysis-input' / 'analysis-index.json'
    index = m.load_json(index_path, {}) if index_path.is_file() else {}
    # Story 1.1 runs carry a single input envelope whose inventory includes
    # Chapter 5 evidence and explicit references that are not all represented
    # by the older authority_inputs map. Validate that envelope before the
    # legacy hash loop; pre-envelope runs retain the historical behavior.
    run_state = m.load_json(index_path.parent.parent / 'run.json', {}) if index_path.parent.parent.is_dir() else {}
    applied_outputs = _applied_outputs(m, checkout, job, index_path, run_state)
    if applied_outputs is None or not _job_envelope_is_current(m, checkout, job, index_path, index, run_state, applied_outputs):
        return False
    return _authority_inputs_are_current(m, root, checkout, job, index, applied_outputs)


def _derived_output_is_current(m, root: Path, job: dict, relative: str) -> bool:
    """Allow a dependent local planning job to advance shared derived files."""
    for action in ('mvg', 'capability'):
        pointer = m.load_json(root / m.JOB_ROOT / f'{action}-latest.json', {})
        if not pointer.get('job_id'):
            continue
        try:
            child = m.read_job(root, pointer['job_id'])
        except ValueError:
            continue
        if child.get('checkout_job_id') != job.get('job_id'):
            continue
        expected = (child.get('output_hashes') or {}).get(relative)
        if expected and m.file_sha(m.execution_root(root, child) / relative) == expected:
            return True
    return False


def selected_result(m, root: Path, action: str) -> dict | None:
    latest_pointer_path = root / m.JOB_ROOT / f'{action}-latest.json'
    pointer = m.load_json(latest_pointer_path, {})
    # A completed local planning result is derived state and its latest pointer
    # can be lost during an interrupted backup/restore.  Recover only when the
    # durable attempt pointer identifies a completed, still-fresh result; failed
    # or incomplete attempts must never become public main data.
    if not pointer.get('job_id') and not latest_pointer_path.is_file():
        pointer = m.load_json(root / m.JOB_ROOT / f'{action}-attempt.json', {})
    if not pointer.get('job_id'):
        return None
    job = m.read_job(root, pointer['job_id'])
    if action == 'mvg' and not m._mvg_epoch_current(root, job):
        return None
    if (job.get('action') != action or job['status'] != 'completed'
            or not m._planning_input_fresh(root, job)):
        return None
    if m.file_sha(m.job_path(root, job['job_id']).parent / 'result.json') != job.get('result_sha256'):
        raise ValueError('Generated planning result identity changed')
    return job


def execution_root(m, root: Path, job: dict) -> Path:
    checkout_id = job['job_id']
    # Keep the Git worktree outside the repository's long logs path. Windows
    # checkout can otherwise fail on tracked execution-plan filenames before
    # the planner gets a chance to read its actual inputs.
    checkout_root = m.Path(m.os.environ.get('SC_KNOWLEDGE_PLANNING_CHECKOUT_ROOT', m.tempfile.gettempdir()))
    # Keep the per-job directory short as well; the full UUID is retained in
    # logs and job metadata, while the checkout only needs a collision-safe
    # prefix to stay below Windows path limits.
    short_id = checkout_id.removeprefix('planning-')[:12]
    return checkout_root / 'nrp' / short_id
