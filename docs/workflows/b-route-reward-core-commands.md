# B 路线奖励受控生产命令与只读状态边界核验（Story 5.4）

本文是 Story 5.4 的 owner 说明。纯 C# BCL-only 领域实现位于 `Game.Core/Services/Reward/{RewardPresentationSnapshot.cs,RewardProductionStateOwner.cs,RewardProductionCommandService.cs}`，对应 xUnit 测试位于 `Game.Core.Tests/Services/Reward/RewardProductionCommandServiceTests.cs`；共享只读局部交接核验服务位于 `scripts/python/_b_route_reward_core_commands.py`（`newrouge.b-route-reward-core-commands.v1`），公共 CLI 为 `py -3 -B scripts/python/dev_cli.py b-route-reward-core-verify`（直接入口 `scripts/python/verify_b_route_reward_core_commands.py`）。本入口仅核验 Task `134` Producer 范围内的纯 C# 受控生产命令、不可变只读快照与既有 M1 契约复用边界，对目标 `--root` 严格只读，零修改 `.taskmaster/tasks/*.json`、玩法源码或 Knowledge canonical 发布指针，恒定 `local_command_scope_only=true`、`runtime_verified=false`、`flow_completed=false`、`default_b_enabled=false`。

- 公共 CLI：`py -3 -B scripts/python/dev_cli.py b-route-reward-core-verify [--root <root>] [--plan-id <id>] [--dotnet-summary <logs/**/*.json>] [--skip-contract-probes] [--report <logs/**/*.json>]`
- 直接入口：`py -3 -B scripts/python/verify_b_route_reward_core_commands.py [--root <root>] [--plan-id <id>] [--dotnet-summary <logs/**/*.json>] [--skip-contract-probes] [--report <logs/**/*.json>]`
- 禁止标志：拒绝 `--apply`、`--switch-default-b`、`--retire-a`、`--write-tasks`、`--publish`、`--refresh-knowledge`、`--write`、`--commit`、`--mutate-tasks`、`--set-status`、`--create-tasks`、`--create-readiness`、`--draft`、`--allow-unready`（退出码 `2`）；传入 `--skip-contract-probes` 同样 fail-closed 退出码 `2`。
- `--report`：仅允许仓库相对非保留 `logs/**/*.json`（拒绝保留目录、已存在文件、符号链接与 Windows 联接点），经排他原子新建写入，不覆写旧报告。

## 零、权威契约与恢复边界（Contract & Recovery）

- `input_contract`：只读消费 Task `134` 来源解析（`resolve_task_origin`）、Stage-4/5 绑定 `docs/planning/b-route/bindings/PLAN-4ce0846fa35f4e91a84e2e32d8817285/3.json`、`docs/planning/b-route/reward-scope-baseline.v1.json`、`Game.Core/Game.Core.csproj`、`Game.Core/**/*.cs`、`Game.Core.Tests/Services/Reward/RewardProductionCommandServiceTests.cs`、既有稳定单测以及 Story 5.5 待接线文件（`Reward.tscn`、`RewardScene.gd`、`Main.gd`）；全部 JSON 解码统一走 `_b_route_codec.strict_json_loads` 并执行 `no_reparse` 校验。
- `output_contract`：标准输出与可选 `--report` 发射 `newrouge.b-route-reward-core-commands.v1` 结构化报告，固定包含 `ok`、`status`、`reason_code`、五大 AC 分项回执、`diagnostics` 六字段列表及恒定不变量（`local_command_scope_only=true`、`runtime_verified=false`、`flow_completed=false`、`default_b_enabled=false`、`a_write_compatibility_retired=false`、`second_state_machine_created=false`、`speed_or_cost_gate_used=false`）。
- `identity_preservation`：完整复用 M1 现有 BCL-only 奖励与存档契约（`OfferItem`、`OfferLockSnapshot`、`OfferProvenance`、`OfferSourceType`、`IOfferService`、`RewardOfferLockedEvent`、`RewardOfferPresentedEvent`、`RewardOfferSelectedEvent`、`RewardOfferSkippedEvent`、`AutosaveSnapshot`、`ContinueMetadata`）及 `DeterministicOfferService`、`RewardRouteOwnershipService`，零无依据新增 DTO，不提前触碰 Story 5.5 的 Godot 薄适配与场景边界。
- `recovery_procedure`：跨会话或 clean-clone 核验直接运行 `dotnet test Game.Core.Tests/Game.Core.Tests.csproj` 与 `py -3 -B scripts/python/dev_cli.py b-route-reward-core-verify`；如出现 BCL 污染、可变集合暴露、公共 `*ForTest`/`Cancel` 后门或提前改动 `Reward.tscn`，核验按 fail-closed 退出码 `2` 阻断并定位精确文件路径。

