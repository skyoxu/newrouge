# Script Entrypoints Index

Generated from source scan on `2026-03-25`. This document inventories recurring workflow-facing executable scripts under `scripts/python/**`, `scripts/sc/**`, and `scripts/sc/build/**`. Internal helper modules (`_*.py`), test files, and one-off maintenance utilities are intentionally excluded.

## Scope

- Goal: give operators and business repos one place to discover workflow-facing script names, paths, repo-local dependencies, and parameter prerequisites.
- Entry script rule: a file is treated as an entrypoint only if it contains a direct `__main__` block, lives under the workflow script roots above, and is not excluded by the stop-loss rules below.
- Dependency scope: only repo-local Python dependencies under `scripts/**` are listed. Standard library and third-party packages are intentionally not expanded here.
- Parameter prerequisite scope: this document records when a parameter family is meaningful. It does not replace each script's own `--help`.

## Exclusion Policy

- Exclude backup/encoding recovery utilities under `scripts/ci/**`.
- Exclude sibling-repo sync, one-off migration, and doc cleanup helpers that are not part of the recurring operator workflow.
- Keep recurring maintenance commands that are already referenced by `workflow.md`, `workflow.example.md`, `README.md`, or the upgrade protocol.

### Excluded One-Off Entrypoints

- `scripts/ci/convert_to_utf8.py`: Encoding recovery and backup scripts live here; they are maintenance utilities, not recurring workflow entrypoints.
- `scripts/ci/fix_encoding_from_backup.py`: Encoding recovery and backup scripts live here; they are maintenance utilities, not recurring workflow entrypoints.
- `scripts/ci/restore_from_backup.py`: Encoding recovery and backup scripts live here; they are maintenance utilities, not recurring workflow entrypoints.
- `scripts/ci/safe_utf8_conversion.py`: Encoding recovery and backup scripts live here; they are maintenance utilities, not recurring workflow entrypoints.
- `scripts/ci/smart_encoding_repair.py`: Encoding recovery and backup scripts live here; they are maintenance utilities, not recurring workflow entrypoints.
- `scripts/python/config_contract_sync_check.py`: Domain-specific consistency checker; not part of the template's recurring workflow.
- `scripts/python/decouple_task_semantics_docs.py`: One-off doc decoupling helper.
- `scripts/python/migrate_tests.py`: One-off test migration helper.
- `scripts/python/sanitize_docs_no_emoji.py`: One-off doc sanitation helper.
- `scripts/python/sanitize_legacy_stack_terms.py`: One-off terminology cleanup helper.
- `scripts/python/sync_acceptance_semantics_methodology.py`: Sibling/template sync helper, not a recurring operator entrypoint.
- `scripts/python/sync_adrs_0028_0030_from_sibling.py`: Sibling/template sync helper, not a recurring operator entrypoint.
- `scripts/python/sync_task_semantics_assets_from_sibling_repo.py`: Sibling/template sync helper, not a recurring operator entrypoint.

## Primary Entrypoints

### Repo bootstrap and recovery

- `scripts/python/dev_cli.py`
- `scripts/python/chapter6_route.py` (live B-route InputSet/readiness/obligations/eligibility revalidation; strictly zero-write under `--recommendation-only`)
- `scripts/python/inspect_run.py` (read-only live B-route recovery validation when active; strictly zero-write under `--recommendation-only`)
- `scripts/python/project_health_scan.py`
- `scripts/python/serve_project_health.py`
- `scripts/python/resume_task.py` (live B-route recovery revalidation and cross-date durable stop-loss scanning; strictly zero-write under `--recommendation-only`)
- `scripts/python/run_single_task_chapter6_lane.py`
- `scripts/python/run_prototype_workflow.py`
- `scripts/python/run_chapter7_ui_wiring.py`
- `scripts/python/check_b_route_entrypoint_parity.py` (read-only five-entrypoint parity, page/runtime/MVG shared gate verifier, and honest Epic 3 -> Epic 4 handoff; zero-write default)

### Repo hard gates

- `scripts/python/run_gate_bundle.py`
- `scripts/python/run_dotnet.py`
- `scripts/python/run_gdunit.py`
- `scripts/python/smoke_headless.py`
- `scripts/python/quality_gates.py`
- `scripts/python/ci_pipeline.py`

### Task loop and TDD

- `scripts/sc/run_review_pipeline.py`
- `scripts/sc/acceptance_check.py`
- `scripts/sc/llm_review.py`
- `scripts/sc/test.py`
- `scripts/sc/build.py`
- `scripts/sc/build/tdd.py`
- `scripts/sc/check_tdd_execution_plan.py`
- `scripts/sc/llm_generate_tests_from_acceptance_refs.py`
- `scripts/python/run_single_task_light_lane_batch.py`
- `scripts/python/run_single_task_light_lane.py`
- `scripts/python/run_single_task_chapter6_lane.py`
- `scripts/python/merge_single_task_light_lane_summaries.py`

### Task generation and triplet compilation

- `scripts/python/build_source_ledger.py`: inventories every declared PRD/GDD/epics/stories/custom source block before semantic filtering; emits source manifest, full Source Block Ledger and add-mode delta.
- `scripts/python/project_semantics_from_sources.py`: prepares bounded Semantic Projection A batches and compiles model/Skill-produced atoms/dispositions into Requirement/Capability/base-edge artifacts. It does not call a specific LLM provider.
- `scripts/python/validate_semantic_conservation.py`: validates source accounting, source/hash integrity, unresolved delivery potential, semantic validity and closure-time Requirement→sink/Task refs/complexity.
- `scripts/python/attest_chapter3_triplet_baseline.py`: runs the Chapter 3 task-link/ref/triplet/semantic-tier validators and writes a machine-readable attestation bound to the current Taskmaster triplet hashes.
- `scripts/python/run_chapter3_guarded.py`: top-level scripted Chapter 3 lifecycle guard; records a start Attempt Preview and always invokes the final refresh after the wrapped child command returns/fails.
- `scripts/python/run_chapter5_guarded.py`: top-level Chapter 5 lifecycle guard; records run-start Attempt Preview and always invokes final Chapter 5 Knowledge refresh around a scripted child workflow.
- `scripts/python/refresh_chapter_knowledge.py`: registered Chapter 3/5 closure hook for Workspace Last Attempt / Latest Successful topology and conditional trusted-ref publication. Prefer the `dev_cli.py refresh-knowledge` wrapper.
- `scripts/python/extract_requirement_anchors.py`: extracts stable requirement anchors from configurable PRD, GDD, epics, stories, overlays, ADRs, and custom planning globs.
- `scripts/python/generate_task_candidates_from_sources.py`: converts requirement anchors into normalized task candidates without writing final task files.
- `scripts/python/enrich_task_candidates.py`: enriches normalized candidates with ADR, chapter, overlay, contract event, test, evidence, owner/layer, acceptance, and duplicate-candidate signals.
- `scripts/python/audit_task_candidate_coverage.py`: audits candidate coverage against requirement anchors and blocks missing P0/P1 coverage.
- `scripts/python/compile_task_triplet.py`: compiles enriched candidates into a reviewable triplet patch, or writes task view files with `--write`.
- `scripts/python/plan_capabilities.py`: post-Chapter-5 Capability stage machine (prepare, isolated three-candidate generation, anonymous review, identity alignment, controlled apply). Prefer `dev_cli.py plan-capabilities`.
- `scripts/python/check_capability_task_evidence.py`: audits full Taskmaster triplet roundtrip, blinding and exclusion accounting; optionally invokes two fixed, fresh raw/encoded comprehension probes through an explicit runner. See `docs/workflows/capability-task-evidence.md`; this command never enables the trial or creates formal readiness.
- `scripts/python/codex_isolated_model_runner.py`: default no-tools isolated runner for formal Capability candidate/review sessions; it uses the authenticated Codex CLI environment-default model and only the prepared workspace snapshot. Capability planning does not automatically fall back to another provider.
- `scripts/python/gemini_isolated_model_runner.py`: official no-tools isolated Plane B runner using authenticated Gemini CLI in a temporary `GEMINI_CLI_HOME` sandbox with locked empty tools/MCP system settings, neutral `GEMINI_SYSTEM_MD`, `stdin` workspace payload, exact model lock from `docs/workflows/llm-routing.json`, and cold-start `.gemini-stream.jsonl` protocol replay (`ADR-0063`).
- `scripts/python/openai_isolated_model_runner.py`: explicit text-only OpenAI API isolation runner, available when deliberately selected; it is not the default Capability runner.
- `scripts/python/plan_mvg.py`: independent post-Capability MVG planning stage machine for initial manifests or guarded cumulative deltas. Prefer `dev_cli.py plan-mvg`.
  `prepare` freezes one explicit Capability file as the only Capability SSoT. `generate` creates three fresh isolated MVG candidates, admits each through deterministic/cumulative/semantic gates, repairs hard issues serially (three attempts per issue), retires exhausted lineages and creates clean replacements, then evaluates only three admitted candidates plus an incumbent D when that incumbent passes the same gate. `review` verifies the selected proposal's hash-bound admission proof; it does not introduce a second semantic veto.

### Taskmaster / semantics / overlay

- `scripts/python/task_links_validate.py`
- `scripts/python/check_tasks_all_refs.py`
- `scripts/python/validate_task_master_triplet.py`
- `scripts/python/collect_ui_wiring_inputs.py`
- `scripts/python/validate_contracts.py`
- `scripts/python/validate_semantic_topology.py`: validates revision/hash-bound semantic topology when present; missing topology remains a compatible `legacy_unmapped` migration state unless `--require-available` is requested.
- `scripts/python/check_domain_contracts.py`
- `scripts/python/sync_task_overlay_refs.py`
- `scripts/sc/llm_generate_overlays_batch.py`


### Chapter 7 UI wiring closure

- `scripts/python/collect_ui_wiring_inputs.py`: collects `status = done` master tasks, joins task views by `taskmaster_id`, and writes `logs/ci/<date>/chapter7-ui-wiring-inputs/summary.json`. Requires real task triplet files in business repos; skips in bare template.
- `scripts/python/chapter7_ui_gdd_writer.py`: writes the governed `docs/gdd/ui-gdd-flow.md` plus `docs/gdd/ui-gdd-flow.candidates.json` candidate sidecar from collected Chapter 7 inputs. Supports `--chapter7-profile-path` for template-safe bucket/surface/title overrides.
- `scripts/python/validate_chapter7_ui_wiring.py`: validates `docs/gdd/ui-gdd-flow.md` sections and done-task `T<id>` coverage. Included in hard gate bundle as `chapter7_ui_wiring_gate`.
- `scripts/python/validate_chapter7_artifact_manifest.py`: validates `artifact-manifest.json` top-level fields, required artifact types, file existence, and SHA-256 integrity.
- `scripts/python/create_chapter7_tasks_from_ui_candidates.py`: creates or refreshes Chapter 7 follow-up task rows from `docs/gdd/ui-gdd-flow.candidates.json`, with parameterized overlay root, story identity, and optional `--chapter7-profile-path` for ids/owners/labels/refs templating.
- `scripts/python/run_chapter7_backlog_gap.py`: compares BMAD design/epics text against the current task triplet and recommends whether new Chapter 7 tasks are justified.
- `scripts/python/apply_chapter7_status_patch.py`: applies or previews the machine-readable Chapter 7 task-status patch contract.
- `scripts/python/run_chapter7_ui_wiring.py`: top-level Chapter 7 orchestrator. Prefer `py -3 scripts/python/dev_cli.py run-chapter7-ui-wiring`. It also emits `inputs.snapshot.json`, `closure-summary.json`, `task-status-patch-preview.json`, `task-status-patch-preview.md`, `task-status-patch.json`, `artifact-manifest.json`, and `artifact-manifest-validation.json`. Optional profile override file: `docs/workflows/chapter7-profile.json`; template seed: `docs/workflows/templates/chapter7-profile.template.json`; operator guide: `docs/workflows/chapter7-profile-guide.md`.

## Parameter Prerequisite Legend

- `Task triplet required`: any `--task-id` / `--task-file` flow assumes Taskmaster data. Template fallback can read `examples/taskmaster/**`, but business repos should use real `.taskmaster/tasks/*.json`.
- `Godot runtime required`: any engine-side verification (`--godot-bin`, GdUnit, smoke, acceptance evidence, scene tests) needs a local Godot .NET console binary.
- `Dotnet required`: `.NET 8 SDK` and a valid auto-resolved `.sln` or explicit `.csproj` path must exist.
- `PRD / overlay input required`: PRD source files, overlay roots, and business-local `PRD-ID` values must be real.
- `LLM runtime required`: model-backed generation / review scripts require the repo's configured LLM runtime or CLI unless the script has an explicit deterministic-only mode.
- `Write flow`: commands with `--write` / `--apply` / `--in-place` or migration verbs mutate repo files and should be reviewed like code changes.
- `Local only`: server / browser helpers are for local `127.0.0.1` use, not CI.

## Family Index

### Deterministic audits and hard gates

- `scripts/python/audit_sc_llm_acceptance_assets.py`
- `scripts/python/audit_tests_godot_mirror_git_tracking.py`
- `scripts/python/check_a11y.py`
- `scripts/python/check_acceptance_stability_template.py`
- `scripts/python/check_architecture_boundary.py`
- `scripts/python/check_b_route_entrypoint_parity.py`
- `scripts/python/check_contract_interface_docs.py`
- `scripts/python/check_csharp_test_conventions.py`
- `scripts/python/check_directory_boundaries.py`
- `scripts/python/check_docs_utf8_integrity.py`
- `scripts/python/check_domain_contracts.py`
- `scripts/python/check_encoding.py`
- `scripts/python/check_gate_bundle_consistency.py`
- `scripts/python/check_no_hardcoded_core_events.py`
- `scripts/python/check_sc_internal_imports.py`
- `scripts/python/check_sentry_secrets.py`
- `scripts/python/check_test_naming.py`
- `scripts/python/check_workflow_gate_enforcement.py`
- `scripts/python/encoding_hard_gate.py`
- `scripts/python/ensure_gdunit_plugin.py`
- `scripts/python/ensure_tests_godot_junction.py`
- `scripts/python/forbid_manual_sc_triplet_examples.py`
- `scripts/python/forbid_mirror_path_refs.py`
- `scripts/python/scan_doc_stack_terms.py`
- `scripts/python/scan_garbled.py`
- `scripts/python/security_hard_audit_gate.py`
- `scripts/python/security_hard_path_gate.py`
- `scripts/python/security_hard_sql_gate.py`
- `scripts/python/security_soft_scan.py`
- `scripts/python/validate_acceptance_anchors.py`
- `scripts/python/validate_acceptance_execution_evidence.py`
- `scripts/python/validate_acceptance_refs.py`
- `scripts/python/validate_contracts.py`
- `scripts/python/validate_docs_utf8_no_bom.py`
- `scripts/python/validate_security_audit_execution_evidence.py`
- `scripts/python/validate_ui_event_json_guards.py`
- `scripts/python/validate_ui_event_source_verification.py`
- `scripts/python/chapter7_ui_gdd_writer.py`
- `scripts/python/validate_chapter7_artifact_manifest.py`
- `scripts/python/validate_chapter7_ui_wiring.py`
- `scripts/sc/check_acceptance_garbled.py`

### LLM-assisted semantics and generation

- `scripts/python/codex_isolated_model_runner.py`
- `scripts/python/gemini_isolated_model_runner.py`
- `scripts/python/openai_isolated_model_runner.py`
- `scripts/sc/llm_align_acceptance_semantics.py`
- `scripts/sc/llm_check_subtasks_coverage.py`
- `scripts/sc/llm_fill_acceptance_refs.py`
- `scripts/sc/llm_semantic_gate_all.py`

### Obligations freeze and jitter toolkit

- `scripts/python/build_obligations_jitter_summary.py`
- `scripts/python/check_obligations_reuse_regression.py`
- `scripts/python/evaluate_obligations_freeze_whitelist.py`
- `scripts/python/generate_obligations_freeze_whitelist_draft.py`
- `scripts/python/promote_obligations_freeze_baseline.py`
- `scripts/python/refresh_obligations_jitter_summary_with_overrides.py`
- `scripts/python/rerun_obligations_hardgate_round3.py`
- `scripts/python/run_obligations_freeze_pipeline.py`
- `scripts/python/run_obligations_jitter_batch5x3.py`
- `scripts/sc/llm_extract_task_obligations.py`
- `scripts/sc/obligations_baseline_sync.py`

### Overlay, PRD, and authoring flows

- `scripts/python/check_prd_gdd_semantic_consistency.py`
- `scripts/python/generate_contracts_catalog.py`
- `scripts/python/generate_task_contract_test_matrix.py`
- `scripts/python/guard_archived_overlays.py`
- `scripts/python/patch_tasks_back_overlay_refs.py`
- `scripts/python/prd_coverage_report.py`
- `scripts/python/remind_overlay_task_drift.py`
- `scripts/python/sync_task_overlay_refs.py`
- `scripts/python/validate_overlay_execution.py`
- `scripts/python/validate_overlay_test_refs.py`
- `scripts/python/validate_task_overlays.py`
- `scripts/sc/llm_generate_overlays_batch.py`
- `scripts/sc/llm_generate_overlays_from_prd.py`

### Repo orchestration and runtime gates

- `scripts/python/ci_pipeline.py`
- `scripts/python/detect_project_stage.py`
- `scripts/python/dev_cli.py`
- `scripts/python/doctor_project.py`
- `scripts/python/godot_selfcheck.py`
- `scripts/python/inspect_run.py`
- `scripts/python/new_decision_log.py`
- `scripts/python/new_execution_plan.py`
- `scripts/python/preflight.py`
- `scripts/python/prepare_gd_tests.py`
- `scripts/python/project_health_scan.py`
- `scripts/python/quality_gates.py`
- `scripts/python/resume_task.py`
- `scripts/python/run_single_task_chapter6_lane.py`
- `scripts/python/run_dotnet.py`
- `scripts/python/run_gate_bundle.py`
- `scripts/python/run_gdunit.py`
- `scripts/python/serve_project_health.py`
- `scripts/python/smoke_headless.py`
- `scripts/python/validate_recovery_docs.py`

### Task loop, review, and TDD

- `scripts/sc/acceptance_check.py`
- `scripts/sc/agent_to_agent_review.py`
- `scripts/sc/analyze.py`
- `scripts/sc/backfill_task_test_refs.py`
- `scripts/sc/build.py`
- `scripts/sc/build/tdd.py`
- `scripts/sc/check_tdd_execution_plan.py`
- `scripts/sc/git.py`
- `scripts/sc/llm_generate_red_test.py`
- `scripts/sc/llm_generate_tests_from_acceptance_refs.py`
- `scripts/python/run_single_task_light_lane.py`
- `scripts/python/run_single_task_chapter6_lane.py`
- `scripts/sc/llm_review.py`
- `scripts/sc/llm_review_needs_fix_fast.py`
- `scripts/sc/run_review_pipeline.py`
- `scripts/sc/test.py`

### Taskmaster triplet and refs maintenance

