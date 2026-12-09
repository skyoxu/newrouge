---
name: workflow-chapter4-overlays-contracts-baseline
description: Run the fixed Chapter 4 overlays and contracts baseline workflow from workflow.md. Use when a business repo needs overlay skeleton generation after a valid triplet baseline, overlay refs freezing, contract skeleton creation or adjustment, contract baseline validation, or idempotent overlay/contract recovery before Chapter 5 and Chapter 6.
---

# Workflow Chapter 4 Overlays And Contracts Baseline

## Role

Operate Chapter 4 from `workflow.md` idempotently for a business repository that is a sibling of the template repository.

## Operating Contract

- Treat `workflow.md` as the normative workflow source.
- Treat business-repo logs as empirical evidence, not policy overrides.
- Use Python with UTF-8 for documentation reads and writes.
- Keep generated code, scripts, tests, comments, and log messages in English.
- Do not modify the business repo unless the user explicitly asks for that change.
- Do not rerun expensive steps before reading existing recovery artifacts.
- During Knowledge Control Plane migration, knowledge lookup is shadow-only: candidates must be re-read from source and never count as architecture/contract authority by themselves.

## Repository Layout

Template and business repositories are siblings under one parent directory, for example `<parent>/godotgame`, `<parent>/<business-repo-a>`, and `<parent>/<business-repo-b>`.

## Purpose

Use this skill to establish overlay skeletons, freeze task overlay refs, and validate Game.Core contract baselines after the task triplet is valid.

## Default Lane

Enter Chapter 4 only after the Chapter 3 triplet baseline is clean. Use batch dry-run, batch simulate, outlier single-page repair, then limited apply; never start with full apply.

## Primary Command Or Action

`py -3 scripts/python/sync_task_overlay_refs.py --prd-id <PRD-ID> --write && py -3 scripts/python/validate_overlay_execution.py --prd-id <PRD-ID> --strict-refs`

## Evidence Rule

Chapter 4 depends on real overlay and contract files. Use business-repo overlays and Game.Core/Contracts as structural evidence, but keep workflow.md as the execution policy source.

A `logs/ci/knowledge-context/**` shadow bundle is optional routing evidence only. It is not part of the overlay/contract SSoT.

## Required Reading

1. Read the relevant Chapter 4 section in the template repo `workflow.md`.
2. Read `docs/workflows/knowledge-context-shadow.md` before using the optional Knowledge Locator shadow preflight.
3. Optionally read `references/business-repos/<repo>.md` only as empirical validation evidence when the target business repo has a generated reference.
4. If that optional evidence file is missing or stale, run `py -3 scripts/python/update_workflow_chapter_skills.py <repo>` from the template repo.

## Idempotent Procedure

1. Confirm the Chapter 3.8 triplet baseline is clean before generating overlays.
2. Before the first overlay/contract write, optionally run the Chapter 4 shadow knowledge preflight from `docs/workflows/knowledge-context-shadow.md`. If it returns `fallback_required`, continue with the direct authoritative sources; do not block Chapter 4 on the shadow layer.
3. Generate overlay skeletons through batch dry-run, batch simulate, single-page repair for outliers, and limited apply.
   - Inspect the generated pages and semantic refs; `similarity_ratio` is diagnostic only, never an apply threshold.
   - Bind the inspected simulation's directory using `--candidate-from` when applying. Read `candidate_bundle_path` / `candidate_manifest_path` from that run's summary; do not choose a directory by modification time.
   - Apply promotes the saved candidate without another model call. If `candidate_apply_blocked` reports stale/missing evidence, simulate and inspect the affected pages again before applying.
   - After outlier repair, apply the repaired page from its single-page run and other pages from their inspected batch. Do not silently substitute a newer uninspected candidate.
4. Do not perform full apply in the first overlay pass, and do not mix acceptance rewrites into overlay generation.
5. Freeze overlay refs with sync_task_overlay_refs and validate_overlay_execution, then rerun task refs and triplet validators.
6. Create or adjust contract skeletons under Game.Core/Contracts only, using the workflow contract templates.
7. Validate contract baseline with validate_contracts, check_domain_contracts, and Game.Core.Tests before leaving Chapter 4.

## Stop-Loss Signals

- Existing `forbidden_commands` blocks the command about to be run.
- `artifact_integrity`, `planned_only_incomplete`, or planned-only run type appears in recovery evidence.
- Route evidence recommends inspect-first, record-residual, fix-deterministic, repo-noise-stop, or pause.
- The same deterministic failure fingerprint appears repeatedly.
- The next action would duplicate work already covered by task, overlay, candidate, or manifest evidence.
- A shadow knowledge candidate conflicts with direct repository authority; direct source wins and the shadow result must be treated as stale/invalid.

## Business Evidence References

Generated evidence may live under `references/business-repos/<repo>.md`. These files are optional regression evidence from known business repositories; they must not define production generation rules.

## Maintenance

Refresh optional evidence after new business-repo logs are generated:

```powershell
py -3 scripts/python/update_workflow_chapter_skills.py <business-repo>
py -3 scripts/python/update_workflow_chapter_skills.py <business-repo-a>,<business-repo-b>
```

## Milestone incremental scope

- Existing Overlay pages are patched, not regenerated as sparse replacements. Merge Task coverage and simple bullets by default; destructive removal/replacement must be explicit and old-content/hash guarded.
- Per-page generation reads complete primary/companion sources and the current page. If the combined source context exceeds 180000 characters, narrow the selected page/source scope before model execution; do not proceed with truncated requirements.
- Restrict `sync_task_overlay_refs.py` to the affected task ids. `--skip-done` is not an impact-analysis substitute.
- Shared contract changes must name producer/consumer impact and an implementation owner before Chapter 6.

## B 路线 Stage-4 绑定边界（Epic 5 Story 5.8 已切新增需求默认走 B，冻结存量 A 有界保留）

- 统一 Task 来源解析（纯只读零落盘）：`py -3 -B scripts/python/dev_cli.py b-route-task-origin --task-id <id>`（`docs/workflows/b-route-task-origin-resolution.md`）按实时 `policy.v1.json`（Story 5.8 经 `OP-b-route-default-switch-58` 已将新增需求 `default_route` 切为 `"B"`，冻结存量 A 仍保持 `a_write_allowed: true`、`a_write_compatibility_retired=false`）将任务归类为 `B`、有界冻结 `A`、`explicit_not_enabled_a` 或 `blocked`，并汇总共享 Task 的适用计划集合与 `applicable_set_digest`。
- Stage-4 绑定细化：`py -3 -B scripts/python/dev_cli.py b-route-chapter4-binding`（`docs/workflows/b-route-chapter4-binding.md`）在 3C 编译后细化生产契约与四部分定义（`domain_rules`、`csharp_adapter`、`binding`、`scene`），保持 3A/3B/3C 规划阶段与 Chapter 4–7 绑定实施阶段边界清晰。
- journal 恢复（`public-sync-journal` 原始字节与后编辑保留）严格区分于模型 resume；Task 局部绑定不等同于 Flow 完成或累计 `full-MVG` 里程碑完成；`workspace_preview`/`attempt`/`stable`/`stabilized` 绝不推进 `knowledge/indexes/current.json`、`last-known-good.json` 或 `refs/heads/main`；已采纳 ADR（`docs/adr/ADR-0038-semantic-delivery-topology.md`、`docs/adr/ADR-0038-mvg-candidate-admission.md`、`docs/adr/ADR-0040-b-route-stages-authority-and-activation.md`）与 `Proposed` ADR 严格分离；Stage-4 绑定不授予 `runtime_verified=true` 或 A 退役。
