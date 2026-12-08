---
title: 'Story 5.7：以Windows真实输入完成奖励双路径取证'
type: 'feature'
created: '2026-11-30'
status: 'done'
review_loop_iteration: 1
baseline_commit: 'bdb044e2312a27353eba36ffc7fc3722bdba09f4'
story_key: '5-7-以windows真实输入完成奖励双路径取证'
context:
  - '{project-root}/AGENTS.md'
  - '{project-root}/_bmad-output/implementation-artifacts/b-route/epic-5-context.md'
  - '{project-root}/_bmad-output/implementation-artifacts/b-route/spec-5-6-reward-reentry-and-continue-save-boundary.md'
  - '{project-root}/docs/workflows/b-route-completion-verdict.md'
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** 5.1–5.6 已完成无 Task 采纳、增量绑定及 C# 命令/薄适配/存档恢复，但尚未在真实 Windows + Godot.NET.Sdk 4.5.1 + C# 下经正式 `VerificationScope`、范围执行器与分层裁决串联双路径实测及 `AC-BR-01..23` 对账。
**Approach:** 在真实 Windows + Godot 4.5.1 + C# 环境运行 `b-route-verification-scope`、`run-mvg-acceptance --verification-scope`、`b-route-chapter7-slice` 与 `b-route-completion-verdict`，采集同快照 `.trx`/XML、7 维证据对照与 `AC-BR-01..23` 逐项审计，交付审阅包与 `b-route-reward-dual-path-verify`。

## Boundaries & Constraints

**Always:** 在真实 Windows + Godot.NET.Sdk 4.5.1 + C# 下跑战斗结果经独立 `Reward.tscn` 领取/跳过回 `Map` 的真实引擎输入链，记录 OS/SDK/引擎版本、代码与整合 snapshot、输入动作、封存 `coverage-receipt.json` 及原始 `.trx`/XML；对账 5.2 无 Task 采纳与 5.3–5.6 增量承接双路径证据，保同一 `combat-reward-return` 与存量 ID/状态/历史且旧 `done` 不抵扣新责任；按 `VerificationScope` 跑齐既有必需回归与新增义务，保未来义务，支持同快照证据复用与测试隔离，禁以单奖励 Flow 冒充全里程碑 `full-MVG`；逐项核对 `AC-BR-01..23` 来源、适用范围、实测正反例或有效证据、限制与未满足项（禁以一句 N/A、旧脚本数或假 runner 替代）；输出 7 维证据对照（准备、输入方式、生产命令/结果、环境、相关输入/snapshot、原始报告，区分规划稳定/应用幂等/业务幂等及 fixture/静态/场景方法/真实引擎 action/未覆盖 OS 鼠标/人工检查）；人工 `manual:reward-visual-and-feel-signoff` 独立保留未完并使 `flow_completed=false`、`cumulative_milestone_completed=false`，零速度/成本门槛，不自动切默认 B 或推 canonical/main 发布。
**Ask First:** 新增统一 OS 鼠标自动化、伪造人工签收、提前改 `default_route` 或删存量测试。
**Never:** 用静态/method/fixture 冒充真实引擎输入；跨快照拼凑累计 PASS；自动启用默认 B。

## I/O & Edge-Case Matrix

| Scenario | Input | Expected | Error |
|---|---|---|---|
| WIN_REAL_INPUT_RUN | Windows + Godot 4.5.1 跑 `VerificationScope` 真实输入链 | 产出同快照 `.trx`/XML 与封存 `coverage-receipt.json` | 漏跑回归、跳测或静态冒充真实输入阻断 |
| DUAL_PATH_LINEAGE | 对账 5.2 无 Task 采纳与 5.3–5.6 增量承接 | 双路径身份、三联→4/5→6→7→Flow 可回链且无重复 Task | 重复 apply、伪造 witness 或旧 done 抵扣阻断 |
| AC_BR_23_AND_MATRIX | 逐项核对 `AC-BR-01..23` 与 7 维证据对照 | 23 项逐一定位正反例与边界，三类幂等与六级证据分离 | 一句 N/A、Windows 环境冒充 OS 输入阻断 |
| PRE_SWITCH_BUNDLE | 汇总分层 `b-route-completion-verdict` 与审阅包 | 人工未完使 `flow_completed=false`，保恢复定位与观测 | 宣称全 Flow/full-MVG 完成、设提速门槛或自动切 B 阻断 |

</frozen-after-approval>

## Code Map

- `scripts/python/{_b_route_reward_dual_path_evidence,verify_b_route_reward_dual_path_evidence,tests/test_b_route_reward_dual_path_evidence}.py`
- `docs/planning/b-route/reward-dual-path-evidence.v1.json`, `docs/workflows/b-route-reward-dual-path-evidence.md`
- `.github/workflows/b-route-runtime-deterministic.yml`, `scripts/python/{dev_cli,dev_cli_builders,_b_route_consumer_alignment,run_gate_bundle}.py`

## Tasks & Acceptance

- [x] Windows + Godot 4.5.1 跑 `VerificationScope` 与 `run-mvg-acceptance` 取真实输入回执
- [x] 对账 5.2/5.3–5.6 双路径、7 维矩阵与 `AC-BR-01..23`
- [x] 分层 `b-route-completion-verdict` 证人工未完 `flow_completed=false` 并出审阅包
- [x] 交付 `b-route-reward-dual-path-verify`、单测、文档及消费者/CI 对齐

**AC:** 双路径、7 维矩阵与 `AC-BR-01..23` 可追溯，人工边界保留，门禁全绿。

## Verification

- `coverage-receipt.json`, `b-route-completion-verdict`, `logs/ci/2026-11-30/story-5-7-step3-verify.log`, `logs/ci/2026-12-01/story-5-7-step4-verify.log`, `logs/ci/2026-12-01/story-5-7-step4-triage.md`