- `scripts/python/audit_task_triplet_delivery.py`
- `scripts/python/backfill_semantic_review_tier.py`
- `scripts/python/build_taskmaster_tasks.py`
- `scripts/python/check_task_contract_refs.py`
- `scripts/python/check_tasks_all_refs.py`
- `scripts/python/check_tasks_back_references.py`
- `scripts/python/migrate_task_optional_hints_to_views.py`
- `scripts/python/task_links_validate.py`
- `scripts/python/update_task_test_refs.py`
- `scripts/python/update_task_test_refs_from_acceptance_refs.py`
- `scripts/python/validate_semantic_review_tier.py`
- `scripts/python/validate_task_context_required_fields.py`
- `scripts/python/validate_task_master_triplet.py`
- `scripts/python/validate_task_test_refs.py`
- `scripts/python/verify_task_mapping.py`

### Utilities and maintenance entrypoints

- `scripts/python/backfill_acceptance_anchors_in_tests.py`
- `scripts/python/db_schema_dump.py`
- `scripts/python/update_testing_framework_from_fragments.py`
- `scripts/python/warn_whitelist_expiry.py`

## Full Inventory

### Deterministic audits and hard gates

#### `scripts/python/audit_sc_llm_acceptance_assets.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: None.
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.

#### `scripts/python/audit_tests_godot_mirror_git_tracking.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--root`, `--mirror-prefix`, `--primary-prefix`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Tests.Godot mirror checks only apply to repos that use the `Tests.Godot` -> `Game.Godot` Junction pattern.

#### `scripts/python/check_a11y.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--out`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.

#### `scripts/python/check_acceptance_stability_template.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--task-files`, `--targets-file`, `--out`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.

#### `scripts/python/check_architecture_boundary.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--out`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.

#### `scripts/python/check_b_route_entrypoint_parity.py`

- Direct local deps: `scripts/python/_b_route_codec.py`, `scripts/python/_b_route_entrypoint_parity.py`, `scripts/python/_b_route_task_resolver.py`
- Transitive local deps: `scripts/python/_b_route_chapter5_readiness.py`, `scripts/python/_b_route_chapter6_gate.py`, `scripts/python/_b_route_chapter6_recovery.py`, `scripts/python/_b_route_codec.py`, `scripts/python/_b_route_commit.py`, `scripts/python/_b_route_defect_routing.py`, `scripts/python/_b_route_entrypoint_parity.py`, `scripts/python/_b_route_input_set.py`, `scripts/python/_b_route_inventory.py`, `scripts/python/_b_route_operation_scope.py`, `scripts/python/_b_route_records.py`, `scripts/python/_b_route_task_resolver.py`, `scripts/python/_planning_apply_journal.py`, `scripts/python/chapter6_route.py`, `scripts/python/check_b_route_chapter6_gate.py`, `scripts/python/resume_task.py`
- Subcommands: None.
- Declared args: `--root`, `--task-id`, `--operation`, `--epic3-handoff`, `--report`, `--handoff-report`
- Parameter prerequisites:
  - Windows PowerShell + `py -3 -B` from repo root.
  - Omit `--report` and `--handoff-report` for strictly zero disk writes; when provided, paths must be distinct canonical non-existing `logs/ci/.../*.json` files.

#### `scripts/python/check_contract_interface_docs.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--interfaces-dir`, `--out`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.

#### `scripts/python/check_csharp_test_conventions.py`

- Direct local deps: `scripts/python/_csharp_test_conventions.py`
- Transitive local deps: `scripts/python/_csharp_test_conventions.py`
- Subcommands: None.
- Declared args: `--task-id`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Task-scoped parameters require a Taskmaster triplet; template fallback can read `examples/taskmaster/**`, but business repos should use real `.taskmaster/tasks/*.json`.

#### `scripts/python/check_directory_boundaries.py`

- Direct local deps: `scripts/python/_project_health_support.py`
- Transitive local deps: `scripts/python/_project_health_checks.py`, `scripts/python/_project_health_common.py`, `scripts/python/_project_health_support.py`
- Subcommands: None.
- Declared args: `--repo-root`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.

#### `scripts/python/check_docs_utf8_integrity.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--roots`, `--out`, `--max-print`, `--allow`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.

#### `scripts/python/check_domain_contracts.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--contracts-dir`, `--domain-prefix`, `--out`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.

#### `scripts/python/check_encoding.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--since-today`, `--since`, `--files`, `--root`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.

#### `scripts/python/check_gate_bundle_consistency.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--out`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.

#### `scripts/python/check_no_hardcoded_core_events.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--out`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.

#### `scripts/python/check_sc_internal_imports.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--out`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.

#### `scripts/python/check_sentry_secrets.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: None.
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Sentry checks only become meaningful when `SENTRY_AUTH_TOKEN`, `SENTRY_ORG`, and `SENTRY_PROJECT` are available.

#### `scripts/python/check_test_naming.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--style`, `--scope`, `--task-id`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Task-scoped parameters require a Taskmaster triplet; template fallback can read `examples/taskmaster/**`, but business repos should use real `.taskmaster/tasks/*.json`.

#### `scripts/python/check_workflow_gate_enforcement.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--allowlist`, `--out`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.

#### `scripts/python/encoding_hard_gate.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--target`, `--out-dir`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.

#### `scripts/python/ensure_gdunit_plugin.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--project`, `--version`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.

#### `scripts/python/ensure_tests_godot_junction.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--root`, `--tests-project`, `--link-name`, `--target-rel`, `--create-if-missing`, `--fix-wrong-target`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Tests.Godot mirror checks only apply to repos that use the `Tests.Godot` -> `Game.Godot` Junction pattern.

#### `scripts/python/forbid_manual_sc_triplet_examples.py`

- Direct local deps: `scripts/python/_whitelist_metadata.py`
- Transitive local deps: `scripts/python/_whitelist_metadata.py`
- Subcommands: None.
- Declared args: `--root`, `--mode`, `--whitelist`, `--whitelist-metadata`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.

#### `scripts/python/forbid_mirror_path_refs.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--root`, `--roots`, `--exts`, `--max-hits`, `--max-hits-per-file`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Tests.Godot mirror checks only apply to repos that use the `Tests.Godot` -> `Game.Godot` Junction pattern.

#### `scripts/python/scan_doc_stack_terms.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--root`, `--out-dir`, `--fail-on-hits`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.

#### `scripts/python/scan_garbled.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--root`, `--out`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.

#### `scripts/python/security_hard_audit_gate.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--out`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.

#### `scripts/python/security_hard_path_gate.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--out`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.

#### `scripts/python/security_hard_sql_gate.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--out`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.

#### `scripts/python/security_soft_scan.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--out`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.

#### `scripts/python/validate_acceptance_anchors.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--task-id`, `--stage`, `--out`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Task-scoped parameters require a Taskmaster triplet; template fallback can read `examples/taskmaster/**`, but business repos should use real `.taskmaster/tasks/*.json`.

#### `scripts/python/validate_acceptance_execution_evidence.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--task-id`, `--run-id`, `--out`, `--date`, `--candidate-revision`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Task-scoped parameters require a Taskmaster triplet; template fallback can read `examples/taskmaster/**`, but business repos should use real `.taskmaster/tasks/*.json`.

#### `scripts/python/validate_acceptance_refs.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--task-id`, `--stage`, `--out`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Task-scoped parameters require a Taskmaster triplet; template fallback can read `examples/taskmaster/**`, but business repos should use real `.taskmaster/tasks/*.json`.

#### `scripts/python/validate_contracts.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--root`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.

#### `scripts/python/validate_docs_utf8_no_bom.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--roots`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.

#### `scripts/python/validate_security_audit_execution_evidence.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--run-id`, `--out`, `--date`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.

#### `scripts/python/validate_ui_event_json_guards.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--out`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.

#### `scripts/python/validate_ui_event_source_verification.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--out`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.

#### `scripts/sc/check_acceptance_garbled.py`

- Direct local deps: `scripts/sc/_garbled_gate.py`, `scripts/sc/_util.py`
- Transitive local deps: `scripts/sc/_garbled_gate.py`, `scripts/sc/_taskmaster.py`, `scripts/sc/_taskmaster_paths.py`, `scripts/sc/_util.py`
- Subcommands: None.
- Declared args: `--task-ids`, `--max-sample-chars`, `--max-print-hits`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Task-scoped parameters require a Taskmaster triplet; template fallback can read `examples/taskmaster/**`, but business repos should use real `.taskmaster/tasks/*.json`.

### LLM-assisted semantics and generation

#### `scripts/python/codex_isolated_model_runner.py`

- Direct local deps: `scripts/python/_capability_input_integrity.py`, `scripts/python/_codex_app_server.py`, `scripts/python/_planning_skill_common.py`, `scripts/python/openai_isolated_model_runner.py`
- Transitive local deps: `scripts/python/_capability_input_integrity.py`, `scripts/python/_capability_task_evidence.py`, `scripts/python/_codex_app_server.py`, `scripts/python/_isolated_runner_registry.py`, `scripts/python/_model_response_identity.py`, `scripts/python/_planning_skill_common.py`, `scripts/python/openai_isolated_model_runner.py`, `scripts/sc/_llm_backend.py`
- Subcommands: None.
- Declared args: `--describe`, `--workspace`, `--prompt-file`, `--output`, `--timeout-sec`, `--max-bytes`, `--max-input-tokens`, `--preflight`, `--model-request-budget`, `--synthesis-timeout-sec`, `--resume-evidence`, `--output-schema`
- Behavior notes: official Plane B isolated runner using Codex App Server stdio with zero model tools, MCP servers, and tool-capable feature flags; captures `.app-server.jsonl` protocol evidence for cold-start replay (`ADR-0063`).
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Requires an authenticated Codex CLI unless `--describe` or `--preflight` is used.

#### `scripts/python/gemini_isolated_model_runner.py`

- Direct local deps: `scripts/python/_capability_input_integrity.py`, `scripts/python/_gemini_cli_protocol.py`, `scripts/python/_isolated_runner_registry.py`, `scripts/python/_planning_skill_common.py`, `scripts/python/openai_isolated_model_runner.py`
- Transitive local deps: `scripts/python/_capability_input_integrity.py`, `scripts/python/_capability_task_evidence.py`, `scripts/python/_gemini_cli_protocol.py`, `scripts/python/_isolated_runner_registry.py`, `scripts/python/_model_response_identity.py`, `scripts/python/_planning_skill_common.py`, `scripts/python/openai_isolated_model_runner.py`, `scripts/sc/_llm_backend.py`
- Subcommands: None.
- Declared args: `--describe`, `--workspace`, `--prompt-file`, `--output`, `--model`, `--timeout-sec`, `--max-bytes`, `--max-input-tokens`, `--preflight`, `--model-request-budget`, `--synthesis-timeout-sec`, `--resume-evidence`, `--output-schema`
- Behavior notes: official Plane B isolated runner using authenticated Gemini CLI stream-json in an empty CWD and temporary `GEMINI_CLI_HOME` sandbox with locked empty tools/MCP system settings, neutral `GEMINI_SYSTEM_MD`, exact model lock from `docs/workflows/llm-routing.json`, and cold-start `.gemini-stream.jsonl` plus `.stderr.txt` replay (`ADR-0063`).
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Requires an authenticated Gemini CLI (`oauth_creds.json` / `google_accounts.json`) unless `--describe` or `--preflight` is used.

#### `scripts/python/openai_isolated_model_runner.py`

- Direct local deps: `scripts/python/_capability_input_integrity.py`, `scripts/python/_capability_task_evidence.py`, `scripts/python/_model_response_identity.py`, `scripts/python/_planning_skill_common.py`, `scripts/sc/_llm_backend.py`
- Transitive local deps: `scripts/python/_capability_input_integrity.py`, `scripts/python/_capability_task_evidence.py`, `scripts/python/_isolated_runner_registry.py`, `scripts/python/_model_response_identity.py`, `scripts/python/_planning_skill_common.py`, `scripts/sc/_llm_backend.py`
- Subcommands: None.
- Declared args: `--describe`, `--workspace`, `--prompt-file`, `--output`, `--timeout-sec`, `--max-bytes`, `--max-input-tokens`, `--preflight`, `--model-request-budget`, `--synthesis-timeout-sec`, `--resume-evidence`, `--output-schema`
- Behavior notes: explicit text-only OpenAI Responses API isolated runner; paid API execution is opt-in (`--allow-paid-api` / `NEWROGUE_ALLOW_PAID_API=1`) and is not the default Plane B runner.
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Requires `OPENAI_API_KEY` and explicit paid API opt-in unless `--describe` or `--preflight` is used.

#### `scripts/sc/llm_align_acceptance_semantics.py`

- Direct local deps: `scripts/sc/_acceptance_semantics_align.py`, `scripts/sc/_acceptance_semantics_runtime.py`, `scripts/sc/_delivery_profile.py`, `scripts/sc/_garbled_gate.py`, `scripts/sc/_taskmaster.py`, `scripts/sc/_util.py`
- Transitive local deps: `scripts/sc/_acceptance_semantics_align.py`, `scripts/sc/_acceptance_semantics_runtime.py`, `scripts/sc/_delivery_profile.py`, `scripts/sc/_garbled_gate.py`, `scripts/sc/_taskmaster.py`, `scripts/sc/_taskmaster_paths.py`, `scripts/sc/_util.py`
- Subcommands: None.
- Declared args: `--delivery-profile`, `--llm-backend`, `--scope`, `--task-ids`, `--fail-on-missing-task-ids`, `--fail-on-missing-views`, `--strict-task-selection`, `--apply`, `--preflight-migrate-optional-hints`, `--skip-preflight-migrate-optional-hints`, `--structural-for-not-done`, `--append-only-for-done`, `--align-view-descriptions-to-master`, `--semantic-findings-json`, `--timeout-sec`, `--max-failures`, `--max-rewrite-change-ratio`, `--garbled-gate`, `--self-check`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Task-scoped parameters require a Taskmaster triplet; template fallback can read `examples/taskmaster/**`, but business repos should use real `.taskmaster/tasks/*.json`.
  - Model-backed steps require the repo's LLM runtime/CLI or an opt-in API backend; `--llm-backend codex-cli|gemini-cli|agy-subagent|openai-api|gemini-api` uses the shared Plane A backend seam, while `--self-check` remains deterministic.
  - Write/apply flows mutate repository files; review diffs before and after execution.

#### `scripts/sc/llm_check_subtasks_coverage.py`

- Direct local deps: `scripts/sc/_delivery_profile.py`, `scripts/sc/_llm_backend.py`, `scripts/sc/_obligations_extract_helpers.py`, `scripts/sc/_subtasks_coverage_garbled.py`, `scripts/sc/_subtasks_coverage_llm.py`, `scripts/sc/_subtasks_coverage_schema.py`, `scripts/sc/_taskmaster.py`, `scripts/sc/_util.py`
- Transitive local deps: `scripts/sc/_delivery_profile.py`, `scripts/sc/_garbled_gate.py`, `scripts/sc/_llm_backend.py`, `scripts/sc/_obligations_extract_helpers.py`, `scripts/sc/_subtasks_coverage_garbled.py`, `scripts/sc/_subtasks_coverage_llm.py`, `scripts/sc/_subtasks_coverage_schema.py`, `scripts/sc/_taskmaster.py`, `scripts/sc/_taskmaster_paths.py`, `scripts/sc/_util.py`
- Subcommands: None.
- Declared args: `--task-id`, `--delivery-profile`, `--llm-backend`, `--timeout-sec`, `--max-prompt-chars`, `--consensus-runs`, `--strict-view-selection`, `--garbled-gate`, `--max-schema-errors`, `--round-id`, `--self-check`
- Behavior notes: `--llm-backend codex-cli|gemini-cli|agy-subagent|openai-api|gemini-api` routes semantic coverage rounds through the shared Plane A backend seam; `--self-check` stays deterministic.
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Task-scoped parameters require a Taskmaster triplet; template fallback can read `examples/taskmaster/**`, but business repos should use real `.taskmaster/tasks/*.json`.
  - Model-backed steps require the repo's LLM runtime/CLI or an API backend; deterministic-only or skip modes can reduce that requirement, but do not assume zero-model execution unless the script explicitly supports it.

#### `scripts/sc/llm_fill_acceptance_refs.py`

- Direct local deps: `scripts/sc/_acceptance_refs_contract.py`, `scripts/sc/_acceptance_refs_helpers.py`, `scripts/sc/_acceptance_refs_prompt.py`, `scripts/sc/_llm_backend.py`, `scripts/sc/_taskmaster.py`, `scripts/sc/_util.py`
- Transitive local deps: `scripts/sc/_acceptance_refs_contract.py`, `scripts/sc/_acceptance_refs_helpers.py`, `scripts/sc/_acceptance_refs_prompt.py`, `scripts/sc/_llm_backend.py`, `scripts/sc/_taskmaster.py`, `scripts/sc/_taskmaster_paths.py`, `scripts/sc/_util.py`
- Subcommands: None.
- Declared args: `--all`, `--task-id`, `--llm-backend`, `--write`, `--overwrite-existing`, `--rewrite-placeholders`, `--timeout-sec`, `--max-refs-per-item`, `--candidate-limit`, `--max-tasks`, `--consensus-runs`, `--self-check`
- Behavior notes: `--llm-backend codex-cli|gemini-cli|agy-subagent|openai-api|gemini-api` routes the per-task consensus mapping call through the shared Plane A backend seam; `--self-check` stays deterministic.
- Behavior notes: `--write` hard-fails when a proposed test ref file is missing or does not contain the matching `ACC:T<id>.<n>` anchor; keep dry-run until test evidence is anchor-bound.
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Task-scoped parameters require a Taskmaster triplet; template fallback can read `examples/taskmaster/**`, but business repos should use real `.taskmaster/tasks/*.json`.
  - Model-backed steps require the repo's LLM runtime/CLI or an API backend; deterministic-only or skip modes can reduce that requirement, but do not assume zero-model execution unless the script explicitly supports it.
  - Write/apply flows mutate repository files; review diffs before and after execution.

#### `scripts/sc/llm_semantic_gate_all.py`

- Direct local deps: `scripts/sc/_delivery_profile.py`, `scripts/sc/_garbled_gate.py`, `scripts/sc/_llm_backend.py`, `scripts/sc/_semantic_gate_all_contract.py`, `scripts/sc/_semantic_gate_all_runtime.py`, `scripts/sc/_util.py`
- Transitive local deps: `scripts/sc/_delivery_profile.py`, `scripts/sc/_garbled_gate.py`, `scripts/sc/_llm_backend.py`, `scripts/sc/_semantic_gate_all_contract.py`, `scripts/sc/_semantic_gate_all_runtime.py`, `scripts/sc/_taskmaster.py`, `scripts/sc/_taskmaster_paths.py`, `scripts/sc/_util.py`
- Subcommands: None.
- Declared args: `--delivery-profile`, `--llm-backend`, `--task-ids`, `--batch-size`, `--timeout-sec`, `--consensus-runs`, `--model-reasoning-effort`, `--max-acceptance-items`, `--max-prompt-chars`, `--max-tasks`, `--max-needs-fix`, `--max-unknown`, `--garbled-gate`, `--self-check`
- Behavior notes: `--llm-backend codex-cli|gemini-cli|agy-subagent|openai-api|gemini-api` routes batch semantic gate calls through the shared Plane A backend seam; `--model-reasoning-effort` is still preserved through that transport layer.
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Task-scoped parameters require a Taskmaster triplet; template fallback can read `examples/taskmaster/**`, but business repos should use real `.taskmaster/tasks/*.json`.
  - Model-backed steps require the repo's LLM runtime/CLI or an API backend; deterministic-only or skip modes can reduce that requirement, but do not assume zero-model execution unless the script explicitly supports it.

