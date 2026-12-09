"""Track deferrable findings, manifest data, and live reverification."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _validate_technical_debt_findings(m, task_id: int, findings: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Validate that all findings are eligible P2..P4 non-P1-floor items without touching disk."""
    normalized: list[dict[str, str]] = []
    for item in findings:
        sev = str(item.get("priority") or item.get("severity") or "").strip().upper()
        cat = str(item.get("category") or item.get("finding_type") or "chapter5").strip().lower()
        if sev in m.P0_P1_SEVERITIES or cat in m.P1_FLOOR_CATEGORIES or sev not in m.DEFERRABLE_SEVERITIES:
            m._fail(
                m.codec.ReasonCode.SEMANTIC_ERROR,
                stage=m.codec.Stage.CONTENT,
                entity_id=str(task_id),
                expected="only P2/P3/P4 non-P1-floor findings may be recorded in technical-debt.md",
                actual={"severity": sev, "category": cat, "finding_id": item.get("finding_id")},
                resume_ref=m.TECHNICAL_DEBT_PATH,
            )
        fid = str(item.get("finding_id") or "").strip()
        msg = str(item.get("reason") or item.get("message") or item.get("status") or "").strip()
        if not fid:
            fid = m._stable_finding_id("ch5", cat, msg, str(task_id))
        normalized.append({"finding_id": fid, "severity": sev, "category": cat, "message": msg or "deferred concern"})
    normalized.sort(key=lambda row: row["finding_id"])
    return normalized


def record_technical_debt_findings(m, root: Path | str, task_id: int, findings: list[dict[str, Any]]) -> list[str]:
    """Record eligible P2..P4 findings in docs/technical-debt.md; forbid P0/P1 parking."""
    root_path = Path(root).resolve()
    debt_path = root_path / m.TECHNICAL_DEBT_PATH
    normalized = m._validate_technical_debt_findings(task_id, findings)
    existing = debt_path.read_text(encoding="utf-8") if debt_path.is_file() else "# Technical Debt Register\n\n"
    existing_norm = existing.replace("\r\n", "\n")

    section_lines = [f"### Task {task_id} (B-route Chapter 5 Concerns)"]
    for row in normalized:
        section_lines.append(
            f"- [{row['severity']}] ({row['category']}) {row['message']} {{finding_id={row['finding_id']}}}"
        )
    task_section = "\n".join(section_lines) + "\n"

    if m._DEBT_BEGIN in existing_norm and m._DEBT_END in existing_norm:
        pre, rest = existing_norm.split(m._DEBT_BEGIN, 1)
        body, post = rest.split(m._DEBT_END, 1)
        body = body.strip("\n")
        pattern = m.re.compile(
            rf"(?ms)^### Task {task_id} \(B-route Chapter 5 Concerns\)\n.*?(?=^### Task \d+ |\Z)"
        )
        if pattern.search(body):
            replacement = task_section + "\n"
            new_body = pattern.sub(lambda _: replacement, body).rstrip("\n")
        else:
            new_body = (body + "\n\n" + task_section.rstrip("\n")).strip("\n") if body else task_section.rstrip("\n")
        updated = f"{pre}{m._DEBT_BEGIN}\n{new_body}\n{m._DEBT_END}{post}"
    else:
        suffix = "\n" if existing_norm.endswith("\n") else "\n\n"
        updated = (
            existing_norm
            + suffix
            + f"{m._DEBT_BEGIN}\n{task_section.rstrip()}\n{m._DEBT_END}\n"
        )

    debt_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = debt_path.with_name(debt_path.name + ".tmp")
    try:
        tmp.write_text(updated, encoding="utf-8", newline="\n")
        tmp.replace(debt_path)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass
    return [row["finding_id"] for row in normalized]


def verify_technical_debt_recorded(m, root: Path | str, task_id: int, findings: list[dict[str, Any]]) -> tuple[bool, list[str], list[str]]:
    """Verify every P2..P4 concern finding_id is recorded in this Task's managed section of docs/technical-debt.md."""
    root_path = Path(root).resolve()
    debt_path = root_path / m.TECHNICAL_DEBT_PATH
    text = debt_path.read_text(encoding="utf-8").replace("\r\n", "\n") if debt_path.is_file() else ""
    task_section_text = ""
    if m._DEBT_BEGIN in text and m._DEBT_END in text:
        _pre, rest = text.split(m._DEBT_BEGIN, 1)
        body, _post = rest.split(m._DEBT_END, 1)
        pattern = m.re.compile(
            rf"(?ms)^### Task {task_id} \(B-route Chapter 5 Concerns\)\n(.*?)(?=^### Task \d+ |\Z)"
        )
        match = pattern.search(body)
        if match:
            task_section_text = match.group(1)
    recorded: list[str] = []
    missing: list[str] = []
    for item in findings:
        fid = str(item.get("finding_id") or "").strip()
        if not fid:
            missing.append("<missing-finding-id>")
            continue
        if f"{{finding_id={fid}}}" in task_section_text:
            recorded.append(fid)
        else:
            missing.append(fid)
    return (len(missing) == 0), sorted(set(recorded)), sorted(set(missing))


