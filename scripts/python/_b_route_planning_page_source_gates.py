"""Planning page source gates."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _gate(
    _owner, stage: str, allowed: bool, *, cli: str, cli_stages: tuple[str, ...],
    diagnostics: list[dict[str, Any]], evidence: Any, **extra: Any,
) -> dict[str, Any]:
    return {"stage": stage, "allowed": bool(allowed), "cli": cli, "cli_stages": list(cli_stages),
            "requires_tasks": False if stage in ("3A", "3B") else extra.pop("requires_tasks", True),
            "requires_chapter5_readiness": False if stage in ("3A", "3B", "3C")
            else extra.pop("requires_chapter5_readiness", True),
            "allow_unready_permitted": False, "draft_permitted": False,
            "diagnostics": diagnostics, "evidence": evidence, **extra}


def _read_main_snapshot(_owner, root: Path) -> Any | None:
    if not (root / ".git").exists() or _owner._main_ref(root) is None:
        return None
    try:
        from _knowledge_catalog_builder import LocalMainSnapshot
        return LocalMainSnapshot(root, "refs/heads/main")
    except (OSError, ValueError, _owner.subprocess.SubprocessError):
        return None


def gate_3a_sources(_owner, root: Path, *, mode: str) -> dict[str, Any]:
    diagnostics: list[dict[str, Any]] = []
    sources: list[Any] = []
    snapshot = _owner._read_main_snapshot(root) if mode == "main" else None
    if snapshot is not None:
        problem = None
        if _owner.SOURCE_SET_PATH not in snapshot.paths:
            value = None
        else:
            try:
                value = _owner.codec.strict_json_loads(snapshot.read_bytes(_owner.SOURCE_SET_PATH))
            except _owner.codec.CodecError as err:
                diag = err.diagnostic
                value = None
                problem = _owner.codec.Diagnostic(diag.reason_code, diag.stage or _owner.codec.Stage.DECODE, _owner.SOURCE_SET_PATH,
                                           diag.expected, diag.actual, _owner.SOURCE_SET_PATH).to_dict()
            except (OSError, _owner.subprocess.SubprocessError, ValueError) as exc:
                value = None
                problem = _owner._diag(_owner.codec.ReasonCode.READ_ERROR, _owner.codec.Stage.CONTENT, _owner.SOURCE_SET_PATH,
                                "readable committed source-set JSON on refs/heads/main", str(exc)[:200],
                                _owner.SOURCE_SET_PATH)
    else:
        value, problem = _owner._read_json(root, _owner.SOURCE_SET_PATH)
    if problem is not None:
        diagnostics.append(problem)
    elif value is None:
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.FILE_NOT_FOUND, _owner.codec.Stage.REFERENCE, _owner.SOURCE_SET_PATH,
                                 "versioned Chapter 3 source set with registered sources", None, _owner.SOURCE_SET_PATH))
    elif not isinstance(value, dict):
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.INVALID_TYPE, _owner.codec.Stage.SCHEMA, _owner.SOURCE_SET_PATH,
                                 "source-set JSON object", type(value).__name__, _owner.SOURCE_SET_PATH))
    else:
        for key in ("active_sources", "active_patterns", "sources"):
            if isinstance(value.get(key), list):
                sources.extend(value[key])
        if not sources:
            diagnostics.append(_owner._diag(_owner.codec.ReasonCode.MISSING_REQUIRED_FIELD, _owner.codec.Stage.SCHEMA, _owner.SOURCE_SET_PATH,
                                     "nonempty active_sources/active_patterns/sources", sorted(value),
                                     _owner.SOURCE_SET_PATH))
        elif snapshot is not None:
            committed_paths = set(snapshot.paths)
            explicit_sources = [p for p in (value.get("active_sources") or []) if type(p) is str and p.strip()]
            missing = [p for p in explicit_sources if p not in committed_paths]
            if missing:
                diagnostics.append(_owner._diag(_owner.codec.ReasonCode.FILE_NOT_FOUND, _owner.codec.Stage.REFERENCE, missing[0],
                                         "registered source file committed on refs/heads/main", missing[:20],
                                         _owner.SOURCE_SET_PATH))
            elif not explicit_sources:
                patterns = [p for p in (value.get("active_patterns") or []) + (value.get("sources") or [])
                            if type(p) is str and p.strip()]
                if patterns and not any(_owner.fnmatch.fnmatchcase(path, pat) for pat in patterns for path in committed_paths):
                    diagnostics.append(_owner._diag(_owner.codec.ReasonCode.FILE_NOT_FOUND, _owner.codec.Stage.REFERENCE, patterns[0],
                                             "registered source pattern matching committed files on refs/heads/main",
                                             patterns[:20], _owner.SOURCE_SET_PATH))
    return _owner._gate("3A", not diagnostics, cli="dev_cli.py b-route-sources", cli_stages=_owner.SOURCE_STAGES,
                 diagnostics=diagnostics,
                 evidence={"source_set": _owner.SOURCE_SET_PATH, "registered_sources": len(sources),
                           "snapshot_source": "refs/heads/main" if snapshot is not None else "workspace"},
                 action="3a_sources")


def _is_planning_eligible_3a_audit(_owner, value: dict[str, Any]) -> bool:
    """Match _b_route_source_audit.py and _b_route_planning_input.py:208-211 eligibility."""
    return (value.get("planning_eligible") is True
            and value.get("execution_complete") is not False
            and value.get("independent_audit") is not False
            and not value.get("semantic_blockers")
            and value.get("evidence_class") in (None, "real_model"))


def _three_a_reports(_owner, root: Path) -> list[dict[str, Any]]:
    """Bounded scan of real 3A independent source audit reports (and unaudited sources for visibility)."""
    found: list[dict[str, Any]] = []
    seen: set[str] = set()

    def record(rel: str, run: str, attempt: str, stage: str, *, allow_accept: bool) -> bool:
        if rel in seen:
            return len(found) >= _owner.MAX_REPORTS
        seen.add(rel)
        value, _problem = _owner._read_json(root, rel)
        if not isinstance(value, dict):
            return len(found) >= _owner.MAX_REPORTS
        accepted = bool(allow_accept and _owner._is_planning_eligible_3a_audit(value))
        found.append({"path": rel, "run_id": run, "attempt_id": attempt, "stage": stage,
                      "accepted": accepted, "planning_eligible": value.get("planning_eligible") is True,
                      "formal_adoption": False})
        return len(found) >= _owner.MAX_REPORTS

    def scan_audit_root(base: str) -> bool:
        if _owner._safe_path(root, base) is None or not (root / base).is_dir():
            return False
        for run in _owner._children(root, base, limit=_owner.MAX_RUN_DIRS)[1]:
            files, attempts = _owner._children(root, f"{base}/{run}", limit=_owner.MAX_ATTEMPTS)
            if "report.json" in files:
                if record(f"{base}/{run}/report.json", run, "default", "audit", allow_accept=True):
                    return True
            for attempt in attempts:
                if record(f"{base}/{run}/{attempt}/report.json", run, attempt, "audit", allow_accept=True):
                    return True
        return False

    _files, ci_dirs = _owner._children(root, "logs/ci", limit=10_000)
    dated = sorted((name for name in ci_dirs if _owner.re.fullmatch(r"\d{4}-\d{2}-\d{2}", name)), reverse=True)
    # 1. Real 3A independent source audit reports: logs/ci/<date>/b-route-source-audit/<run>/<attempt>/report.json
    for date in dated[:_owner.MAX_LOG_DATES]:
        if scan_audit_root(f"logs/ci/{date}/{_owner.SOURCE_AUDIT_DIR_NAME}"):
            return found
    # 2. Undated 3A independent source audit reports: logs/ci/b-route-source-audit/<run>/<attempt>/report.json
    if scan_audit_root(f"logs/ci/{_owner.SOURCE_AUDIT_DIR_NAME}"):
        return found
    # 3. 3A sources verify (only if planning_eligible is True) and account/audit for visibility.
    for date in dated[:_owner.MAX_LOG_DATES]:
        base = f"logs/ci/{date}/{_owner.SOURCES_DIR_NAME}"
        if _owner._safe_path(root, base) is None or not (root / base).is_dir():
            continue
        for run in _owner._children(root, base, limit=_owner.MAX_RUN_DIRS)[1]:
            for attempt in _owner._children(root, f"{base}/{run}", limit=_owner.MAX_ATTEMPTS)[1]:
                for stage in ("verify", "audit", "account"):
                    rel = f"{base}/{run}/{attempt}/{stage}/report.json"
                    # Unaudited account reports NEVER unlock stage_3b_planning.
                    if record(rel, run, attempt, stage, allow_accept=stage == "verify"):
                        return found
    return found


def gate_3b_planning(_owner, root: Path, gate_3a: dict[str, Any]) -> dict[str, Any]:
    reports = _owner._three_a_reports(root)
    accepted = [row for row in reports if row["accepted"]]
    diagnostics: list[dict[str, Any]] = []
    if not gate_3a["allowed"]:
        diagnostics.extend(gate_3a["diagnostics"])
    if not accepted:
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING, _owner.codec.Stage.TARGET,
                                 "3a-source-audit",
                                 "accepted 3A independent source audit report with planning_eligible=true for --input-stage 3b",
                                 {"reports_found": len(reports), "accepted": 0}, _owner.SOURCE_SET_PATH))
    return _owner._gate("3B", not diagnostics, cli="plan_capabilities.py|plan_mvg.py --input-stage 3b; b-route-adoption",
                 cli_stages=_owner.PLANNER_NEW_STAGES + _owner.PLANNER_RESUME_STAGES, diagnostics=diagnostics,
                 evidence={"accepted_3a_reports": accepted[:20], "reports_found": len(reports)},
                 actions=["3b_capability", "3b_mvg", "3b_adoption"])