### Obligations freeze and jitter toolkit

#### `scripts/python/build_obligations_jitter_summary.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--raw`, `--out-summary`, `--out-report`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.

#### `scripts/python/check_obligations_reuse_regression.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--task-id`, `--task-files`, `--round-prefix`, `--timeout-sec`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Task-scoped parameters require a Taskmaster triplet; template fallback can read `examples/taskmaster/**`, but business repos should use real `.taskmaster/tasks/*.json`.

#### `scripts/python/evaluate_obligations_freeze_whitelist.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--whitelist`, `--summary`, `--out-dir`, `--allow-draft`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.

#### `scripts/python/generate_obligations_freeze_whitelist_draft.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--summary`, `--out-json`, `--out-md`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Write/apply flows mutate repository files; review diffs before and after execution.

#### `scripts/python/promote_obligations_freeze_baseline.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--draft`, `--baseline-dir`, `--baseline-date`, `--baseline-tag`, `--current`, `--report`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Write/apply flows mutate repository files; review diffs before and after execution.

#### `scripts/python/refresh_obligations_jitter_summary_with_overrides.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--base-summary`, `--override-rerun`, `--out-summary`, `--out-report`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.

#### `scripts/python/rerun_obligations_hardgate_round3.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--task-ids`, `--tasks-file`, `--max-tasks`, `--rounds`, `--timeout-sec`, `--delivery-profile`, `--security-profile`, `--out-dir`, `--out-json`, `--out-md`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.

#### `scripts/python/run_obligations_freeze_pipeline.py`

- Direct local deps: `scripts/python/_obligations_freeze_pipeline_steps.py`, `scripts/python/_obligations_freeze_runtime.py`
- Transitive local deps: `scripts/python/_obligations_freeze_pipeline_steps.py`, `scripts/python/_obligations_freeze_runtime.py`
- Subcommands: None.
- Declared args: `--out-dir`, `--skip-jitter`, `--raw`, `--task-ids`, `--tasks-file`, `--batch-size`, `--rounds`, `--start-group`, `--end-group`, `--timeout-sec`, `--round-id-prefix`, `--delivery-profile`, `--security-profile`, `--consensus-runs`, `--min-obligations`, `--garbled-gate`, `--auto-escalate`, `--escalate-max-runs`, `--max-schema-errors`, `--reuse-last-ok`, `--explain-reuse-miss`, `--override-rerun`, `--draft-json`, `--draft-md`, `--eval-dir`, `--allow-draft-eval`, `--no-allow-draft-eval`, `--require-judgable`, `--require-freeze-pass`, `--approve-promote`, `--baseline-dir`, `--baseline-date`, `--baseline-tag`, `--current-baseline`, `--promote-report`, `--jitter-timeout-sec`, `--step-timeout-sec`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.

#### `scripts/python/run_obligations_jitter_batch5x3.py`

- Direct local deps: `scripts/python/_obligations_freeze_runtime.py`
- Transitive local deps: `scripts/python/_obligations_freeze_runtime.py`
- Subcommands: None.
- Declared args: `--task-ids`, `--tasks-file`, `--batch-size`, `--rounds`, `--start-group`, `--end-group`, `--timeout-sec`, `--round-id-prefix`, `--out-raw`, `--delivery-profile`, `--security-profile`, `--consensus-runs`, `--min-obligations`, `--garbled-gate`, `--auto-escalate`, `--escalate-max-runs`, `--max-schema-errors`, `--reuse-last-ok`, `--explain-reuse-miss`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.

#### `scripts/sc/llm_extract_task_obligations.py`

- Direct local deps: `scripts/sc/_delivery_profile.py`, `scripts/sc/_garbled_gate.py`, `scripts/sc/_obligations_artifacts.py`, `scripts/sc/_obligations_code_fingerprint.py`, `scripts/sc/_obligations_extract_helpers.py`, `scripts/sc/_obligations_guard.py`, `scripts/sc/_obligations_input_fingerprint.py`, `scripts/sc/_obligations_main_flow.py`, `scripts/sc/_obligations_prompt_acceptance.py`, `scripts/sc/_obligations_reuse_explain.py`, `scripts/sc/_obligations_reuse_index.py`, `scripts/sc/_obligations_runtime_helpers.py`, `scripts/sc/_obligations_self_check.py`, `scripts/sc/_security_profile.py`, `scripts/sc/_taskmaster.py`, `scripts/sc/_util.py`
- Transitive local deps: `scripts/sc/_delivery_profile.py`, `scripts/sc/_garbled_gate.py`, `scripts/sc/_obligations_artifacts.py`, `scripts/sc/_obligations_code_fingerprint.py`, `scripts/sc/_obligations_extract_helpers.py`, `scripts/sc/_obligations_guard.py`, `scripts/sc/_obligations_input_fingerprint.py`, `scripts/sc/_obligations_main_flow.py`, `scripts/sc/_obligations_output_contract.py`, `scripts/sc/_obligations_prompt_acceptance.py`, `scripts/sc/_obligations_reuse_explain.py`, `scripts/sc/_obligations_reuse_index.py`, `scripts/sc/_obligations_runtime_helpers.py`, `scripts/sc/_obligations_self_check.py`, `scripts/sc/_obligations_text_rules.py`, `scripts/sc/_security_profile.py`, `scripts/sc/_taskmaster.py`, `scripts/sc/_taskmaster_paths.py`, `scripts/sc/_util.py`
- Subcommands: None.
- Declared args: `--task-id`, `--delivery-profile`, `--llm-backend`, `--timeout-sec`, `--max-prompt-chars`, `--consensus-runs`, `--min-obligations`, `--round-id`, `--security-profile`, `--garbled-gate`, `--auto-escalate`, `--escalate-max-runs`, `--escalate-task-ids`, `--max-schema-errors`, `--reuse-last-ok`, `--explain-reuse-miss`, `--dry-run-fingerprint`, `--self-check`
- Behavior notes: `--llm-backend codex-cli|gemini-cli|agy-subagent|openai-api|gemini-api` routes task-obligation extraction through the shared Plane A backend seam; `--self-check` stays deterministic.
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Task-scoped parameters require a Taskmaster triplet; template fallback can read `examples/taskmaster/**`, but business repos should use real `.taskmaster/tasks/*.json`.
  - Model-backed steps require the repo's LLM runtime/CLI; deterministic-only or skip modes can reduce that requirement, but do not assume zero-model execution unless the script explicitly supports it.

#### `scripts/sc/obligations_baseline_sync.py`

- Direct local deps: `scripts/sc/_taskmaster.py`, `scripts/sc/_util.py`
- Transitive local deps: `scripts/sc/_taskmaster.py`, `scripts/sc/_taskmaster_paths.py`, `scripts/sc/_util.py`
- Subcommands: None.
- Declared args: `--task-ids`, `--baseline-file`, `--refresh-baseline`, `--apply`, `--verify`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Task-scoped parameters require a Taskmaster triplet; template fallback can read `examples/taskmaster/**`, but business repos should use real `.taskmaster/tasks/*.json`.
  - Model-backed steps require the repo's LLM runtime/CLI; deterministic-only or skip modes can reduce that requirement, but do not assume zero-model execution unless the script explicitly supports it.
  - Write/apply flows mutate repository files; review diffs before and after execution.

### Overlay, PRD, and authoring flows

#### `scripts/python/check_prd_gdd_semantic_consistency.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--config`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.

#### `scripts/python/generate_contracts_catalog.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--prd-id`, `--domain-prefix`, `--contracts-dir`, `--tasks-back`, `--tasks-gameplay`, `--out-md`, `--out-json`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - PRD/overlay parameters require real PRD sources, overlay roots, and business-local `PRD-ID` values.
  - Write/apply flows mutate repository files; review diffs before and after execution.

#### `scripts/python/generate_task_contract_test_matrix.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--task-views`, `--contracts-root`, `--tests-root`, `--out-json`, `--out-md`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - PRD/overlay parameters require real PRD sources, overlay roots, and business-local `PRD-ID` values.
  - Write/apply flows mutate repository files; review diffs before and after execution.

#### `scripts/python/guard_archived_overlays.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--strict-git`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - PRD/overlay parameters require real PRD sources, overlay roots, and business-local `PRD-ID` values.

#### `scripts/python/patch_tasks_back_overlay_refs.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--task-file`, `--dry-run`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Task-scoped parameters require a Taskmaster triplet; template fallback can read `examples/taskmaster/**`, but business repos should use real `.taskmaster/tasks/*.json`.
  - PRD/overlay parameters require real PRD sources, overlay roots, and business-local `PRD-ID` values.
  - Write/apply flows mutate repository files; review diffs before and after execution.

#### `scripts/python/prd_coverage_report.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: None.
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - PRD/overlay parameters require real PRD sources, overlay roots, and business-local `PRD-ID` values.

#### `scripts/python/remind_overlay_task_drift.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--write`, `--overlay-index`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - PRD/overlay parameters require real PRD sources, overlay roots, and business-local `PRD-ID` values.
  - Write/apply flows mutate repository files; review diffs before and after execution.

#### `scripts/python/sync_task_overlay_refs.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--write`, `--dry-run`, `--prd-id`, `--tasks-dir`, `--skip-done`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - PRD/overlay parameters require real PRD sources, overlay roots, and business-local `PRD-ID` values.
  - Write/apply flows mutate repository files; review diffs before and after execution.

#### `scripts/python/validate_overlay_execution.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--prd-id`, `--overlay-dir`, `--require-heading`, `--strict-refs`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - PRD/overlay parameters require real PRD sources, overlay roots, and business-local `PRD-ID` values.
  - Use `--strict-refs` after limited apply when missing `Arch-Refs` / `ADRs` / `Test-Refs` should block the overlay baseline.

#### `scripts/python/validate_overlay_test_refs.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--overlay`, `--out`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - PRD/overlay parameters require real PRD sources, overlay roots, and business-local `PRD-ID` values.

#### `scripts/python/validate_task_overlays.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--task-file`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Task-scoped parameters require a Taskmaster triplet; template fallback can read `examples/taskmaster/**`, but business repos should use real `.taskmaster/tasks/*.json`.
  - PRD/overlay parameters require real PRD sources, overlay roots, and business-local `PRD-ID` values.

#### `scripts/sc/llm_generate_overlays_batch.py`

- Direct local deps: `scripts/sc/_overlay_generator_batch.py`, `scripts/sc/_overlay_generator_support.py`, `scripts/sc/_util.py`, `scripts/sc/llm_generate_overlays_from_prd.py`
- Transitive local deps: `scripts/sc/_overlay_generator_batch.py`, `scripts/sc/_overlay_generator_contract.py`, `scripts/sc/_overlay_generator_diff.py`, `scripts/sc/_overlay_generator_markdown_patch.py`, `scripts/sc/_overlay_generator_model.py`, `scripts/sc/_overlay_generator_patch.py`, `scripts/sc/_overlay_generator_prompting.py`, `scripts/sc/_overlay_generator_runtime.py`, `scripts/sc/_overlay_generator_scaffold.py`, `scripts/sc/_overlay_generator_scaffold_prompting.py`, `scripts/sc/_overlay_generator_support.py`, `scripts/sc/_util.py`, `scripts/sc/llm_generate_overlays_from_prd.py`
- Subcommands: None.
- Declared args: `--prd`, `--prd-id`, `--prd-docs`, `--pages`, `--page-family`, `--page-mode`, `--timeout-sec`, `--dry-run`, `--apply`, `--batch-suffix`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Task-scoped parameters require a Taskmaster triplet; template fallback can read `examples/taskmaster/**`, but business repos should use real `.taskmaster/tasks/*.json`.
  - PRD/overlay parameters require real PRD sources, overlay roots, and business-local `PRD-ID` values.
  - Model-backed steps require the repo's LLM runtime/CLI; deterministic-only or skip modes can reduce that requirement, but do not assume zero-model execution unless the script explicitly supports it.
  - Write/apply flows mutate repository files; review diffs before and after execution.

#### `scripts/sc/llm_generate_overlays_from_prd.py`

- Direct local deps: `scripts/sc/_overlay_generator_diff.py`, `scripts/sc/_overlay_generator_markdown_patch.py`, `scripts/sc/_overlay_generator_patch.py`, `scripts/sc/_overlay_generator_prompting.py`, `scripts/sc/_overlay_generator_runtime.py`, `scripts/sc/_overlay_generator_scaffold.py`, `scripts/sc/_overlay_generator_scaffold_prompting.py`, `scripts/sc/_overlay_generator_support.py`, `scripts/sc/_util.py`
- Transitive local deps: `scripts/sc/_overlay_generator_contract.py`, `scripts/sc/_overlay_generator_diff.py`, `scripts/sc/_overlay_generator_markdown_patch.py`, `scripts/sc/_overlay_generator_model.py`, `scripts/sc/_overlay_generator_patch.py`, `scripts/sc/_overlay_generator_prompting.py`, `scripts/sc/_overlay_generator_runtime.py`, `scripts/sc/_overlay_generator_scaffold.py`, `scripts/sc/_overlay_generator_scaffold_prompting.py`, `scripts/sc/_overlay_generator_support.py`, `scripts/sc/_util.py`
- Subcommands: None.
- Declared args: `--prd`, `--prd-id`, `--prd-docs`, `--timeout-sec`, `--dry-run`, `--apply`, `--page-filter`, `--page-family`, `--page-mode`, `--run-suffix`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Task-scoped parameters require a Taskmaster triplet; template fallback can read `examples/taskmaster/**`, but business repos should use real `.taskmaster/tasks/*.json`.
  - PRD/overlay parameters require real PRD sources, overlay roots, and business-local `PRD-ID` values.
  - Model-backed steps require the repo's LLM runtime/CLI; deterministic-only or skip modes can reduce that requirement, but do not assume zero-model execution unless the script explicitly supports it.
  - Write/apply flows mutate repository files; review diffs before and after execution.

### Repo orchestration and runtime gates

#### `scripts/python/ci_pipeline.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: `all`
- Declared args: `--solution`, `--configuration`, `--godot-bin`, `--project`, `--build-solutions`, `--dotnet-stage-timeout-ms`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Engine-side options require a local Godot .NET console binary; without it, Godot/GdUnit/smoke stages will skip or fail depending on the script.
  - Dotnet-related options require `.NET 8 SDK` and valid solution/project paths (default usually `auto`, which resolves to the project-preferred `.sln`).

#### `scripts/python/detect_project_stage.py`

- Direct local deps: `scripts/python/_project_health_support.py`
- Transitive local deps: `scripts/python/_project_health_checks.py`, `scripts/python/_project_health_common.py`, `scripts/python/_project_health_support.py`
- Subcommands: None.
- Declared args: `--repo-root`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.

#### `scripts/python/dev_cli.py`

- Direct local deps: `scripts/python/dev_cli_builders.py`, `scripts/python/local_hard_checks_harness.py`
- Transitive local deps: `scripts/python/dev_cli_builders.py`, `scripts/python/local_hard_checks_harness.py`, `scripts/python/local_hard_checks_support.py`
  - Subcommands: `b-route-preflight`, `b-route-sources`, `b-route-adoption`, `run-ci-basic`, `run-quality-gates`, `run-local-hard-checks`, `run-local-hard-checks-preflight`, `run-gdunit-hard`, `run-gdunit-full`, `generate-image`, `run-preflight`, `run-acceptance-preflight`, `run-smoke-strict`, `run-prototype-tdd`, `new-execution-plan`, `new-decision-log`, `resume-task`, `inspect-run`, `chapter6-route`, `run-single-task-chapter6`, `plan-capabilities`, `plan-mvg`, `detect-project-stage`, `doctor-project`, `check-directory-boundaries`, `project-health-scan`, `serve-project-health`
  - Declared args: `--solution`, `--configuration`, `--godot-bin`, `--delivery-profile`, `--security-profile`, `--fix-through`, `--task-file`, `--out-dir`, `--run-id`, `--legacy-preflight`, `--build-solutions`, `--gdunit-hard`, `--smoke`, `--timeout-sec`, `--prompt`, `--prompt-file`, `--out`, `--manifest-out`, `--model`, `--group`, `--size`, `--quality`, `--output-format`, `--response-format`, `--background`, `--api-key-env`, `--base-url`, `--test-project`, `--slug`, `--expect`, `--prototype-dir`, `--record-path`, `--skip-record`, `--owner`, `--related-task-id`, `--hypothesis`, `--scope-in`, `--scope-out`, `--success-criteria`, `--evidence`, `--next-step`, `--create-record-only`, `--dotnet-target`, `--filter`, `--gdunit-path`, `--title`, `--status`, `--goal`, `--scope`, `--current-step`, `--stop-loss`, `--next-action`, `--exit-criteria`, `--adr`, `--decision-log`, `--task-id`, `--stage`, `--latest-json`, `--output`, `--why-now`, `--context`, `--decision`, `--consequences`, `--recovery-impact`, `--validation`, `--supersedes`, `--superseded-by`, `--execution-plan`, `--repo-root`, `--latest`, `--kind`, `--record-residual`, `--out-json`, `--out-md`, `--recommendation-only`, `--recommendation-format`, `--input-stage`, `--planning-contract`, `--prepared-ref`, `--planning-profile`, `--operation-id`, `--runner`, `--llm-backend`, `--allow-paid-api`, `--serve`, `--port`, `--self-check`, `--dry-run`
  - Parameter prerequisites:
    - Windows PowerShell + `py -3` from repo root.
    - Engine-side options require a local Godot .NET console binary; without it, Godot/GdUnit/smoke stages will skip or fail depending on the script.
    - Task-scoped parameters require a Taskmaster triplet; template fallback can read `examples/taskmaster/**`, but business repos should use real `.taskmaster/tasks/*.json`.
    - Dotnet-related options require `.NET 8 SDK` and valid solution/project paths (default usually `auto`, which resolves to the project-preferred `.sln`).
    - Serving parameters are local-only: use on `127.0.0.1`, not in CI.
    - `b-route-preflight`, `b-route-sources`, `b-route-adoption`, `plan-capabilities`, and `plan-mvg` expose explicit B-route and post-Chapter-5 planning stages; opt-in paid API backends (`openai-api`, `gemini-api`) require explicit `--allow-paid-api` authorization.
    - `run-acceptance-preflight` is the stable lightweight wrapper for `validate_acceptance_refs.py + validate_acceptance_anchors.py`; default stage is `refactor`.
    - `generate-image` is the stable image bridge for repo-local skills and expects prompt input plus a writable output path; real requests also need the OpenAI SDK and `AIARTMIRROR_API_KEY`.

#### `scripts/python/doctor_project.py`

