# B 路线补偿回退反例、精确失效与诚实迁移收口（Story 5.11）

本文是 Story 5.11 的 owner 说明。本能力在隔离临时工作区中演练策略默认切换（`default_route: "B"` -> `"A"`）与计划/绑定补偿回退正反例，验证后编辑、实时 Task 进度、操作历史与 B 来源身份保护、Windows `msvcrt` 锁争用/中断/损坏/同 ID 异内容阻断以及合同范围精确失效与同快照未受影响 Flow 复用；同时对真实 `newrouge` 仓库执行跨 Stories 4.9、4.10、5.1–5.10 的只读收口对账，产出确定性摘要 `docs/planning/b-route/migration-closeout.v1.json`，如实声明默认 B 已切、A 退出门禁已交付但 `5-10: blocked`（A 写未撤权、旧代码未清理）、奖励双路径已实测但人工视觉/手感与累计 `full-MVG` 未完，以及 `epic-5: in-progress`。

- 稳定公共入口：`py -3 -B scripts/python/dev_cli.py b-route-migration-closeout [--root <root>] [--verify-committed] [--fast|--no-isolated-probes] [--write-summary] [--report <logs/**/*.json>]`
- 直接脚本入口：`py -3 -B scripts/python/verify_b_route_migration_closeout.py [--root <root>] [--verify-committed] [--fast|--no-isolated-probes] [--write-summary] [--report <logs/**/*.json>]`
- 禁止标志：拒绝 `--apply`、`--rollback-live`、`--force-epic-done`、`--retire-a`、`--write`、`--commit`、`--publish`、`--mutate-tasks`、`--create-tasks`、`--create-readiness`、`--draft`、`--allow-unready`、`--force` 及任意 `--skip-*` 标志（退出码 `2`）。
- 明确边界：默认运行对真实仓库 100% 只读，零修改 `policy.v1.json`、`catalog.v1.json`、`task-origins.v1.json`、Taskmaster 三联、Knowledge canonical 发布指针与 `workflow.md`；绝不以 Story 5.9 或 5.11 掩盖或豁免 `5-10: blocked`（`story_5_10_hidden_or_waived=false`），绝不提前宣称 `epic-5: done`、`a_write_compatibility_retired=true`、`reward_flow_completed=true` 或 `whole_game_accepted=true`，零提速/省钱门槛（`speedup_or_cost_gate_enforced=false`），账单成本保持 `billed_cost="unknown"`。

## 零、权威契约与恢复边界（Contract & Recovery）

- `input_contract`：只读读取 `docs/planning/b-route/{policy.v1.json,catalog.v1.json,task-origins.v1.json,default-switch-record.v1.json,reward-dual-path-evidence.v1.json,reward-scope-baseline.v1.json,migration-closeout.v1.json}`、`docs/adr/ADR-0040-b-route-stages-authority-and-activation.md`、`.taskmaster/tasks/{tasks,tasks_back,tasks_gameplay}.json`、`_bmad-output/implementation-artifacts/b-route/sprint-status.yaml` 及 `NewRouge.csproj`，并复用 `_b_route_a_exit_gate.evaluate_a_exit_eligibility`、`_b_route_a_revocation.evaluate_story_5_10_completion` 与 `_b_route_observability.build_b_route_observability_report`；全部 JSON 走 `_b_route_codec.strict_json_loads` 与 `no_reparse` 校验，零私有 `json.loads`，大小写不敏感拒绝 `--report` 写入保留目录（`logs/b-route/`、`logs/ci/b-route-protection/`、`logs/ci/capability-planning/`、`logs/ci/*/b-route-source*` 等）或覆写既有文件（`"xb"` 排他创建）。
- `output_contract`：发射 `newrouge.b-route-migration-closeout.v1` 单行 JSON，包含 `default_b_for_new_work_switched`、`a_exit_gate_delivered`、`live_a_exit_eligibility`、`a_write_revoked`、`legacy_write_code_cleaned`、`story_5_10_status`、`historical_read_access_valid`、`reward_dual_path_runtime_verified`、`reward_manual_visual_feel_pending`、`reward_flow_completed`、`cumulative_full_mvg_completed`、`epic_5_overall_completed`、`epic_5_sprint_status_required`、`live_checks`、`isolated_probes`、`summary`、`diagnostics` 与静态安全不变量；`docs/planning/b-route/migration-closeout.v1.json` 遵循 `newrouge.b-route-migration-closeout-summary.v1`，不含易变时间戳或墙钟耗时，支持 clean-clone（无 `logs/`）下 `--verify-committed` 确定性复验。
- `identity_preservation`：隔离补偿演练严格绑定当前前像与原副作用，保留合法后编辑、最新 Task 状态进度、全部历史回执与 B 来源任务（`134`/`135`）身份；禁止旧 `before` 覆盖后编辑，禁止因策略回退将 B 任务降级回 A（B 治理依据不足时必须阻断而非偷偷走 legacy）。
- `recovery_procedure`：补偿演练与原提交同等严格核对 journal、最小回执、`catalog.v1.json` 与 authority：同内容重复执行返回 `noop=true`；遇 `msvcrt` 锁争用、提交中断、损坏字节或同 `operation_id` 异内容（`conflict`）立即 fail-closed 停止，并完整保留既有审计日志、候选预算、epoch 与 reopen 计数。