def _load_bound_manifests(
    m,
    root: Path,
    loaded_bindings: dict[str, tuple[dict[str, Any], bytes, dict[str, Any], dict[str, Any]]],
    *,
    entity_id: str,
) -> dict[str, dict[str, Any]]:
    """Load and validate all MVG manifests referenced by Stage-5 bindings."""
    manifests: dict[str, dict[str, Any]] = {}
    for _pid, (_bref, _braw, bdoc, _mapping) in loaded_bindings.items():
        for obl in bdoc.get("obligations") or []:
            for vref in obl.get("verification_refs") or []:
                if vref.get("owner") not in ("manifest", "mvg_manifest"):
                    continue
                for frow in vref.get("files") or []:
                    mrel = m.preflight.path(frow["path"])
                    if mrel in manifests:
                        continue
                    mpath = root / mrel
                    if not mpath.is_file():
                        m._fail(
                            m.codec.ReasonCode.FILE_NOT_FOUND,
                            stage=m.codec.Stage.PATH,
                            entity_id=entity_id,
                            expected={"mvg_manifest": mrel, "return_stage": "5"},
                            actual={"exists": False, "return_stage": "5"},
                            resume_ref=mrel,
                        )
                    mraw = mpath.read_bytes()
                    actual_dg = m.codec.raw_digest(mraw)
                    if actual_dg != frow["raw_digest"]:
                        m._fail(
                            m.codec.ReasonCode.INPUT_STALE,
                            stage=m.codec.Stage.CONTENT,
                            entity_id=entity_id,
                            expected={"path": mrel, "raw_digest": frow["raw_digest"], "return_stage": "5"},
                            actual={"path": mrel, "raw_digest": actual_dg, "return_stage": "5"},
                            resume_ref=mrel,
                        )
                    manifests[mrel] = m.codec.strict_json_loads(mraw)
    return manifests


def _compute_live_reverification(
    m,
    task_id: int,
    *,
    master_tasks: dict[int, dict[str, Any]],
    loaded_plans: dict[str, tuple[dict[str, Any], bytes, dict[str, Any]]],
    loaded_bindings: dict[str, tuple[dict[str, Any], bytes, dict[str, Any], dict[str, Any]]],
    manifests: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Compute live read-only old-done reverification status without copying status into authority."""
    live_status = str(master_tasks[task_id].get("status", "")).strip().lower()
    is_old_done = live_status == "done"
    has_new_obligation = False
    planned_test_ids: set[str] = set()
    requires_on_done = False

    for pid in sorted(loaded_bindings):
        _bref, _braw, bdoc, _mapping = loaded_bindings[pid]
        _pref, _praw, pdoc = loaded_plans[pid]
        if bdoc.get("stage") != "5":
            continue
        s5_sem = m.stage5_obls.extract_stage5_semantics(
            pdoc, bdoc, master_tasks=master_tasks, manifests=manifests
        )
        reverification_summary = s5_sem.get("reverification_summary")
        rows = reverification_summary.get("tasks") if type(reverification_summary) is dict else []
        for row in rows or []:
            if row["task_id"] != task_id:
                continue
            if row.get("has_new_obligation"):
                has_new_obligation = True
            planned_test_ids.update(row.get("planned_test_ids") or [])
            if row.get("requires_reverification_on_done") or row.get("requires_reverification"):
                requires_on_done = True

    requires_reverification = bool(is_old_done and requires_on_done)
    return {
        "live_status": live_status,
        "is_old_done": is_old_done,
        "has_new_obligation": has_new_obligation,
        "planned_test_ids": sorted(planned_test_ids),
        "requires_reverification_on_done": requires_on_done,
        "requires_chapter6_reverification": requires_reverification,
        "old_done_covers_new_obligations": False,
    }


def _build_minimal_input_set_baseline(m, snapshot: dict[str, Any]) -> dict[str, Any]:
    return {
        "schema_version": m.input_set.SCHEMA,
        "task_id": snapshot["task_id"],
        "route": snapshot["route"],
        "uses_candidate_binding": snapshot["uses_candidate_binding"],
        "input_set_digest": snapshot["input_set_digest"],
        "items": m.deepcopy(snapshot["items"]),
    }


def _extract_return_stage_from_diag(m, diag: dict[str, Any]) -> str:
    for field in ("actual", "expected"):
        val = diag.get(field)
        if type(val) is dict and val.get("return_stage") in m.STAGE_RANK:
            return str(val["return_stage"])
    inferred = m.input_set._stage_for_diag(diag)
    return inferred if inferred in m.STAGE_RANK else "5"


def _blocked_response(
    m,
    *,
    task_id: int | None,
    operation: str | None,
    diagnostics: list[dict[str, Any]],
    return_stage: str | None,
    started: float,
    route: str = "blocked",
    reconciliation_path: str | None = None,
    readiness_path: str | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    elapsed = round(max(0.0, m.time.monotonic() - started), 6)
    inferred = return_stage or (m._extract_return_stage_from_diag(diagnostics[0]) if diagnostics else "5")
    payload: dict[str, Any] = {
        "schema_version": m.B_ROUTE_SCHEMA,
        "ok": False,
        "status": "blocked",
        "route": route,
        "task_id": task_id,
        "operation": operation,
        "readiness": "BLOCKED",
        "closure_allowed": False,
        "requires_chapter6_reverification": False,
        "old_done_covers_new_obligations": False,
        "input_set_digest": None,
        "applicable_set_digest": None,
        "scope_ids": [],
        "plan_refs": [],
        "binding_refs": [],
        "reconciliation_sha256": None,
        "return_stage": inferred,
        "metrics": {
            "active_elapsed_seconds": elapsed,
            "model_invocation_count": 0,
            "source_audit_reused": False,
            "reused_3a_proof_count": 0,
            "return_stage": inferred,
        },
        "reconciliation_path": reconciliation_path,
        "readiness_path": readiness_path,
        "diagnostics": diagnostics,
        **m.INVARIANT_FLAGS,
    }
    if extra:
        payload.update(extra)
    payload["runtime_verified"] = False
    payload["default_b_enabled"] = False
    return payload
