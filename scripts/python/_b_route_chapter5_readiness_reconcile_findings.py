"""Collect findings under the existing priority floor and record authorized concerns."""

from __future__ import annotations

from typing import Any
from pathlib import Path
from types import SimpleNamespace


def _check_reconciliation_quality_floor(m, decisions_doc, add_blocking) -> None:
    for fkey, fmsg in m._FORBIDDEN_DOWNGRADE_KEYS.items():
        if decisions_doc.get(fkey):
            add_blocking(
                {
                    "finding_type": "quality_floor",
                    "category": "artifact-integrity",
                    "status": f"forbidden_{fkey}",
                    "priority": "P0",
                    "reason": fmsg,
                },
                reason_code=m.codec.ReasonCode.SEMANTIC_ERROR,
                rstage="5",
            )

    fix_through = str(decisions_doc.get("fix_through") or "P1").strip().upper()
    if fix_through not in m.P0_P1_SEVERITIES:
        # fix_through must at least cover P1 (P1, P2, P3, P4 are valid thresholds; only "none" or invalid weakens P1 floor).
        if fix_through not in m.ALL_SEVERITIES:
            add_blocking(
                {
                    "finding_type": "quality_floor",
                    "category": "artifact-integrity",
                    "status": "invalid_fix_through_threshold",
                    "priority": "P0",
                    "reason": f"invalid or weakened fix_through threshold: {fix_through}",
                },
                rstage="5",
            )
    if fix_through == "P0":
        add_blocking(
            {
                "finding_type": "quality_floor",
                "category": "artifact-integrity",
                "status": "p1_floor_lowered",
                "priority": "P0",
                "reason": "fix_through=P0 lowers the mandatory P1 floor",
            },
            rstage="5",
        )


def _reconciliation_findings(m, entity_id: str):
    all_findings: list[dict[str, Any]] = []
    blocking_findings: list[dict[str, Any]] = []
    concern_findings: list[dict[str, Any]] = []
    diagnostics: list[dict[str, Any]] = []
    return_stages: list[str] = []

    def add_blocking(
        finding: dict[str, Any],
        *,
        reason_code: codec.ReasonCode = m.codec.ReasonCode.SEMANTIC_ERROR,
        rstage: str = "5",
        resume_ref: str | None = None,
    ) -> None:
        row = dict(finding)
        row.setdefault("priority", "P1")
        row["return_stage"] = rstage
        row.setdefault(
            "finding_id",
            m._stable_finding_id(
                "ch5",
                str(row.get("category") or row.get("finding_type") or "blocking"),
                str(row.get("reason") or row.get("status") or ""),
                entity_id,
            ),
        )
        all_findings.append(row)
        blocking_findings.append(row)
        return_stages.append(rstage)
        diagnostics.append(
            m._diag(
                reason_code,
                stage=m.codec.Stage.CONTENT,
                entity_id=entity_id,
                expected={"status": "resolved", "return_stage": rstage},
                actual={"finding": row.get("status"), "reason": row.get("reason"), "return_stage": rstage},
                resume_ref=resume_ref,
            )
        )

    def add_concern(finding: dict[str, Any], *, rstage: str = "5") -> None:
        row = dict(finding)
        sev = str(row.get("priority") or row.get("severity") or "P2").upper()
        cat = str(row.get("category") or row.get("finding_type") or "concern").lower()
        if sev in m.P0_P1_SEVERITIES or cat in m.P1_FLOOR_CATEGORIES:
            add_blocking(row, rstage=rstage)
            return
        row["priority"] = sev if sev in m.DEFERRABLE_SEVERITIES else "P2"
        row["return_stage"] = rstage
        row.setdefault(
            "finding_id",
            m._stable_finding_id("ch5", cat, str(row.get("reason") or row.get("status") or ""), entity_id),
        )
        all_findings.append(row)
        concern_findings.append(row)
    return SimpleNamespace(
        all_findings=all_findings, blocking_findings=blocking_findings, concern_findings=concern_findings,
        diagnostics=diagnostics, return_stages=return_stages,
        add_blocking=add_blocking, add_concern=add_concern,
    )


