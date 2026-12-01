---
name: maintain-knowledge-base
description: Inspect, validate, rebuild, publish, or recover derived repository knowledge artifacts without altering repository source authority.
---

# Maintain Knowledge Base

Use this skill only to inspect, validate, rebuild, publish, or recover **derived repository knowledge artifacts**.

## Non-negotiable boundaries

- Repository source remains authority.
- Do not edit product/runtime/source documents merely to make the knowledge catalog pass.
- Do not fetch, merge, checkout, reset, or otherwise move repository source authority as an implicit maintenance side effect.
- Default trusted ref is `refs/heads/main`.
- Do not promote dirty worktree content as repository facts.
- Dirty knowledge policy/evaluation/control-plane changes block publication until committed.
- Do not treat `logs/**` as global knowledge truth.
- Do not create ad-hoc replacement indexes when the registered catalog is stale.
- Consumer workflows must not rebuild or publish global knowledge as an implicit recovery side effect.

## Read-only inspection

```powershell
py -3 scripts/python/build_knowledge_catalog.py
```

This reads committed source from the trusted ref and reports source/module counts without writing derived artifacts.

`build_knowledge_catalog.py --write` remains a low-level migration/debug primitive. It does **not** create a valid current publication and must not be used as the normal maintenance publication path.

## Registered Chapter closure producers

Chapter 3 and Chapter 5 are the only workflow stages allowed to call the registered closure refresh hook:

    py -3 scripts/python/dev_cli.py refresh-knowledge --source chapter3 --trigger-run-id <run-id> --refresh-local
    py -3 scripts/python/dev_cli.py refresh-knowledge --source chapter5 --trigger-run-id <run-id> --refresh-local

This is not a consumer recovery side effect. The rules are:

- every registered Chapter run may update the run-scoped Workspace **last attempt** topology so failure/concern state is inspectable;
- only a passed closure gate may advance the Workspace **latest successful** topology;
- failed or partial runs must never overwrite latest successful;
- `--write-planning-artifacts` is allowed only after the registered closure gate has passed;
- `--publish-if-eligible` remains subject to the same trusted-ref and clean-worktree publication rules below;
- registered Chapter closure must PASS before publication is attempted; blocked/unknown closure returns publication deferred even on clean main;
- Chapter 6, Review, recovery, and ordinary consumers must never call this hook to repair or advance global knowledge implicitly.
## Explicit publication

After maintainer review:

```powershell
py -3 scripts/python/publish_knowledge_catalog.py --publish
```

Publication:

1. reads source from the trusted ref;
2. builds snapshot/catalog/projections in memory;
3. runs the repository-real deterministic query suite;
4. writes an immutable generation only after validation passes;
5. atomically updates canonical snapshot/catalog/projections;
6. updates `knowledge/indexes/current.json`;
7. advances `knowledge/indexes/last-known-good.json` only after the validated generation exists.

A failed candidate publication must not advance `current` or LKG.

## Publication check

```powershell
py -3 scripts/python/publish_knowledge_catalog.py --check
```

This verifies:

- current pointer -> generation manifest binding;
- generation artifact hashes;
- canonical snapshot/catalog/projection equality with the generation;
- trusted ref still points at the generation source commit;
- published evaluation status is passed.

## Last Known Good recovery

If canonical generated files are damaged or partially replaced:

```powershell
py -3 scripts/python/publish_knowledge_catalog.py --restore-lkg
```

This restores canonical snapshot/catalog/projections and `current.json` from the immutable LKG generation. It does not move Git source authority. If the trusted ref has since advanced, consumers may still fail freshness and must use direct-source fallback until a new generation is successfully published.

## Locator smoke check

After a valid publication, submit a request bound to the published trusted commit:

```powershell
Get-Content request.json | py -3 scripts/python/knowledge_locator.py
```

The canonical Locator requires a valid `current.json` publication. A stale snapshot, policy mismatch, projection mismatch, missing source, source hash drift, or publication binding failure returns `status=blocked`.

## Consumer rule

Locator candidates are not semantic truth. A trusted consumer must re-read the source, verify the source hash, and record an `accepted` or `rejected` decision using `knowledge-consumption-decision.v1` semantics before claiming a required context class is satisfied.

## Terminal validation

```powershell
py -3 scripts/python/validate_knowledge_control_plane.py
py -3 scripts/python/validate_knowledge_control_plane.py --require-generated
```

The generated-state form requires a valid current publication, current generated layers, and the repository query evaluation.

## Rollback

The migration has no game runtime dependency. If the knowledge system is unavailable, use the repository's existing direct authority routing from `AGENTS.md`, `docs/PROJECT_DOCUMENTATION_INDEX.md`, and `docs/agents/13-rag-sources-and-session-ssot.md`.

## B 路线派生投影、规划页面与过程观测边界（Epic 5 Story 5.8 已切新增需求默认走 B，冻结存量 A 有界保留）

- 只读派生 B 路线 Knowledge 投影：`py -3 -B scripts/python/dev_cli.py b-route-knowledge-projection`（`docs/workflows/b-route-knowledge-projection.md`、`GET /api/knowledge/b-route-projection`）分离 `planning_state`、`implementation_state`、`runtime_state` 与六类 `evidence_level`，严格区分 Task readiness、Flow 完成与累计 `full-MVG` 里程碑完成；Story 5.8 经 `OP-b-route-default-switch-58`（`docs/workflows/b-route-default-switch.md`）切新增默认 B 后如实投影 `policy_default_route="B"` 与仍活跃冻结 A 边界（`a_write_compatibility_retired=false`、`runtime_verified=false`）。
- 按真实阶段的 B 路线规划页面与过程观测：`py -3 -B scripts/python/dev_cli.py b-route-planning-page`（`docs/workflows/b-route-planning-page.md`、`GET`/`POST /api/knowledge/b-route-planning`）、`py -3 -B scripts/python/dev_cli.py b-route-observability`（`docs/workflows/b-route-observability.md`、`GET /api/knowledge/b-route-observability`）、消费者对齐审计 `py -3 -B scripts/python/dev_cli.py b-route-consumer-alignment`（`docs/workflows/b-route-consumer-alignment.md`）与默认切 B 核验 `py -3 -B scripts/python/dev_cli.py b-route-default-switch-verify`（`docs/workflows/b-route-default-switch.md`）。
- 不可逾越的发布与索引边界：`workspace_preview`、`attempt`、`stable` 与 `stabilized` 模式绝不推进 `knowledge/indexes/current.json`、`last-known-good.json` 或 `refs/heads/main`；journal 恢复与模型 resume 严格分离；3A/3B/3C 规划与 Chapter 4-7 实施严格分离；且 `logs/**`、`backup/**`、`docs/migration/**` 绝不进入全局语义 Knowledge 检索（`knowledge/policies/source-exclusions.v1.json`）。
