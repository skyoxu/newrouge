# B 路线奖励重入与 Continue 边界恢复核验（Story 5.6）

本文是 Story 5.6 的 owner 说明。基于 ADR-0032（`docs/adr/ADR-0032-save-resume-determinism.md`）单槽两边界语义，`RewardProductionStateOwner`、`RewardProductionCommandService`、`RewardProductionSessionBridge`、`MainMenu.cs` 与 `Main.gd` 统一承接 `user://autosave_slot.json` 中 `reward_lock:`（边界 1：首显锁 offer）与 `reward_settled:`（边界 2：单次合法 settle 写回）的跨重启 Continue 恢复与同会话重入/薄适配重建；对应新增 xUnit 套件为 `Game.Core.Tests/Services/Reward/RewardContinueBoundaryRecoveryTests.cs`，新增 GdUnit4 套件为 `Tests.Godot/tests/Scenes/Reward/test_reward_continue_and_reentry_boundary.gd`。共享只读核验服务位于 `scripts/python/_b_route_reward_continue_recovery.py`（`newrouge.b-route-reward-continue-recovery.v1`），公共 CLI 为 `py -3 -B scripts/python/dev_cli.py b-route-reward-continue-verify`（直接入口 `scripts/python/verify_b_route_reward_continue_recovery.py`）。本入口对 `--root` 严格只读，零修改 `.taskmaster/tasks/*.json`、玩法源码或 Knowledge canonical 发布指针，恒定 `continue_boundary_scope_only=true`、`runtime_verified=false`、`flow_completed=false`、`cumulative_milestone_completed=false`、`default_b_enabled=false`、`a_write_compatibility_retired=false`、`second_state_machine_created=false`、`mid_combat_autosave_added=false`、`speed_or_cost_gate_used=false`。

- 公共 CLI：`py -3 -B scripts/python/dev_cli.py b-route-reward-continue-verify [--root <root>] [--plan-id <id>] [--xunit-report <logs/**/*.{trx,xml,json}>] [--gdunit-report <logs/**/*.{xml,json}>] [--skip-contract-probes] [--report <logs/**/*.json>]`
- 直接入口：`py -3 -B scripts/python/verify_b_route_reward_continue_recovery.py [--root <root>] [--plan-id <id>] [--xunit-report <logs/**/*.{trx,xml,json}>] [--gdunit-report <logs/**/*.{xml,json}>] [--skip-contract-probes] [--report <logs/**/*.json>]`
- 禁止标志：拒绝 `--apply`、`--switch-default-b`、`--retire-a`、`--write-tasks`、`--publish`、`--refresh-knowledge`、`--write`、`--commit`、`--mutate-tasks`、`--set-status`、`--create-tasks`、`--create-readiness`、`--draft`、`--allow-unready`（退出码 `2`）；传入 `--skip-contract-probes` 同样 fail-closed 退出码 `2`。
- `--report`：仅允许仓库相对非保留 `logs/**/*.json`（拒绝保留目录、已存在文件、符号链接与 Windows 联接点），经排他原子新建写入，不覆写旧报告。

## 零、权威契约与恢复边界（Contract & Recovery）

- `input_contract`：只读消费 `docs/planning/b-route/{catalog.v1.json,policy.v1.json,task-origins.v1.json}`、`docs/planning/b-route/plans/PLAN-4ce0846fa35f4e91a84e2e32d8817285/1.json`、`docs/planning/b-route/bindings/PLAN-4ce0846fa35f4e91a84e2e32d8817285/3.json`、`docs/adr/ADR-0032-save-resume-determinism.md`、`Game.Core/Services/Reward/{RewardProductionStateOwner.cs,RewardProductionCommandService.cs}`、`Game.Godot/Scenes/Reward.tscn`、`Game.Godot/Scripts/Reward/{RewardSceneThinAdapter.cs,RewardProductionSessionBridge.cs}`、`Game.Godot/Scripts/UI/MainMenu.cs`、`Game.Godot/Scripts/{Main.gd,RewardScene.gd}`、新增与既有 Offer/Save xUnit 及 GdUnit4 测试套件，以及可选的 `--xunit-report` / `--gdunit-report`；全部 JSON 解码统一走 `_b_route_codec.strict_json_loads` 并执行 `no_reparse` 校验。
- `output_contract`：标准输出与可选 `--report` 发射 `newrouge.b-route-reward-continue-recovery.v1` 结构化报告，固定包含 `ok`、`status`、`reason_code`、五大 AC 分项回执、`diagnostics` 六字段列表及全部恒定不变量。
- `identity_preservation`：完整保留 Task `134`/`135` B 路线来源、独立场景 `Game.Godot/Scenes/Reward.tscn`（精确固定 `raw_digest` `sha256:182d5fd751460f448a120286d2ebba72c187fd00bbdceb03844d1c5cf549f6c0`）、既有 `combat*` 初始状态恢复边界（绝不新增战斗中存档点）、旧 `"reward_pick"` `unsupported_resume_target` 兼容行为、既有 3 套 Offer/Save xUnit 套件与 3 套 GdUnit4 套件以及 Knowledge canonical 发布指针。
- `recovery_procedure`：跨会话或 clean-clone 核验直接运行 `py -3 -B scripts/python/dev_cli.py b-route-reward-continue-verify`（可附 `--xunit-report` / `--gdunit-report` 核对测试报告）；若出现 `ValidateAndRestoreContinue` 断链、生产代码回调 `*ForTest`/可变字典、战斗中存档点注入、原子 `.tmp` 写回缺失、损坏/不兼容/篡改存档未 fail-closed 或测试跳过/空测，核验立即按 fail-closed 退出码 `2` 阻断并定位精确文件路径。

