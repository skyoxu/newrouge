"""Dual input evidence."""

from __future__ import annotations

def _read_dual_path_evidence_bundle(_owner, root_resolved, diagnostics, evidence_path):
    if not _owner._is_nonempty_str(evidence_path) or evidence_path != evidence_path.strip():
        raise _owner.codec.CodecError(_owner.codec.Diagnostic(
            _owner.codec.ReasonCode.INVALID_ARGUMENT,
            _owner.codec.Stage.PATH,
            "evidence_path",
            "nonempty repository-relative path to reward-dual-path-evidence.v1.json",
            evidence_path,
            None,
        ))
    norm_ev = evidence_path.replace("\\", "/")
    if norm_ev.startswith("logs/"):
        raise _owner.codec.CodecError(_owner.codec.Diagnostic(
            _owner.codec.ReasonCode.UNSAFE_PATH,
            _owner.codec.Stage.PATH,
            "evidence_path",
            "tracked repository-relative path (not logs/**)",
            evidence_path,
            None,
        ))

    before_knowledge = _owner.reward_core._snapshot_knowledge_pointers(root_resolved)
    evidence_doc = _owner.reward_core._safe_read_json(root_resolved, norm_ev, diagnostics)
    if isinstance(evidence_doc, dict) and evidence_doc.get("schema_version") != _owner.EVIDENCE_SCHEMA_VERSION:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.UNKNOWN_SCHEMA,
            _owner.codec.Stage.SCHEMA,
            norm_ev,
            _owner.EVIDENCE_SCHEMA_VERSION,
            evidence_doc.get("schema_version"),
            norm_ev,
        ))
    return norm_ev, before_knowledge, evidence_doc