- Direct local deps: `scripts/python/_project_health_support.py`
- Transitive local deps: `scripts/python/_project_health_checks.py`, `scripts/python/_project_health_common.py`, `scripts/python/_project_health_support.py`
- Subcommands: None.
- Declared args: `--repo-root`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.

#### `scripts/python/godot_selfcheck.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: `fix-autoload`, `run`
- Declared args: `--project`, `--godot-bin`, `--build-solutions`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Engine-side options require a local Godot .NET console binary; without it, Godot/GdUnit/smoke stages will skip or fail depending on the script.

#### `scripts/python/inspect_run.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--repo-root`, `--latest`, `--kind`, `--task-id`, `--run-id`, `--out-json`, `--recommendation-only`
- Behavior notes: pipeline inspection now extracts `latest_summary_signals` (`reason`, `run_type`, `reuse_mode`, `artifact_integrity`, `diagnostics_keys`) and derived `chapter6_hints` (`next_action`, `can_skip_6_7`, `can_go_to_6_8`, `blocked_by`).
- Behavior notes: `--recommendation-only` prints the compact recovery block instead of the full JSON payload, which is useful when only the next stop-loss / rerun decision is needed.
- Behavior notes: `chapter6_hints.blocked_by` now also covers `llm_retry_stop_loss`, `sc_test_retry_stop_loss`, and `waste_signals`, not only generic rerun guard states.
- Behavior notes: if inspection resolves `run_type = planned-only`, `reason = planned_only_incomplete`, or `blocked_by = artifact_integrity`, the bundle must be treated as evidence-only rather than a resumable producer run.
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Task-scoped parameters require a Taskmaster triplet; template fallback can read `examples/taskmaster/**`, but business repos should use real `.taskmaster/tasks/*.json`.

#### `scripts/python/chapter6_route.py`

- Direct local deps: `scripts/python/resume_task.py`, `scripts/python/_recovery_doc_scaffold.py`
- Transitive local deps: `scripts/python/inspect_run.py`, `scripts/python/resume_task.py`, `scripts/python/_recovery_doc_scaffold.py`, `scripts/sc/llm_review_needs_fix_fast.py`
- Subcommands: None.
- Declared args: `--repo-root`, `--task-id`, `--run-id`, `--latest`, `--record-residual`, `--out-json`, `--out-md`, `--recommendation-only`, `--recommendation-format`
- Behavior notes: reads recovery artifacts first, then routes Chapter 6 to `run-6.7`, `run-6.8`, `fix-deterministic`, `repo-noise-stop`, `record-residual`, or `inspect-first`.
- Behavior notes: `6.8` is only recommended when current edits hit the previous reviewer anchors.
- Behavior notes: explicit `--record-residual` writes only eligible deferred findings to `docs/technical-debt.md`; it does not auto-create Decision Log or Execution Plan.
- Behavior notes: residual recording applies a deterministic P1 floor for acceptance refs, artifact integrity, planned-only, security-boundary, and false-green categories.
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Task-scoped parameters require real recovery artifacts under `logs/ci/**`.

#### `scripts/python/run_single_task_chapter6_lane.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--task-id`, `--godot-bin`, `--delivery-profile`, `--security-profile`, `--fix-through`, `--out-dir`, `--self-check`
- Behavior notes: starts from `resume-task` and `chapter6-route`, then routes to either the full `6.3 -> 6.9` path or the narrower `6.8` closure path based on recovery artifacts.
- Behavior notes: `playable-ea`, `fast-ship`, and `standard` all enforce a P1 must-fix floor. Explicit `--fix-through P0` is rejected; `P2` or `P3` is stricter and makes that severity must-fix.
- Behavior notes: `--self-check` writes the resolved command plan without executing the Chapter 6 tools.
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Task-scoped parameters require a Taskmaster triplet and normal Chapter 6 entrypoint availability.
  - `--godot-bin` is strongly recommended because the lane includes repo-level hard checks and may need engine-side verification.

#### `scripts/python/run_prototype_tdd.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--slug`, `--stage`, `--expect`, `--prototype-dir`, `--record-path`, `--skip-record`, `--owner`, `--related-task-id`, `--hypothesis`, `--scope-in`, `--scope-out`, `--success-criteria`, `--evidence`, `--next-step`, `--create-record-only`, `--dotnet-target`, `--filter`, `--configuration`, `--godot-bin`, `--gdunit-path`, `--timeout-sec`, `--out-dir`
- Behavior notes: lightweight prototype-lane TDD entry; writes notes under `docs/prototypes/**` and evidence under `logs/ci/**` without publishing formal task recovery pointers.
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - `--godot-bin` is required when `--gdunit-path` is used.
  - `--create-record-only` is valid when you only want the prototype note scaffold without executing verification.

#### `scripts/python/new_decision_log.py`

- Direct local deps: `scripts/python/_recovery_doc_scaffold.py`
- Transitive local deps: `scripts/python/_recovery_doc_scaffold.py`
- Subcommands: None.
- Declared args: `--title`, `--status`, `--why-now`, `--context`, `--decision`, `--consequences`, `--recovery-impact`, `--validation`, `--supersedes`, `--superseded-by`, `--adr`, `--execution-plan`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Write/apply flows mutate repository files; review diffs before and after execution.

#### `scripts/python/new_execution_plan.py`

- Direct local deps: `scripts/python/_recovery_doc_scaffold.py`
- Transitive local deps: `scripts/python/_recovery_doc_scaffold.py`
- Subcommands: None.
- Declared args: `--title`, `--status`, `--goal`, `--scope`, `--current-step`, `--stop-loss`, `--next-action`, `--exit-criteria`, `--adr`, `--decision-log`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Write/apply flows mutate repository files; review diffs before and after execution.

#### `scripts/python/preflight.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--test-project`, `--configuration`, `--out-dir`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Dotnet-related options require `.NET 8 SDK` and valid solution/project paths (default usually `auto`, which resolves to the project-preferred `.sln`).

#### `scripts/python/prepare_gd_tests.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--project`, `--runtime`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Tests.Godot mirror checks only apply to repos that use the `Tests.Godot` -> `Game.Godot` Junction pattern.

#### `scripts/python/project_health_scan.py`

- Direct local deps: `scripts/python/_project_health_server.py`, `scripts/python/_project_health_support.py`
- Transitive local deps: `scripts/python/_project_health_checks.py`, `scripts/python/_project_health_common.py`, `scripts/python/_project_health_server.py`, `scripts/python/_project_health_support.py`
- Subcommands: None.
- Declared args: `--repo-root`, `--serve`, `--port`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Serving parameters are local-only: use on `127.0.0.1`, not in CI.

#### `scripts/python/quality_gates.py`

- Direct local deps: `scripts/python/quality_gates_builders.py`
- Transitive local deps: `scripts/python/quality_gates_builders.py`
- Subcommands: `all`
- Declared args: `--solution`, `--configuration`, `--build-solutions`, `--godot-bin`, `--delivery-profile`, `--task-file`, `--out-dir`, `--run-id`, `--gdunit-hard`, `--smoke`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Engine-side options require a local Godot .NET console binary; without it, Godot/GdUnit/smoke stages will skip or fail depending on the script.
  - Task-scoped parameters require a Taskmaster triplet; template fallback can read `examples/taskmaster/**`, but business repos should use real `.taskmaster/tasks/*.json`.
  - Dotnet-related options require `.NET 8 SDK` and valid solution/project paths (default usually `auto`, which resolves to the project-preferred `.sln`).

#### `scripts/python/resume_task.py`

- Direct local deps: `scripts/python/inspect_run.py`, `scripts/python/validate_recovery_docs.py`
- Transitive local deps: `scripts/python/inspect_run.py`, `scripts/python/validate_recovery_docs.py`
- Subcommands: None.
- Declared args: `--repo-root`, `--task-id`, `--run-id`, `--latest`, `--out-json`, `--out-md`, `--recommendation-only`
- Behavior notes: recovery summaries now surface `latest_summary_signals`, `chapter6_hints`, and a derived `Chapter6 stop-loss note` so operators can see why another full `6.7` would be wasteful; this includes `run_type`, `artifact_integrity`, and planned-only terminal bundle handling.
- Behavior notes: `--recommendation-only` prints the compact recovery recommendation and skips the default JSON/Markdown writes unless explicit output paths are requested.
- Behavior notes: recovery outputs also surface `recommended_action_why`; when the resolved action is `needs-fix-fast`, operators should prefer targeted closure instead of another full rerun.
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Task-scoped parameters require a Taskmaster triplet; template fallback can read `examples/taskmaster/**`, but business repos should use real `.taskmaster/tasks/*.json`.

#### `scripts/python/run_dotnet.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--solution`, `--configuration`, `--filter`, `--out-dir`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Dotnet-related options require `.NET 8 SDK` and valid solution/project paths (default usually `auto`, which resolves to the project-preferred `.sln`).

#### `scripts/python/run_gate_bundle.py`

- Direct local deps: `scripts/python/gate_bundle_retention.py`
- Transitive local deps: `scripts/python/gate_bundle_retention.py`
- Subcommands: None.
- Declared args: `--mode`, `--strict-soft`, `--delivery-profile`, `--task-links-max-warnings`, `--stability-template-hard`, `--task-files`, `--out-dir`, `--run-id`, `--retention-days`, `--max-runs-per-day`, `--skip-prune-runs`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.

#### `scripts/python/run_gdunit.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--godot-bin`, `--project`, `--add`, `--timeout-sec`, `--prewarm`, `--rd`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Engine-side options require a local Godot .NET console binary; without it, Godot/GdUnit/smoke stages will skip or fail depending on the script.

#### `scripts/python/serve_project_health.py`

- Direct local deps: `scripts/python/_project_health_server.py`
- Transitive local deps: `scripts/python/_project_health_common.py`, `scripts/python/_project_health_server.py`
- Subcommands: None.
- Declared args: `--repo-root`, `--port`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Serving parameters are local-only: use on `127.0.0.1`, not in CI.

#### `scripts/python/smoke_headless.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--godot-bin`, `--project-path`, `--scene`, `--timeout-sec`, `--strict`, `--task-id`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Engine-side options require a local Godot .NET console binary; without it, Godot/GdUnit/smoke stages will skip or fail depending on the script.
  - Task-scoped parameters require a Taskmaster triplet; template fallback can read `examples/taskmaster/**`, but business repos should use real `.taskmaster/tasks/*.json`.

#### `scripts/python/validate_recovery_docs.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--dir`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.

### Task loop, review, and TDD

#### `scripts/sc/acceptance_check.py`

- Direct local deps: `scripts/sc/_acceptance_orchestration.py`, `scripts/sc/_acceptance_report.py`, `scripts/sc/_acceptance_runtime.py`, `scripts/sc/_acceptance_steps.py`, `scripts/sc/_acceptance_task_requirements.py`, `scripts/sc/_risk_summary.py`, `scripts/sc/_security_profile.py`, `scripts/sc/_summary_schema.py`, `scripts/sc/_taskmaster.py`, `scripts/sc/_unit_metrics.py`, `scripts/sc/_util.py`
- Transitive local deps: `scripts/sc/_acceptance_evidence_steps.py`, `scripts/sc/_acceptance_orchestration.py`, `scripts/sc/_acceptance_report.py`, `scripts/sc/_acceptance_runtime.py`, `scripts/sc/_acceptance_steps.py`, `scripts/sc/_acceptance_steps_quality.py`, `scripts/sc/_acceptance_steps_runner.py`, `scripts/sc/_acceptance_steps_security.py`, `scripts/sc/_acceptance_task_requirements.py`, `scripts/sc/_delivery_profile.py`, `scripts/sc/_env_evidence_helpers.py`, `scripts/sc/_env_evidence_preflight.py`, `scripts/sc/_post_evidence_config.py`, `scripts/sc/_quality_rules.py`, `scripts/sc/_repo_targets.py`, `scripts/sc/_risk_summary.py`, `scripts/sc/_security_profile.py`, `scripts/sc/_step_result.py`, `scripts/sc/_subtasks_coverage_step.py`, `scripts/sc/_summary_schema.py`, `scripts/sc/_summary_schema_fallback.py`, `scripts/sc/_summary_schema_local_hard_checks.py`, `scripts/sc/_taskmaster.py`, `scripts/sc/_taskmaster_paths.py`, `scripts/sc/_test_quality.py`, `scripts/sc/_unit_metrics.py`, `scripts/sc/_util.py`
- Subcommands: None.
- Declared args: None.
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Engine-side options require a local Godot .NET console binary; without it, Godot/GdUnit/smoke stages will skip or fail depending on the script.
  - Task-scoped parameters require a Taskmaster triplet; template fallback can read `examples/taskmaster/**`, but business repos should use real `.taskmaster/tasks/*.json`.
  - Model-backed steps require the repo's LLM runtime/CLI; deterministic-only or skip modes can reduce that requirement, but do not assume zero-model execution unless the script explicitly supports it.

#### `scripts/sc/agent_to_agent_review.py`

- Direct local deps: `scripts/sc/_agent_review_contract.py`, `scripts/sc/_agent_review_policy.py`, `scripts/sc/_artifact_schema.py`, `scripts/sc/_util.py`
- Transitive local deps: `scripts/sc/_agent_review_contract.py`, `scripts/sc/_agent_review_policy.py`, `scripts/sc/_artifact_schema.py`, `scripts/sc/_artifact_schema_fallback.py`, `scripts/sc/_util.py`
- Subcommands: None.
- Declared args: `--pipeline-out-dir`, `--task-id`, `--run-id`, `--reviewer`, `--strict`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Task-scoped parameters require a Taskmaster triplet; template fallback can read `examples/taskmaster/**`, but business repos should use real `.taskmaster/tasks/*.json`.
  - Model-backed steps require the repo's LLM runtime/CLI; deterministic-only or skip modes can reduce that requirement, but do not assume zero-model execution unless the script explicitly supports it.

#### `scripts/sc/analyze.py`

- Direct local deps: `scripts/sc/_taskmaster.py`, `scripts/sc/_util.py`
- Transitive local deps: `scripts/sc/_taskmaster.py`, `scripts/sc/_taskmaster_paths.py`, `scripts/sc/_util.py`
- Subcommands: None.
- Declared args: `target`, `--task-id`, `--tasks-json-path`, `--tasks-back-path`, `--tasks-gameplay-path`, `--taskdoc-dir`, `--focus`, `--depth`, `--format`, `--max-pattern-hits`, `--strict`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Task-scoped parameters require a Taskmaster triplet; template fallback can read `examples/taskmaster/**`, but business repos should use real `.taskmaster/tasks/*.json`.

#### `scripts/sc/backfill_task_test_refs.py`

- Direct local deps: `scripts/sc/_taskmaster.py`, `scripts/sc/_util.py`
- Transitive local deps: `scripts/sc/_taskmaster.py`, `scripts/sc/_taskmaster_paths.py`, `scripts/sc/_util.py`
- Subcommands: None.
- Declared args: `--statuses`, `--all-tasks`, `--task-id`, `--write`, `--timeout-sec`, `--verify`, `--godot-bin`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Engine-side options require a local Godot .NET console binary; without it, Godot/GdUnit/smoke stages will skip or fail depending on the script.
  - Task-scoped parameters require a Taskmaster triplet; template fallback can read `examples/taskmaster/**`, but business repos should use real `.taskmaster/tasks/*.json`.
  - Write/apply flows mutate repository files; review diffs before and after execution.

#### `scripts/sc/build.py`

- Direct local deps: `scripts/sc/_delivery_profile.py`, `scripts/sc/_repo_targets.py`, `scripts/sc/_security_profile.py`, `scripts/sc/_util.py`
- Transitive local deps: `scripts/sc/_delivery_profile.py`, `scripts/sc/_repo_targets.py`, `scripts/sc/_security_profile.py`, `scripts/sc/_util.py`
- Subcommands: None.
- Declared args: `target`, `--type`, `--clean`, `--optimize`, `--verbose`, `--delivery-profile`, `--security-profile`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Engine-side options require a local Godot .NET console binary; without it, Godot/GdUnit/smoke stages will skip or fail depending on the script.
  - Task-scoped parameters require a Taskmaster triplet; template fallback can read `examples/taskmaster/**`, but business repos should use real `.taskmaster/tasks/*.json`.

#### `scripts/sc/build/tdd.py`

- Direct local deps: `scripts/sc/build.py`, `scripts/sc/build/_tdd_shared.py`, `scripts/sc/build/_tdd_steps.py`
- Transitive local deps: `scripts/sc/_delivery_profile.py`, `scripts/sc/_repo_targets.py`, `scripts/sc/_security_profile.py`, `scripts/sc/_util.py`, `scripts/sc/build.py`, `scripts/sc/build/_tdd_shared.py`, `scripts/sc/build/_tdd_steps.py`
- Subcommands: None.
- Declared args: `--stage`, `--task-id`, `--solution`, `--configuration`, `--delivery-profile`, `--security-profile`, `--generate-red-test`, `--no-coverage-gate`, `--allow-contract-changes`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Engine-side options require a local Godot .NET console binary; without it, Godot/GdUnit/smoke stages will skip or fail depending on the script.
  - Task-scoped parameters require a Taskmaster triplet; template fallback can read `examples/taskmaster/**`, but business repos should use real `.taskmaster/tasks/*.json`.
  - Dotnet-related options require `.NET 8 SDK` and valid solution/project paths (default usually `auto`, which resolves to the project-preferred `.sln`).

#### `scripts/sc/check_tdd_execution_plan.py`

- Direct local deps: `scripts/sc/_execution_plan_policy.py`, `scripts/sc/_taskmaster.py`, `scripts/sc/_util.py`
- Transitive local deps: `scripts/sc/_acceptance_testgen_refs.py`, `scripts/sc/_execution_plan_policy.py`, `scripts/sc/_taskmaster.py`, `scripts/sc/_taskmaster_paths.py`, `scripts/sc/_util.py`
- Subcommands: None.
- Declared args: `--task-id`, `--tdd-stage`, `--verify`, `--execution-plan-policy`, `--latest-json`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Task-scoped parameters require a Taskmaster triplet; template fallback can read `examples/taskmaster/**`, but business repos should use real `.taskmaster/tasks/*.json`.

#### `scripts/sc/git.py`

- Direct local deps: `scripts/sc/_taskmaster.py`, `scripts/sc/_util.py`
- Transitive local deps: `scripts/sc/_taskmaster.py`, `scripts/sc/_taskmaster_paths.py`, `scripts/sc/_util.py`
- Subcommands: None.
- Declared args: `operation`, `args`, `--smart-commit`, `--interactive`, `--yes`, `--task-id`, `--task-ref`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Task-scoped parameters require a Taskmaster triplet; template fallback can read `examples/taskmaster/**`, but business repos should use real `.taskmaster/tasks/*.json`.

#### `scripts/sc/llm_generate_red_test.py`