## 一、重入锁单、已结算幂等与战斗/原子写边界（AC-1 / AC-2 / AC-3）

- 核对 Task `134`/`135` B 路线来源与 ADR-0032 引用，确认 `RewardProductionStateOwner`、`RewardProductionCommandService`、`RewardProductionSessionBridge`、`MainMenu.cs` 与 `Main.gd` 完整接通 `ValidateAndRestoreContinue` 与 `reward_lock:`/`reward_settled:` 单槽 `user://autosave_slot.json` 恢复，同会话重入与 `RewardSceneThinAdapter` 重建复用同一 `RewardProductionStateOwner`，零重抽、零重排、零推进五条 RNG 流（`run`/`combat`/`event`/`loot`/`offer`）。
- 核对 `reward_settled:` Continue 恢复与结算后重入/适配重建零重复发放、零额外写回并幂等路由回 `Map` 或 Boss `Settlement`；严格扫描 `Main.gd`、`RewardScene.gd`、`RewardSceneThinAdapter.cs`、`RewardProductionSessionBridge.cs` 与 `MainMenu.cs` 生产代码段，确保零禁用 `*ForTest` 调用与零 `_reward_selection_state_by_context` 并行状态权威。
- 核对 `Main.gd` 与 `MainMenu.cs` 完整保留 `combat*` 初始态恢复至 `COMBAT_SCENE`、零战斗中存档点、`Reward.tscn` 独立性与 `raw_digest` 不变，以及 `RewardProductionSessionBridge.cs` 原子 `.tmp` 写入 + `Flush(flushToDisk: true)` + `File.Move(..., overwrite: true)` 并在写入失败时清理 `.tmp` 保留原有效存档。

## 二、Fail-Closed 分类、证据分层与下游 5.7 交接（AC-4 / AC-5）

- 核对 `MainMenu.cs` 与 `RewardProductionSessionBridge.cs` 对 `Corrupt`、`VersionIncompatible`、`ValidationFailed` 全链路只读 fail-closed，绝不覆盖磁盘 `autosave_slot.json`，同时保留旧 `"reward_pick"` `unsupported_resume_target` 兼容路径。
- 严格区分夹具单测证据（`dotnet_unit`）与真实引擎 Continue/UI 输入证据（`gdunit_engine_input`），对可选 `--xunit-report`（`.trx`/`.xml`/`.json`）与 `--gdunit-report`（`.xml`/`.json`）拒绝 `<!DOCTYPE`/`<!ENTITY`、布尔/负数/空值计数、失败或跳过用例，并在提供 `--gdunit-report` 时要求包含 `test_reward_continue_and_reentry_boundary`；无论是否提供外部报告，顶层 `runtime_verified` 恒定保持 `false` 直到 Story 5.7 双路径验收。
- 核对新增 xUnit 套件（不少于 8 条严格 `ShouldDoX_WhenY` `[Fact]` 且零跳过）、新增 GdUnit4 套件（不少于 7 条 `func test_` 且零跳过/零空体）、6 套既有 Offer/Save/Continue 套件完整保留，显式登记 Story 5.7 下游待办 `story_5_7_windows_dual_path_and_manual_signoff` 与 `manual:reward-visual-and-feel-signoff`。

验证套件：`scripts/python/tests/test_b_route_reward_continue_recovery.py`，已纳入 `scripts/python/run_gate_bundle.py`、`scripts/python/tests/test_b_route_runtime_ci.py` 与 `.github/workflows/b-route-runtime-deterministic.yml`。