## 一、纯 C# BCL 领域边界与四分支语义（AC-1 / AC-2）

- `RewardProductionStateOwner` 作为单一权威状态 owner，私有持有上下文记录并强制 ADR-0032 双边界存档（边界 1 `reward_lock:<contextId>` 仅首锁写入一次，边界 2 `reward_settled:<contextId>` 仅单次有效 `Confirm`/`Skip` 结算写入一次），禁止重入、只读投影或未提交预览重写存档或推进 RNG。
- `RewardPresentationSnapshot` 对所有集合属性（含嵌套 `OfferLockSnapshot.StableIds`/`DisplayOrder`）使用 `Array.AsReadOnly` 深拷贝封装，零可变 `Dictionary`/`List` 与公共 setter。
- `RewardProductionCommandService` 仅暴露受控生产命令（`EnterAndLockOffers`、`GetPresentationSnapshot`、`PreviewSelectionOrReturn`、`Confirm`、`Skip`、`ResolveRouteReturn`、`ValidateAndRestoreContinue`），零 `*ForTest` 后门与零破坏性 `Cancel` 命令；有效 `Confirm` 仅 `1` 次写回并发 `RewardOfferSelectedEvent`，缺选/越界/重复拒绝且零额外写回；未结算 `Skip` 仅 `1` 次写回、零发牌并发 `RewardOfferSkippedEvent`；已结算返回幂等解析 `Map` 或 Boss `Settlement` 唯一 `1` 次跳转；Continue 校验按 `Corrupt`/`VersionIncompatible`/`ValidationFailed` 分类 fail-closed 阻断并返回 `["ReturnToTitle", "StartNewRun"]`。

## 二、契约复用、测试与 Story 5.5 交接边界（AC-3 / AC-4 / AC-5）

- 校验全部既有 M1 奖励/存档契约与 `08-Contracts-M1.md` 摘要与 Story 5.1 基线一致，且 `Game.Core/Contracts/**` 零无依据新增 DTO。
- 校验 `RewardProductionCommandServiceTests.cs` 含不少于 14 条严格 `ShouldDoX_WhenY` 命名 `[Fact]` 测试，且既有稳定测试（`RewardSelectionServiceTests`、`OfferServiceDeterminismTests`、`RewardOfferLockingServiceTests`、`MvgRewardOfferIntegrationTests`）完整保留。
- 校验 `Reward.tscn`、`RewardScene.gd`、`Main.gd` 在 Story 5.4 期间保持零改动，显式登记下游待办 `ADP-REWARD-THIN-SCENE`（Task `135` / Story 5.5）与 `manual:reward-visual-and-feel-signoff`（Story 5.7），且 Knowledge canonical 指针零变动。

验证套件：`scripts/python/tests/test_b_route_reward_core_commands.py`，已纳入 `scripts/python/run_gate_bundle.py`、`scripts/python/tests/test_b_route_runtime_ci.py` 与 `.github/workflows/b-route-runtime-deterministic.yml`。
