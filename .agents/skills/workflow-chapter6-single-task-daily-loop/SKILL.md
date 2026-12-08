---
name: workflow-chapter6-single-task-daily-loop
description: Run the fixed Chapter 6 single-task daily loop from workflow.md. Use when a business repo needs resume-task, chapter6-route, TDD red/green/refactor, 6.7 review pipeline, 6.8 Needs Fix cleanup, 6.9 repository validation, stop-loss, rerun guard, or idempotent recovery from Chapter 6 logs.
---

# Workflow Chapter 6 Single Task Daily Loop

## Role

Operate Chapter 6 from `workflow.md` idempotently for a business repository that is a sibling of the template repository.

## Operating Contract

- Treat `workflow.md` as the normative workflow source.
- Treat business-repo logs as empirical evidence, not policy overrides.
- Use Python with UTF-8 for documentation reads and writes.
- Keep generated code, scripts, tests, comments, and log messages in English.
- Do not modify the business repo unless the user explicitly asks for that change.
- Do not rerun expensive steps before reading existing recovery artifacts.
- Chapter 6 may query bounded Knowledge only before RED; a frozen context must not silently widen during RED/GREEN/REFACTOR.
- Chapter 6 is not a global Knowledge producer. Execution, recovery, 6.7, 6.8, and 6.9 must not refresh Project Health, rebuild catalogs, or publish KCP as side effects.

## Repository Layout

Template and business repositories are siblings under one parent directory, for example `<parent>/godotgame`, `<parent>/<business-repo-a>`, and `<parent>/<business-repo-b>`.

## Purpose

Use this skill to drive one task through implementation, review, repair, and repository validation.

## Default Lane

Use the top-level Chapter 6 orchestrator unless active-task or chapter6-route already recommends a narrower recovery command.

## Primary Command Or Action

`py -3 scripts/python/dev_cli.py run-single-task-chapter6 --task-id <id> --godot-bin "$env:GODOT_BIN" --delivery-profile <profile>`

## Evidence Rule

Start recovery with the compact `resume-task --recommendation-only` and `chapter6-route --recommendation-only` projections. Both `--recommendation-only` entrypoints are strictly read-only (zero disk writes: never repairing active-task sidecars, never writing `docs/technical-debt.md`, and never writing summary files) and revalidate live B-route InputSet, Chapter 5 readiness, Stage-5 obligations, pending/post-edit journals, Story 2.9 epoch/reopen revocations, and real-time Task/dependency eligibility before returning any recommendation. Never trust cached `ready`/`ok` flags in `summary.json`, `latest.json`, or `active-task` to bypass live revalidation. Expand only the artifacts needed for the selected decision: open summary/repair/review sidecars when their fields are insufficient, and read `run-events.jsonl` only when event ordering or turn history matters. Historical logs are evidence, not current instructions.

A `logs/ci/knowledge-context/**` file is a separate shadow routing artifact. It is not part of `summary.json`, `execution-context.json`, `latest.json`, or the review sidecar protocol. Deleting `active-task` or `latest.json`, opening a new `run_id`, switching entrypoints, or rebuilding Knowledge never clears durable `rerun_guard`, stop-loss, failure budgets, or Story 2.9 epoch/reopen revocations.

## Required Reading

1. Read the relevant Chapter 6 section in the template repo `workflow.md`.
2. Read `docs/workflows/knowledge-context-shadow.md` before using the optional pre-RED knowledge preflight.
3. Optionally read `references/business-repos/<repo>.md` only as empirical validation evidence when the target business repo has a generated reference.
4. If that optional evidence file is missing or stale, run `py -3 scripts/python/update_workflow_chapter_skills.py <repo>` from the template repo.

## Idempotent Procedure

1. Read active-task first when a task id exists.
2. Run resume-task and chapter6-route recommendation-only before expensive reruns.
3. After route recovery and before RED, optionally run the Chapter 6 shadow knowledge preflight from `docs/workflows/knowledge-context-shadow.md`. If it returns `fallback_required`, continue from direct authoritative sources. Do not issue another semantic Locator query during the same RED/GREEN/REFACTOR sequence.
4. Use the TDD order 6.3, 6.4, 6.5, 6.6 before 6.7 unless recovery evidence says otherwise.
5. Run 6.7 only when deterministic evidence is stale or required by changed implementation, tests, contracts, scripts, or runtime assets.
6. Run 6.8 only when route evidence says Needs Fix cleanup is the right lane.
7. Run 6.9 repository validation before commit or PR closure with `py -3 scripts/python/dev_cli.py run-local-hard-checks --skip-project-health ...`. The Chapter 6 path must never run Project Health scan, global Knowledge rebuild, or publication as an implicit side effect.

