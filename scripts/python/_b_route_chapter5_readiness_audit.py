"""Verify current 3A audit evidence and sealed source digests."""

from __future__ import annotations

from typing import Any

from pathlib import Path


def _verify_3a_source_audit(
    m,
    root: Path,
    rel_ref: str,
    *,
    scope_hint: str | None,
    expected_sources_by_path: dict[str, str] | None,
    expected_manifest_digests: set[str] | None,
    entity_id: str,
) -> str:
    """Read-only validate a 3A source_audit event.json/report.json or newrouge.b-route-source-audit.v1 artifact."""
    root_resolved = Path(root).resolve()
    obs, target_rel, report_doc = _read_source_audit_report(m, root_resolved, rel_ref, entity_id)
    parent_dir = (root_resolved / target_rel).parent
    is_event_bundle = (
        "/b-route-source-audit/" in target_rel
        or (parent_dir / "proof.json").is_file()
        or (parent_dir / "event.json").is_file()
    )
    expected_sources = dict(expected_sources_by_path or {})
    expected_manifests = set(expected_manifest_digests or ())

    if is_event_bundle:
        return _verify_source_audit_bundle(m, obs, target_rel, report_doc, scope_hint,
                                           expected_sources, entity_id)
    _validate_source_audit_report(m, report_doc, target_rel, entity_id)
    _verify_source_audit_digests(m, root_resolved, report_doc, target_rel, expected_sources,
                                 expected_manifests, entity_id)
    return target_rel


def _read_source_audit_report(m, root_resolved: Path, rel_ref: str, entity_id: str):
    _target, norm_rel = m._validate_log_path(root_resolved, rel_ref, require_logs=False)
    target_rel = norm_rel
    if norm_rel == "event.json" or norm_rel.endswith("/event.json"):
        sibling_report = norm_rel[: -len("event.json")] + "report.json"
        if not (root_resolved / sibling_report).is_file():
            m._fail(
                m.codec.ReasonCode.FILE_NOT_FOUND,
                stage=m.codec.Stage.PATH,
                entity_id=entity_id,
                expected={"sibling_report_json": sibling_report, "return_stage": "3A"},
                actual={"exists": False, "return_stage": "3A"},
                resume_ref=norm_rel,
            )
        target_rel = sibling_report

    obs = m.b_sources.Observations(root_resolved)
    try:
        report_doc = obs.json(target_rel)
    except m.codec.CodecError as err:
        d = err.diagnostic
        m._fail(
            d.reason_code,
            stage=d.stage or m.codec.Stage.CONTENT,
            entity_id=entity_id,
            expected={"audit_ref": target_rel, "expected": d.expected, "return_stage": "3A"},
            actual={"actual": d.actual, "return_stage": "3A"},
            resume_ref=target_rel,
        )
    except Exception as exc:
        m._fail(
            m.codec.ReasonCode.FILE_NOT_FOUND if isinstance(exc, FileNotFoundError) else m.codec.ReasonCode.READ_ERROR,
            stage=m.codec.Stage.PATH,
            entity_id=entity_id,
            expected={"valid_3a_source_audit_proof": target_rel, "return_stage": "3A"},
            actual={"error": f"{type(exc).__name__}: {exc}", "return_stage": "3A"},
            resume_ref=target_rel,
        )

    if type(report_doc) is not dict or report_doc.get("schema_version") != m.source_audit.SCHEMA:
        m._fail(
            m.codec.ReasonCode.SCHEMA_MISMATCH,
            stage=m.codec.Stage.SCHEMA,
            entity_id=entity_id,
            expected={"schema_version": m.source_audit.SCHEMA, "return_stage": "3A"},
            actual={
                "schema_version": report_doc.get("schema_version") if type(report_doc) is dict else type(report_doc).__name__,
                "return_stage": "3A",
            },
            resume_ref=target_rel,
        )
    return obs, target_rel, report_doc