- Direct local deps: `scripts/sc/_llm_backend.py`, `scripts/sc/_taskmaster.py`, `scripts/sc/_util.py`
- Transitive local deps: `scripts/sc/_llm_backend.py`, `scripts/sc/_taskmaster.py`, `scripts/sc/_taskmaster_paths.py`, `scripts/sc/_util.py`
- Subcommands: None.
- Declared args: `--task-id`, `--llm-backend`, `--timeout-sec`, `--verify-red`
- Behavior notes: `--llm-backend codex-cli|gemini-cli|agy-subagent|openai-api|gemini-api` routes red-test drafting through the shared Plane A backend seam; `--verify-red` remains the deterministic follow-up after file write.
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Task-scoped parameters require a Taskmaster triplet; template fallback can read `examples/taskmaster/**`, but business repos should use real `.taskmaster/tasks/*.json`.
  - Model-backed steps require the repo's LLM runtime/CLI or an API backend; deterministic-only or skip modes can reduce that requirement, but do not assume zero-model execution unless the script explicitly supports it.

#### `scripts/sc/llm_generate_tests_from_acceptance_refs.py`

- Direct local deps: `scripts/sc/_acceptance_testgen_flow.py`, `scripts/sc/_acceptance_testgen_llm.py`, `scripts/sc/_acceptance_testgen_quality.py`, `scripts/sc/_acceptance_testgen_red.py`, `scripts/sc/_acceptance_testgen_refs.py`, `scripts/sc/_llm_backend.py`, `scripts/sc/_taskmaster.py`, `scripts/sc/_util.py`
- Transitive local deps: `scripts/sc/_acceptance_testgen_flow.py`, `scripts/sc/_acceptance_testgen_llm.py`, `scripts/sc/_acceptance_testgen_quality.py`, `scripts/sc/_acceptance_testgen_red.py`, `scripts/sc/_acceptance_testgen_refs.py`, `scripts/sc/_llm_backend.py`, `scripts/sc/_taskmaster.py`, `scripts/sc/_taskmaster_paths.py`, `scripts/sc/_util.py`
- Subcommands: None.
- Declared args: `--task-id`, `--llm-backend`, `--timeout-sec`, `--select-timeout-sec`, `--tdd-stage`, `--verify`, `--godot-bin`, `--include-prd-context`, `--prd-context-path`
- Behavior notes: `--llm-backend codex-cli|gemini-cli|agy-subagent|openai-api|gemini-api` routes both primary-ref selection and per-file acceptance-test generation calls through the shared Plane A backend seam.
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Engine-side options require a local Godot .NET console binary; without it, Godot/GdUnit/smoke stages will skip or fail depending on the script.
  - Task-scoped parameters require a Taskmaster triplet; template fallback can read `examples/taskmaster/**`, but business repos should use real `.taskmaster/tasks/*.json`.
  - Model-backed steps require the repo's LLM runtime/CLI or an API backend; deterministic-only or skip modes can reduce that requirement, but do not assume zero-model execution unless the script explicitly supports it.

#### `scripts/python/merge_single_task_light_lane_summaries.py`

Purpose:
- merge split workflow 5.1 summaries into one transparent merged summary
- preserve per-task winning source, candidate source list, and overridden task ids

Important parameters:
- `--date`: logs date folder under `logs/ci/YYYY-MM-DD`
- `--logs-root`: override logs root if you are merging from a custom folder
- `--input`: explicit summary paths, repeatable
- `--out-dir`: merged output directory

Prerequisites:
- one or more `single-task-light-lane-v2*/summary.json` files already exist
- source summaries should be from the same repo and same logical batch family

Notes:
- default discovery ignores `*-merged` outputs
- later/newer source summaries win for overlapping `task_id`
- output adds `task_source_map`, `task_source_candidates`, and `overridden_task_ids`
- output also adds `validation`; hard issues make the command fail, warnings keep merge success but flag partial/overlapping inputs

#### `scripts/python/run_single_task_light_lane_batch.py`

Purpose:
- coordinate workflow 5.1 across isolated shards instead of reusing one batch `out-dir`
- run the existing light-lane wrapper once per shard, then auto-merge shard summaries
- keep one top-level `summary.json` for batch monitoring and one `merged/summary.json` for merged task results

Important parameters:
- `--batch-preset`: recommended bundle such as `stable-batch` or `long-batch`; explicit flags still win
- `--task-ids` / `--task-id-start` / `--task-id-end` / `--max-tasks`: select the task range using the same selection semantics as the direct light-lane wrapper
- `--max-tasks-per-shard`: shard size for one batch coordinator run
- `--out-dir`: coordinator output root; shard summaries go under `shards/`, merged report goes under `merged/`
- `--batch-lane`, `--fill-refs-mode`, `--downstream-on-extract-fail`, `--resume-failed-task-from`: pass-through shard behavior
- `--rolling-extract-policy`, `--rolling-extract-rate-threshold`, `--rolling-extract-min-observed-tasks`: rolling early-stop / degrade guard for long ranges
- `--rolling-family-policy`, `--rolling-family-streak-threshold`: repeated extract failure family stop-loss and quarantine-range generation
- `--rolling-timeout-backoff-threshold`, `--rolling-timeout-backoff-min-observed-tasks`, `--rolling-timeout-backoff-sec`, `--rolling-timeout-backoff-max-llm-timeout-sec`, `--rolling-shard-reduction-factor`: shard-local timeout backoff for the next shard
- `--self-check`: write the resolved shard plan without executing shards

Prerequisites:
- task triplet available; template fallback can read `examples/taskmaster/tasks.json` when real `.taskmaster/tasks/tasks.json` is absent
- model-backed semantics steps require the repo's LLM runtime/CLI
- use this entrypoint for long ranges; keep the direct wrapper for one task or a small ad-hoc batch

Notes:
- shard runs use isolated subdirectories, so overlapping reruns do not mutate another shard's `last_task_id`
- coordinator `summary.json` tracks shard-level status while `merged/summary.json` tracks task-level merged results
- coordinator `summary.json` now also emits `preferred_lane`, `recommended_action`, `recommended_command`, `forbidden_commands`, `latest_reason`, and `recommended_action_why`
- timeout/model/soft-step reruns now recommend batch-aware commands over failed task ids, instead of pointing operators back to the single-task wrapper
- merge-validation failures and rolling stop-loss cutovers route to `inspect-first` or `split-batch` for safer recovery
- merged output reuses the transparent source mapping from `merge_single_task_light_lane_summaries.py`
- top-level and merged summaries surface both `extract_fail_signature_*` and `extract_fail_family_*`; prefer families for grouped extract triage and signatures for exact evidence

#### `scripts/python/run_single_task_light_lane.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--task-ids`, `--task-id-start`, `--task-id-end`, `--max-tasks`, `--timeout-sec`, `--llm-timeout-sec`, `--out-dir`, `--no-resume`, `--fill-refs-after-extract-fail`, `--fill-refs-mode`, `--downstream-on-extract-fail`, `--batch-lane`, `--resume-failed-task-from`, `--stop-on-step-failure`, `--no-align-apply`, `--delivery-profile`, `--self-check`
- Behavior notes: `--max-rewrite-change-ratio` forwards to `llm_align_acceptance_semantics.py` and hard-fails overly broad rewrite-only acceptance edits before task views are written.
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Task-scoped parameters require a Taskmaster triplet; template fallback can read `examples/taskmaster/tasks.json` when real `.taskmaster/tasks/tasks.json` is absent.
  - Model-backed steps require the repo's LLM runtime/CLI for semantics-related stages.
  - Write/apply flow is controlled by `--no-align-apply`; default behavior includes `align --apply`.
  - Multi-task runs can resolve `--batch-lane auto` to `extract-first` and `--fill-refs-mode auto` to `none`.
- Summary outputs now also expose `preferred_lane`, `recommended_action`, `recommended_command`, `forbidden_commands`, `latest_reason`, and `recommended_action_why` so recovery tooling can consume one stable route contract.

#### `scripts/sc/llm_review.py`

- Direct local deps: `scripts/sc/_llm_review_engine.py`
- Transitive local deps: `scripts/sc/_acceptance_artifacts.py`, `scripts/sc/_delivery_profile.py`, `scripts/sc/_deterministic_review.py`, `scripts/sc/_llm_backend.py`, `scripts/sc/_llm_review_acceptance.py`, `scripts/sc/_llm_review_cli.py`, `scripts/sc/_llm_review_engine.py`, `scripts/sc/_llm_review_exec.py`, `scripts/sc/_llm_review_models.py`, `scripts/sc/_llm_review_prompting.py`, `scripts/sc/_security_profile.py`, `scripts/sc/_taskmaster.py`, `scripts/sc/_taskmaster_paths.py`, `scripts/sc/_util.py`
- Subcommands: None.
- Declared args: see engine-managed CLI in `scripts/sc/_llm_review_cli.py`; key runtime knobs include `--delivery-profile`, `--task-id`, `--agents`, `--diff-mode`, `--timeout-sec`, `--agent-timeout-sec`, `--semantic-gate`, `--prompt-budget-gate`, and `--llm-backend codex-cli|gemini-cli|agy-subagent|openai-api|gemini-api`.
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Task-scoped parameters require a Taskmaster triplet; template fallback can read `examples/taskmaster/**`, but business repos should use real `.taskmaster/tasks/*.json`.
  - Model-backed steps require the repo's LLM runtime/CLI or an opt-in API backend (`--llm-backend codex-cli|gemini-cli|agy-subagent|openai-api|gemini-api`). Opt-in API backends (`openai-api`, `gemini-api`) require explicit paid API authorization (`--allow-paid-api` / `NEWROGUE_ALLOW_PAID_API=1`).

#### `scripts/sc/llm_review_needs_fix_fast.py`

- Direct local deps: `scripts/sc/_delivery_profile.py`, `scripts/sc/_util.py`
- Transitive local deps: `scripts/sc/_delivery_profile.py`, `scripts/sc/_util.py`
- Subcommands: None.
- Declared args: `--task-id`, `--delivery-profile`, `--security-profile`, `--agents`, `--review-template`, `--base`, `--diff-mode`, `--llm-backend`, `--max-rounds`, `--rerun-failing-only`, `--no-rerun-failing-only`, `--time-budget-min`, `--llm-timeout-sec`, `--agent-timeout-sec`, `--step-timeout-sec`, `--min-llm-budget-min`, `--final-pass`, `--skip-sc-test`, `--python`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Task-scoped parameters require a Taskmaster triplet; template fallback can read `examples/taskmaster/**`, but business repos should use real `.taskmaster/tasks/*.json`.
  - Model-backed steps require the repo's LLM runtime/CLI; deterministic-only or skip modes can reduce that requirement, but do not assume zero-model execution unless the script explicitly supports it.
  - First round reviewer selection can auto-shrink from the previous task run's `agent-review.json` or `sc-llm-review` summary when those artifacts exist and are stable.
  - Deterministic reuse can scan recent same-task pipeline artifacts across dates; git snapshot or security-profile mismatch still disables reuse.
  - `--final-pass` disables deterministic shortcuts and narrow finding-only reuse, then reruns the single reviewer across all applicable Spec Compliance / Edge Case / Verification Gap lenses; it does not restore the historical multi-persona roster.
- Behavior notes: round summaries now record `timeout_agents`; when `rc=124` and no child summary was produced, `failure_kind` becomes `timeout-no-summary` so timeout-only rounds are not misread as clean.
- Behavior notes: `--llm-backend codex-cli|gemini-cli|agy-subagent|openai-api|gemini-api` passes through to the nested `run_review_pipeline.py -> llm_review.py` call chain, so transport piloting does not require a custom wrapper.
- Behavior notes: before paying for deterministic / LLM work, the script consumes `chapter6-route` when a recoverable prior run already has review evidence; only `preferred_lane = run-6.8` may continue, while `inspect-first` / `repo-noise-stop` / `fix-deterministic` / `run-6.7` become controlled stop-loss exits and `record-residual` records eligible debt in `docs/technical-debt.md`.

#### `scripts/sc/run_review_pipeline.py`

- Direct local deps: `scripts/sc/_active_task_sidecar.py`, `scripts/sc/_agent_review_policy.py`, `scripts/sc/_delivery_profile.py`, `scripts/sc/_harness_capabilities.py`, `scripts/sc/_llm_review_tier.py`, `scripts/sc/_marathon_policy.py`, `scripts/sc/_marathon_state.py`, `scripts/sc/_pipeline_approval.py`, `scripts/sc/_pipeline_events.py`, `scripts/sc/_pipeline_helpers.py`, `scripts/sc/_pipeline_plan.py`, `scripts/sc/_pipeline_session.py`, `scripts/sc/_pipeline_support.py`, `scripts/sc/_repair_guidance.py`, `scripts/sc/_summary_schema.py`, `scripts/sc/_taskmaster.py`, `scripts/sc/_technical_debt.py`, `scripts/sc/_util.py`, `scripts/sc/agent_to_agent_review.py`
- Transitive local deps: `scripts/sc/_active_task_sidecar.py`, `scripts/sc/_agent_review_contract.py`, `scripts/sc/_agent_review_policy.py`, `scripts/sc/_approval_contract.py`, `scripts/sc/_artifact_schema.py`, `scripts/sc/_artifact_schema_fallback.py`, `scripts/sc/_delivery_profile.py`, `scripts/sc/_harness_capabilities.py`, `scripts/sc/_llm_review_tier.py`, `scripts/sc/_marathon_policy.py`, `scripts/sc/_marathon_state.py`, `scripts/sc/_pipeline_approval.py`, `scripts/sc/_pipeline_events.py`, `scripts/sc/_pipeline_helpers.py`, `scripts/sc/_pipeline_plan.py`, `scripts/sc/_pipeline_session.py`, `scripts/sc/_pipeline_support.py`, `scripts/sc/_repair_approval.py`, `scripts/sc/_repair_guidance.py`, `scripts/sc/_repair_recommendations.py`, `scripts/sc/_sidecar_schema.py`, `scripts/sc/_summary_schema.py`, `scripts/sc/_summary_schema_fallback.py`, `scripts/sc/_summary_schema_local_hard_checks.py`, `scripts/sc/_taskmaster.py`, `scripts/sc/_taskmaster_paths.py`, `scripts/sc/_technical_debt.py`, `scripts/sc/_util.py`, `scripts/sc/agent_to_agent_review.py`
- Subcommands: None.
- Declared args: `--task-id`, `--run-id`, `--fork-from-run-id`, `--godot-bin`, `--delivery-profile`, `--security-profile`, `--reselect-profile`, `--skip-test`, `--skip-acceptance`, `--skip-llm-review`, `--skip-agent-review`, `--allow-full-rerun`, `--allow-repeat-deterministic-failures`, `--allow-full-unit-fallback`, `--llm-agents`, `--llm-backend`, `--llm-timeout-sec`, `--llm-agent-timeout-sec`, `--llm-agent-timeouts`, `--llm-semantic-gate`, `--llm-base`, `--llm-diff-mode`, `--llm-no-uncommitted`, `--llm-strict`, `--review-template`, `--resume`, `--abort`, `--fork`, `--max-step-retries`, `--max-wall-time-sec`, `--context-refresh-after-failures`, `--context-refresh-after-resumes`, `--context-refresh-after-diff-lines`, `--context-refresh-after-diff-categories`, `--dry-run`, `--allow-overwrite`, `--force-new-run-id`.
- Behavior notes: task-scoped previous timeout evidence can inject targeted `--agent-timeouts` for timed-out reviewers only; this is automatic and profile-aware.
- Behavior notes: `--llm-agent-timeouts` is mainly for orchestration layers such as `llm_review_needs_fix_fast.py`; explicit values override auto-derived reviewer timeout bumps.
- Behavior notes: `--llm-backend codex-cli|gemini-cli|agy-subagent|openai-api|gemini-api` propagates into the internal `llm_review.py` invocation, so backend pilots can stay on the main task-level orchestration path.
- Behavior notes: fresh non-resume runs inherit the latest same-task `delivery/security profile` lock; switching away from that lock requires explicit `--reselect-profile`.
- Behavior notes: when deterministic is already green in the same invocation and `sc-llm-review` hits a first long timeout, the pipeline records `diagnostics.llm_retry_stop_loss` and skips a second long wait in that round.
- Behavior notes: when the same invocation already proves a known `sc-test` unit failure, the pipeline records `diagnostics.sc_test_retry_stop_loss` and stops the same-run retry instead of paying for another identical attempt.
- Behavior notes: bundles ending as `run_type = planned-only` / `reason = planned_only_incomplete` are evidence-only and must not be reused as producer-run recovery baselines.
- Behavior notes: before a fresh full rerun pays refactor preflight or deterministic cost, the script now consumes `chapter6-route`; recoverable tasks route-block to `inspect-first`, `repo-noise-stop`, `fix-deterministic`, or `run-6.8` instead of blindly reopening 6.7.
- Behavior notes: `--llm-base` defaults to `origin/main`.
- Behavior notes: `--allow-full-unit-fallback` only affects the internal `sc-test` call when task-scoped unit coverage fails at `0.0%`; default delivery profiles keep this off to avoid accidental repo-wide retries.
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Task-scoped parameters require a Taskmaster triplet; template fallback can read `examples/taskmaster/**`, but business repos should use real `.taskmaster/tasks/*.json`.
  - Model-backed steps require the repo's LLM runtime/CLI; deterministic-only or skip modes can reduce that requirement, but do not assume zero-model execution unless the script explicitly supports it.

#### `scripts/sc/test.py`

- Direct local deps: `scripts/sc/_delivery_profile.py`, `scripts/sc/_sc_test_refs.py`, `scripts/sc/_sc_test_steps.py`, `scripts/sc/_security_profile.py`, `scripts/sc/_summary_schema.py`, `scripts/sc/_util.py`
- Transitive local deps: `scripts/sc/_delivery_profile.py`, `scripts/sc/_sc_test_refs.py`, `scripts/sc/_sc_test_steps.py`, `scripts/sc/_security_profile.py`, `scripts/sc/_summary_schema.py`, `scripts/sc/_summary_schema_fallback.py`, `scripts/sc/_summary_schema_local_hard_checks.py`, `scripts/sc/_taskmaster_paths.py`, `scripts/sc/_util.py`
- Subcommands: None.
- Declared args: `--type`, `--task-id`, `--solution`, `--configuration`, `--delivery-profile`, `--security-profile`, `--godot-bin`, `--run-id`, `--smoke-scene`, `--timeout-sec`, `--skip-smoke`, `--no-coverage-gate`, `--no-coverage-report`, `--allow-full-unit-fallback`
- Behavior notes: when task-scoped unit coverage fails at `0.0%`, the default behavior is fail-fast; `--allow-full-unit-fallback` opts into one explicit retry without the task filter.
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Engine-side options require a local Godot .NET console binary; without it, Godot/GdUnit/smoke stages will skip or fail depending on the script.
  - Task-scoped parameters require a Taskmaster triplet; template fallback can read `examples/taskmaster/**`, but business repos should use real `.taskmaster/tasks/*.json`.
  - Dotnet-related options require `.NET 8 SDK` and valid solution/project paths (default usually `auto`, which resolves to the project-preferred `.sln`).

### Taskmaster triplet and refs maintenance

#### `scripts/python/audit_task_triplet_delivery.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--task-id`, `--task-ids`, `--require-non-empty-test-refs`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Task-scoped parameters require a Taskmaster triplet; template fallback can read `examples/taskmaster/**`, but business repos should use real `.taskmaster/tasks/*.json`.

#### `scripts/python/backfill_semantic_review_tier.py`

