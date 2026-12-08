"""Segmented runtime segmented policy identity."""

from __future__ import annotations

from pathlib import Path

from _b_route_adoption_review_policy_host_files import POLICY_HOST_FILES
from _b_route_adoption_review_policy_workflow_files import POLICY_WORKFLOW_FILES


_SELECTOR_POLICY_FILES = (
    "_b_route_selector_recovery_metadata_apply.py",
    "_b_route_selector_recovery_metadata_transactions.py",
    "_b_route_selector_recovery_original_artifact_shape.py",
    "_b_route_selector_recovery_publication_artifacts.py",
    "_b_route_selector_recovery_retained_authority.py",
    "_b_route_selector_recovery_retained_candidate_materials.py",
    "_b_route_selector_recovery_retained_current_pins.py",
    "_b_route_selector_recovery_retained_manifest_projection.py",
    "_b_route_selector_recovery_selector_admission.py",
    "_b_route_selector_recovery_selector_config.py",
    "_b_route_selector_recovery_selector_primitives.py",
    "_b_route_selector_recovery_selector_reconciliation.py",
    "_b_route_selector_recovery_transaction_journal.py",
    "_b_route_selector_recovery_transaction_outputs.py",
)


def include_split_policy_sources(names):
    """Add explicitly registered leaves for the policy sources the caller owns."""
    source_prefixes = tuple(
        ("_" if not name.startswith("_") else "") + name.removesuffix(".py") + "_"
        for name in names
    )
    leaves = (
        name for name in (*POLICY_HOST_FILES, *POLICY_WORKFLOW_FILES)
        if name not in names and name.startswith(source_prefixes)
    )
    return (*names, *dict.fromkeys(leaves))


def policy_identity(_owner):
    from _b_route_schema_resources import identity
    directory = Path(_owner.__file__).absolute().parent
    names = ('_b_route_segmented_runtime.py', '_b_route_segmented_workflow.py', '_b_route_segmented_requests.py',
        '_b_route_segmented_plan.py', 'plan_segmented.py', '_b_route_compact_literal.py',
        '_b_route_segmented_response_wire.py',
        '_b_route_segmented_journal.py', '_b_route_segmented_candidates.py', '_b_route_planning_input.py',
        '_b_route_source_audit.py', '_b_route_sources.py', '_b_route_inventory.py', '_b_route_codec.py',
        '_b_route_execution_transition.py', '_b_route_selector_recovery.py', '_planning_skill_common.py',
        '_capability_input_integrity.py', '_mvg_evidence_transport.py',
        '_mvg_capability_recovery.py', '_mvg_capability_checkpoint.py', '_planning_apply_journal.py',
        '_planning_execution_binding.py', '_codex_app_server.py', 'codex_isolated_model_runner.py',
        'openai_isolated_model_runner.py', '_b_route_schema_resources.py')
    active_runner = _owner._configured_segmented_runner_script()
    if active_runner == 'gemini_isolated_model_runner.py':
        names = (*names, '_gemini_cli_protocol.py', 'gemini_isolated_model_runner.py', '_isolated_runner_registry.py')
        source_names = _owner._MODEL_SOURCE_NAMES
    else:
        source_names = _owner._DESCRIBE_NAMES
    names = (*include_split_policy_sources(names), *_SELECTOR_POLICY_FILES)
    model_files = {
        (name if '/' in name else 'scripts/python/' + name): _owner.codec.raw_digest(
            (directory.parents[1] / (name if '/' in name else 'scripts/python/' + name)).read_bytes()
        )
        for name in source_names
    }
    return {'source_root': str(directory.parents[1]), 'python': _owner.sys.version,
        'files': {name: _owner.codec.raw_digest((directory / name).read_bytes()) for name in names},
        'model_source_files': model_files, 'schemas': identity(auxiliary=True)}


def _configured_store(_owner, root):
    expected = Path(root).absolute() / 'logs/ci/mvg-recovery'
    configured = _owner.os.environ.get('SC_MVG_RECOVERY_ROOT')
    _owner.require(configured is None or Path(configured).absolute() == expected, 'foreign_registry_before_owner_io')
    return expected