## 一、隔离工作区补偿回退与精确失效演练（AC-1 / AC-2 / AC-3）

- **AC-1（后编辑、Task 进度与 B 来源保护）**：`verify_compensation_preservation_counterexamples` 在隔离区先推进 Task 状态并写入合法后编辑，再执行策略切换回退与绑定补偿，证明后编辑与 Task 进度完好、旧 `before` 覆写被拒、B 任务 `134`/`135` 保持 B 来源不降级回 A，且破坏 B 依据后触发阻断而非回落 A。
- **AC-2（故障、冲突与审计/预算保留）**：`verify_compensation_fault_and_conflict_guards` 逐项验证同内容回放 `noop=true`、跨进程 Windows `msvcrt` 锁争用阻断、提交中断恢复、损坏回执/操作文件阻断、同 ID 异内容 `conflict`，且全程零擦除原审计记录或重置候选预算/epoch/reopen。
- **AC-3（合同范围精确失效与反拼凑）**：`verify_selective_invalidation_and_reuse` 证明绑定补偿精确使受影响的 `combat-reward-return`（Task `134` InputSet、Chapter 5 readiness、VerificationScope 与旧运行结论）失效，同时同快照下未受影响的 `continue-resume-recovery` 保持可复用，拒绝跨快照拼凑与单 Flow 冒充累计 `full-MVG`，且 Knowledge 投影与规划页与最新 `catalog.v1.json` 对齐且零推进发布指针。

## 二、真实仓库收口对账与诚实声明（AC-4 / AC-5）

- `verify_migration_closeout` 与 `build_migration_closeout_summary` 逐项核对 Story 5.8 `OP-b-route-default-switch-58`（`policy_revision: 2`、`default_route: "B"`、`a_write_allowed: true`）、Story 5.7 Windows + `Godot.NET.Sdk/4.5.1` + C# 与全部 23 项 `AC-BR-01..23` 定位器、Story 5.9 实测 `blocked`（`46` 活跃 A + `87` `historical_evidence_not_proven`）、Story 5.10 三要件完成门禁（`story_5_10_status="blocked"`、`historical_read_access_valid=true`、`a_write_revoked=false`、`legacy_write_code_cleaned=false`）、Story 4.8 过程观测不变量与 `sprint-status.yaml`（若篡改 `5-10: done` 或 `epic-5: done` 立即 fail-closed 失败）。
- 验证套件：`scripts/python/tests/test_b_route_migration_closeout.py`，已纳入 `scripts/python/run_gate_bundle.py`、`scripts/python/tests/test_b_route_runtime_ci.py` 与 `.github/workflows/b-route-runtime-deterministic.yml`。