def _verify_source_audit_bundle(
    m,
    obs, target_rel: str, report_doc: dict[str, Any], scope_hint: str | None,
    expected_sources: dict[str, str], entity_id: str,
) -> str:
    scope_id = scope_hint or str(report_doc.get("scope_id") or "")
    try:
        proof = m.source_audit.verify_current_proof(obs, target_rel, scope_id=scope_id)
        obs.verify()
    except m.codec.CodecError as err:
        d = err.diagnostic
        m._fail(
            d.reason_code,
            stage=d.stage or m.codec.Stage.CONTENT,
            entity_id=entity_id,
            expected={"audit_ref": target_rel, "expected": d.expected, "return_stage": "3A"},
            actual={"actual": d.actual, "return_stage": "3A"},
            resume_ref=target_rel,
        )
    except Exception as exc:
        m._fail(
            m.codec.ReasonCode.INPUT_STALE,
            stage=m.codec.Stage.CONTENT,
            entity_id=entity_id,
            expected={"valid_3a_source_audit_proof": target_rel, "return_stage": "3A"},
            actual={"error": f"{type(exc).__name__}: {exc}", "return_stage": "3A"},
            resume_ref=target_rel,
        )
    rep = proof["report"]
    comp = proof.get("comparison") or {}
    if rep.get("execution_complete") is not True or rep.get("independent_audit") is not True or rep.get("satisfied") is False:
        m._fail(
            m.codec.ReasonCode.SEMANTIC_ERROR,
            stage=m.codec.Stage.CONTENT,
            entity_id=entity_id,
            expected={"execution_complete": True, "independent_audit": True, "return_stage": "3A"},
            actual={
                "execution_complete": rep.get("execution_complete"),
                "independent_audit": rep.get("independent_audit"),
                "satisfied": rep.get("satisfied"),
                "return_stage": "3A",
            },
            resume_ref=target_rel,
        )
    if rep.get("semantic_blockers") or comp.get("findings") or rep.get("termination_reason") != "complete":
        m._fail(
            m.codec.ReasonCode.SEMANTIC_ERROR,
            stage=m.codec.Stage.CONTENT,
            entity_id=entity_id,
            expected={"semantic_blockers": [], "termination_reason": "complete", "return_stage": "3A"},
            actual={
                "semantic_blockers_count": len(rep.get("semantic_blockers") or []),
                "comparison_findings_count": len(comp.get("findings") or []),
                "termination_reason": rep.get("termination_reason"),
                "return_stage": "3A",
            },
            resume_ref=target_rel,
        )
    audited_files = {
        str(f.get("path")): str(f.get("raw_digest"))
        for f in (proof.get("bundle") or {}).get("files") or []
        if type(f) is dict and f.get("path")
    }
    for spath, expected_sdig in sorted(expected_sources.items()):
        actual_sdig = audited_files.get(spath)
        if actual_sdig != expected_sdig:
            m._fail(
                m.codec.ReasonCode.INPUT_STALE,
                stage=m.codec.Stage.CONTENT,
                entity_id=entity_id,
                expected={"path": spath, "raw_digest": expected_sdig, "return_stage": "3A"},
                actual={"path": spath, "raw_digest": actual_sdig, "return_stage": "3A"},
                resume_ref=target_rel,
            )
    return target_rel


def _validate_source_audit_report(m, report_doc: dict[str, Any], target_rel: str, entity_id: str) -> None:
    if "satisfied" in report_doc and report_doc["satisfied"] is not True:
        m._fail(
            m.codec.ReasonCode.SEMANTIC_ERROR,
            stage=m.codec.Stage.CONTENT,
            entity_id=entity_id,
            expected={"satisfied": True, "return_stage": "3A"},
            actual={"satisfied": report_doc.get("satisfied"), "return_stage": "3A"},
            resume_ref=target_rel,
        )
    if "execution_complete" in report_doc and report_doc["execution_complete"] is not True:
        m._fail(
            m.codec.ReasonCode.SEMANTIC_ERROR,
            stage=m.codec.Stage.CONTENT,
            entity_id=entity_id,
            expected={"execution_complete": True, "return_stage": "3A"},
            actual={"execution_complete": report_doc.get("execution_complete"), "return_stage": "3A"},
            resume_ref=target_rel,
        )
    if "independent_audit" in report_doc and report_doc["independent_audit"] is not True:
        m._fail(
            m.codec.ReasonCode.SEMANTIC_ERROR,
            stage=m.codec.Stage.CONTENT,
            entity_id=entity_id,
            expected={"independent_audit": True, "return_stage": "3A"},
            actual={"independent_audit": report_doc.get("independent_audit"), "return_stage": "3A"},
            resume_ref=target_rel,
        )
    if not (
        report_doc.get("satisfied") is True
        or (report_doc.get("execution_complete") is True and report_doc.get("independent_audit") is True)
    ):
        m._fail(
            m.codec.ReasonCode.SEMANTIC_ERROR,
            stage=m.codec.Stage.CONTENT,
            entity_id=entity_id,
            expected={"satisfied_or_complete_audit": True, "return_stage": "3A"},
            actual={"satisfied": report_doc.get("satisfied"), "execution_complete": report_doc.get("execution_complete"), "return_stage": "3A"},
            resume_ref=target_rel,
        )
    raw_blockers = list(report_doc.get("semantic_blockers") or [])
    raw_findings = list(report_doc.get("findings") or [])
    blocking_in_findings = [
        f
        for f in raw_findings
        if type(f) is dict and str(f.get("severity") or "blocking").strip().lower() in ("blocking", "p0", "p1")
    ]
    if (
        raw_blockers
        or blocking_in_findings
        or int(report_doc.get("blocking_count") or 0) > 0
        or report_doc.get("exit_code") not in (None, 0)
    ):
        m._fail(
            m.codec.ReasonCode.SEMANTIC_ERROR,
            stage=m.codec.Stage.CONTENT,
            entity_id=entity_id,
            expected={"blocking_findings": 0, "return_stage": "3A"},
            actual={
                "semantic_blockers_count": len(raw_blockers),
                "blocking_findings_count": len(blocking_in_findings),
                "blocking_count": report_doc.get("blocking_count"),
                "exit_code": report_doc.get("exit_code"),
                "return_stage": "3A",
            },
            resume_ref=target_rel,
        )