- Direct local deps: `scripts/python/_semantic_review_tier_support.py`
- Transitive local deps: `scripts/python/_semantic_review_tier_support.py`
- Subcommands: None.
- Declared args: `--tasks-json-path`, `--tasks-back-path`, `--tasks-gameplay-path`, `--delivery-profile`, `--mode`, `--task-ids`, `--write`, `--rewrite-existing`, `--summary-path`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Task-scoped parameters require a Taskmaster triplet; template fallback can read `examples/taskmaster/**`, but business repos should use real `.taskmaster/tasks/*.json`.
  - Write/apply flows mutate repository files; review diffs before and after execution.

#### `scripts/python/build_taskmaster_tasks.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--tag`, `--tasks-file`, `--ids`, `--ids-file`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.

#### `scripts/python/check_task_contract_refs.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--task-files`, `--consistency-whitelist`, `--out`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Task-scoped parameters require a Taskmaster triplet; template fallback can read `examples/taskmaster/**`, but business repos should use real `.taskmaster/tasks/*.json`.

#### `scripts/python/check_tasks_all_refs.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--max-warnings`, `--summary-out`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Task-scoped parameters require a Taskmaster triplet; template fallback can read `examples/taskmaster/**`, but business repos should use real `.taskmaster/tasks/*.json`.

#### `scripts/python/check_tasks_back_references.py`

- Direct local deps: `scripts/python/check_tasks_all_refs.py`
- Transitive local deps: `scripts/python/check_tasks_all_refs.py`
- Subcommands: None.
- Declared args: None.
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.

#### `scripts/python/migrate_task_optional_hints_to_views.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--task-ids`, `--write`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Write/apply flows mutate repository files; review diffs before and after execution.

#### `scripts/python/task_links_validate.py`

- Direct local deps: `scripts/python/check_tasks_all_refs.py`, `scripts/python/check_tasks_back_references.py`
- Transitive local deps: `scripts/python/check_tasks_all_refs.py`, `scripts/python/check_tasks_back_references.py`
- Subcommands: None.
- Declared args: `--mode`, `--max-warnings`, `--summary-out`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Task-scoped parameters require a Taskmaster triplet; template fallback can read `examples/taskmaster/**`, but business repos should use real `.taskmaster/tasks/*.json`.

#### `scripts/python/update_task_test_refs.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--task-id`, `--add`, `--auto`, `--write`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Task-scoped parameters require a Taskmaster triplet; template fallback can read `examples/taskmaster/**`, but business repos should use real `.taskmaster/tasks/*.json`.
  - Write/apply flows mutate repository files; review diffs before and after execution.

#### `scripts/python/update_task_test_refs_from_acceptance_refs.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--task-id`, `--mode`, `--write`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Task-scoped parameters require a Taskmaster triplet; template fallback can read `examples/taskmaster/**`, but business repos should use real `.taskmaster/tasks/*.json`.
  - Write/apply flows mutate repository files; review diffs before and after execution.

#### `scripts/python/validate_semantic_review_tier.py`

- Direct local deps: `scripts/python/_semantic_review_tier_support.py`
- Transitive local deps: `scripts/python/_semantic_review_tier_support.py`
- Subcommands: None.
- Declared args: `--tasks-json-path`, `--tasks-back-path`, `--tasks-gameplay-path`, `--delivery-profile`, `--mode`, `--task-ids`, `--allow-missing`, `--summary-path`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Task-scoped parameters require a Taskmaster triplet; template fallback can read `examples/taskmaster/**`, but business repos should use real `.taskmaster/tasks/*.json`.

#### `scripts/python/validate_task_context_required_fields.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--task-id`, `--stage`, `--context`, `--out`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Task-scoped parameters require a Taskmaster triplet; template fallback can read `examples/taskmaster/**`, but business repos should use real `.taskmaster/tasks/*.json`.

#### `scripts/python/validate_task_master_triplet.py`

- Direct local deps: `scripts/python/check_tasks_all_refs.py`
- Transitive local deps: `scripts/python/check_tasks_all_refs.py`
- Subcommands: None.
- Declared args: None.
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Task-scoped parameters require a Taskmaster triplet; template fallback can read `examples/taskmaster/**`, but business repos should use real `.taskmaster/tasks/*.json`.

#### `scripts/python/validate_task_test_refs.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--task-id`, `--out`, `--require-non-empty`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Task-scoped parameters require a Taskmaster triplet; template fallback can read `examples/taskmaster/**`, but business repos should use real `.taskmaster/tasks/*.json`.

#### `scripts/python/verify_task_mapping.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: None.
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.

### Utilities and maintenance entrypoints

#### `scripts/python/backfill_acceptance_anchors_in_tests.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--task-ids`, `--all-done`, `--write`, `--migration`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Write/apply flows mutate repository files; review diffs before and after execution.

#### `scripts/python/db_schema_dump.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: `--glob`, `--db`, `--out`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.

#### `scripts/python/update_testing_framework_from_fragments.py`

- Direct local deps: None.
- Transitive local deps: None.
- Subcommands: None.
- Declared args: None.
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.
  - Write/apply flows mutate repository files; review diffs before and after execution.

#### `scripts/python/warn_whitelist_expiry.py`

- Direct local deps: `scripts/python/_whitelist_metadata.py`
- Transitive local deps: `scripts/python/_whitelist_metadata.py`
- Subcommands: None.
- Declared args: `--root`, `--whitelist`, `--warn-days`, `--fail-on-expired`
- Parameter prerequisites:
  - Windows PowerShell + `py -3` from repo root.

## Reverse Dependency Index

Helper modules below are referenced directly by at least two included entry scripts. This section helps migration work avoid copying only the command wrapper and forgetting the shared implementation module.

### `scripts/python/_obligations_freeze_runtime.py`

- `scripts/python/run_obligations_freeze_pipeline.py`
- `scripts/python/run_obligations_jitter_batch5x3.py`

### `scripts/python/_project_health_server.py`

- `scripts/python/project_health_scan.py`
- `scripts/python/serve_project_health.py`

### `scripts/python/_project_health_support.py`

- `scripts/python/check_directory_boundaries.py`
- `scripts/python/detect_project_stage.py`
- `scripts/python/doctor_project.py`
- `scripts/python/project_health_scan.py`

### `scripts/python/_recovery_doc_scaffold.py`

- `scripts/python/new_decision_log.py`
- `scripts/python/new_execution_plan.py`

### `scripts/python/_semantic_review_tier_support.py`

- `scripts/python/backfill_semantic_review_tier.py`
- `scripts/python/validate_semantic_review_tier.py`

### `scripts/python/_whitelist_metadata.py`

- `scripts/python/forbid_manual_sc_triplet_examples.py`
- `scripts/python/warn_whitelist_expiry.py`

### `scripts/python/check_tasks_all_refs.py`

- `scripts/python/check_tasks_back_references.py`
- `scripts/python/task_links_validate.py`
- `scripts/python/validate_task_master_triplet.py`

### `scripts/sc/_agent_review_policy.py`

- `scripts/sc/agent_to_agent_review.py`
- `scripts/sc/run_review_pipeline.py`

### `scripts/sc/_delivery_profile.py`

- `scripts/sc/build.py`
- `scripts/sc/llm_align_acceptance_semantics.py`
- `scripts/sc/llm_check_subtasks_coverage.py`
- `scripts/sc/llm_extract_task_obligations.py`
- `scripts/sc/llm_semantic_gate_all.py`
- `scripts/sc/run_review_pipeline.py`
- `scripts/sc/test.py`

### `scripts/sc/_garbled_gate.py`

- `scripts/sc/check_acceptance_garbled.py`
- `scripts/sc/llm_align_acceptance_semantics.py`
- `scripts/sc/llm_extract_task_obligations.py`
- `scripts/sc/llm_semantic_gate_all.py`

### `scripts/sc/_obligations_extract_helpers.py`

- `scripts/sc/llm_check_subtasks_coverage.py`
- `scripts/sc/llm_extract_task_obligations.py`

### `scripts/sc/_overlay_generator_support.py`

- `scripts/sc/llm_generate_overlays_batch.py`
- `scripts/sc/llm_generate_overlays_from_prd.py`

### `scripts/sc/_security_profile.py`

- `scripts/sc/acceptance_check.py`
- `scripts/sc/build.py`
- `scripts/sc/llm_extract_task_obligations.py`
- `scripts/sc/test.py`

### `scripts/sc/_summary_schema.py`

- `scripts/sc/acceptance_check.py`
- `scripts/sc/run_review_pipeline.py`
- `scripts/sc/test.py`

### `scripts/sc/_taskmaster.py`

- `scripts/sc/acceptance_check.py`
- `scripts/sc/analyze.py`
- `scripts/sc/backfill_task_test_refs.py`
- `scripts/sc/check_tdd_execution_plan.py`
- `scripts/sc/git.py`
- `scripts/sc/llm_align_acceptance_semantics.py`
- `scripts/sc/llm_check_subtasks_coverage.py`
- `scripts/sc/llm_extract_task_obligations.py`
- `scripts/sc/llm_fill_acceptance_refs.py`
- `scripts/sc/llm_generate_red_test.py`
- `scripts/sc/llm_generate_tests_from_acceptance_refs.py`
- `scripts/sc/obligations_baseline_sync.py`
- `scripts/sc/run_review_pipeline.py`

### `scripts/sc/_util.py`

- `scripts/sc/acceptance_check.py`
- `scripts/sc/agent_to_agent_review.py`
- `scripts/sc/analyze.py`
- `scripts/sc/backfill_task_test_refs.py`
- `scripts/sc/build.py`
- `scripts/sc/check_acceptance_garbled.py`
- `scripts/sc/check_tdd_execution_plan.py`
- `scripts/sc/git.py`
- `scripts/sc/llm_align_acceptance_semantics.py`
- `scripts/sc/llm_check_subtasks_coverage.py`
- `scripts/sc/llm_extract_task_obligations.py`
- `scripts/sc/llm_fill_acceptance_refs.py`
- `scripts/sc/llm_generate_overlays_batch.py`
- `scripts/sc/llm_generate_overlays_from_prd.py`
- `scripts/sc/llm_generate_red_test.py`
- `scripts/sc/llm_generate_tests_from_acceptance_refs.py`
- `scripts/sc/llm_review_needs_fix_fast.py`
- `scripts/sc/llm_semantic_gate_all.py`
- `scripts/sc/obligations_baseline_sync.py`
- `scripts/sc/run_review_pipeline.py`
- `scripts/sc/test.py`

## Maintenance Rule

- When adding or deleting a workflow-facing entrypoint, update this document in the same change set as the script.
- If a business repo copies entrypoints from this template, copy the listed direct and transitive local deps in the same migration batch.
- Do not re-add one-off migration or sibling-sync scripts unless they graduate into a recurring workflow and are documented elsewhere first.\n

### Milestone incremental workflow

- `scripts/python/milestone_incremental_handoff.py`: validates reviewed new/extend/reuse/replace/retire/unresolved decisions and produces a task-local handoff bound to Chapter 5 readiness.
- `scripts/python/update_mvg_baseline.py`: previews or applies a hash-bound cumulative MVG manifest delta; retirement and deterministic weakening require reviewed repository authority.
- `scripts/python/plan_capabilities.py`: owns the formal derived Capability lifecycle after Chapter 5; formal three-candidate generation requires a verifiable isolated runner.
- `scripts/python/plan_mvg.py`: consumes one explicit Capability version and plans initial/cumulative MVG obligations without invoking Capability generation.
  GDD, task views, contracts and tests are supporting evidence only; they cannot introduce Capability IDs or remap Requirement membership across the selected Capability.
- `scripts/python/build_source_ledger.py`: add mode also consumes `docs/workflows/chapter3-source-set.json`; source retirement is explicit.
- `scripts/python/compile_task_triplet.py`: emits v2 explicit task operations and an affected-id export file for lossless Taskmaster export.

- `dev-cli run-single-task-chapter6`: forwards `--milestone-handoff` and `--milestone-regression-summary`; consumes regression evidence only for current HEAD and a clean worktree.

## B 路线只读预检入口增量

`scripts/python/preflight_b_route_migration.py` 是 `dev_cli.py b-route-preflight` 的直接 owner；显式 `--root / --epics / --protection-input / --candidate / --intents / --run-id`，仅全新 logs。直接依赖 `_b_route_preflight.py`；复用 `_b_route_codec.py / _b_route_records.py / _b_route_protection.py / _b_route_inventory.py / _b_route_record_owners.py` 与累计防削弱规则。候选逻辑路径覆盖层复用 `_mvg_manifest.py / build_source_ledger.py` 的原生静态规则和模式解析，报告末尾重采当前与候选依赖闭包，不调用旧 compiler 或写者。退出 0／1／2、Windows 正负样本及恢复边界见[owner 说明](b-route-migration-preflight.md)。

## B 路线 3A 来源记账 owner

`scripts/python/account_b_route_sources.py` 是 `dev_cli.py b-route-sources` 的直接入口；`_b_route_sources.py` 唯一拥有 prepare／account 编排。`--stage audit|verify` 交给唯一 `_b_route_source_audit.py` owner；两步独立性、真实／synthetic 证明、持久预算及只读复验见[来源审计说明](b-route-source-audit.md)。复用原生累计解析、语义分批／编译／投影及无损传输，仅写全新 logs。显式声明／提议、路径、原字节归档、退出码、不可变事件及验证限制见[owner 说明](b-route-source-accounting.md)。来源注册、Task、manifest、旧 proof 和正式规划记录保持原状；准备、完整记账、独立审计和正式采纳分别判断，现行 A 有效。


## 显式 B 原生规划与正式 operation

`dev_cli.py plan-capabilities|plan-mvg` 的显式 3B 路线与原直接脚本共用 owner；`b_route_adoption.py` 提供 review、prepare/reserve、commit/read 和原 operation 恢复。阶段参数、默认 runner、原 ID 续接和不同资格边界见[原生规划导航](b-route-native-planning-status.md)。此导航不授权调用或默认启用 B。

`b_route_adoption.py --stage review-execute` 经 `_b_route_segmented_runner.py` 有界并发执行已准备的 Stage-6b 分段采纳审阅（`--max-workers 1..8`、`--runner`、`--timeout-sec`、`--resume-segments`），全程持业务 scope 租约与 coordinator 锁，篡改/损坏/残缺证据原样保留并以 `conflict` 失败。`plan-capabilities`/`plan-mvg` 的 `generate` 支持 `--max-workers` 或 `NEWROGUE_3B_MAX_WORKERS`（默认 `1`，可选 `1..8`，越界或非 `generate` 拒绝；Gemini OAuth 建议保持单 worker）。`_b_route_fast_cache.py` 为确定性内容键缓存，失配即失效。

## B 路线 3C 只读任务变更预览 owner

`scripts/python/preview_b_route_task_changes.py` 是 `dev_cli.py b-route-task-preview` 的直接入口；`_b_route_task_preview.py` 唯一拥有 3C 只读复用盘点与任务变更预览编排。复用 `_b_route_commit.read_committed`、`_b_route_source_audit.verify_current_proof`、`_b_route_records.TaskJoinContext`、`_b_route_protection`、`_b_route_preflight.Observations` 与 `normalize_task_intents.py` 确定性规范化字段；输出 `view_deltas` 及同构 `binding_preview`（`stage="3C"`）/`origins_preview`，仅独占写全新 logs，不写三联或正式规划、不分配永久 Task ID。详见[3C 预览 owner 说明](b-route-task-preview.md)。

## B 路线 3C 受治理三联编译 owner

`scripts/python/compile_b_route_tasks.py` 是 `dev_cli.py b-route-task-compile` 的直接入口；`_b_route_task_compilation.py` 唯一拥有 `producer="task_compilation"` 适配与九阶段编排。复用 `compile_task_triplet.py`、`build_taskmaster_tasks.py`、`chapter3_task_scope.py`、`_b_route_task_preview.py`、`_b_route_source_audit.py`、`_b_route_records.py`、`_planning_apply_journal.py`、`_b_route_commit_projection.py` 与 `_b_route_commit.py`；仅 `prepare` 分配永久 `taskmaster_id` 与 `NG/GM`，`apply` 锁内合活 `status` 封存前后像与投影，末推 `catalog.v1.json`，事件落 `logs/ci/b-route-task-compilation/<op>/events.jsonl`。详见[3C 编译 owner 说明](b-route-task-compilation.md)。

## B 路线统一 Task 来源解析 owner

`scripts/python/resolve_b_route_task_origin.py` 是 `dev_cli.py b-route-task-origin` 的直接入口；`_b_route_task_resolver.py` 唯一拥有零写 Task 来源分类、三方反向一致性核验、冻结 A 边界核验与 `applicable_set_digest` 汇总。复用 `_b_route_codec.py`、`_b_route_records.py`（`published_bundle`/`TaskJoinContext`）、`_b_route_preflight.py`（`Observations`）、`_b_route_protection.py`、`chapter3_task_scope.py`、`_planning_apply_journal.py`（只读 `operation_state_graph`）与 `_b_route_operation_scope.py`（只读 `_legacy_pending`/`resource_scopes`）；无 `--report` 时零目录/零锁创建，并由 `_b_route_adoption_review.py` 策略锚定。详见[Task 来源解析 owner 说明](b-route-task-origin-resolution.md)。

## B 路线 Chapter 4 绑定细化 owner

`scripts/python/refine_b_route_chapter4_binding.py` 是 `dev_cli.py b-route-chapter4-binding` 的直接入口；`_b_route_chapter4_binding.py` 唯一拥有 `producer="chapter4_binding"` 适配、双态（`planned`/`existing`）核验、原始字节 `public-sync-journal.json` 前滚、错配归因（`3A`/`3B`/`3C`/`4`）与 `extract_stage4_semantics` 编排。复用 `_b_route_codec.py`、`_b_route_records.py`（`published_bundle`/`validate_record`）、`_b_route_task_resolver.py`（`resolve_task_origin`）、`_b_route_commit.py`、`_b_route_commit_projection.py`、`_b_route_record_owners.py`、`_planning_apply_journal.py`、`validate_contracts.py`、`check_task_contract_refs.py`、`_overlay_generator_markdown_patch.py` 与 `validate_overlay_execution.py`；仅显式 `public_changes` 经原始字节同步 journal 写入 BCL-only 契约/`EventTypes.cs`/增量 Overlay，`publish` 末推 `catalog.v1.json`，事件落 `logs/ci/b-route-chapter4-binding/<op>/events.jsonl`。详见[Chapter 4 绑定细化 owner 说明](b-route-chapter4-binding.md)。

## B 路线共同 InputSet 与新鲜度 owner

