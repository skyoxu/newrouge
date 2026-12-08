# 显式 B 路线规划、状态与恢复

本文导航已有 owner。原 A 路线保持有效，B 必须显式选择；Epic 2（Story 2.1～2.10，其中 Story 2.10 依赖 2.1–2.9）已完成正式验收，本文档仅作路由导航，不授予模型调用、正式采纳、Task readiness 或默认 B 启用资格。

## 从来源到原生候选

3A 沿用[来源记账](b-route-source-accounting.md)与[独立来源审计](b-route-source-audit.md)。完整记账与审计证明不同；复用原审计前确认相关来源与规则仍适用。

Capability 与 MVG 使用同一个显式 3B 输入合同，分别保留原 planner、运行 ID、prepared 引用和执行 profile：

```powershell
py -3 scripts/python/dev_cli.py plan-capabilities --stage prepare --run-id <cap-run> --input-stage 3b --planning-contract <contract.json>
py -3 scripts/python/dev_cli.py plan-mvg --stage prepare --run-id <mvg-run> --input-stage 3b --planning-contract <contract.json>
py -3 scripts/python/dev_cli.py plan-mvg --stage generate --run-id <mvg-run> --input-stage 3b --prepared-ref <returned-prepared-ref> --planning-profile 3b-mvg-v1
py -3 scripts/python/dev_cli.py plan-mvg --stage verify-selection --run-id <mvg-run> --input-stage 3b --prepared-ref <returned-prepared-ref> --planning-profile 3b-mvg-v1
py -3 scripts/python/dev_cli.py plan-mvg --stage review --run-id <mvg-run> --input-stage 3b --prepared-ref <returned-prepared-ref> --planning-profile 3b-mvg-v1
py -3 scripts/python/dev_cli.py plan-mvg --stage validate --run-id <mvg-run> --input-stage 3b --prepared-ref <returned-prepared-ref> --planning-profile 3b-mvg-v1
py -3 scripts/python/dev_cli.py plan-mvg --stage status --run-id <mvg-run> --input-stage 3b --prepared-ref <returned-prepared-ref> --planning-profile 3b-mvg-v1
```

Capability 使用其原 `3b-capabilities-v1` profile。实际 profile 以当前 owner 的 `--help` 与冻结输入为准。启用 ADR-0062 的 `<= 70,000` UTF-8 字节分段执行时，`generate` 可按需传入有界切片参数 `--max-new-dispatches` 与 `--pause-after-sec`。显式 B 的多模型隔离 runner 路由由 `docs/workflows/llm-routing.json` 定义（默认可解析至官方 Codex 或已登记的 Gemini 隔离 runner）；显式指定的 runner 或路由别名原样传递，由执行 owner 检查合法性并绑定工具指纹。现有 A 的生成 backend 和 review 默认值保留。不得把 Task、manifest、readiness 或 `allow-unready-draft` 当作 3B 的替代入口。

`--input-stage 3b --stage generate` 另可显式传入有界并发 `--max-workers <1..8>`（或环境变量 `NEWROGUE_3B_MAX_WORKERS`）：默认 `1`，越界值一律拒绝，legacy CLI 阶段传入 `--max-workers` 显式报 `b_route_runtime_requires_explicit_3b`，非 `generate` 阶段亦一律拒绝；并发候选的子进程仅在其自身环境中固定 `NEWROGUE_3B_MAX_WORKERS="1"`，避免嵌套 Stage-5 放大，且 `--max-new-dispatches` 在并发下零超发。Gemini OAuth runner 建议保持单 worker 默认值。已准备的 Stage-6b 分段采纳审阅使用 `b_route_adoption.py --stage review-execute`（`--max-workers`、`--runner`、`--timeout-sec`、`--resume-segments`），派发前原子落盘 `segmented-dispatch-ledger.json` 与 `s/<sid>/dispatch-intent.json`，超时/失败/未知调用原样保留并 fail-closed 拒自动重发，详见[采纳说明](b-route-adoption.md)。

`generate` 会执行模型工作，必须已有实际预算与授权。`status` 会检查原 checkpoint，并可能恢复该 checkpoint；它不是完全无副作用的文件浏览。中断后先检查原进程、回执与 journal，保留未知调用占用，不重发未知请求或通过换 ID 清空历史。

## 全局审计与重开

