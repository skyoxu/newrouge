---
title: 'Story 5.11：以补偿回退反例收口迁移与完成声明'
type: 'feature'
created: '2026-12-01'
status: 'done'
review_loop_iteration: 1
baseline_commit: 'be7fe11c128cf6fe197a949b3373aba1444caee9'
story_key: '5-11-以补偿回退反例收口迁移与完成声明'
context:
  - '{project-root}/AGENTS.md'
  - '{project-root}/_bmad-output/implementation-artifacts/b-route/epic-5-context.md'
  - '{project-root}/_bmad-output/implementation-artifacts/b-route/spec-5-10-conditional-a-revocation-and-bounded-block.md'
  - '{project-root}/docs/adr/ADR-0040-b-route-stages-authority-and-activation.md'
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** 5.7 双路径取证、5.8 默认切 B、5.9 退出门禁与 5.10 有界阻断已就绪，需以切换/绑定补偿回退反例验证后编辑、Task 进度与 B 来源保护，并产出诚实的迁移收口声明。
**Approach:** 构建 `_b_route_migration_closeout.py` 与 `b-route-migration-closeout`，在隔离工作区演练切换/绑定补偿回退正反例及按合同精确失效与复用，核对真实仓库 5.7–5.10 全链路交接并输出版本化 `migration-closeout.v1.json`，如实保留 `5-10: blocked` 与 `epic-5: in-progress`。

## Boundaries & Constraints

**Always:** 审阅切换/绑定补偿 operation 时绑定当前前像、原副作用与适用 scope，保留历史、最新 Task 进度与后编辑及 B 来源，绝不把旧 `before` 覆盖新内容，绝不用旧默认开关把已归 B 对象降回 A（B 依据不足须阻断而非偷偷走 legacy）；补偿遇到锁占用、中断、损坏证据或同 ID 异内容时与原提交同等严格核对 journal/receipt/`catalog` 及 authority，同内容 `no-op`、冲突保全部证据且不擦除原审计或重置候选预算/epoch/reopen；补偿后重读 Task/Flow/milestone/页面时按各自合同精确使受影响绑定/readiness/运行证据失效并复用未受影响有效结果，禁跨快照拼凑或以单 Flow 冒充累计 `full-MVG`；最终迁移交接逐项引用默认 B 已切换（5.8）、A 退出门禁可用但实际撤权与代码清理未完成（5.9/5.10 `blocked`）、历史读取有效、奖励双路径已验及人工/累计未完责任（5.7）、Windows/Godot/C# 与 `AC-BR-01..23` 及耗时/调用/复用/返工/`unknown` 账单，保持 `epic-5: in-progress`。
**Ask First:** 宣称 Epic 5 整体全部 `done`、直接还原真实仓库已提交策略或隐瞒未完 A 退出责任。
**Never:** 用旧 `before` 覆盖后编辑；把 B 对象降级回 A；宣称 A 已退役或整游戏已验收；设提速/省钱门槛。

## I/O & Edge-Case Matrix

| Scenario | Input | Expected | Error |
|---|---|---|---|
| COMPENSATE_PRESERVE | 含后编辑、新 Task 状态与 B 对象的隔离区跑切换/绑定补偿 | 绑定当前前像保后编辑与 B 来源，缺 B 依据阻断不走 legacy | 旧 `before` 覆盖后编辑或 B 降回 A 阻断 |
| FAULT_AND_CONFLICT | 补偿遇锁占用、中断、损坏证据或同 ID 异内容 | 完整匹配 `no-op`，冲突阻断保原审计与候选预算/epoch | 擦除审计、重置预算或伪造运行通过阻断 |
| SELECTIVE_INVALIDATION | 补偿后重读 Task/Flow/milestone/页面投影 | 受影响绑定/readiness/证据精确失效，未受影响有效证据复用 | 跨快照拼凑、单 Flow 冒充 `full-MVG` 阻断 |
| HONEST_CLOSEOUT_HANDOFF | 汇总 5.7–5.10 真实状态生成 `migration-closeout.v1.json` | 明确默认 B 已切、`5-10: blocked`、人工与累计待办及 `epic-5: in-progress` | 借 5.11 收口宣称 `epic-5: done` 或 A 已退役阻断 |

</frozen-after-approval>

## Code Map

- `docs/planning/b-route/migration-closeout.v1.json`, `docs/workflows/b-route-migration-closeout.md`
- `scripts/python/{_b_route_migration_closeout,verify_b_route_migration_closeout,tests/test_b_route_migration_closeout}.py`
- `scripts/python/{_b_route_consumer_alignment,dev_cli,dev_cli_builders,run_gate_bundle}.py`
- `AGENTS.md`, `.github/workflows/b-route-runtime-deterministic.yml`

## Tasks & Acceptance

- [x] 实现 `_b_route_migration_closeout.py` 与 `b-route-migration-closeout`
- [x] 验证后编辑/进度/B 来源保护、锁/中断/损坏阻断与精确失效
- [x] 生成 `migration-closeout.v1.json`，保 `5-10: blocked` 与 `epic-5: in-progress`
- [x] 完成文档、对齐、单测、Step 4 修复与 CI

**AC:** 补偿正反例与精确失效全绿，保 `5-10: blocked` 与待办，门禁全绿。

## Verification

- `dev_cli.py b-route-migration-closeout`, `test_b_route_migration_closeout.py`, `logs/ci/2026-12-01/story-5-11-step4-verify.log`

## Implementation & Review Notes

- `[PATCH-1..5]` (`logs/ci/2026-12-01/story-5-11-step4-triage.md`): governed commits, `134`/`135` gate, 6 reader files, `--write-summary` guards, clean-clone tests, `NewRouge.csproj`.
