---
name: workflow-chapter7-ui-wiring-closure
description: Run the fixed Chapter 7 UI wiring closure workflow from workflow.md. Use when a business repo needs UI/GDD closure after Chapter 6, chapter7 profile overrides, UI wiring GDD generation, candidate sidecars, artifact manifests, hard gates, task generation, or idempotent Chapter 7 readiness checks.
---

# Workflow Chapter 7 UI Wiring Closure

## Role

Operate Chapter 7 from `workflow.md` idempotently for a business repository that is a sibling of the template repository.

## Operating Contract

- Treat `workflow.md` as the normative workflow source.
- Treat business-repo logs as empirical evidence, not policy overrides.
- Use Python with UTF-8 for documentation reads and writes.
- Keep generated code, scripts, tests, comments, and log messages in English.
- Do not modify the business repo unless the user explicitly asks for that change.
- Do not rerun expensive steps before reading existing recovery artifacts.

## Repository Layout

Template and business repositories are siblings under one parent directory, for example `<parent>/godotgame`, `<parent>/<business-repo-a>`, and `<parent>/<business-repo-b>`.

## Purpose

Use this skill to convert completed domain and gameplay capabilities into player-facing UI wiring and governed Chapter 7 artifacts.

## Default Lane

Start with self-check, then write-doc, then create-tasks only after the candidate sidecar and artifact manifest are valid.

## Primary Command Or Action

- Legacy / full-repo self-check: `py -3 scripts/python/dev_cli.py run-chapter7-ui-wiring --delivery-profile <profile> --self-check`
- B-route target-slice read-only UI closure (zero-write default, no whole-game wait, no global Knowledge refresh): `py -3 -B scripts/python/dev_cli.py b-route-chapter7-slice [--flow-id <flow-id>] [--slice <bucket>] [--task-id <id>] [--root <root>] [--profile <json>] [--evidence-dir <dir>] [--ui-evidence <json>] [--gap-input <json>] [--operation <op>] [--report <logs/ci/.../*.json>]`
- Target-slice Chapter 7 orchestrator / backlog-gap options: pass `--slice <bucket>` (repeatable) and/or `--flow-id <flow-id>` (plus `--chapter7-profile-path <path>` and `--ui-evidence <json>` on `run-chapter7-backlog-gap`) to `dev_cli.py run-chapter7-ui-wiring` and `dev_cli.py run-chapter7-backlog-gap` (on active B-route repos, `--create-tasks` emits a read-only Story 3.1/3.2 governed delta candidate with `operations` instead of writing `.taskmaster/tasks/*.json`, and `dev_cli.py apply-chapter7-status-patch --patch <path> [--repo-root <root>]` preserves mature `done` status across all triplet views). See `docs/workflows/b-route-chapter7-slice.md`.

## Evidence Rule

Chapter 7 currently has little or no business-repo runtime history. Use workflow.md, chapter7-profile.json, the profile guide, and generated manifests as the stable source until real logs exist.

## Required Reading

1. Read the relevant Chapter 7 section in the template repo `workflow.md`.
2. Optionally read `references/business-repos/<repo>.md` only as empirical validation evidence when the target business repo has a generated reference.
3. If that optional evidence file is missing or stale, run `py -3 scripts/python/update_workflow_chapter_skills.py <repo>` from the template repo.

## Idempotent Procedure

1. Confirm Chapter 6 has no unrecorded P0/P1 Needs Fix.
2. Confirm real task triplet files exist before treating the Chapter 7 gate as complete.
3. Use a Chapter 7 profile override for policy-level business repo differences instead of forking scripts.
4. Run self-check before write-doc.
5. Validate UI GDD, candidates, artifact manifest, and hard gate outputs before task creation.
6. Stop when backlog-gap evidence says candidate tasks are already covered.

## Stop-Loss Signals

- Existing `forbidden_commands` blocks the command about to be run.
- `artifact_integrity`, `planned_only_incomplete`, or planned-only run type appears in recovery evidence.
- Route evidence recommends inspect-first, record-residual, fix-deterministic, repo-noise-stop, or pause.
- The same deterministic failure fingerprint appears repeatedly.
- The next action would duplicate work already covered by task, overlay, candidate, or manifest evidence.

## Business Evidence References

Generated evidence may live under `references/business-repos/<repo>.md`. These files are optional regression evidence from known business repositories; they must not define production generation rules.

## Maintenance

Refresh optional evidence after new business-repo logs are generated:

```powershell
py -3 scripts/python/update_workflow_chapter_skills.py <business-repo>
py -3 scripts/python/update_workflow_chapter_skills.py <business-repo-a>,<business-repo-b>
```

## B 路线验证、缺陷路由与完成裁决边界（Epic 5 Story 5.8 已切新增需求默认走 B，冻结存量 A 有界保留）

- Chapter 7 目标 slice 收口（`py -3 -B scripts/python/dev_cli.py b-route-chapter7-slice`、`docs/workflows/b-route-chapter7-slice.md`）共用实时 Chapter 6 门禁（`py -3 -B scripts/python/dev_cli.py b-route-chapter6-gate`、`docs/workflows/b-route-chapter6-gate.md`）、恢复边界（`docs/workflows/b-route-chapter6-recovery.md`）与缺陷返回阶段路由（`py -3 -B scripts/python/dev_cli.py b-route-defect-routing`、`docs/workflows/b-route-defect-routing.md`）。Story 5.8 经 `OP-b-route-default-switch-58` 切换后新增需求默认走 B，存量冻结 A 仍有界保留（`a_write_compatibility_retired=false`）。持久化 journal 恢复严格区分于模型 resume，Stage 3A/3B/3C 规划严格区分于 Chapter 4–7 实施与 UI 收口。
- 端到端 UI 与 Flow 验证消费已封存 `VerificationScope`（`py -3 -B scripts/python/dev_cli.py b-route-verification-scope`、`docs/workflows/b-route-verification-scope.md`），经 `py -3 -B scripts/python/dev_cli.py run-mvg-acceptance --verification-scope <scope.json>`（`docs/workflows/b-route-scope-runner.md`、`docs/workflows/b-route-evidence-reuse.md`）执行，再经 `py -3 -B scripts/python/dev_cli.py b-route-completion-verdict`（`docs/workflows/b-route-completion-verdict.md`）分别裁决 Task 局部、目标 Flow 与累计 `full-MVG` 里程碑完成。Chapter 7 slice 收口绝不触发全局 Knowledge 刷新，绝不将 `workspace_preview`/`workspace` 状态发布至 `knowledge/indexes/current.json`、`last-known-good.json` 或 `refs/heads/main`，且不授予 `runtime_verified=true` 或整游戏已验收声明。
