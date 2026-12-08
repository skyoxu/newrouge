# Epic 5 Context: 用奖励双路径证明B路线并有条件切换入口

<!-- Compiled from planning artifacts. Edit freely. Regenerate with compile-epic-context if planning docs change. -->

## Goal

玩家经同一受控生产命令领取或跳过奖励并沿既有路由返回 Map，重入与 Continue 沿 ADR-0032 存档边界保持锁定候选与顺序；维护者以真实业务变化分别证明“无变更 Task 前置 3A/3B 正式采纳”与“成熟 Flow（`combat-reward-return`）存量增量 3C/4–7 承接 + Windows 真实 Godot 4.5.1/C# 输入取证”双路径成立，在此基础上经受控补偿演练切换新增需求默认入口为 B，并交付独立 A 退出资格门禁与诚实迁移收口（当存量活跃 A 前置未满足时保持 Story 5.10 `blocked` 且不虚报 Epic 5 整体完成）。

## Stories

- Story 5.1: 固定奖励真实变更与存量复用边界
- Story 5.2: 在无变更Task时正式采纳奖励规划
- Story 5.3: 以存量增量路径承接真实任务和实施绑定
- Story 5.4: 实现奖励受控生产命令与只读状态边界
- Story 5.5: 将原生Reward场景接入必要C#薄适配
- Story 5.6: 使奖励重入与Continue沿既有存档边界恢复
- Story 5.7: 以Windows真实输入完成奖励双路径取证
- Story 5.8: 在证据齐备后切换新增需求默认入口为B
- Story 5.9: 核对A退出资格并交付统一门禁能力
- Story 5.10: 在条件成熟后实际撤权并清理A写入兼容（受 `sprint-status.yaml` `blocked-until-real-exit-prerequisites-proven` 约束）
- Story 5.11: 以补偿回退反例收口迁移与完成声明

## Requirements & Constraints

- **真实奖励边界与存量复用（FR-6/7/14/18，AR-4/7/12/13/14，ADR-0020/0032）：** 保持 `combat-reward-return` 身份、独立 route-owned `Game.Godot/Scenes/Reward.tscn`、Map 返回归属、锁定候选集合/顺序、纯 UI 不推进 RNG 与原生场景人工区域；替换 `RewardScene.gd` / `Main.gd` 中以 `ResolveRewardForTest` 字符串/可变字典充当生产入口的缺口为受控生产命令、不可变只读状态与必要 C# 薄适配，`Game.Core` 与 `Game.Core/Contracts` 保持 BCL-only，不为适配机械泛滥新建无依据 DTO/同义 Flow/重复 Task。
- **双路径真实取证（FR-1..18，AR-2/8/9/15/18/25，ADR-0062/0063）：** 5.2 在尚无该变更实施 Task/readiness 时经正式 3A/3B（物理无工具隔离运行器，运行期间禁并发启动 `agy`）完成采纳；5.3 在成熟 `[61,83,84,85,114,115,128]` 成果上增量编译 3C 并完成 Stage-4/5 与 Chapter 5 readiness；5.7 在真实 Windows + Godot.NET.Sdk 4.5.1 下完成真实引擎输入双路径取证与 `AC-BR-01..23` 逐项对账，保留人工视觉/手感独立边界，禁以协议夹具或跨 snapshot 拼接冒充。
- **默认 B 切换、独立 A 退出门禁与补偿诚实收口（FR-8/9/13/14/17，AR-5/6/16/17/18/22/23/28，ADR-0040）：** 5.8 先在隔离工作区完成绑定候选的切换/补偿演练再经公共提交服务切换新增需求默认 B（存量冻结 A 有界保留）；5.9 交付只读 A 退出资格门禁（验证允许/阻断/未知正反例并如实报告当前仓库活跃 A 阻断）；5.10 严格遵守 `conditional_constraints`，若当前仓库活跃 A 未全部完成或迁入则保持 `blocked` 且不删活体兼容；5.11 验证补偿保留后编辑/Task 状态/B 来源并收口迁移说明，在 5.10 未完成时保持 `epic-5: in-progress`。

## Technical Decisions

- 领域受控命令与只读快照优先在 `Game.Core/Services/**` 与现有 `OfferLockSnapshot`/`OfferProvenance`/Reward 事件契约上演进；Godot 侧在 `Game.Godot/Scripts/Reward/**` 提供薄 C# 适配桥接原生 `Reward.tscn` 与路由宿主，保留现有测试辅助入口仅作测试隔离用途而不冒充生产调用链。
- 复用 Epic 2–4 已交付的共享提交/恢复、InputSet、Chapter 6 门禁、Chapter 7 slice、`VerificationScope` 执行器、分层完成裁决、派生投影、过程观测与消费者对齐审计，不建第二套状态机。

## Cross-Story Dependencies

承接 Story 4.10：5.1（只读边界盘点）→ 5.2（无变更 Task 3A/3B 采纳）→ 5.3（增量 3C + Ch4/5 readiness）→ 5.4（Core 受控命令与只读状态）→ 5.5（原生 `Reward.tscn` C# 薄适配 + Ch7 slice）→ 5.6（重入与 Continue 恢复）→ 5.7（Windows 真实 Godot 双路径取证 + `AC-BR-01..23`）→ 5.8（演练与切换新增默认 B）→ 5.9（A 退出资格门禁）→ 5.10（条件检查与受控阻断/撤权）& 5.11（补偿回退反例与最终迁移交接）。