## Stop-Loss Signals

- Existing `forbidden_commands` blocks the command about to be run.
- `artifact_integrity`, `planned_only_incomplete`, or planned-only run type appears in recovery evidence.
- Route evidence recommends inspect-first, record-residual, fix-deterministic, repo-noise-stop, or pause.
- The same deterministic failure fingerprint appears repeatedly.
- The next action would duplicate work already covered by task, overlay, candidate, or manifest evidence.
- A task scope change would require a new knowledge query after RED; stop and create a new explicit preflight/context revision instead of widening context invisibly.

## Business Evidence References

Generated evidence may live under `references/business-repos/<repo>.md`. These files are optional regression evidence from known business repositories; they must not define production generation rules.

## Maintenance

Refresh optional evidence after new business-repo logs are generated:

```powershell
py -3 scripts/python/update_workflow_chapter_skills.py <business-repo>
py -3 scripts/python/update_workflow_chapter_skills.py <business-repo-a>,<business-repo-b>
```

## Milestone incremental consumption

- Chapter 6 remains task-local. When a milestone handoff exists, pass it through `--milestone-handoff` and consume only its task-owned behavior, authorities and regression obligations.
- For declared MVG regression IDs, pass `--milestone-regression-summary <path>` through `dev-cli run-single-task-chapter6` or the underlying lane. Evidence must cover the current HEAD and exact manifest; a dirty current worktree blocks consumption. Commit changes and rerun acceptance before completion.
- A stale readiness binding, unresolved change, or task mismatch blocks before RED.
- If task/contract scope changes during implementation, stop and regenerate Chapter 5 readiness/handoff instead of widening the current RED/GREEN context.
- Task-local success is not milestone acceptance; cumulative MVG closure remains a separate same-revision run.
- Page triggers (`POST /api/knowledge/b-route`, `project_health_runtime.py`, and `/api/knowledge/mvg-run`) must enforce the exact same live Chapter 6 gate, dynamic `InputSet`, eligibility, and business-scope leases as `cli`/`direct`/`resume`/`route`; `preview` and `workspace` triggers must never advance `current.json`, `last-known-good.json`, `latest.json`, or `refs/heads/main`. Verify five-entrypoint parity and Epic 3 -> Epic 4 handoff via `py -3 -B scripts/python/dev_cli.py b-route-entrypoint-parity` (`docs/workflows/b-route-entrypoint-parity.md`).

## B 路线门禁、恢复、缺陷路由与完成裁决边界（Epic 5 Story 5.8 已切新增需求默认走 B，冻结存量 A 有界保留）

- 统一实施门禁（CLI、直接通道、`_mvg_obligations.py` 与页面触发共用）：`py -3 -B scripts/python/dev_cli.py b-route-chapter6-gate`（`docs/workflows/b-route-chapter6-gate.md`）配合实时恢复/路由重验（`docs/workflows/b-route-chapter6-recovery.md`）与缺陷分类路由 `py -3 -B scripts/python/dev_cli.py b-route-defect-routing`（`docs/workflows/b-route-defect-routing.md`）。Story 5.8 经 `OP-b-route-default-switch-58` 切换后新增需求全入口默认走 B 且缺证拒绝，冻结存量 A 仅在 `allowed_a_operations` 边界内运行（`a_write_compatibility_retired=false`）。Stage 3A/3B/3C 规划与 Chapter 4–7 实施严格分离，模型 resume 绝不旁路持久化 journal 恢复与后编辑保留。
- 范围验证与证据复用：经 `py -3 -B scripts/python/dev_cli.py b-route-verification-scope`（`docs/workflows/b-route-verification-scope.md`）合成三类义务 `VerificationScope`，由 `py -3 -B scripts/python/dev_cli.py run-mvg-acceptance --verification-scope <scope.json>`（`docs/workflows/b-route-scope-runner.md`、`docs/workflows/b-route-evidence-reuse.md`）执行，再经 `py -3 -B scripts/python/dev_cli.py b-route-completion-verdict`（`docs/workflows/b-route-completion-verdict.md`）分别核对 Task 局部、目标 Flow、累计 `full-MVG` 里程碑与合法非 Flow 完成。Task 局部通过绝不等同于 Flow 或累计里程碑完成，`workspace_preview`/`workspace` 运行绝不推进 `main`，且门禁本身不授予 `runtime_verified=true`。
