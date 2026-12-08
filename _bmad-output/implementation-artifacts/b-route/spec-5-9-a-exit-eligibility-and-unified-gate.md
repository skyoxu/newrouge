---
title: 'Story 5.9：核对A退出资格并交付统一门禁能力'
type: 'feature'
created: '2026-11-30'
status: 'done'
review_loop_iteration: 1
baseline_commit: '82d48a4596167927343d7e70e101ffbb0a9ca6bc'
story_key: '5-9-核对a退出资格并交付统一门禁能力'
context:
  - '{project-root}/AGENTS.md'
  - '{project-root}/_bmad-output/implementation-artifacts/b-route/epic-5-context.md'
  - '{project-root}/_bmad-output/implementation-artifacts/b-route/spec-5-8-switch-new-work-default-route-to-b.md'
  - '{project-root}/docs/adr/ADR-0040-b-route-stages-authority-and-activation.md'
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** 5.8 已将新增需求默认切为 B 并冻结存量 A 边界，但尚缺独立可验的只读 A 退出资格统一门禁来区分 `allowed`、`blocked` 与 `unknown` 并防漂移误放行。
**Approach:** 基于当前 Taskmaster、冻结 A 清单、已提交 B 迁入记录、pending 操作与消费者对齐构建只读 `_b_route_a_exit_gate.py` 与 `b-route-a-exit-gate`，在隔离夹具验证 `allowed`/`blocked`/`unknown` 与漂移失效，并在真实仓库如实报告活跃 A 阻断交接给 5.10。

## Boundaries & Constraints

**Always:** 严格只读核对全部存量 A（从当前 Taskmaster、`policy.frozen_a_refs`、`task-origins.v1.json`、`catalog.v1.json`、未决 pending 与 4.9 入口一致性逐项盘点），不修改 `policy`/`catalog`/`origins`/Task 状态且不删除任何源码；准确区分 `allowed`（全部活跃 A 已完成或受治理迁入 B 且恢复/一致性满足，绑定当前输入与政策摘要）、`blocked`（仍有未完/未迁入活跃 A 或未决 pending，定位每项责任与后续治理入口）与 `unknown`（依据缺失/损坏/历史证据未证，绝不当零活跃放行）；先前 `allowed` 后若发生来源/定义/迁入/pending 漂移或保护锁冲突立即判过期阻断，禁凭旧缓存或刷时间戳授权；真实仓库如实报告活跃/未证存量 A 阻断，把实际退役留给 5.10（保持 5.10 `blocked`）。
**Ask First:** 在本 Story 实际撤除 A 写权限、删除旧 A 兼容代码或强迫范围外未来 Flow 提前实现。
**Never:** 篡改 Task `status` 或删 trace 清空活跃 A 名单；把默认 B 已启用或夹具 `allowed` 当真实仓库已退役 A。

## I/O & Edge-Case Matrix

| Scenario | Input | Expected | Error |
|---|---|---|---|
| LIVE_REPO_BLOCKED | 在当前 `newrouge` 运行 `b-route-a-exit-gate` | 如实列出活跃/历史未证存量 A 并返回 `blocked` 交接 5.10 | 虚报 `allowed`、撤除 A 或隐瞒 5.10 `blocked` 阻断 |
| FIXTURE_ALLOWED | 全部活跃 A 已完成或受治理迁入且一致性满足的隔离夹具 | 返回绑定当前输入/政策身份的只读 `allowed` 资格且零改写文件 | 把资格报告当撤权 receipt 或直接改 `policy` 阻断 |
| UNKNOWN_OR_CORRUPT | 冻结清单缺失、JSON 损坏、未决 pending 或历史依据未证 | 按 `unknown`/阻断 fail-closed 返回六字段诊断，不当零活跃 | 将未知/损坏判为空名单放行阻断 |
| POST_ALLOW_DRIFT | `allowed` 结果生成后出现定义/来源/迁入/pending 漂移 | 识别 `input_stale` 要求重验并阻断消费旧结果 | 用旧缓存或刷时间戳授权实际退出阻断 |

</frozen-after-approval>

## Code Map

- `scripts/python/{_b_route_a_exit_gate,check_b_route_a_exit_gate,tests/test_b_route_a_exit_gate}.py`
- `docs/workflows/b-route-a-exit-gate.md`, `AGENTS.md`, `docs/workflows/{stable-public-entrypoints,script-entrypoints-index}.md`
- `.github/workflows/b-route-runtime-deterministic.yml`, `scripts/python/{dev_cli,dev_cli_builders,_b_route_consumer_alignment,run_gate_bundle}.py`

## Tasks & Acceptance

- [x] 实现只读 A 退出资格核对与漂移重验服务 `_b_route_a_exit_gate.py` 及 CLI `b-route-a-exit-gate`
- [x] 验证隔离夹具 `allowed`、`blocked`、`unknown`、删 trace 防绕过与 `allowed` 后漂移失效
- [x] 在真实 `newrouge` 运行门禁产出诚实 `blocked` 交接证据（零撤权、零删码）
- [x] 完成消费者对齐、文档、单测与 CI 接线

**AC:** 只读 A 退出门禁准确区分 `allowed`/`blocked`/`unknown` 与漂移失效，真实仓库诚实阻断并交接 5.10，门禁全绿。

## Verification

- `dev_cli.py b-route-a-exit-gate`, `test_b_route_a_exit_gate.py`, `logs/ci/2026-12-01/story-5-9/live-a-exit-gate-handoff.json`, `logs/ci/2026-12-01/story-5-9-step3-verify.log`, `logs/ci/2026-12-01/story-5-9-step4-verify.log`

## Review Summary

- Step 4 multi-lens review (`[PATCH-1..4]`, `[DEFER]`, `[DISMISS]`) closed in `logs/ci/2026-12-01/story-5-9-step4-triage.md` and verified green in `logs/ci/2026-12-01/story-5-9-step4-verify.log`.
