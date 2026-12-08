"""MVG prepare bundle freezer and analysis-index builder."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from _plan_mvg_runtime import pm


def _collect_prepare_evidence_refs(
    root: Path,
    capabilities: dict[str, Any],
    manifest_path: Path | None,
    evidence_refs: list[str] | None,
) -> tuple[Path | None, list[str]]:
    prior_trace = None
    refs = list(evidence_refs or [])
    if manifest_path is not None and manifest_path.is_file():
        from _mvg_requirement_accounting import evidence_rows
        from _mvg_requirement_routes import authority_ids, matching_trace

        prior_trace = matching_trace(root, manifest_path, authority_ids(pm.load_json(root / pm.SEMANTICS, {}), capabilities))
        if prior_trace is not None:
            previous = pm.load_json(prior_trace, {})
            historical_refs: list[str] = []
            for row in previous.get("coverage_table", []):
                key = {"deferred": "authority_ref", "other_verification": "verification_ref"}.get(row.get("disposition"))
                if key and row.get(key):
                    historical_refs.append(str(row[key]))
            historical_refs.extend(
                row["source_ref"] for row in evidence_rows(previous)
                if isinstance(row, dict) and row.get("source_ref")
            )
            refs = [*refs, prior_trace.relative_to(root).as_posix(), *historical_refs]
    from _mvg_requirement_accounting import runtime_paths, source_path

    runtime_companions: list[str] = []
    for ref in refs:
        canonical = source_path(ref)
        if canonical.startswith("logs/ci/mvg-acceptance/") and canonical.endswith("/summary.json"):
            runtime_companions.extend(runtime_paths(ref, pm.load_json(pm.repo_path(root, canonical), {})))
    return prior_trace, [*refs, *runtime_companions]


def _copy_prepare_core_files(
    root: Path,
    bundle: Path,
    capabilities_path: Path,
    prior_trace: Path | None,
) -> tuple[dict[str, str], dict[str, Any]]:
    files: dict[str, str] = {}
    if prior_trace is not None:
        files["existing-planning-trace.json"] = pm._copy_file(root, prior_trace, bundle, "existing-planning-trace.json")
    files["capabilities.v1.json"] = pm._copy_file(root, capabilities_path, bundle, "capabilities.v1.json")
    files["source-manifest.v1.json"] = pm._copy_file(root, root / pm.SOURCE_MANIFEST, bundle, "source-manifest.v1.json")
    files["source-blocks.v1.json"] = pm._copy_file(root, root / pm.LEDGER, bundle, "source-blocks.v1.json")
    files["semantic-requirements.v1.json"] = pm._copy_file(root, root / pm.SEMANTICS, bundle, "semantic-requirements.v1.json")
    manifest = pm.load_json(root / pm.SOURCE_MANIFEST, {})
    for row in manifest.get("sources", []):
        if not isinstance(row, dict) or not str(row.get("path") or "").strip():
            continue
        value = str(row["path"])
        files[f"sources/{value}"] = pm._copy_file(root, pm.repo_path(root, value), bundle, f"sources/{value}")
    for path in pm.TASK_VIEWS:
        files[f"task-views/{path.name}"] = pm._copy_file(root, root / path, bundle, f"task-views/{path.name}")
    for path, prepared_name in (
        (Path("docs/planning/semantic-topology/topology-manifest.v1.json"), "topology-manifest.v1.json"),
        (Path("docs/planning/semantic-topology/topology-edges.v1.json"), "topology-edges.v1.json"),
    ):
        if (root / path).is_file():
            files[prepared_name] = pm._copy_file(root, root / path, bundle, prepared_name)
    files["task-master.json"] = pm._copy_file(root, root / ".taskmaster/tasks/tasks.json", bundle, "task-master.json")
    return files, manifest


def _collect_and_copy_references(
    root: Path,
    bundle: Path,
    files: dict[str, str],
    envelope: dict[str, Any],
    *,
    manifest_path: Path | None,
    prior_trace: Path | None,
    evidence_refs: list[str],
) -> tuple[set[str], dict[str, Any] | None]:
    from _mvg_input_envelope import _acceptance_refs, _reference_path

    referenced: set[str] = set()
    contract_root = root / "Game.Core" / "Contracts"
    if contract_root.is_dir():
        referenced.update(
            path.resolve().relative_to(root.resolve()).as_posix()
            for path in contract_root.rglob("*.cs") if path.is_file()
        )
    planning_scope = None
    if manifest_path is not None and manifest_path.is_file():
        existing_manifest = pm.load_json(manifest_path, {})
        planning_scope = pm._manifest_planning_scope(existing_manifest, pm._task_view_rows(root))
        if prior_trace is not None:
            previous = pm.load_json(bundle / "existing-planning-trace.json", {})
            previous_ids = {row["requirement_id"] for row in previous.get("coverage_table", [])}
            planning_scope["requirement_ids"] = sorted(set(planning_scope["requirement_ids"]) | previous_ids)
            envelope["historical_authority_requirement_ids"] = sorted(previous_ids)
        files["existing-manifest.json"] = pm._copy_file(root, manifest_path, bundle, "existing-manifest.json")
        for flow in existing_manifest.get("flows", []):
            referenced.update(str(p) for p in flow.get("source_paths", []))
            referenced.update(str(h["contract_ref"]) for h in flow.get("handoffs", []))
        referenced.update(str(t["path"]) for t in existing_manifest.get("tests", []))
    for ref in evidence_refs:
        normalized_ref = _reference_path(ref)
        path = pm.repo_path(root, normalized_ref)
        if not path.is_file():
            raise ValueError(f"explicit MVG evidence file is missing:{normalized_ref}")
        referenced.add(path.relative_to(root.resolve()).as_posix())
    for row in pm._task_view_rows(root):
        for field in ("overlay_refs", "contractRefs", "test_refs"):
            for value in pm._list_field(row, field):
                text = _reference_path(value)
                if text:
                    referenced.add(text)
        for acceptance in pm._list_field(row, "acceptance"):
            if "Refs:" not in str(acceptance):
                continue
            for value in _acceptance_refs(acceptance):
                cleaned = _reference_path(value)
                if cleaned:
                    referenced.add(cleaned)
    for value in sorted(referenced):
        try:
            path = pm.repo_path(root, value)
        except ValueError:
            continue
        if path.is_file():
            files[f"references/{value}"] = pm._copy_file(root, path, bundle, f"references/{value}")
    for row in envelope["inventory"]:
        rel = row.get("prepared_path")
        if row["sha256"] is not None and rel not in files:
            files[rel] = pm._copy_file(root, pm.repo_path(root, row["path"]), bundle, rel)
    return referenced, planning_scope


def _write_prepare_skeletons(
    root: Path,
    bundle: Path,
    *,
    capabilities: dict[str, Any],
    readiness: dict[str, Any],
    planning_scope: dict[str, Any] | None,
    prior_trace: Path | None,
    envelope: dict[str, Any],
    files: dict[str, str],
) -> None:
    pm.atomic_json(bundle / "readiness-summary.json", readiness)
    files["readiness-summary.json"] = pm.file_sha(bundle / "readiness-summary.json")
    scoped_req_ids = set(planning_scope["requirement_ids"]) if planning_scope is not None else None
    skeleton = pm.build_coverage_skeleton(pm.load_json(root / pm.SEMANTICS, {}), pm._task_view_rows(root), scoped_req_ids)
    pm.atomic_json(bundle / "coverage-skeleton.json", {"schema_version": "newrouge.mvg-coverage-skeleton.v1", "rows": skeleton})
    files["coverage-skeleton.json"] = pm.file_sha(bundle / "coverage-skeleton.json")
    entrypoint_tasks = sorted(
        set(planning_scope["task_ids"]) if planning_scope is not None else {
            int(row.get("taskmaster_id")) for row in pm._task_view_rows(root)
            if str(row.get("taskmaster_id", "")).isdigit()
        }
    )
    pm.atomic_json(bundle / "entrypoint-skeleton.json", {
        "schema_version": "newrouge.mvg-entrypoint-skeleton.v1",
        "rows": pm.build_entrypoint_skeleton(entrypoint_tasks),
    })
    files["entrypoint-skeleton.json"] = pm.file_sha(bundle / "entrypoint-skeleton.json")
    if prior_trace is not None:
        from _mvg_capability_generation import capability_scopes
        prior = pm.load_json(bundle / "existing-planning-trace.json", {})
        envelope["requirement_routes_protocol"] = "newrouge.requirement-routes.v1"
        envelope["requirement_accounting_protocol"] = "newrouge.requirement-accounting.v1"
        envelope["scopes"] = capability_scopes(
            capabilities, pm.load_json(root / pm.SEMANTICS, {}), planning_scope,
            accepted_requirement_ids=[row["requirement_id"] for row in prior.get("coverage_table", [])],
        )


def _build_prepare_authority_and_index(
    root: Path,
    bundle: Path,
    *,
    capabilities_path: Path,
    manifest_path: Path | None,
    manifest: dict[str, Any],
    task_ids: list[str],
    readiness: dict[str, Any],
    planning_scope: dict[str, Any] | None,
    envelope: dict[str, Any],
    files: dict[str, str],
    referenced: set[str],
    budget: dict[str, Any],
) -> dict[str, Any]:
    from chapter5_semantic_reconciliation import (
        DEFAULT_EXTRACTION_SNAPSHOT,
        readiness_path_for_task,
        reconciliation_path_for_task,
    )

    originals: list[Path] = [
        capabilities_path, root / pm.SOURCE_MANIFEST, root / pm.LEDGER, root / pm.SEMANTICS,
        root / ".taskmaster/tasks/tasks.json", *(root / p for p in pm.TASK_VIEWS),
    ]
    originals.extend(
        root / path for path in (
            Path("docs/planning/semantic-topology/topology-manifest.v1.json"),
            Path("docs/planning/semantic-topology/topology-edges.v1.json"),
        ) if (root / path).is_file()
    )
    originals.extend(pm.repo_path(root, str(row["path"])) for row in manifest.get("sources", []))
    originals.extend(pm.repo_path(root, value) for value in referenced)
    originals.append(root / DEFAULT_EXTRACTION_SNAPSHOT)
    for task_id in [row["task_id"] for row in readiness["tasks"]]:
        originals.extend([readiness_path_for_task(root, task_id), reconciliation_path_for_task(root, task_id)])
        reconciliation = pm.load_json(reconciliation_path_for_task(root, task_id), {})
        for kind in ("contracts", "adrs"):
            for row in (reconciliation.get("authority_scope") or {}).get(kind, []):
                path = pm.repo_path(root, str(row["path"]))
                originals.append(path)
                rel = path.resolve().relative_to(root.resolve()).as_posix()
                if path.is_file() and f"references/{rel}" not in files:
                    files[f"references/{rel}"] = pm._copy_file(root, path, bundle, f"references/{rel}")
    if manifest_path is not None:
        originals.append(manifest_path)
    authority = {
        path.resolve().relative_to(root.resolve()).as_posix(): (pm.normalized_file_sha(path) if path.is_file() else None)
        for path in originals
    }
    envelope.update(budget)
    index: dict[str, Any] = {
        "schema_version": "newrouge.mvg-planning-input.v1",
        "planning_completion_protocol": "newrouge.mvg-planning-completion.v1",
        "generation_strategy": "capability-local-selection.v1",
        "requirement_routes_protocol": "newrouge.requirement-routes.v1",
        "requirement_accounting_protocol": "newrouge.requirement-accounting.v1",
        "checkpoint_strategy": "capability-selected-checkpoint.v1",
        "checkpoint_schema_version": "newrouge.mvg-capability-checkpoint.v1",
        "capabilities_sha256": pm.file_sha(capabilities_path),
        "files": files, "task_scope": task_ids, "planning_scope": planning_scope,
        "authority_inputs": authority, "input_envelope": envelope,
        "existing_manifest": (
            {"path": manifest_path.resolve().relative_to(root.resolve()).as_posix(), "sha256": pm.file_sha(manifest_path)}
            if manifest_path is not None and manifest_path.is_file() else None
        ),
        **budget,
    }
    index["analysis_identity_sha256"] = pm.canonical_sha(index)
    pm.atomic_json(bundle / "analysis-index.json", index)
    return index


def _prepare_impl(
    root: Path,
    *,
    run_id: str,
    capabilities_path: Path,
    task_ids: list[str],
    manifest_path: Path | None,
    allow_unready: bool,
    evidence_refs: list[str] | None = None,
    run_invocation_limit: int | None = None,
) -> dict[str, Any]:
    budget = {
        "mvg.run_invocation_limit": 192 if run_invocation_limit is None else run_invocation_limit,
        "mvg.run_invocation_limit_source": "default" if run_invocation_limit is None else "explicit",
    }
    if type(budget["mvg.run_invocation_limit"]) is not int or budget["mvg.run_invocation_limit"] <= 0:
        raise ValueError("mvg_run_invocation_limit_invalid")
    capabilities = pm.load_json(capabilities_path, {})
    if capabilities.get("schema_version") != "newrouge.capabilities.v1":
        raise ValueError("explicit Capability input is missing or invalid")
    run_dir = pm._run_dir(root, run_id)
    if (run_dir / "run.json").is_file():
        raise ValueError("MVG run already exists; resume its incomplete stage or use a new run ID")
    run_dir.mkdir(parents=True, exist_ok=True)
    bundle = run_dir / "analysis-input"
    if bundle.exists():
        shutil.rmtree(bundle)
    bundle.mkdir(parents=True)
    from _mvg_input_envelope import freeze_envelope
    readiness = pm._task_readiness(root, task_ids, allow_unready)
    prior_trace, expanded_refs = _collect_prepare_evidence_refs(root, capabilities, manifest_path, evidence_refs)
    envelope = freeze_envelope(
        root, run_id=run_id, capabilities_path=capabilities_path,
        readiness=readiness, manifest_path=manifest_path, evidence_refs=expanded_refs,
    )
    files, manifest = _copy_prepare_core_files(root, bundle, capabilities_path, prior_trace)
    referenced, planning_scope = _collect_and_copy_references(
        root, bundle, files, envelope,
        manifest_path=manifest_path, prior_trace=prior_trace, evidence_refs=expanded_refs,
    )
    _write_prepare_skeletons(
        root, bundle, capabilities=capabilities, readiness=readiness,
        planning_scope=planning_scope, prior_trace=prior_trace, envelope=envelope, files=files,
    )
    index = _build_prepare_authority_and_index(
        root, bundle, capabilities_path=capabilities_path, manifest_path=manifest_path,
        manifest=manifest, task_ids=task_ids, readiness=readiness, planning_scope=planning_scope,
        envelope=envelope, files=files, referenced=referenced, budget=budget,
    )
    state: dict[str, Any] = {
        "schema_version": pm.RUN_SCHEMA, "generation_strategy": "capability-local-selection.v1",
        "checkpoint_strategy": index["checkpoint_strategy"],
        "requirement_routes_protocol": index["requirement_routes_protocol"],
        "requirement_accounting_protocol": index["requirement_accounting_protocol"],
        "checkpoint_schema_version": index["checkpoint_schema_version"],
        "planning_completion_protocol": index["planning_completion_protocol"],
        "run_id": run_id, "phase": "prepared", "created_at_utc": pm.now(),
        "formal_ready": readiness["formal_ready"],
        "analysis_identity_sha256": index["analysis_identity_sha256"],
        "input_envelope_sha256": pm.canonical_sha(envelope),
        "capabilities_path": capabilities_path.resolve().relative_to(root.resolve()).as_posix(),
        "capabilities_sha256": index["capabilities_sha256"],
        "manifest_path": manifest_path.resolve().relative_to(root.resolve()).as_posix() if manifest_path is not None else None,
        "existing_manifest_sha256": pm.file_sha(manifest_path) if manifest_path is not None and manifest_path.is_file() else None,
        "task_scope": task_ids, "planning_scope": planning_scope, "applied": False, **budget,
    }
    pm._validate_input_freshness(root, run_dir, state)
    from _mvg_capability_recovery import bind_epoch
    bind_epoch(root, state)
    pm.atomic_json(run_dir / "run.json", state)
    return state


EXPORTS = ("_prepare_impl",)