`scripts/python/resolve_b_route_input_set.py` 是 `dev_cli.py b-route-input-set` 的直接入口；`_b_route_input_set.py` 唯一拥有共同 InputSet 构造、规范化 `input_set_digest`、基线新鲜度对比与最早 `return_stage`（`3A`..`5`）归因、以及业务 scope 租约重验 `guarded_input_set`。复用 `_b_route_task_resolver.py`（`resolve_task_origin`/`write_report`）、`_b_route_chapter4_binding.py`（`extract_stage4_semantics`）、`_chapter5_contract_bindings.py`（`resolve_contract`）、`_b_route_protection.py`（`task_definition_projection`）、`_b_route_records.py`（`validate_record`/`TaskJoinContext`）、`_mvg_manifest.py`（`manifest_sha256`/`validate_manifest`）、`validate_overlay_execution.py`、`_b_route_adoption_review.py`（`policy_observations`）与 `_b_route_operation_scope.py`（`resource_scopes`/`business_guard(review_only=True)`）；无 `--report`/`--lock-mode scope` 时零写盘零建锁，并由 `_b_route_adoption_review.py` 策略锚定。详见[InputSet 与新鲜度 owner 说明](b-route-input-set-resolution.md)。

## B 路线 Stage-5 真实 MVG 义务与合法其他验证依据绑定 owner

`scripts/python/bind_b_route_stage5_obligations.py` 是 `dev_cli.py b-route-stage5-obligations` 的直接入口；`_b_route_stage5_obligations.py` 唯一拥有 `producer="stage5_obligations"` 编排、manifest/delta 防削弱与 `public-sync-journal.json` 前滚、合法非 Flow 豁免校验、三类影响分类与保守扩大、三类角色无自锁核验、共享去重与旧 `done` 重验标记、审阅义务退休及 clean-clone `extract_stage5_semantics`。复用 `_b_route_chapter4_binding.py`（`extract_stage4_semantics`/`STAGE4_OBL_PREFIX`）、`_b_route_task_resolver.py`（`resolve_task_origin`）、`_b_route_input_set.py`（`resolve_input_set`/`_validate_mvg_manifest_decoupled`/`_compute_dependency_closure`）、`_mvg_manifest.py`（`manifest_sha256`/`recommend`/`_dedicated_integration_owner_task_ids`）、`update_mvg_baseline.py`（`apply_delta`）、`_b_route_commit.py`、`_b_route_commit_projection.py`、`_b_route_records.py` 与 `_planning_apply_journal.py`；发布 `stage="5"` 绑定与 `task-origins.v1.json` 并末推 `catalog.v1.json`，事件落 `logs/ci/b-route-stage5-obligations/<op>/events.jsonl`，并由 `_b_route_adoption_review.py` 策略锚定。详见[Stage-5 义务绑定 owner 说明](b-route-stage5-obligations.md)。

## B 路线 Chapter 5 同源核对与有效 Readiness owner

`scripts/python/reconcile_b_route_chapter5_readiness.py` 是 `dev_cli.py b-route-chapter5-readiness` 的直接入口；`_b_route_chapter5_readiness.py` 唯一拥有 B 路线 Chapter 5 同源语义核对、3A 只读证明复用、三类角色无自锁与合法 `planned` 校验、旧 `done` 重验标记（`requires_chapter6_reverification`）、P0/P1 底线与 `docs/technical-debt.md` P2..P4 记债、InputSet 冻结/抗时间戳伪造复验以及 `chapter5_semantic_reconciliation.py`（`load_task_readiness`/`validate_chapter5_evidence_freshness`）与 `refresh_chapter_knowledge.py`（`chapter5_closure_evidence`）桥接。复用 `_b_route_task_resolver.py`（`resolve_task_origin`）、`_b_route_input_set.py`（`guarded_input_set`/`resolve_input_set`/`_compute_dependency_closure`）、`_b_route_chapter4_binding.py`（`extract_stage4_semantics`）、`_b_route_stage5_obligations.py`（`extract_stage5_semantics`）、`_b_route_source_audit.py`（`verify_current_proof`）、`_b_route_sources.py`、`_b_route_records.py`、`_b_route_preflight.py`、`_chapter5_contract_bindings.py`、`_mvg_manifest.py` 与 `_b_route_codec.py`；产物落标准 `logs/ci/chapter5/reconciliation/task-<id>.json` 与 `logs/ci/chapter5/readiness/task-<id>.json`，恒定 `runtime_verified=false`/`default_b_enabled=false`，并由 `_b_route_adoption_review.py` 策略锚定。详见[Chapter 5 readiness owner 说明](b-route-chapter5-readiness.md)。

## B 路线 Chapter 6 统一实施门禁 owner

`scripts/python/check_b_route_chapter6_gate.py` 是 `dev_cli.py b-route-chapter6-gate` 的直接入口；`_b_route_chapter6_gate.py` 唯一拥有 Chapter 6 统一实施门禁（`evaluate_chapter6_gate`）、经密钥哈希与 OS 字节锁实测凭据验证的父子业务 scope 租约（`guarded_chapter6_execution`）、短锁状态写保护（`write_taskmaster_status_guarded`）、`test_refs` 写保护（`guard_task_test_refs_sync`）与观测事件落盘（`record_chapter6_gate_event`）。由 `dev_cli.py`、`dev_cli_builders.py`、`_mvg_obligations.py`、`run_single_task_chapter6_lane.py`、`update_task_test_refs_from_acceptance_refs.py`、`apply_chapter7_status_patch.py`、`run_single_task_light_lane.py` 以及 `scripts/sc/`（`check_tdd_execution_plan.py`、`llm_generate_tests_from_acceptance_refs.py`、`build/tdd.py`、`run_review_pipeline.py`、`llm_review_needs_fix_fast.py`、`_llm_review_engine.py`、`acceptance_check.py`、`test.py`）共同消费；复用 Story 3.3/3.5/3.6/3.7 与 `_b_route_operation_scope.py`/`_mvg_capability_checkpoint.py`/`_b_route_protection.py`，并由 `_b_route_adoption_review.py` 策略锚定。恒定 `runtime_verified=false`/`default_b_enabled=false`。详见[Chapter 6 统一实施门禁 owner 说明](b-route-chapter6-gate.md)。

## B 路线缺陷分类与归属阶段路由 owner

`scripts/python/check_b_route_defect_routing.py` 是 `dev_cli.py b-route-defect-routing` 的直接入口；`_b_route_defect_routing.py` 唯一拥有纯实现缺陷与定义/契约/所有权/交接/绑定/义务变更分类（`evaluate_defect_routing`）、反伪装拦截（弱化验收/Refs、自由 `N/A`、失败改 `done`、删测/Skip、削弱 MVG manifest）、Story 3.1/3.2 治理业务 delta 校验（`validate_repair_task_delta`、禁同义重复任务与旧 `done` 遮新义务）、跨目录复现定位/上游复用与诚实义务拆解（`build_chapter6_handoff_summary`）。由 `dev_cli.py`、`dev_cli_builders.py`、`resume_task.py`、`chapter6_route.py` 与 `run_single_task_chapter6_lane.py` 消费；复用 Story 3.1/3.2/3.5/3.8/3.9 与 `update_mvg_baseline.py`，默认零写盘且恒定 `runtime_verified=false`/`default_b_enabled=false`。详见[缺陷分类与归属阶段路由 owner 说明](b-route-defect-routing.md)。

## B 路线目标 slice Chapter 7 收口 owner

`scripts/python/check_b_route_chapter7_slice.py` 是 `dev_cli.py b-route-chapter7-slice` 的直接入口；`_b_route_chapter7_slice.py` 唯一拥有目标 Flow/slice UI 责任与合法非 UI 核对（`evaluate_chapter7_slice`）、Chapter 6 真实引擎输入证据按当前 `InputSet` 与测试身份复用、确定性 `.tscn`/C#/GD 接线与类型/生命周期检查（`inspect_scene_and_adapter_wiring`）、原生 `.tscn` 人工区保护、Story 3.10 缺口归属与 Story 3.1/3.2 只读治理 delta 候选以及四分可回溯交接。由 `dev_cli.py`、`dev_cli_builders.py`、`run_chapter7_ui_wiring.py`、`run_chapter7_backlog_gap.py` 消费，并与 `apply_chapter7_status_patch.py` 的 B 路线成熟 `done` 保护联动；默认零写盘、`global_knowledge_refresh="not_performed"` 且恒定 `runtime_verified=false`/`default_b_enabled=false`。详见[目标 slice Chapter 7 收口 owner 说明](b-route-chapter7-slice.md)。

## B 路线页面实施触发与全入口一致性 owner

`scripts/python/check_b_route_entrypoint_parity.py` 是 `dev_cli.py b-route-entrypoint-parity` 的直接入口；`_b_route_entrypoint_parity.py` 唯一拥有页面触发服务（`handle_page_b_route_trigger`，由 `_project_health_http.py` `POST /api/knowledge/b-route` 挂载）、运行与 MVG 先行门禁及联合业务 scope 租约（`enforce_runtime_task_gate`、`enforce_mvg_manifest_gate`、`acquire_runtime_scope_leases`，由 `project_health_runtime.py` 与 `_project_health_http.py` `run_mvg_manifest` 在快照或 Godot 启动前消费）、五入口归一化决策一致性校验（`evaluate_entrypoint_parity`）、Windows 并发与日志重放核验（`verify_completed_apply_status_preservation`、`verify_incomplete_apply_raw_preimage_guard`、`verify_projection_vs_irrelevant_change`、`verify_shared_task_union_scope_and_pending_guard`）与动态诚实 Epic 3→Epic 4 交接校验（`build_epic3_to_epic4_handoff`）。默认零写盘，确保 `preview`/`recommendation_only`/`workspace` 零推进发布指针，恒定 `flow_completed=false`/`runtime_verified=false`/`default_b_enabled=false`。详见[全入口一致性与 Epic3 交接 owner 说明](b-route-entrypoint-parity.md)。

## B 路线受治理完整传递影响闭包 owner

`scripts/python/compute_b_route_impact_closure.py` 是 `dev_cli.py b-route-impact-closure` 的直接入口；`_b_route_impact_closure.py` 唯一拥有受治理反向图构建（`build_governed_reverse_graph`）、环安全去重的完整传递影响闭包与保守扩大（`compute_impact_closure`）以及类型化输入身份的分区选择性复验（`revalidate_impact_proof`）。由 `dev_cli.py`、`dev_cli_builders.py` 消费，单测由 `run_gate_bundle.py` 与 `b-route-runtime-deterministic.yml` 纳入；默认零写盘，零修改 `tasks.json` 与发布指针，恒定 `impact_accounting_only=true`/`implementation_completed=false`/`runtime_verified=false`/`default_b_enabled=false`。详见[影响闭包 owner 说明](b-route-impact-closure.md)。

## B 路线可执行三类义务 VerificationScope owner

`scripts/python/build_b_route_verification_scope.py` 是 `dev_cli.py b-route-verification-scope` 的直接入口；`_b_route_verification_scope.py` 唯一拥有三类义务验证合同的构建（`build_verification_scope`）、辅助 schema 与 `scope_id` 校验（`validate_verification_scope`）以及按原请求重建的漂移失效复验（`revalidate_verification_scope`），消费 `_b_route_impact_closure.py`、`_b_route_input_set.py`、`_b_route_schema_resources.py`（`AUXILIARY` 中的 `verification-scope`）与 `_mvg_manifest.py`。由 `dev_cli.py`、`dev_cli_builders.py` 消费，单测由 `run_gate_bundle.py` 与 `b-route-runtime-deterministic.yml` 纳入；默认零写盘，零修改 `tasks.json` 与发布指针，恒定 `scope_authorizes_verification_only=true`/`task_completed=false`/`runtime_verified=false`/`default_b_enabled=false`。详见[VerificationScope owner 说明](b-route-verification-scope.md)。

## B 路线真实执行器消费 VerificationScope 与覆盖回执 owner

`scripts/python/_b_route_scope_runner.py` 唯一拥有 `run_mvg_acceptance.py` 在传入 `--verification-scope` 时的范围校验与前后漂移复验、短 metadata→业务 scope Windows `msvcrt` 租约（不长占全局 writer 锁）、隔离快照消费、`scoped`/`conservative_superset` 真实执行集选择、六类证据等级与静态 `.tscn`/适配器接线检查（`inspect_scoped_static_wiring`）、真实引擎输入与 `*ForTest` 后门核验（`inspect_gdunit_input_authenticity`）、持久与运行中确定性止损以及封存覆盖回执（`newrouge.b-route-execution-receipt.v1`）生成；与 `_mvg_execution.py`（逐测试 `command.json`/`console.log`/TRX/XML 证据）及 `dev_cli.py`/`dev_cli_builders.py`（`run-mvg-acceptance`）联动。单测 `test_b_route_scope_runner.py` 由 `run_gate_bundle.py` 与 `b-route-runtime-deterministic.yml` 纳入；协议夹具恒置 `runtime_verified=false`，零修改 Task 状态，恒定 `authorizes_task_status_write=false`/`task_completed=false`/`flow_completed=false`/`milestone_completed=false`/`default_b_enabled=false`。详见[范围执行器 owner 说明](b-route-scope-runner.md)。

## B 路线构建预热复用、共享测试证据去重与可变状态隔离 owner

`scripts/python/_b_route_evidence_reuse.py` 唯一拥有 `dotnet_build`/`godot_prewarm` 构建预热工件身份计算与复用评估（`compute_build_artifact_identity`/`evaluate_build_reuse`/`load_prior_build_record`）、同整合快照共享测试身份与跨运行复用核验（`compute_test_evidence_identity`/`evaluate_test_evidence_reuse`/`collect_requirement_route_coverage`，重验 `receipt_id` 封存与原始 `.trx`/`.xml` 并保留 `original_executed_at`）、逐测试独立 `isolated-user-data`/`isolated-temp` 隔离与快照只读防污染核验（`prepare_isolated_test_env`/`verify_post_test_isolation`）以及确定性 `event_id` 事件去重写入（`append_deduplicated_event`）；接入 `_b_route_scope_runner.py`、`run_mvg_acceptance.py`、`_mvg_execution.py` 与 `dev_cli_builders.py`（`--reuse-evidence-from`/`--reuse-build-from`/`--events-log`）。单测 `test_b_route_evidence_reuse.py` 由 `run_gate_bundle.py` 与 `b-route-runtime-deterministic.yml` 纳入；绝不新建第二证明或完成缓存，绝不把构建复用当测试通过或拿预算预留充省钱，绝不混用 Story 2.9 规划 adoption 回执，恒定 `build_reuse_implies_test_pass=false`/`manual_satisfied_by_machine_reuse=false`/`planning_adoption_interchangeable=false`/`speedup_or_cost_gate_enforced=false`/`reserved_budget_claimed_as_savings=false`。详见[构建与共享证据复用 owner 说明](b-route-evidence-reuse.md)。

## B 路线分层完成核对（Task / Flow / 累计 full-MVG / 非 Flow）owner

`scripts/python/check_b_route_completion_verdict.py` 是 `dev_cli.py b-route-completion-verdict` 的直接只读入口；`_b_route_completion_verdict.py` 唯一拥有分层完成核对服务（`evaluate_completion_verdict`，`newrouge.b-route-completion-verdict.v1`），并与适配后的 `scripts/python/milestone_incremental_handoff.py`（`build_task_handoff`/`validate_task_handoff`/`validate_milestone_regressions`/`validate_b_route_milestone_completion`）协同工作。分别核对单 Task 局部通过、目标 Flow 完成（实时复验 `VerificationScope`、`coverage-receipt.json` 封存与原始 `.trx`/`.xml`，严禁证据等级混代、协议夹具充真实运行或机器代人工，豁免专用集成 owner 自身先 `done`）、同 snapshot 累计 `full-MVG` 里程碑完成（禁跨 snapshot 拼接、禁部分冒充全量，合并旧 Flow A 阻断与范围外/迁入范围 Flow B 规则）以及合法非 Flow `other_verification` 完成；损坏/过期/空/跳测统一报六字段 `Diagnostic`，默认零写盘，零修改 `tasks.json`/`catalog.v1.json`/发布指针，`default_b_enabled=false`。单测 `test_b_route_completion_verdict.py` 由 `run_gate_bundle.py` 与 `b-route-runtime-deterministic.yml` 纳入。详见[分层完成核对 owner 说明](b-route-completion-verdict.md)。

## B 路线派生规划、实施与运行身份投影 owner

`scripts/python/query_b_route_knowledge_projection.py` 是 `dev_cli.py b-route-knowledge-projection` 的直接只读入口；`_b_route_knowledge_projection.py` 唯一拥有派生投影服务（`build_b_route_knowledge_projection`，`newrouge.b-route-knowledge-projection.v1`），并被 `_project_health_http.py`（`GET /api/knowledge/b-route-projection`）与 `project_health_knowledge.py`（附加 `b_route_identity`）复用；`_semantic_topology.py` 的工作区视图附加 `provenance_binding`，`_project_health_mvg_versions.py` 回链 `coverage-receipt.json` 且协议夹具永不为 `passed`，`_project_health_planning_http.py` 的 `mvg-clear` 附加 `formal_git_adoptions_preserved`。投影分离计划、实施、运行与六类证据等级，绑定快照身份与 `partial_planning`，零写来源、`tasks.json`、`catalog.v1.json` 与发布指针。单测 `test_b_route_knowledge_projection.py` 由 `run_gate_bundle.py` 与 `b-route-runtime-deterministic.yml` 纳入。详见[派生知识投影 owner 说明](b-route-knowledge-projection.md)。

## B 路线规划页面按真实阶段操作与恢复 owner

`scripts/python/query_b_route_planning_page.py` 是 `dev_cli.py b-route-planning-page` 的直接入口；`_b_route_planning_page.py` 唯一拥有规划页面共享服务（`inspect_planning_page_state`、`execute_planning_page_action`，`newrouge.b-route-planning-page.v1`），并被 `_project_health_http.py`（`GET`/`POST /api/knowledge/b-route-planning`）复用；前端 `project_health_planning.js`（`mountBRouteStagePanel`、`formatBRouteDiagnostic`）、`project_health_topology.html/js`、`project_health_scenes.html`、`project_health_mvg_versions.js` 与 `project_health_knowledge.js` 消费该服务。服务委托真实 3A/3B/3C/3.12 入口，不建第二状态机，`resume` 不重置预算，零写发布指针。单测 `test_b_route_planning_page.py` 与 `test_topology_frontend.py`（含 `test_b_route_planning_page_ui.cjs`）由 `run_gate_bundle.py` 与 `b-route-runtime-deterministic.yml` 纳入。详见[规划页面 owner 说明](b-route-planning-page.md)。

## B 路线可追溯过程观测与统一诊断 owner

`scripts/python/query_b_route_observability.py` 是 `dev_cli.py b-route-observability` 的直接只读入口；`_b_route_observability.py` 唯一拥有五维过程观测与统一诊断服务（`build_b_route_observability_report`、`write_observability_report`，`newrouge.b-route-observability.v1`），并被 `_project_health_http.py`（只读 `GET /api/knowledge/b-route-observability`，不取写锁）与 `project_health_planning.js`（`window.renderBRouteObservability` 及折叠只读区 `<details data-b-route-observability data-knowledge-readonly>`）消费；`_b_route_planning_page.py` 与 `query_b_route_planning_page.py` 可选支持 `--events-log` 经 `_b_route_evidence_reuse.append_deduplicated_event` 追加阶段事件。服务有界扫描 `logs/**`（禁对 `mvg-planning`/`capability-planning` 做 `rglob`），严格唯一计数、分列实测/暂停墙钟/预留/`unknown`、隔离三类复用不刷旧时间并守五类质量底线。单测 `test_b_route_observability.py` 与 `test_b_route_planning_page_ui.cjs` 由 `run_gate_bundle.py` 与 `b-route-runtime-deterministic.yml` 纳入。详见[过程观测 owner 说明](b-route-observability.md)。

