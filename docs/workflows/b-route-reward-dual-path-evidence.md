# B 路线奖励 Windows 真实输入双路径取证核验（Story 5.7）

本文是 Story 5.7 的 owner 说明。基于真实 Windows 11 + .NET SDK 8.0.415 + Godot 4.5.1.stable.mono 环境下的正式 `VerificationScope`（`b-route-verification-scope`）、`run-mvg-acceptance --verification-scope`（Run 1 `m1-critical.json` 含 `--challenge-input` 断链反例 + Run 2 `reward-pilot.json` 同快照构建/预热复用与状态隔离）、`b-route-chapter7-slice`、`b-route-completion-verdict` 与 `b-route-observability` 实测结果，已将紧凑结构化取证摘要提交至 `docs/planning/b-route/reward-dual-path-evidence.v1.json`，并将原始审阅包与 `.trx`/`.xml`/回执落盘至 `logs/ci/2026-11-30/story-5-7/`。共享只读核验服务位于 `scripts/python/_b_route_reward_dual_path_evidence.py`（`newrouge.b-route-reward-dual-path-verify.v1`），公共 CLI 为 `py -3 -B scripts/python/dev_cli.py b-route-reward-dual-path-verify`（直接入口 `scripts/python/verify_b_route_reward_dual_path_evidence.py`）。本入口对 `--root` 严格只读，零修改 `.taskmaster/tasks/*.json`、玩法源码、策略文件或 Knowledge canonical 发布指针，恒定 `protocol_fixture_only=false`、`windows_os_proves_os_mouse_input=false`、`manual_pending=true`、`flow_completed=false`、`cumulative_full_mvg_completed=false`、`publish_pointer_mutated=false`、`a_write_compatibility_retired=false`、`second_state_machine_created=false`、`speed_or_cost_gate_used=false`。

- 公共 CLI：`py -3 -B scripts/python/dev_cli.py b-route-reward-dual-path-verify [--root <root>] [--plan-id <id>] [--evidence <path>] [--scope-report <logs/**/*.json>] [--receipt <logs/**/*.json> ...] [--report <logs/**/*.json>]`
- 直接入口：`py -3 -B scripts/python/verify_b_route_reward_dual_path_evidence.py [--root <root>] [--plan-id <id>] [--evidence <path>] [--scope-report <logs/**/*.json>] [--receipt <logs/**/*.json> ...] [--report <logs/**/*.json>]`
- 禁止标志：拒绝 `--apply`、`--write`、`--commit`、`--publish`、`--mutate-tasks`、`--enable-b`、`--switch-default`、`--switch-default-b`、`--retire-a`、`--write-tasks`、`--refresh-knowledge`、`--set-status`、`--create-tasks`、`--create-readiness`、`--draft`、`--allow-unready` 及任意 `--skip-*` 标志（退出码 `2`）。
- `--report`：仅允许仓库相对非保留 `logs/**/*.json`（拒绝保留目录、已存在文件、符号链接与 Windows 联接点），经排他原子新建写入，不覆写旧报告。

## 零、权威契约与恢复边界（Contract & Recovery）

- `input_contract`：只读消费 `docs/planning/b-route/reward-dual-path-evidence.v1.json`、`docs/planning/b-route/{catalog.v1.json,policy.v1.json,task-origins.v1.json}`、`docs/planning/b-route/plans/PLAN-4ce0846fa35f4e91a84e2e32d8817285/1.json`、`docs/planning/b-route/bindings/PLAN-4ce0846fa35f4e91a84e2e32d8817285/{1..5}.json`、`docs/planning/b-route/commits/OP-reward-*.json`、`.taskmaster/tasks/tasks.json`、全部受封存的追踪奖励源码/场景/契约/测试/MVG 清单文件，以及可选本地 `--scope-report` 与可重复 `--receipt`（并对其引用的原始 `.trx`/`.xml` 报告执行 XML 严审）；全部 JSON 解码统一走 `_b_route_codec.strict_json_loads` 并执行 `no_reparse` 校验。
- `output_contract`：标准输出与可选 `--report` 发射 `newrouge.b-route-reward-dual-path-verify.v1` 结构化报告，固定包含 `ok`、`status`、`reason_code`、`clean_clone_mode`、七大 AC 分项回执、`diagnostics` 六字段列表及全部不变量（`default_b_enabled` 按实时 `policy.v1.json` 报告：5.8 切换前为 `false`，5.8 经受治理提交 `OP-b-route-default-switch-58.json` 切换后兼容报告 `true`）。
- `identity_preservation`：完整保留单一 Flow `FLOW-52ab5bfcaf7946d99fa3b303b262a8a8`（`combat-reward-return`）、独立原生 `Game.Godot/Scenes/Reward.tscn`（固定 `raw_digest`）、存量 133 个 A 路线任务（含参考任务 `[61,83,84,85,114,115,128]`）与新增 B 路线任务 `134`/`135`，严禁制造假 witness Task、同义 Flow 或以历史 `done` 抵扣新义务。
- `recovery_procedure`：clean-clone CI 直接运行 `py -3 -B scripts/python/dev_cli.py b-route-reward-dual-path-verify --root .`；本地 Windows 复验可附 `--scope-report logs/ci/2026-11-30/story-5-7/verification-scope.json --receipt logs/ci/mvg-acceptance/20261201T034950Z-07baf7f8/coverage-receipt.json --receipt logs/ci/mvg-acceptance/20261201T035351Z-3e15208b/coverage-receipt.json`；任何追踪摘要漂移、跨快照拼接、协议夹具冒充真实运行、缺失 `AC-BR-01..23` 项、敷衍 `N/A`/`302` 替代、宣称人工未完时 `flow_completed=true` 或以单 Flow 冒充累计 `full-MVG` 均 fail-closed 退出码 `2`。

