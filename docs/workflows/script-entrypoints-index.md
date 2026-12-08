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
- `scripts/python/check_code_size_ratchet.py`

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
- `scripts/python/check_code_size_ratchet.py`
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

## Full Inventory & Reverse Dependency Reference

The complete per-script dependency inventory (`## Full Inventory`) and reverse dependency lookup (`## Reverse Dependency Index`) were moved verbatim to [script-entrypoints-full-inventory.md](script-entrypoints-full-inventory.md) to keep this index concise while preserving all primary entrypoints, family groupings, and B-route owner anchors below.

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
