# Execution Rules

This document preserves the execution-time rules that used to live in the long AGENTS file. Use it when implementing, editing, or splitting work.

## Planning And Tracking
- Keep an explicit live plan for multi-step work.
- Prefer TodoWrite when it is available; otherwise keep the active planning tool updated as steps move from in progress to completed.
- Do not defer task tracking until the end of the session.

## Implementation Stop-Loss
- Remove dead code when changing behavior.
- Do not keep compatibility shims or legacy branches unless the user or an accepted ADR explicitly requires them.
- Deliver complete, runnable behavior.
- Do not leave MVP placeholders, TODO-only branches, or stub implementations as the final state.

## Workstyle
- Work in small, green, deterministic steps.
- Prefer Understand -> Test (red) -> Implement (green) -> Refactor.
- If you are stuck after three real attempts, record the failure mode, list two or three alternatives, and choose the simpler path or narrow the scope.

## Script Size Guardrail
- New Python script/module files under `scripts/python/` and `scripts/sc/` must stay at or below `400` lines.
- New Python functions and methods under `scripts/python/` and `scripts/sc/` must stay at or below `80` lines.
- Legacy oversized files, legacy oversized functions, and `tool_identity` closure counts are governed by a strict non-increasing ratchet in `docs/workflows/code-size-ratchet.json` (shrink or split by responsibility; never grow past recorded maxima).
- Split by responsibility into flat `scripts/python/_<owner>_*.py` helpers before adding more flags, branches, or mixed concerns.
- If exceeding the `400`-line file cap or `80`-line function cap is unavoidable, document the reason and obtain approval first before updating the baseline.
- Verify locally with `py -3 scripts/python/check_code_size_ratchet.py`.

## Old AGENTS Coverage Map
- 任务管理：强制频繁使用 TodoWrite 规划/跟踪；逐项标记进行/完成，不要堆到最后 -> Planning And Tracking
- 删除无用代码，修改功能不保留旧的兼容性代码 -> Implementation Stop-Loss
- 完整实现，禁止MVP/占位/TODO，必须完整可运行 -> Implementation Stop-Loss
- 3 Engineering Workstyle stop-loss rules -> Workstyle
- 单个脚本文件不得超过400行 -> Script Size Guardrail


## Interaction And Test Discipline
- Ask clarifying questions when requirements are ambiguous.
- Ask for confirmation before high-risk operations.
- End substantial work with the most relevant next-step question when a clear follow-up exists.
- Never disable tests to get green; fix the failure instead.
