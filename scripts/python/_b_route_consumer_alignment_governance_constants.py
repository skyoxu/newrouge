"""Governance constants."""

SCHEMA_VERSION = "newrouge.b-route-consumer-alignment.v1"

EPIC5_REMAINING_GATES: tuple[str, ...] = (
    "reward_gap_and_no_task_3b_adoption",
    "reward_incremental_3c_and_production_csharp_adapter",
    "reward_windows_godot_dual_path_runtime_evidence",
    "governed_default_b_switch_for_new_work",
    "independent_a_exit_gate_and_revocation",
)

INVARIANTS: dict[str, bool] = {
    "read_only": True,
    "default_b_enabled": False,
    "a_write_compatibility_retired": False,
    "second_state_machine_created": False,
    "summary_only_claim_rejected": True,
    "workflow_md_mutated": False,
    "implicit_global_refresh_performed": False,
    "runtime_verified": False,
}

# ADRs whose docs/adr/ADR-*.md bodies are Proposed (never Accepted).
BODY_PROPOSED_ADRS: tuple[str, ...] = (
    "ADR-0016",
    "ADR-0017",
    "ADR-0036",
    "ADR-0037",
    "ADR-0043",
    "ADR-0044",
    "ADR-0045",
    "ADR-0046",
    "ADR-0047",
    "ADR-0048",
    "ADR-0053",
)

# All ADRs listed as Proposed in ADR_INDEX_GODOT.md (plus BODY_PROPOSED_ADRS).
PROPOSED_ADRS: tuple[str, ...] = (
    "ADR-0016",
    "ADR-0017",
    "ADR-0021",
    "ADR-0022",
    "ADR-0031",
    "ADR-0036",
    "ADR-0037",
    "ADR-0043",
    "ADR-0044",
    "ADR-0045",
    "ADR-0046",
    "ADR-0047",
    "ADR-0048",
    "ADR-0053",
)

DUAL_ADR_0038_FILES: tuple[str, ...] = (
    "docs/adr/ADR-0038-semantic-delivery-topology.md",
    "docs/adr/ADR-0038-mvg-candidate-admission.md",
)

GOVERNED_SKILLS: tuple[str, ...] = (
    ".agents/skills/workflow-chapter3-task-triplet-baseline/SKILL.md",
    ".agents/skills/workflow-chapter4-overlays-contracts-baseline/SKILL.md",
    ".agents/skills/workflow-chapter5-semantics-stabilization/SKILL.md",
    ".agents/skills/workflow-chapter6-single-task-daily-loop/SKILL.md",
    ".agents/skills/workflow-chapter7-ui-wiring-closure/SKILL.md",
    ".agents/skills/plan-capabilities/SKILL.md",
    ".agents/skills/plan-mvg/SKILL.md",
    ".agents/skills/maintain-knowledge-base/SKILL.md",
)

# Per-Skill mandatory governance tokens: every single governed Skill must individually
# declare its B-route entrypoint, the A-default-until-Epic-5 rule, and relevant boundaries.
PER_SKILL_REQUIRED_TOKENS: dict[str, tuple[str, ...]] = {
    ".agents/skills/workflow-chapter3-task-triplet-baseline/SKILL.md": (
        "b-route-sources",
        "b-route-task-compile",
        "Epic 5",
        "journal",
        "workspace_preview",
        "ADR-0038-semantic-delivery-topology.md",
        "ADR-0038-mvg-candidate-admission.md",
    ),
    ".agents/skills/workflow-chapter4-overlays-contracts-baseline/SKILL.md": (
        "b-route-task-origin",
        "b-route-chapter4-binding",
        "Epic 5",
        "journal",
        "workspace_preview",
        "full-MVG",
        "ADR-0038-semantic-delivery-topology.md",
        "ADR-0038-mvg-candidate-admission.md",
    ),
    ".agents/skills/workflow-chapter5-semantics-stabilization/SKILL.md": (
        "b-route-input-set",
        "b-route-stage5-obligations",
        "b-route-chapter5-readiness",
        "Epic 5",
        "journal",
        "workspace_preview",
        "full-MVG",
    ),
    ".agents/skills/workflow-chapter6-single-task-daily-loop/SKILL.md": (
        "b-route-chapter6-gate",
        "b-route-defect-routing",
        "b-route-completion-verdict",
        "Epic 5",
        "journal",
        "workspace_preview",
        "full-MVG",
    ),
    ".agents/skills/workflow-chapter7-ui-wiring-closure/SKILL.md": (
        "b-route-chapter7-slice",
        "b-route-chapter6-gate",
        "b-route-completion-verdict",
        "Epic 5",
        "journal",
        "workspace_preview",
        "full-MVG",
    ),
    ".agents/skills/plan-capabilities/SKILL.md": (
        "--input-stage 3b",
        "b-route-adoption",
        "Epic 5",
        "apply-journal.json",
        "workspace_preview",
        "full-MVG",
    ),
    ".agents/skills/plan-mvg/SKILL.md": (
        "--input-stage 3b",
        "b-route-adoption",
        "Epic 5",
        "apply-journal.json",
        "workspace_preview",
        "full-MVG",
    ),
    ".agents/skills/maintain-knowledge-base/SKILL.md": (
        "b-route-knowledge-projection",
        "b-route-planning-page",
        "b-route-observability",
        "b-route-consumer-alignment",
        "Epic 5",
        "workspace_preview",
        "current.json",
        "last-known-good.json",
        "refs/heads/main",
    ),
}

REQUIRED_WORKFLOW_PROTECTIONS: tuple[str, ...] = (
    ".github/workflows/b-route-runtime-deterministic.yml",
    ".github/workflows/windows-quality-gate.yml",
    ".github/workflows/ci-windows.yml",
    ".github/workflows/publish-knowledge-catalog.yml",
)

MIGRATION_DOC_PATH = "docs/workflows/b-route-consumer-alignment.md"
REQUIRED_WORKFLOW_DOCS: tuple[str, ...] = (
    "docs/workflows/b-route-reward-dual-path-evidence.md",
    "docs/workflows/b-route-a-revocation.md",
    "docs/workflows/b-route-migration-closeout.md",
)
MIGRATION_REQUIRED_SECTIONS: tuple[str, ...] = (
    "input_contract",
    "output_contract",
    "identity_preservation",
    "recovery_procedure",
)