def _verify_source_audit_digests(
    m,
    root_resolved: Path, report_doc: dict[str, Any], target_rel: str,
    expected_sources: dict[str, str], expected_manifests: set[str], entity_id: str,
) -> None:
    artifact_manifest_dg = report_doc.get("source_manifest_digest") or report_doc.get("manifest_sha256")
    artifact_sources_map: dict[str, str] = {}
    raw_sources = report_doc.get("sources") or report_doc.get("source_digests")
    if type(raw_sources) is dict:
        for k, v in raw_sources.items():
            if type(k) is str and type(v) is str:
                artifact_sources_map[m.preflight.path(k.replace("\\", "/"))] = v
    elif type(raw_sources) is list:
        for row in raw_sources:
            if type(row) is dict and row.get("path"):
                dg = row.get("raw_digest") or row.get("sha256")
                if type(dg) is str:
                    artifact_sources_map[m.preflight.path(str(row["path"]).replace("\\", "/"))] = dg

    if not artifact_manifest_dg and not artifact_sources_map:
        m._fail(
            m.codec.ReasonCode.DIGEST_MISMATCH,
            stage=m.codec.Stage.CONTENT,
            entity_id=entity_id,
            expected={"source_digest_binding": True, "return_stage": "3A"},
            actual={"source_digest_binding": False, "return_stage": "3A"},
            resume_ref=target_rel,
        )
    if artifact_manifest_dg and expected_manifests and str(artifact_manifest_dg) not in expected_manifests:
        m._fail(
            m.codec.ReasonCode.INPUT_STALE,
            stage=m.codec.Stage.CONTENT,
            entity_id=entity_id,
            expected={"source_manifest_digest": sorted(expected_manifests), "return_stage": "3A"},
            actual={"source_manifest_digest": artifact_manifest_dg, "return_stage": "3A"},
            resume_ref=target_rel,
        )
    if artifact_sources_map:
        for spath, expected_sdig in sorted(expected_sources.items()):
            actual_sdig = artifact_sources_map.get(spath)
            if actual_sdig != expected_sdig:
                m._fail(
                    m.codec.ReasonCode.INPUT_STALE,
                    stage=m.codec.Stage.CONTENT,
                    entity_id=entity_id,
                    expected={"path": spath, "raw_digest": expected_sdig, "return_stage": "3A"},
                    actual={"path": spath, "raw_digest": actual_sdig, "return_stage": "3A"},
                    resume_ref=target_rel,
                )
        for spath, claimed_sdig in sorted(artifact_sources_map.items()):
            sfile = root_resolved / spath
            if not sfile.is_file():
                m._fail(
                    m.codec.ReasonCode.FILE_NOT_FOUND,
                    stage=m.codec.Stage.PATH,
                    entity_id=entity_id,
                    expected={"source_path": spath, "return_stage": "3A"},
                    actual={"exists": False, "return_stage": "3A"},
                    resume_ref=spath,
                )
            live_dg = m.codec.raw_digest(sfile.read_bytes())
            if live_dg != claimed_sdig:
                m._fail(
                    m.codec.ReasonCode.INPUT_STALE,
                    stage=m.codec.Stage.CONTENT,
                    entity_id=entity_id,
                    expected={"path": spath, "raw_digest": claimed_sdig, "return_stage": "3A"},
                    actual={"path": spath, "raw_digest": live_dg, "return_stage": "3A"},
                    resume_ref=spath,
                )
