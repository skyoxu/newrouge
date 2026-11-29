# B 路线原生 Reward 场景与 C# 薄适配核验（Story 5.5）

本文是 Story 5.5 的 owner 说明。独立原生场景 `Game.Godot/Scenes/Reward.tscn` 通过 C# 薄适配 `Game.Godot/Scripts/Reward/RewardSceneThinAdapter.cs` 与会话桥 `Game.Godot/Scripts/Reward/RewardProductionSessionBridge.cs` 对接 Story 5.4 的 `RewardProductionStateOwner` 与 `RewardProductionCommandService`，对应 GdUnit4 实输入套件位于 `Tests.Godot/tests/Scenes/Reward/test_reward_thin_adapter_production_flow.gd`；共享只读局部交接核验服务位于 `scripts/python/_b_route_reward_thin_adapter.py`（`newrouge.b-route-reward-thin-adapter.v1`），公共 CLI 为 `py -3 -B scripts/python/dev_cli.py b-route-reward-adapter-verify`（直接入口 `scripts/python/verify_b_route_reward_thin_adapter.py`）。本入口仅核验 Task `135`（`GM-0235`）Consumer 范围内的原生场景保护、C# 薄适配接线、生产 GDScript 解耦与 GdUnit4 套件完整性，对目标 `--root` 严格只读，零修改 `.taskmaster/tasks/*.json`、玩法源码或 Knowledge canonical 发布指针，恒定 `thin_adapter_scope_only=true`、`native_scene_manual_regions_preserved=true`、`runtime_verified=false`、`flow_completed=false`、`cumulative_milestone_completed=false`、`default_b_enabled=false`。

- 公共 CLI：`py -3 -B scripts/python/dev_cli.py b-route-reward-adapter-verify [--root <root>] [--plan-id <id>] [--gdunit-report <logs/**/*.{json,xml}>] [--chapter7-report <logs/**/*.json>] [--skip-contract-probes] [--report <logs/**/*.json>]`
- 直接入口：`py -3 -B scripts/python/verify_b_route_reward_thin_adapter.py [--root <root>] [--plan-id <id>] [--gdunit-report <logs/**/*.{json,xml}>] [--chapter7-report <logs/**/*.json>] [--skip-contract-probes] [--report <logs/**/*.json>]`
- 禁止标志：拒绝 `--apply`、`--switch-default-b`、`--retire-a`、`--write-tasks`、`--publish`、`--refresh-knowledge`、`--write`、`--commit`、`--mutate-tasks`、`--set-status`、`--create-tasks`、`--create-readiness`、`--draft`、`--allow-unready`（退出码 `2`）；传入 `--skip-contract-probes` 同样 fail-closed 退出码 `2`。
- `--report`：仅允许仓库相对非保留 `logs/**/*.json`（拒绝保留目录、已存在文件、符号链接与 Windows 联接点），经排他原子新建写入，不覆写旧报告。

## 零、权威契约与恢复边界（Contract & Recovery）

