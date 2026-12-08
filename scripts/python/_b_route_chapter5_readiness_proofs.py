"""Validate existing source identities, ledger evidence, and audit proofs."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def verify_3a_source_proofs(
    m,
    root: Path,
    *,
    loaded_plans: dict[str, tuple[dict[str, Any], bytes, dict[str, Any]]],
    sealed_digests: dict[str, str],
    explicit_audit_refs: list[str] | None,
    require_full_audit_proof: bool,
    entity_id: str,
) -> dict[str, Any]:
    """Read-only verify 3A source identities and proofs without rerunning 3A or invoking models."""
    source_revisions: list[str] = []
    verified_proof_refs: list[str] = []
    candidate_audit_refs: list[tuple[str, str | None]] = []
    expected_sources_by_path: dict[str, str] = {}
    expected_manifest_digests: set[str] = set()

    for ref_str in explicit_audit_refs or []:
        rel = m.preflight.path(str(ref_str).replace("\\", "/"))
        candidate_audit_refs.append((rel, None))

    for pid in sorted(loaded_plans):
        pref, _praw, pdoc = loaded_plans[pid]
        src_id = pdoc["source_identity"]
        srev = str(src_id["source_revision"])
        sdig = str(src_id["source_manifest_digest"])
        expected_manifest_digests.add(sdig)
        if srev not in source_revisions:
            source_revisions.append(srev)
        _verify_plan_source_identity(m,
            root, pref, pdoc, src_id, srev, sdig, sealed_digests, entity_id, expected_sources_by_path,
        )
        _collect_plan_proof_refs(m,
            root, pid, pref, pdoc, sealed_digests, entity_id, verified_proof_refs, candidate_audit_refs,
        )
    verified_full_audit_refs = _verify_full_source_audits(m,
        root, candidate_audit_refs, expected_sources_by_path, expected_manifest_digests,
        require_full_audit_proof, entity_id,
    )
    reuse_reason = (
        "read_only_3a_full_audit_proof_reused"
        if verified_full_audit_refs
        else "read_only_committed_3a_source_identity_and_proof_reused"
    )
    return {
        "reused": True,
        "reuse_reason": reuse_reason,
        "source_revisions": sorted(source_revisions),
        "verified_proof_refs": sorted(verified_proof_refs),
        "verified_full_audit_refs": sorted(verified_full_audit_refs),
        "reused_3a_proof_count": len(verified_full_audit_refs) or len(verified_proof_refs),
        "model_invocation_count": 0,
    }


def _verify_plan_source_identity(
    m,
    root: Path,
    pref: dict[str, Any],
    pdoc: dict[str, Any],
    src_id: dict[str, Any],
    srev: str,
    sdig: str,
    sealed_digests: dict[str, str],
    entity_id: str,
    expected_sources_by_path: dict[str, str],
) -> None:
    manifest_bytes_map = _read_source_identity_ref(m, root, src_id["manifest_ref"], sealed_digests, entity_id)
    ledger_bytes_map = _read_source_identity_ref(m, root, src_id["ledger_ref"], sealed_digests, entity_id)
    # Verify manifest & ledger internal bindings and live non-log source files when present on disk.
    manifest_path = m.preflight.path(src_id["manifest_ref"]["ref"].partition("#")[0])
    ledger_path = m.preflight.path(src_id["ledger_ref"]["ref"].partition("#")[0])
    m_raw = manifest_bytes_map.get(manifest_path)
    l_raw = ledger_bytes_map.get(ledger_path)
    if m_raw is not None:
        _verify_source_manifest(m, root, m_raw, manifest_path, srev, sdig, expected_sources_by_path, entity_id)
    block_ids = _verified_ledger_block_ids(m, l_raw, ledger_path, srev, sdig, entity_id) if l_raw is not None else None
    if block_ids is not None:
        for req in pdoc.get("requirements") or []:
            for bid in req.get("source_block_ids") or []:
                if str(bid) not in block_ids:
                    m._fail(
                        m.codec.ReasonCode.UNRESOLVED_REFERENCE,
                        stage=m.codec.Stage.REFERENCE,
                        entity_id=entity_id,
                        expected={"block_id": bid, "ledger": ledger_path, "return_stage": "3A"},
                        actual={"missing_block_id": bid, "requirement_id": req.get("requirement_id"), "return_stage": "3A"},
                        resume_ref=pref["path"],
                    )


def _read_source_identity_ref(m, root, ref, sealed_digests, entity_id):
    return m._read_owned_ref_bytes(
        root, ref, sealed_digests=sealed_digests, allow_sealed_logs=True, entity_id=entity_id, return_stage="3A",
    )


def _verify_source_manifest(
    m,
    root: Path,
    m_raw: bytes,
    manifest_path: str,
    srev: str,
    sdig: str,
    expected_sources_by_path: dict[str, str],
    entity_id: str,
) -> None:
    m_doc = m.codec.strict_json_loads(m_raw)
    if type(m_doc) is not dict:
        m._fail(
            m.codec.ReasonCode.SCHEMA_VALIDATION_FAILED,
            stage=m.codec.Stage.SCHEMA,
            entity_id=entity_id,
            expected={"schema": "source-manifest object", "return_stage": "3A"},
            actual={"type": type(m_doc).__name__, "return_stage": "3A"},
            resume_ref=manifest_path,
        )
    if str(m_doc.get("source_revision") or "") != srev:
        m._fail(
            m.codec.ReasonCode.INPUT_STALE,
            stage=m.codec.Stage.CONTENT,
            entity_id=entity_id,
            expected={"source_revision": srev, "return_stage": "3A"},
            actual={"source_revision": m_doc.get("source_revision"), "return_stage": "3A"},
            resume_ref=manifest_path,
        )
    if str(m_doc.get("manifest_sha256") or "") != sdig:
        m._fail(
            m.codec.ReasonCode.DIGEST_MISMATCH,
            stage=m.codec.Stage.CONTENT,
            entity_id=entity_id,
            expected={"manifest_sha256": sdig, "return_stage": "3A"},
            actual={"manifest_sha256": m_doc.get("manifest_sha256"), "return_stage": "3A"},
            resume_ref=manifest_path,
        )
    for srow in m_doc.get("sources") or []:
        if type(srow) is not dict or not srow.get("path"):
            continue
        srel = m.preflight.path(str(srow["path"]).replace("\\", "/"))
        sfile = root / srel
        if not sfile.is_file():
            m._fail(
                m.codec.ReasonCode.FILE_NOT_FOUND,
                stage=m.codec.Stage.PATH,
                entity_id=entity_id,
                expected={"source_path": srel, "return_stage": "3A"},
                actual={"exists": False, "return_stage": "3A"},
                resume_ref=srel,
            )
        raw_sbytes = sfile.read_bytes()
        live_sdig = m.codec.raw_digest(raw_sbytes)
        expected_sdig = str(srow.get("sha256") or "")
        if expected_sdig:
            if expected_sdig.startswith("sha256:"):
                sdig_ok = live_sdig == expected_sdig
            else:
                live_text_sha = m.hashlib.sha256(
                    sfile.read_text(encoding="utf-8").encode("utf-8")
                ).hexdigest()
                sdig_ok = (
                    live_text_sha == expected_sdig
                    or live_sdig.removeprefix("sha256:") == expected_sdig
                )
            if not sdig_ok:
                m._fail(
                    m.codec.ReasonCode.INPUT_STALE,
                    stage=m.codec.Stage.CONTENT,
                    entity_id=entity_id,
                    expected={"path": srel, "sha256": expected_sdig, "return_stage": "3A"},
                    actual={"path": srel, "sha256": live_sdig, "return_stage": "3A"},
                    resume_ref=srel,
                )
        expected_sources_by_path[srel] = live_sdig


def _verified_ledger_block_ids(m, l_raw: bytes, ledger_path: str, srev: str, sdig: str, entity_id: str) -> set[str]:
    l_doc = m.codec.strict_json_loads(l_raw)
    if type(l_doc) is not dict:
        m._fail(
            m.codec.ReasonCode.SCHEMA_VALIDATION_FAILED,
            stage=m.codec.Stage.SCHEMA,
            entity_id=entity_id,
            expected={"schema": "source-ledger object", "return_stage": "3A"},
            actual={"type": type(l_doc).__name__, "return_stage": "3A"},
            resume_ref=ledger_path,
        )
    if str(l_doc.get("source_revision") or "") != srev:
        m._fail(
            m.codec.ReasonCode.INPUT_STALE,
            stage=m.codec.Stage.CONTENT,
            entity_id=entity_id,
            expected={"source_revision": srev, "return_stage": "3A"},
            actual={"source_revision": l_doc.get("source_revision"), "return_stage": "3A"},
            resume_ref=ledger_path,
        )
    if str(l_doc.get("source_manifest_sha256") or "") != sdig:
        m._fail(
            m.codec.ReasonCode.DIGEST_MISMATCH,
            stage=m.codec.Stage.CONTENT,
            entity_id=entity_id,
            expected={"source_manifest_sha256": sdig, "return_stage": "3A"},
            actual={"source_manifest_sha256": l_doc.get("source_manifest_sha256"), "return_stage": "3A"},
            resume_ref=ledger_path,
        )
    return {
        str(b.get("block_id"))
        for b in (l_doc.get("blocks") or [])
        if type(b) is dict and str(b.get("block_id") or "").strip()
    }


def _collect_plan_proof_refs(
    m,
    root: Path, pid: str, pref: dict[str, Any], pdoc: dict[str, Any], sealed_digests: dict[str, str],
    entity_id: str, verified_proof_refs: list[str], candidate_audit_refs: list[tuple[str, str | None]],
) -> None:
    proof_refs = list(pdoc.get("adoption_proof_refs") or [])
    if not proof_refs:
        m._fail(
            m.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            stage=m.codec.Stage.BUNDLE,
            entity_id=entity_id,
            expected={"adoption_proof_refs": "nonempty", "return_stage": "3A"},
            actual={"plan_id": pid, "return_stage": "3A"},
            resume_ref=pref["path"],
        )
    for proof_ref in proof_refs:
        pbytes = m._read_owned_ref_bytes(
            root,
            proof_ref,
            sealed_digests=sealed_digests,
            allow_sealed_logs=True,
            entity_id=entity_id,
            return_stage="3A",
        )
        ref_path = m.preflight.path(proof_ref["ref"].partition("#")[0])
        if ref_path not in verified_proof_refs:
            verified_proof_refs.append(ref_path)
        raw_doc = pbytes.get(ref_path)
        is_audit_candidate = (
            proof_ref.get("owner") == "source_audit"
            or "/b-route-source-audit/" in ref_path
        )
        if not is_audit_candidate and raw_doc is not None and ref_path.endswith(".json"):
            try:
                parsed = m.codec.strict_json_loads(raw_doc)
                if type(parsed) is dict and parsed.get("schema_version") == m.source_audit.SCHEMA:
                    is_audit_candidate = True
            except m.codec.CodecError:
                pass
        if is_audit_candidate and raw_doc is not None:
            parsed = m.codec.strict_json_loads(raw_doc)
            scope_hint = parsed.get("scope_id") if type(parsed) is dict else None
            candidate_audit_refs.append((ref_path, scope_hint))


def _verify_full_source_audits(
    m,
    root: Path,
    candidate_audit_refs: list[tuple[str, str | None]],
    expected_sources_by_path: dict[str, str],
    expected_manifest_digests: set[str],
    require_full_audit_proof: bool,
    entity_id: str,
) -> list[str]:
    verified_full_audit_refs: list[str] = []
    seen_audit: set[str] = set()
    for rel_ref, scope_hint in candidate_audit_refs:
        if rel_ref in seen_audit:
            continue
        seen_audit.add(rel_ref)
        verified_rel = m._verify_3a_source_audit(
            root,
            rel_ref,
            scope_hint=scope_hint,
            expected_sources_by_path=expected_sources_by_path,
            expected_manifest_digests=expected_manifest_digests,
            entity_id=entity_id,
        )
        if verified_rel not in verified_full_audit_refs:
            verified_full_audit_refs.append(verified_rel)

    if require_full_audit_proof and not verified_full_audit_refs:
        m._fail(
            m.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            stage=m.codec.Stage.BUNDLE,
            entity_id=entity_id,
            expected={"full_3a_source_audit_proof": True, "return_stage": "3A"},
            actual={"verified_full_audit_refs": [], "return_stage": "3A"},
            resume_ref=None,
        )
    return verified_full_audit_refs
