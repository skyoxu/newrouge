"""Task preview preview reread."""

from __future__ import annotations

from typing import Any


def _reread_preview_audit(_owner, audit_obs, drift_diags, scope_id, audit_ref):
    if audit_obs is not None:
        try:
            audit_obs.verify()
        except _owner.codec.CodecError as error:
            drift_diags.append(
                _owner._tag_diagnostic(
                    _owner.codec.Diagnostic(
                        _owner.codec.ReasonCode.FILE_CHANGED,
                        error.diagnostic.stage or _owner.codec.Stage.PATH,
                        error.diagnostic.entity_id or scope_id,
                        error.diagnostic.expected,
                        error.diagnostic.actual,
                        error.diagnostic.resume_ref or audit_ref,
                    ),
                    owning_stage="3A",
                    resume_ref=audit_ref,
                )
            )
        except (OSError, ValueError) as error:
            drift_diags.append(
                _owner._diag(
                    _owner.codec.ReasonCode.FILE_CHANGED,
                    owning_stage="3A",
                    stage=_owner.codec.Stage.PATH,
                    entity_id=scope_id,
                    expected="unchanged 3A source/audit observations during preview",
                    actual=f"{type(error).__name__}: {error}",
                    resume_ref=audit_ref,
                    path=audit_ref,
                )
            )


def _reread_preview_catalog(_owner, root_path, committed_catalog_digest, drift_diags):
    if committed_catalog_digest is not None and root_path is not None:
        try:
            after_cat = _owner.codec.read_reference_bytes(root_path, _owner.records.CATALOG_PATH)
            if _owner.codec.raw_digest(after_cat) != committed_catalog_digest:
                drift_diags.append(
                    _owner._diag(
                        _owner.codec.ReasonCode.FILE_CHANGED,
                        owning_stage="3B",
                        stage=_owner.codec.Stage.BUNDLE,
                        entity_id=_owner.records.CATALOG_PATH,
                        expected=committed_catalog_digest,
                        actual=_owner.codec.raw_digest(after_cat),
                        resume_ref=_owner.records.CATALOG_PATH,
                        path=_owner.records.CATALOG_PATH,
                    )
                )
        except (_owner.codec.CodecError, OSError) as error:
            drift_diags.append(
                _owner._diag(
                    _owner.codec.ReasonCode.FILE_CHANGED,
                    owning_stage="3B",
                    stage=_owner.codec.Stage.BUNDLE,
                    entity_id=_owner.records.CATALOG_PATH,
                    expected=committed_catalog_digest,
                    actual=type(error).__name__,
                    resume_ref=_owner.records.CATALOG_PATH,
                    path=_owner.records.CATALOG_PATH,
                )
            )


def _reread_preview_observations(_owner, audit_obs, obs, root_path, committed_catalog_digest, scope_id, audit_ref):
    drift_diags: list[dict[str, Any]] = []
    _reread_preview_audit(_owner, audit_obs, drift_diags, scope_id, audit_ref)
    if obs is not None:
        for raw_drift in obs.finish():
            drift_diags.append(_owner._tag_diagnostic(raw_drift, owning_stage="3C"))
    _reread_preview_catalog(_owner, root_path, committed_catalog_digest, drift_diags)
    return drift_diags