- `input_contract`：只读消费 `docs/planning/b-route/{catalog.v1.json,policy.v1.json,task-origins.v1.json,reward-scope-baseline.v1.json}`、`docs/planning/b-route/plans/PLAN-4ce0846fa35f4e91a84e2e32d8817285/1.json`、`docs/planning/b-route/bindings/PLAN-4ce0846fa35f4e91a84e2e32d8817285/{2,3}.json`、`.taskmaster/tasks/{tasks.json,tasks_gameplay.json}`、`Game.Godot/Scenes/{Reward,Combat,Map/Map,Shop}.tscn`、`Game.Godot/Scripts/Reward/{RewardSceneThinAdapter.cs,RewardProductionSessionBridge.cs}`、`Game.Godot/Scripts/{RewardScene.gd,Main.gd}`、`Game.Godot/Translations/{en,zh-CN}.csv`、`Game.Core/Contracts/**` 与 Reward GdUnit4 测试套件；全部 JSON 解码统一走 `_b_route_codec.strict_json_loads` 并执行 `no_reparse` 校验。
- `output_contract`：标准输出与可选 `--report` 发射 `newrouge.b-route-reward-thin-adapter.v1` 结构化报告，固定包含 `ok`、`status`、`reason_code`、五大 AC 分项回执、`diagnostics` 六字段列表及恒定不变量（`thin_adapter_scope_only=true`、`native_scene_manual_regions_preserved=true`、`runtime_verified=false`、`flow_completed=false`、`cumulative_milestone_completed=false`、`default_b_enabled=false`、`a_write_compatibility_retired=false`、`second_state_machine_created=false`、`speed_or_cost_gate_used=false`）。
- `identity_preservation`：完整保留独立路线场景 `Game.Godot/Scenes/Reward.tscn`（精确固定 `raw_digest` `sha256:182d5fd751460f448a120286d2ebba72c187fd00bbdceb03844d1c5cf549f6c0`）、3 张卡槽与手工视觉/布局区域、卡面资源引用、ZH/EN 本地化键、`Combat.tscn`/`Map.tscn`/`Shop.tscn` 与既有 M1 BCL-only 契约，不破坏旧 `*ForTest` 测试隔离边界。
- `recovery_procedure`：跨会话或 clean-clone 核验直接运行 `py -3 -B scripts/python/dev_cli.py b-route-reward-adapter-verify` 与目标 slice `b-route-chapter7-slice`；如出现 `Reward.tscn` 篡改、生产 GDScript 回调 `*ForTest`/可变字典、控件缺失/类型错配、构造函数触碰场景树或 GdUnit4 跳测/空测，核验按 fail-closed 退出码 `2` 阻断并定位精确文件路径。

## 一、独立场景保护、C# 薄适配与 GDScript 生产解耦（AC-1 / AC-2）

- Task `135`（`GM-0235`，`consumer` / `adapter`）绑定 `ADP-REWARD-THIN-SCENE`、`BIND-REWARD-SCENE-CONTROLS` 与 `SCENE-REWARD-NATIVE`；`Reward.tscn` 保持独立根 `Control` 且绝不嵌入 `Combat.tscn`。
- `RewardSceneThinAdapter`（`[GlobalClass] public partial class RewardSceneThinAdapter : Node`）暴露 `OnSelectCandidate`、`OnConfirmPressed`、`OnSkipPressed`、`OnRouteReturnRequested`、`BindScene`、`_ExitTree`，经 `RewardProductionSessionBridge` 委托至 `RewardProductionCommandService` / `RewardProductionStateOwner`，零重复领域状态机与零 `*ForTest` 生产调用。
- `RewardScene.gd` 与 `Main.gd` 生产代码段零调用 `ResolveRewardForTest`、`SkipRemainingRewardsForTest`、`SelectChoiceForTest`、`ConfirmSelectedForTest`、`SkipForTest`、`GetRewardOfferSnapshotForScene` 与 `_reward_selection_state_by_context`；复用 `_b_route_chapter7_slice.inspect_scene_and_adapter_wiring` 验证静态接线零告警。

## 二、Fail-Closed 控件守卫、证据分层与下游交接（AC-3 / AC-4 / AC-5）

- 验证缺控件与类型错配 fail-closed 守卫（`IsBindingValid`、`BindingErrorCode`、`ValidateControl<T>`）、`_ExitTree` 退树解绑与后置拦截且绝不伪造控件节点，并严格区分四级证据（`static_wiring`、`csharp_compile`、`scene_method_unit`、`real_engine_input`），顶层 `runtime_verified` 恒定保持 `false` 直到 Story 5.7 完整双路径验收。
- 验证防重提守卫（`_submissionInFlight` + `ClaimWritebackCount`/`SkipWritebackCount`）以及 4 套 Reward GdUnit4 套件完整性（新增 `test_reward_thin_adapter_production_flow.gd` 不少于 5 条实测且零跳过，既有 3 套套件完整保留）。
- 显式登记下游待办 `story_5_6_cross_restart_continue_persistence`、`story_5_7_windows_dual_path_and_manual_signoff` 与 `manual:reward-visual-and-feel-signoff`，核对 Task `135` `contractRefs` 与 `EventTypes.cs` 一致且 Knowledge canonical 指针零变动。

验证套件：`scripts/python/tests/test_b_route_reward_thin_adapter.py`，已纳入 `scripts/python/run_gate_bundle.py`、`scripts/python/tests/test_b_route_runtime_ci.py` 与 `.github/workflows/b-route-runtime-deterministic.yml`。