def _apply_explicit_review_findings(m, decisions_doc, entity_id, add_blocking, add_concern) -> None:
    # 5h. Merge BOTH findings AND review_findings from decisions (strict schema + duplicate finding_id check).
    combined_raw_findings: list[tuple[str, Any]] = []
    for fkey in ("findings", "review_findings"):
        if fkey in decisions_doc and decisions_doc[fkey] is not None:
            raw_list = decisions_doc[fkey]
            if type(raw_list) is not list:
                add_blocking(
                    {
                        "finding_type": "decisions_schema",
                        "status": "invalid_decisions_schema",
                        "priority": "P1",
                        "field": fkey,
                        "reason": f"decisions.{fkey} must be a list",
                    },
                    rstage="5",
                )
            else:
                for entry in raw_list:
                    combined_raw_findings.append((fkey, entry))

    seen_explicit_fids: set[str] = set()
    for fkey, raw_f in combined_raw_findings:
        if type(raw_f) is not dict:
            add_blocking(
                {
                    "finding_type": "decisions_schema",
                    "status": "invalid_decisions_schema",
                    "priority": "P1",
                    "field": fkey,
                    "reason": f"decisions.{fkey} contains non-object entry",
                },
                rstage="5",
            )
            continue
        explicit_fid = str(raw_f.get("finding_id") or "").strip()
        if explicit_fid:
            if explicit_fid in seen_explicit_fids:
                add_blocking(
                    {
                        "finding_type": "decisions_schema",
                        "status": "duplicate_decision_key",
                        "priority": "P1",
                        "field": fkey,
                        "finding_id": explicit_fid,
                        "reason": f"duplicate explicit finding_id={explicit_fid}",
                    },
                    rstage="5",
                )
                continue
            seen_explicit_fids.add(explicit_fid)
        sev = str(raw_f.get("priority") or raw_f.get("severity") or "P1").strip().upper()
        cat = str(raw_f.get("category") or raw_f.get("finding_type") or "review").strip().lower()
        msg = str(raw_f.get("reason") or raw_f.get("message") or "").strip()
        fid = explicit_fid or m._stable_finding_id("ch5", cat, msg, entity_id)
        f_stage = str(raw_f.get("return_stage") or "5")
        if f_stage not in m.STAGE_RANK:
            f_stage = "5"
        normalized_f = {
            "finding_id": fid,
            "finding_type": raw_f.get("finding_type") or "review_finding",
            "category": cat,
            "status": raw_f.get("status") or "review_finding",
            "priority": sev,
            "reason": msg or "explicit Chapter 5 review finding",
            "source_path": raw_f.get("source_path"),
        }
        if sev not in m.ALL_SEVERITIES or sev in m.P0_P1_SEVERITIES or cat in m.P1_FLOOR_CATEGORIES:
            add_blocking(normalized_f, rstage=f_stage)
        else:
            add_concern(normalized_f, rstage=f_stage)


def _record_reconciliation_concerns(
    m,
    root_path: Path, validated_tid: int, entity_id: str, decisions_doc: dict[str, Any], findings,
    write_artifacts: bool, record_technical_debt: bool,
) -> tuple[bool, list[str]]:
    allow_concerns = bool(decisions_doc.get("allow_concerns", False))
    if findings.blocking_findings or not findings.concern_findings:
        return allow_concerns, []
    if not allow_concerns:
        _report_disallowed_concerns(m, entity_id, findings)
        return allow_concerns, []
    if record_technical_debt:
        if not write_artifacts:
            validated = m._validate_technical_debt_findings(validated_tid, findings.concern_findings)
            return allow_concerns, [row["finding_id"] for row in validated]
        m.record_technical_debt_findings(root_path, validated_tid, findings.concern_findings)
    all_recorded, recorded_ids, missing_ids = m.verify_technical_debt_recorded(
        root_path, validated_tid, findings.concern_findings,
    )
    if not all_recorded:
        _report_missing_concerns(m, findings.add_blocking, missing_ids)
    return allow_concerns, recorded_ids


def _report_disallowed_concerns(m, entity_id, findings) -> None:
    return_stages = findings.return_stages
    diagnostics = findings.diagnostics
    concern_findings = findings.concern_findings
    return_stages.append("5")
    diagnostics.append(
        m._diag(
            m.codec.ReasonCode.SEMANTIC_ERROR,
            stage=m.codec.Stage.CONTENT,
            entity_id=entity_id,
            expected={"allow_concerns": True, "technical_debt_recorded": True, "return_stage": "5"},
            actual={"allow_concerns": False, "concern_count": len(concern_findings), "return_stage": "5"},
        )
    )


def _report_missing_concerns(m, add_blocking, missing_ids) -> None:
    add_blocking(
        {
            "finding_type": "technical_debt",
            "category": "artifact-integrity",
            "status": "technical_debt_unrecorded",
            "priority": "P1",
            "missing_finding_ids": missing_ids,
            "reason": f"P2..P4 concerns require recording in {m.TECHNICAL_DEBT_PATH}: {missing_ids}",
        },
        rstage="5",
        resume_ref=m.TECHNICAL_DEBT_PATH,
    )