## B 路线生产者消费者对齐与切换前只读审计 owner

`scripts/python/audit_b_route_consumer_alignment.py` 是 `dev_cli.py b-route-consumer-alignment` 的直接只读入口；`_b_route_consumer_alignment.py` 唯一拥有十组消费者逐项 AST/文件核对、五态版本合同与防降级活体探针、`AGENTS.md`/入口索引/owning 文档/受治理 Skill/ADR 与 `ADR-0038-semantic-delivery-topology.md`/`ADR-0038-mvg-candidate-admission.md` 完整文件名核验、空 `logs/` clean-clone 与检索排除及零私有 codec 扫描，以及可重建切换前覆盖报告服务（`audit_b_route_consumer_alignment`、`write_alignment_report`，`newrouge.b-route-consumer-alignment.v1`）。严格只读，拒绝切换/写入/发布/刷新标志，不改 `workflow.md`，按已提交 Story 5.8 受治理切换状态如实报告 `default_b_enabled`（`OP-b-route-default-switch-58` 提交后为 `true`，切换前为 `false`），恒定 `a_write_compatibility_retired=false`、`second_state_machine_created=false`。单测 `test_b_route_consumer_alignment.py` 由 `run_gate_bundle.py` 与 `b-route-runtime-deterministic.yml` 纳入。详见[消费者对齐与切换前审计 owner 说明](b-route-consumer-alignment.md)。

## B 路线 Windows 故障与共享变更端到端核对 owner

`scripts/python/verify_b_route_e2e_fault_matrix.py` 是 `dev_cli.py b-route-e2e-matrix` 的直接只读入口；`_b_route_e2e_fault_matrix.py` 唯一拥有 Story 4.10 端到端 Windows 故障注入与共享变更核对服务（`run_b_route_e2e_fault_matrix`、`validate_e2e_report_path`、`write_e2e_report`，`newrouge.b-route-e2e-fault-matrix.v1`）。在隔离临时 Windows 目录中运行真实 `msvcrt` 锁争用与 `taskkill /F /T` 释放、六阶段提交故障重启、共享 Task 多 scope 扩张与漂移/旧 pending/防绕过核对、Flow A/B 共享变更演进、共享测试隔离与异快照/伪证据拒收，以及规划页面/Knowledge 投影/过程观测一致性验证，并结合 Story 4.9 实时对齐审计生成 `epic5_handoff_readiness_report`。对目标仓库严格只读，`protocol_fixture_is_not_reward_gameplay_acceptance=true`，`runtime_verified`/`default_b_enabled`/`a_write_compatibility_retired` 恒定 `false`。单测 `test_b_route_e2e_fault_matrix.py` 由 `run_gate_bundle.py` 与 `b-route-runtime-deterministic.yml` 纳入。详见[Windows 故障与共享变更端到端核对 owner 说明](b-route-e2e-fault-matrix.md)。

## B 路线固定奖励真实变更与存量复用边界 owner

`scripts/python/inventory_b_route_reward_scope.py` 是 `dev_cli.py b-route-reward-scope` 的直接只读入口；`_b_route_reward_scope_inventory.py` 唯一拥有 Story 5.1 奖励真实生产缺口与存量复用边界盘点服务（`run_reward_scope_inventory`、`build_committed_baseline`、`validate_external_proposal`、`validate_scope_report_path`、`write_scope_report`，`newrouge.b-route-reward-scope-baseline.v1`）。只读核对累计来源集合、Taskmaster 三联、累计 MVG manifest、M1 Overlay、`Game.Core` BCL 契约与 `Game.Godot` 场景/脚本，验证 `docs/planning/b-route/reward-scope-baseline.v1.json` 确定性摘要，排他写入非保留 `logs/**` 报告，恒定零修改三联与玩法源码、`runtime_verified=false`、`default_b_enabled=false`。单测 `test_b_route_reward_scope_inventory.py` 由 `run_gate_bundle.py` 与 `b-route-runtime-deterministic.yml` 纳入。详见[奖励真实变更与复用边界 owner 说明](b-route-reward-scope-inventory.md)。

## B 路线无变更 Task 奖励规划正式采纳复验 owner

`scripts/python/verify_b_route_reward_no_task_adoption.py` 是 `dev_cli.py b-route-reward-adoption-verify` 的直接只读入口；`_b_route_reward_no_task_adoption.py` 唯一拥有 Story 5.2 无变更 Task 奖励规划正式采纳复验服务（`verify_reward_no_task_adoption`、`validate_adoption_report_path`、`write_adoption_report`，`newrouge.b-route-reward-no-task-adoption.v1`）。只读核对 3A 来源记账与独立审计、3B 单一 `combat-reward-return` 四部分语义准入、共享发布五件正式记录（`catalog`/`policy`/`task-origins`/`plan`/`commit`）、跨会话复验/重规划谱系/篡改漂移隔离探针、CLI/规划页/Knowledge 投影/过程观测三端一致及 Stage-3B 必需闭包正反例，排他写入非保留 `logs/**` 报告，恒定零修改三联与玩法源码、`readiness=false`、`runtime_verified=false`、`default_b_enabled=false`。单测 `test_b_route_reward_no_task_adoption.py` 由 `run_gate_bundle.py` 与 `b-route-runtime-deterministic.yml` 纳入。详见[奖励规划无任务采纳 owner 说明](b-route-reward-no-task-adoption.md)。

## B 路线奖励增量任务承接与实施绑定复验 owner

`scripts/python/verify_b_route_reward_incremental_binding.py` 是 `dev_cli.py b-route-reward-binding-verify` 的直接只读入口；`_b_route_reward_incremental_binding.py` 唯一拥有 Story 5.3 奖励增量任务承接与 Stage-4/5 实施绑定复验服务（`verify_reward_incremental_binding`、`validate_binding_report_path`、`write_binding_report`，`newrouge.b-route-reward-incremental-binding.v1`）。只读核对 133 存量任务与累计 MVG 基线保护、非四拆真实缺口 B 起源三联（`134` Producer/`135` Consumer）、前置无 Task 与成熟 Flow 增量双路径谱系、`extract_stage4_semantics` 生产边界与现有 M1 BCL-only 契约复用及 `Reward.tscn` 人工区、`extract_stage5_semantics`/Chapter 5 readiness/`b-route-chapter6-gate` 放行，以及重复 `noop` 保活状态、中断前像恢复与防直写 `tasks.json` 隔离探针，排他写入非保留 `logs/**` 报告，恒定 `runtime_verified=false`、`default_b_enabled=false`。单测 `test_b_route_reward_incremental_binding.py` 由 `run_gate_bundle.py` 与 `b-route-runtime-deterministic.yml` 纳入。详见[奖励增量任务与实施绑定 owner 说明](b-route-reward-incremental-binding.md)。

## B 路线奖励受控生产命令与只读状态边界核验 owner

`scripts/python/verify_b_route_reward_core_commands.py` 是 `dev_cli.py b-route-reward-core-verify` 的直接只读入口；`_b_route_reward_core_commands.py` 唯一拥有 Story 5.4 奖励受控生产命令与只读状态边界核验服务（`verify_reward_core_commands`、`validate_core_report_path`、`write_core_report`，`newrouge.b-route-reward-core-commands.v1`）。只读核对 Task `134` B 路线来源与 Stage-4 类型对齐、`Game.Core` 纯 BCL-only、`RewardPresentationSnapshot` `ReadOnlyCollection` 不可变封装、`RewardProductionCommandService`/`RewardProductionStateOwner` 零 `*ForTest`/零破坏性 `Cancel`、既有 M1 契约复用零无依据新 DTO、`RewardProductionCommandServiceTests.cs` 与稳定单测保留及 `Reward.tscn`/`RewardScene.gd`/`Main.gd` 留待 Story 5.5 交接边界，排他写入非保留 `logs/**` 报告，恒定 `local_command_scope_only=true`、`runtime_verified=false`、`flow_completed=false`、`default_b_enabled=false`。单测 `test_b_route_reward_core_commands.py` 由 `run_gate_bundle.py` 与 `b-route-runtime-deterministic.yml` 纳入。详见[奖励受控生产命令与只读状态 owner 说明](b-route-reward-core-commands.md)。

## B 路线原生 Reward 场景与 C# 薄适配核验 owner

`scripts/python/verify_b_route_reward_thin_adapter.py` 是 `dev_cli.py b-route-reward-adapter-verify` 的直接只读入口；`_b_route_reward_thin_adapter.py` 唯一拥有 Story 5.5 原生 Reward 场景与 C# 薄适配核验服务（`verify_reward_thin_adapter`、`validate_adapter_report_path`、`write_adapter_report`，`newrouge.b-route-reward-thin-adapter.v1`）。只读核对 Task `135`（`GM-0235`）B 路线来源与 Stage-4/5 绑定、独立原生 `Reward.tscn`（固定 `raw_digest` 与手工视觉区）、`RewardSceneThinAdapter`/`RewardProductionSessionBridge` 受控委托、生产 `RewardScene.gd`/`Main.gd` 零 `*ForTest` 与可变字典回调、`inspect_scene_and_adapter_wiring` 静态接线零告警、缺控件/错类型/`_ExitTree` fail-closed 守卫、四级证据分离、防重提守卫与 4 套 GdUnit4 套件完整性，排他写入非保留 `logs/**` 报告，恒定 `thin_adapter_scope_only=true`、`native_scene_manual_regions_preserved=true`、`runtime_verified=false`、`flow_completed=false`、`cumulative_milestone_completed=false`、`default_b_enabled=false`。单测 `test_b_route_reward_thin_adapter.py` 由 `run_gate_bundle.py` 与 `b-route-runtime-deterministic.yml` 纳入。详见[原生 Reward 场景与 C# 薄适配 owner 说明](b-route-reward-thin-adapter.md)。

## B 路线奖励重入与 Continue 边界恢复核验 owner

`scripts/python/verify_b_route_reward_continue_recovery.py` 是 `dev_cli.py b-route-reward-continue-verify` 的直接只读入口；`_b_route_reward_continue_recovery.py` 唯一拥有 Story 5.6 奖励重入与 Continue 边界恢复核验服务（`verify_reward_continue_recovery`、`validate_continue_report_path`、`write_continue_report`，`newrouge.b-route-reward-continue-recovery.v1`）。只读核对 Task `134`/`135` 来源与 ADR-0032 两边界单槽 `reward_lock:`/`reward_settled:` Continue 恢复、同会话重入与薄适配重建零重抽/零 RNG 漂移、已结算幂等路由与生产零 `*ForTest`/可变字典、`combat*` 初始态边界与原子 `.tmp` 写回、`Corrupt`/`VersionIncompatible`/`ValidationFailed` fail-closed 不覆写磁盘、双级证据分离与新增/既有 Offer/Save xUnit 与 GdUnit4 套件完整性，排他写入非保留 `logs/**` 报告，恒定 `continue_boundary_scope_only=true`、`mid_combat_autosave_added=false`、`runtime_verified=false`、`flow_completed=false`、`cumulative_milestone_completed=false`、`default_b_enabled=false`。单测 `test_b_route_reward_continue_recovery.py` 由 `run_gate_bundle.py` 与 `b-route-runtime-deterministic.yml` 纳入。详见[奖励重入与 Continue 边界恢复 owner 说明](b-route-reward-continue-recovery.md)。

## B 路线奖励 Windows 真实输入双路径取证核验 owner

`scripts/python/verify_b_route_reward_dual_path_evidence.py` 是 `dev_cli.py b-route-reward-dual-path-verify` 的直接只读入口；`_b_route_reward_dual_path_evidence.py` 唯一拥有 Story 5.7 奖励 Windows 真实输入双路径取证核验服务（`verify_reward_dual_path_evidence`、`validate_dual_path_report_path`、`write_dual_path_report`，`newrouge.b-route-reward-dual-path-verify.v1`）。只读核验已提交 `docs/planning/b-route/reward-dual-path-evidence.v1.json`、受封存追踪文件 SHA-256、Story 5.2 无 Task 3A/3B 正式采纳与 Story 5.3–5.7 成熟 Flow 增量承接双路径谱系（保单 Flow `FLOW-52ab5bfcaf7946d99fa3b303b262a8a8`/`combat-reward-return` 与存量 `[61,83,84,85,114,115,128]`）、`AC-BR-01..23` 逐项审计、7 维对照矩阵（区分三类稳定性与六级证据/输入分类且明确 Windows 不冒充 OS 鼠标）、人工 `manual:reward-visual-and-feel-signoff` 独立未完边界（`flow_completed=false`）、单奖励 Flow 不冒充累计 `full-MVG`（`cumulative_full_mvg_completed=false`），以及可选本地 `--scope-report`/`--receipt` 原始 `.trx`/`.xml` 与同快照一致性复验，排他写入非保留 `logs/**` 报告。单测 `test_b_route_reward_dual_path_evidence.py` 由 `run_gate_bundle.py` 与 `b-route-runtime-deterministic.yml` 纳入。详见[奖励 Windows 真实输入双路径取证 owner 说明](b-route-reward-dual-path-evidence.md)。

## B 路线新增需求默认入口切换与补偿演练 owner

`scripts/python/verify_b_route_default_switch.py` 是 `dev_cli.py b-route-default-switch-verify`（只读核验）与 `dev_cli.py b-route-default-switch`（受治理切换/演练）的直接入口；`_b_route_default_switch.py` 唯一拥有 Story 5.8 新增需求默认切 B 服务（`check_prerequisites`、`verify_frozen_a_and_b_origin_boundary`、`run_isolated_rehearsal`、`apply_default_switch`、`verify_default_switch`，辅助 schema `docs/planning/b-route/schemas/policy-switch-operation.schema.json`）。复验 Story 4.9/4.10/5.7 前置与冻结 A/B 来源边界，在隔离工作区完成绑定候选与合同版本的切换/补偿演练，经共享 journal/receipt/`catalog.v1.json` 提交 `OP-b-route-default-switch-58`（`policy.v1.json` `policy_revision: 2`、`default_route: "B"`、`a_write_allowed: true`），核验切换后全入口拒绝未纳管新任务（`route_required: "B"`）、冲突与后编辑守卫以及文档/Skill 一致性，恒定 `a_write_compatibility_retired=false`/`runtime_verified=false`/`whole_game_accepted=false`。单测 `test_b_route_default_switch.py` 由 `run_gate_bundle.py` 与 `b-route-runtime-deterministic.yml` 纳入。详见[新增需求默认切 B owner 说明](b-route-default-switch.md)。

## B 路线只读统一 A 退出资格门禁 owner

`scripts/python/check_b_route_a_exit_gate.py` 是 `dev_cli.py b-route-a-exit-gate` 的直接只读入口；`_b_route_a_exit_gate.py` 唯一拥有 Story 5.9 统一 A 退出资格门禁服务（`evaluate_a_exit_eligibility`、`validate_gate_report_path`、`write_gate_report`，`newrouge.b-route-a-exit-gate.v1`）。只读交叉核对 Taskmaster 三联、`policy.frozen_a_refs`、`task-origins.v1.json`、`catalog.v1.json`、活跃 pending 操作与 Story 4.9 消费者对齐，逐项划分 `governed_migrated_to_b`/`completed_with_proven_exit_closure`/`active_a_blocking_exit`/`unknown_or_unproven`，准确区分 `allowed`/`blocked`/`unknown`/`stale` 并绑定当前 `authority_digest` 供 Story 5.10 应用边界带 `prior_eligibility` 与 `require_scope_leases=True` 复用；防绕过拒绝旧 `done` 单独清责、删任务、删 trace 与未知/损坏依据，真实仓库诚实报告 `133` 存量冻结 A 阻断并交接 Story 5.10，恒定 `is_revocation_receipt=false`/`actual_revocation_executed=false`/`code_cleanup_proven=false`/`a_write_compatibility_retired=false`/`runtime_verified=false`。单测 `test_b_route_a_exit_gate.py` 由 `run_gate_bundle.py` 与 `b-route-runtime-deterministic.yml` 纳入。详见[A 退出资格门禁 owner 说明](b-route-a-exit-gate.md)。

## B 路线条件成熟后受治理 A 写入撤权与有界阻断 owner

`scripts/python/revoke_b_route_a_compatibility.py` 是 `dev_cli.py b-route-a-revocation` 的直接入口；`_b_route_a_revocation.py` 唯一拥有 Story 5.10 条件撤权、有界阻断与完成三要件服务（`inspect_a_revocation`、`verify_bounded_block`、`apply_a_revocation`、`recover_a_revocation`、`verify_post_revocation_enforcement`、`evaluate_story_5_10_completion`，辅助 schema `docs/planning/b-route/schemas/a-revocation-operation.schema.json`）。在实际撤权边界实时复验 Story 5.9 门禁并持有共享 `policy:default` 业务租约：在 `allowed` 隔离夹具经共享 journal/最小回执/`catalog.v1.json` 发布 `a_write_allowed: false` 并核验全写入口拒 A 写、历史只读与中断/后编辑恢复（journal 绝不删源码，策略补偿不宣称恢复源码）；在真实 `newrouge` 诚实保持有界阻断与 `a_write_compatibility_retired=false`/`5-10: blocked`，三要件缺一即未完成。单测 `test_b_route_a_revocation.py` 由 `run_gate_bundle.py` 与 `b-route-runtime-deterministic.yml` 纳入。详见[A 写入撤权与有界阻断 owner 说明](b-route-a-revocation.md)。

## B 路线补偿回退反例与诚实迁移收口 owner

`scripts/python/verify_b_route_migration_closeout.py` 是 `dev_cli.py b-route-migration-closeout` 的直接只读入口；`_b_route_migration_closeout.py` 唯一拥有 Story 5.11 补偿回退反例、合同精确失效与诚实迁移收口服务（`verify_compensation_preservation_counterexamples`、`verify_compensation_fault_and_conflict_guards`、`verify_selective_invalidation_and_reuse`、`build_migration_closeout_summary`、`verify_migration_closeout`、`validate_closeout_report_path`、`write_closeout_report`，输出 `newrouge.b-route-migration-closeout.v1` 与确定性摘要 `docs/planning/b-route/migration-closeout.v1.json`）。在隔离工作区演练策略切换与绑定补偿回退正反例（保护后编辑、Task 状态与 B 来源，阻断旧 `before` 覆写与 B 降回 A，覆盖 `noop=true`、`msvcrt` 锁争用、中断、损坏字节、同 ID 异内容及精确失效/同快照复用/反跨快照拼凑），并只读对账 Stories 4.9/4.10/5.1–5.10，诚实保留 `5-10: blocked`、`a_write_revoked=false`、`reward_flow_completed=false` 与 `epic-5: in-progress`，排他写入非保留 `logs/**` 报告。单测 `test_b_route_migration_closeout.py` 由 `run_gate_bundle.py` 与 `b-route-runtime-deterministic.yml` 纳入。详见[迁移收口与补偿反例 owner 说明](b-route-migration-closeout.md)。
