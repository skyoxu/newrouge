#!/usr/bin/env python3
"""Prerequisite, surface-classification, and task-preflight helpers for scripts/sc/build/tdd.py."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def _read_json(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}
    return payload if isinstance(payload, dict) else {}


def _normalize_task_id(value: Any) -> str:
    return str(value or "").split(".", 1)[0].strip()


def find_latest_red_first_summary(task_id: str, *, tdd_mod: Any) -> tuple[Path | None, dict[str, Any]]:
    logs_root = tdd_mod.repo_root() / "logs" / "ci"
    if not logs_root.exists():
        return None, {}
    candidates = sorted(
        [item for item in logs_root.glob(f"*/sc-llm-acceptance-tests/summary-{task_id}.json") if item.is_file()],
        key=lambda item: item.stat().st_mtime,
        reverse=True,
    )
    for candidate in candidates:
        payload = _read_json(candidate)
        if _normalize_task_id(payload.get("task_id")) == task_id:
            return candidate, payload
    return None, {}


def find_latest_green_summary(task_id: str, *, tdd_mod: Any) -> tuple[Path | None, dict[str, Any]]:
    logs_root = tdd_mod.repo_root() / "logs" / "ci"
    if not logs_root.exists():
        return None, {}
    candidates = sorted(
        [item for item in logs_root.glob("*/sc-build-tdd/summary.json") if item.is_file()],
        key=lambda item: item.stat().st_mtime,
        reverse=True,
    )
    for candidate in candidates:
        payload = _read_json(candidate)
        if str(payload.get("stage") or "").strip().lower() != "green":
            continue
        task_info = payload.get("task")
        summary_task_id = _normalize_task_id(task_info.get("task_id")) if isinstance(task_info, dict) else ""
        if summary_task_id == task_id:
            return candidate, payload
    return None, {}


def _empty_surface_state() -> dict[str, Any]:
    return {
        "metadata_present": False,
        "manual_only": False,
        "automated_obligations": [],
        "integration_obligations": [],
        "human_obligations": [],
        "red_not_required": False,
        "unclassified_anchors": [],
        "errors": [],
    }


def _collect_acceptance_anchors(triplet: Any, task_id: str) -> set[str]:
    anchors: set[str] = set()
    for view in (getattr(triplet, "back", None), getattr(triplet, "gameplay", None)):
        if not isinstance(view, dict):
            continue
        acceptance = view.get("acceptance")
        if not isinstance(acceptance, list):
            continue
        for index, _item in enumerate(acceptance, start=1):
            anchors.add(f"ACC:T{task_id}.{index}")
    return anchors


def _check_human_obligation(label: str, obligation: dict[str, Any], errors: list[str]) -> None:
    primary = obligation.get("primary_evidence")
    if (
        obligation.get("human_evidence_required") is not True
        or not isinstance(primary, list)
        or not primary
        or any(not str(item or "").strip() for item in primary)
    ):
        errors.append(f"{label}: human manual preflight requires bound primary_evidence and human_evidence_required=true")
    status = str(obligation.get("human_evidence_status") or "").strip().lower()
    if status not in {"pending", "failed", "passed"}:
        errors.append(f"{label}: human manual preflight requires explicit pending/failed/passed status")
    if status == "passed" and not str(obligation.get("human_evidence_revision") or "").strip():
        errors.append(f"{label}: passed human evidence requires human_evidence_revision")


def _has_valid_mvg_manifest(primary: Any, expected_mode: str, root: Path) -> bool:
    if not isinstance(primary, list):
        return False
    manifest_refs = [
        str(item or "").strip().replace("\\", "/")
        for item in primary
        if isinstance(item, str)
        and str(item or "").strip().replace("\\", "/").startswith("docs/testing/mvg/")
        and str(item or "").strip().lower().endswith(".json")
    ]
    for manifest_ref in manifest_refs:
        manifest_path = root / manifest_ref
        try:
            manifest_payload = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        coverage = manifest_payload.get("coverage") if isinstance(manifest_payload, dict) else None
        if isinstance(coverage, dict) and str(coverage.get("mode") or "").strip().lower() == expected_mode:
            return True
    return False


def _classify_obligation(
    label: str,
    obligation: dict[str, Any],
    root: Path,
    automated: list[str],
    integration: list[str],
    human: list[str],
    errors: list[str],
) -> None:
    surface = str(obligation.get("verification_surface") or "").strip()
    if surface == "human-experience":
        human.append(label)
        _check_human_obligation(label, obligation, errors)
    elif surface == "player-journey":
        journey_scope = str(obligation.get("journey_scope") or "task-local").strip().lower()
        if journey_scope == "task-local":
            automated.append(label)
        elif journey_scope in {"mvg-critical", "mvg-full"}:
            integration.append(label)
            expected_mode = "critical" if journey_scope == "mvg-critical" else "full"
            if not _has_valid_mvg_manifest(obligation.get("primary_evidence"), expected_mode, root):
                errors.append(
                    f"{label}: {journey_scope} requires a readable docs/testing/mvg manifest "
                    f"with coverage.mode={expected_mode}"
                )
        else:
            errors.append(f"{label}: invalid journey_scope={journey_scope or '<missing>'}")
    elif surface in {"core-behavior", "godot-scene"}:
        automated.append(label)
    else:
        errors.append(f"{label}: invalid or missing verification_surface")


def green_prerequisite_surface_state(triplet: Any | None, *, tdd_mod: Any) -> dict[str, Any]:
    if triplet is None:
        return _empty_surface_state()
    mapping = tdd_mod.collect_acceptance_verification(triplet)
    if not mapping:
        return _empty_surface_state()

    task_id = str(getattr(triplet, "task_id", "") or "").strip()
    acceptance_anchors = _collect_acceptance_anchors(triplet, task_id)
    automated: list[str] = []
    integration: list[str] = []
    human: list[str] = []
    errors: list[str] = []
    root = tdd_mod.repo_root()

    for anchor, row in sorted(mapping.items()):
        obligations = row.get("obligations") if isinstance(row, dict) else None
        rows = obligations if isinstance(obligations, list) and obligations else [row]
        for index, obligation in enumerate(rows, start=1):
            if not isinstance(obligation, dict):
                errors.append(f"{anchor}: verification obligation #{index} must be an object")
                continue
            label = f"{anchor}#{str(obligation.get('obligation_id') or '').strip() or index}" if isinstance(obligations, list) else anchor
            _classify_obligation(label, obligation, root, automated, integration, human, errors)

    unclassified = sorted(anchor for anchor in acceptance_anchors if anchor not in mapping)
    manual_only = bool(mapping) and bool(human) and not automated and not integration and not unclassified and not errors
    red_not_required = bool(mapping) and bool(human or integration) and not automated and not unclassified and not errors
    return {
        "metadata_present": True,
        "manual_only": manual_only,
        "red_not_required": red_not_required,
        "automated_obligations": automated,
        "integration_obligations": integration,
        "human_obligations": human,
        "unclassified_anchors": unclassified,
        "errors": errors,
    }


def _inspect_red_first_payload(payload: dict[str, Any], errors: list[str], failed_refs: list[str]) -> None:
    if str(payload.get("tdd_stage") or "").strip().lower() != "red-first":
        errors.append("latest acceptance test summary is not red-first")
    results = payload.get("results")
    if isinstance(results, list):
        for item in results:
            if isinstance(item, dict) and str(item.get("status") or "").strip().lower() == "fail":
                failed_refs.append(str(item.get("ref") or "").strip())
    if failed_refs:
        errors.append(f"red-first summary contains failed refs: {len(failed_refs)}")
    if int(payload.get("created") or 0) > 0:
        red_verify = payload.get("red_verify")
        red_status = str(red_verify.get("status") or "").strip().lower() if isinstance(red_verify, dict) else ""
        if red_status != "ok":
            errors.append("red-first created new tests but red_verify.status is not ok")


def validate_green_red_prerequisite(
    *,
    task_id: str,
    out_dir: Path,
    triplet: Any | None = None,
    tdd_mod: Any,
) -> dict[str, Any]:
    surface_state = tdd_mod._green_prerequisite_surface_state(triplet)
    errors: list[str] = list(surface_state.get("errors") or [])
    failed_refs: list[str] = []
    summary_path: Path | None = None
    if surface_state.get("unclassified_anchors"):
        errors.append(
            "verification surface metadata is partial; unclassified anchors cannot waive RED: "
            + ", ".join(surface_state["unclassified_anchors"])
        )
    if not surface_state.get("red_not_required"):
        summary_path, payload = tdd_mod._find_latest_red_first_summary(task_id)
        if summary_path is None:
            errors.append("missing red-first summary: run workflow chapter 6.4 first")
        else:
            _inspect_red_first_payload(payload, errors, failed_refs)

    log_path = out_dir / "validate_green_red_prerequisite.log"
    lines = [
        f"task_id={task_id}",
        f"summary_path={summary_path if summary_path is not None else ''}",
        f"errors={len(errors)}",
        f"manual_only={bool(surface_state.get('manual_only'))}",
        f"red_not_required={bool(surface_state.get('red_not_required'))}",
        f"automated_obligations={len(surface_state.get('automated_obligations') or [])}",
        f"integration_obligations={len(surface_state.get('integration_obligations') or [])}",
        f"human_obligations={len(surface_state.get('human_obligations') or [])}",
        *(f"FAILED_REF: {ref}" for ref in failed_refs[:30]),
        *(f"ERROR: {err}" for err in errors),
    ]
    tdd_mod.write_text(log_path, "\n".join(lines) + "\n")
    return {
        "name": "validate_green_red_prerequisite",
        "cmd": ["internal:validate_green_red_prerequisite"],
        "rc": 0 if not errors else 1,
        "log": str(log_path),
        "status": "ok" if not errors else "fail",
        "summary_path": str(summary_path) if summary_path is not None else "",
        "manual_only": bool(surface_state.get("manual_only")),
        "red_not_required": bool(surface_state.get("red_not_required")),
        "automated_obligations": list(surface_state.get("automated_obligations") or []),
        "integration_obligations": list(surface_state.get("integration_obligations") or []),
        "human_obligations": list(surface_state.get("human_obligations") or []),
        "unclassified_anchors": list(surface_state.get("unclassified_anchors") or []),
        "errors": errors,
    }


def validate_refactor_green_prerequisite(*, task_id: str, out_dir: Path, tdd_mod: Any) -> dict[str, Any]:
    summary_path, payload = tdd_mod._find_latest_green_summary(task_id)
    errors: list[str] = []
    if summary_path is None:
        errors.append("missing green summary: run workflow chapter 6.5 first")
    elif str(payload.get("status") or "").strip().lower() != "ok":
        errors.append(f"latest green summary status is not ok: {payload.get('status')}")

    log_path = out_dir / "validate_refactor_green_prerequisite.log"
    lines = [
        f"task_id={task_id}",
        f"summary_path={summary_path if summary_path is not None else ''}",
        f"errors={len(errors)}",
        *(f"ERROR: {err}" for err in errors),
    ]
    tdd_mod.write_text(log_path, "\n".join(lines) + "\n")
    return {
        "name": "validate_refactor_green_prerequisite",
        "cmd": ["internal:validate_refactor_green_prerequisite"],
        "rc": 0 if not errors else 1,
        "log": str(log_path),
        "status": "ok" if not errors else "fail",
        "summary_path": str(summary_path) if summary_path is not None else "",
        "errors": errors,
    }


def run_task_preflight(*, triplet: Any, out_dir: Path, tdd_mod: Any) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    task_id = str(getattr(triplet, "task_id", "") or "").strip()
    master = dict(getattr(triplet, "master", {}) or {})
    back = dict(getattr(triplet, "back", {}) or {})
    gameplay = dict(getattr(triplet, "gameplay", {}) or {})

    if not task_id:
        errors.append("missing task_id in triplet")
    if not str(master.get("title") or "").strip():
        errors.append("missing master.title")
    if not isinstance(back.get("acceptance"), list):
        warnings.append("missing back.acceptance list")
    if not isinstance(gameplay.get("acceptance"), list):
        warnings.append("missing gameplay.acceptance list")

    payload = {"task_id": task_id, "errors": errors, "warnings": warnings, "status": "ok" if not errors else "fail"}
    out_json = out_dir / "task-preflight.json"
    tdd_mod.write_json(out_json, payload)
    log_path = out_dir / "task-preflight.log"
    if errors:
        tdd_mod.write_text(log_path, "\n".join(f"ERROR: {item}" for item in errors) + "\n")
        return {
            "name": "task_preflight",
            "cmd": ["internal:task_preflight"],
            "rc": 1,
            "log": str(log_path),
            "status": "fail",
            "errors": errors,
            "warnings": warnings,
            "out": str(out_json),
        }
    lines = [f"OK: task_id={task_id}", f"warnings={len(warnings)}", *(f"WARN: {item}" for item in warnings)]
    tdd_mod.write_text(log_path, "\n".join(lines) + "\n")
    return {
        "name": "task_preflight",
        "cmd": ["internal:task_preflight"],
        "rc": 0,
        "log": str(log_path),
        "status": "ok",
        "warnings": warnings,
        "out": str(out_json),
    }


def bind_prereq_helpers(tdd_mod: Any) -> dict[str, Any]:
    return {
        "_find_latest_red_first_summary": lambda task_id: find_latest_red_first_summary(task_id, tdd_mod=tdd_mod),
        "_find_latest_green_summary": lambda task_id: find_latest_green_summary(task_id, tdd_mod=tdd_mod),
        "_green_prerequisite_surface_state": lambda triplet: green_prerequisite_surface_state(triplet, tdd_mod=tdd_mod),
        "validate_green_red_prerequisite": lambda *, task_id, out_dir, triplet=None: validate_green_red_prerequisite(
            task_id=task_id, out_dir=out_dir, triplet=triplet, tdd_mod=tdd_mod
        ),
        "validate_refactor_green_prerequisite": lambda *, task_id, out_dir: validate_refactor_green_prerequisite(
            task_id=task_id, out_dir=out_dir, tdd_mod=tdd_mod
        ),
        "run_task_preflight": lambda *, triplet, out_dir: run_task_preflight(
            triplet=triplet, out_dir=out_dir, tdd_mod=tdd_mod
        ),
    }