候选独立准入、候选选择、全局审计与正式发布各有证据。一个合法 selected/handoff 或已发布前缀都不能单独证明全局规划完成。完成判断需共同核对原生语义准入、全局义务/依赖与冲突审计，以及正式 committed reader；缺少任一项时明确记录尚缺证据。

显式 3B 的 `generate` 在完成选择后**不会**自动执行全局 `audit`，操作者必须显式调用下述 `plan-mvg --stage audit`。MVG 的原全局审计按原运行 ID 路由，**不附加** `--input-stage 3b`、prepared-ref 或 execution profile：

```powershell
py -3 scripts/python/dev_cli.py plan-mvg --stage audit --run-id <original-mvg-run>
py -3 scripts/python/dev_cli.py plan-mvg --stage reopen-plan --run-id <original-mvg-run> --audit <returned-audit-path> --audit-sha256 <returned-hash>
py -3 scripts/python/dev_cli.py plan-mvg --stage reopen --run-id <original-mvg-run> --plan <returned-plan-path> --plan-sha256 <returned-hash>
```

先审阅实际审计/重开计划，再执行原 `reopen`。需要源冲突声明时，按[原全局审计合同](mvg-integration-acceptance.md)传递 `--conflict-report` 与 `--conflict-report-sha256`。普通重叠不能自行授权重开。旧代次、回执与费用保留，新代次只执行新允许的工作。此入口不是独立 Capability run 的通用重开命令。

## 从候选到正式 operation

[采纳与 host review owner](b-route-adoption.md)负责 `origin-prepare`（按需通过 `--origin-profile` 冻结初始采纳 profile）、`review-prepare → review-complete`（或面向已发布历史补偿的分段采纳审阅 `review-segmented-preflight / review-segmented-prepare / review-segmented-execute / review-segmented-resume / review-segmented-repair-*`）以及 `prepare → reserve`，随后原 commit owner 负责 `apply → verify → publish → read`。使用原 request、operation ID 与返回引用。`origin-prepare`、`review-prepare` 与 `review-segmented-preflight/prepare` 只准备材料；它们不执行模型、不创建预算。多模型路由配置见 `docs/workflows/llm-routing.json`。独立 reviewer 必须有真实执行证明，不能以人工布尔值或请求参数代替。

```powershell
py -3 scripts/python/dev_cli.py b-route-adoption --root <target-root> --stage inspect --operation-id <original-id> --context
py -3 scripts/python/dev_cli.py b-route-adoption --root <target-root> --stage read --operation-id <original-id> --context
```

只有校验通过的 committed publication 可以返回 `formal_adoption=true`；这仍不代表 runtime verified、Task readiness 或默认 B 已启用。`read` 使用受保护的原 committed reader，可能初始化本地协调锁元数据；不写入或修复正式内容。`--context` 仅支持 inspect/read，显示同一 operation 的原证据，不执行采纳、复用或全局完成判断。

## 三类恢复分别处理

不同恢复路线严格分离，互不替代，也不得将任一恢复许可泛化到其他路线（对齐 Story 2.9 AC-5）：

1. 原生完成项复用（`_mvg_capability_recovery` / `_b_route_completed_reuse`）：仅基于原已提交 `run.json` 单 Capability checkpoint 进行对象键、历史 proof 与当前相关依赖/delta 校验；绝不复用未完成候选，也绝不能通过 `b-route-adoption --context` 替代或触发。
2. Capability `--resume-evidence`：Capability runner 的显式恢复参数，严格绑定精确准备输入、历史 batch 与 receipt（见 `test_capability_input_integrity.py`）；绝不泛化为新 MVG 执行复用未完成候选的资格。
3. 已持久化 operation journal 恢复（Story 2.8）：先执行 `b-route-adoption --root <target-root> --stage recover-inspect --operation-id <original-id>`，按实际 `next_stage`、`target_states` 和 `resume_ref` 决定原 `recover`，不先重做 apply 或更换 ID。
4. 正式补偿（`b-route-adoption`）：沿用原 lineage、authority 和 compensation request；`read` 返回 successor 时定位该原 successor，不伪装为旧 receipt。本文不创建新补偿权限。

错误保持原 owner 的实际输出：adoption/commit 使用结构化 diagnostic 与 resume_ref；原 planner 可能只返回 status/reason。不得补写成功回执。逻辑调用次数不等于物理请求数；官方返回的运行时模型/high 配置可记录，但服务端实际模型、实际推理与实际费用未知时必须保留未知。