## 一、Windows 真实输入取证与双路径谱系（AC-1 / AC-2 / AC-3 / AC-4）

- 核对真实 Windows + Godot 4.5.1.stable.mono + .NET 8 SDK 实测环境与 `protocol_fixture_only=false`、`evidence_authenticity="real_runtime"`，核对 `--challenge-input` 断链反例通过，核对 `RewardScene.gd`/`Main.gd`/`RewardSceneThinAdapter.cs` 零生产 `*ForTest` 与可变字典回调，并在提供本地 `--receipt` 时逐份复验真实 `engine-input`（`player_action_input_detected=true`）与原始 `.trx`/`.xml`。
- 核对双路径已提交谱系：路径 1 为 Story 5.2 无变更 Task/readiness 前置 3A/3B 正式采纳（`OP-reward-52-adopt-20261126`），路径 2 为 Story 5.3–5.7 在成熟 Flow 上增量编译 `134`/`135` 并沿 `OP-reward-53-3c-20261128` → `OP-reward-53-ch4/s5-20261128` → `OP-reward-57-ch4/s5-20261130` 推进至活跃 Stage-5 绑定 `5.json`。
- 核对分层裁决边界：Task `134` 局部通过且不宣称 Flow 完成；`combat-reward-return` 与 `FLOW-52ab5bfcaf7946d99fa3b303b262a8a8` 自动化运行均通过，但独立人工检查 `manual:reward-visual-and-feel-signoff` 保持 `manual_pending`，因此 `flow_completed` 恒为 `false`。
- 核对 `VerificationScope` 三类义务分类（`existing_required`、`current_new`、`out_of_scope_future`）、同快照一致性与逐测试目录隔离（`per_test_dirs_isolated=true`、`pollution_detected=false`、`original_executed_at` 保留），严禁跨快照拼接，且单奖励 Flow / `m1-critical` 不得宣称累计 `full-MVG` 完成（`cumulative_full_mvg_completed=false`）。

## 二、AC-BR-01..23 逐项审计、切换前审阅与 7 维对照矩阵（AC-5 / AC-6 / AC-7）

- 核对 `ac_br_audit` 完整覆盖 `AC-BR-01` 至 `AC-BR-23` 全部 23 项，逐项给出 `source_ref`、实质性 `applicability`、至少一条可验证追踪文件的 `positive_evidence_refs` 与 `negative_or_boundary_evidence_refs`、`observed_evidence_summary`、`limitations` 与 `unmet_or_pending_items`，严格拒绝一句 `N/A`、`302` 历史脚本数或假 runner 冒充。
- 核对切换前审阅摘要完整保留双路径身份、实测耗时/调度/构建复用/返工计数、`billed_cost="unknown"`、零提速/省钱门槛、剩余义务（人工视觉手感签收、`m1-full` 累计 Flow、Story 5.8 受控默认切换）与恢复定位符，不推进任何发布指针。
- 核对 7 维证据对照矩阵完整覆盖准备方式、输入方式、生产命令与观测结果、运行环境、相关输入与快照、原始报告、稳定性与分层归类，严格分离三类稳定性（`planning_stability`、`apply_idempotency`、`reward_business_idempotency`）与六级证据/输入分类（`fixture_setup`、`static_wiring_and_compile`、`scene_method`、`engine_action_input`、`os_mouse_uncovered`、`human_visual_and_feel_pending`），并显式声明 Windows 宿主运行不等于 OS 物理鼠标输入覆盖。

验证套件：`scripts/python/tests/test_b_route_reward_dual_path_evidence.py`，已纳入 `scripts/python/run_gate_bundle.py`、`scripts/python/tests/test_b_route_runtime_ci.py` 与 `.github/workflows/b-route-runtime-deterministic.yml`。
