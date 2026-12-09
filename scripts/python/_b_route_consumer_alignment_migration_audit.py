"""Migration audit."""

from __future__ import annotations

from _b_route_consumer_alignment_migration_probes import _probe_corrupted_material
from _b_route_consumer_alignment_migration_probes import _probe_failed_downgrade_attempts
from _b_route_consumer_alignment_migration_probes import _probe_legacy_a_state
from _b_route_consumer_alignment_migration_probes import _probe_legal_nonflow_absence
from _b_route_consumer_alignment_migration_probes import _probe_new_b_state
from _b_route_consumer_alignment_migration_probes import _probe_unknown_record_versions
from pathlib import Path
from typing import Any


def _read_alignment_migration_contract(_owner, diagnostics, root):
    migration_doc_ok = True
    missing_sections: list[str] = []
    try:
        mig_raw = _owner._safe_read_bytes(root, _owner.MIGRATION_DOC_PATH, allow_logs=False)
        mig_text = mig_raw.decode("utf-8-sig")
        for sec in _owner.MIGRATION_REQUIRED_SECTIONS:
            if sec not in mig_text:
                missing_sections.append(sec)
        if missing_sections:
            migration_doc_ok = False
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.MISSING_REQUIRED_FIELD,
                _owner.codec.Stage.CONTENT,
                _owner.MIGRATION_DOC_PATH,
                list(_owner.MIGRATION_REQUIRED_SECTIONS),
                {"missing_sections": missing_sections},
                _owner.MIGRATION_DOC_PATH,
            ))
    except (OSError, ValueError, UnicodeDecodeError) as exc:
        migration_doc_ok = False
        diagnostics.append(_owner._diag(
            _owner._classify_read_exc(exc),
            _owner.codec.Stage.PATH,
            _owner.MIGRATION_DOC_PATH,
            "format migration documentation with input/output/identity/recovery contracts",
            str(exc)[:200],
            _owner.MIGRATION_DOC_PATH,
        ))
    return migration_doc_ok, missing_sections


def _report_probe_requirement(_owner, diagnostics, migration_doc_ok, missing_sections):
    diagnostics.append(_owner._diag(
        _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
        _owner.codec.Stage.BUNDLE,
        "probe:live_probes_skipped",
        "live five-state version contract and anti-downgrade probes executed",
        "skip_live_probes",
        None,
    ))
    return {
        "ok": False,
        "live_probes_executed": False,
        "legacy_a_bounded_to_frozen_scope": False,
        "anti_downgrade_verified": False,
        "migration_doc": {
            "path": _owner.MIGRATION_DOC_PATH,
            "ok": migration_doc_ok,
            "missing_sections": missing_sections,
        },
        "states": {},
        "diagnostics": diagnostics,
    }


def _five_state_probe_cache_key(_owner, root: Path) -> str | None:
    """Compute reparse-checked SHA-256 key over exact inputs read by temp five-state probes."""
    try:
        h = _owner.hashlib.sha256()
        adr_raw = _owner._safe_read_bytes(root, _owner.task_resolver.ADR_0040, allow_logs=False)
        h.update(b"adr\0" + adr_raw + b"\0")
        schemas_dir, schemas_err = _owner._safe_dir_ready(root, "docs/planning/b-route/schemas")
        if schemas_err is not None or schemas_dir is None:
            return None
        for sf in sorted(schemas_dir.glob("*.schema.json")):
            rel_s = f"docs/planning/b-route/schemas/{sf.name}"
            h.update(rel_s.encode("utf-8") + b"\0" + _owner._safe_read_bytes(root, rel_s, allow_logs=False) + b"\0")
        excl_rel = "knowledge/policies/source-exclusions.v1.json"
        excl_ok, _, _ = _owner._safe_existing_file(root, excl_rel, allow_logs=False)
        if excl_ok:
            h.update(b"excl\0" + _owner._safe_read_bytes(root, excl_rel, allow_logs=False) + b"\0")
        return h.hexdigest()
    except (OSError, ValueError):
        return None


def _audit_five_state_and_migration(_owner, root: Path, *, probe_temp_contracts: bool) -> dict[str, Any]:
    """AC-2: Live five-state version contract probes, anti-downgrade, and migration doc audit."""
    diagnostics: list[dict[str, _owner.Any]] = []
    probes: dict[str, dict[str, _owner.Any]] = {}

    migration_doc_ok, missing_sections = _read_alignment_migration_contract(_owner, diagnostics, root)

    if not probe_temp_contracts:
        return _report_probe_requirement(_owner, diagnostics, migration_doc_ok, missing_sections)

    cache_key = _owner._five_state_probe_cache_key(root)
    probe_entry = None
    if cache_key is not None:
        with _owner._ALIGN_CACHE_LOCK:
            probe_entry = _owner._FIVE_STATE_PROBE_CACHE.get(cache_key)
    if probe_entry is not None:
        cached_probes, cached_diags = probe_entry
        probes = _owner.copy.deepcopy(cached_probes)
        diagnostics.extend(_owner.copy.deepcopy(cached_diags))
        all_ok = migration_doc_ok and all(p.get("ok") is True for p in probes.values())
        return {
            "ok": all_ok,
            "live_probes_executed": True,
            "legacy_a_bounded_to_frozen_scope": bool(probes["legacy_a_format"]["ok"]),
            "anti_downgrade_verified": bool(probes["anti_downgrade"]["ok"]),
            "migration_doc": {
                "path": _owner.MIGRATION_DOC_PATH,
                "ok": migration_doc_ok,
                "missing_sections": missing_sections,
            },
            "states": probes,
            "diagnostics": diagnostics,
        }

    diag_start = len(diagnostics)
    with _owner.tempfile.TemporaryDirectory(prefix="nr-b-align-probes-") as tmpdir:
        tmp_base = _owner.Path(tmpdir)

        # State 1: new_b_format (valid v1 records + shared Task across 2 plans)
        b_root, built, plan_path, plan_doc = _probe_new_b_state(_owner, diagnostics, probes, root, tmp_base)

        # State 2: legacy_a_format (explicit_not_enabled_a + policy.v1.json frozen_a_refs enforcement)
        _probe_legacy_a_state(_owner, diagnostics, probes, root, tmp_base, b_root)

        # State 3: legal_absence (pre-3C no-Task 3B adoption + legal non-Flow with rationale & refs)
        _probe_legal_nonflow_absence(_owner, diagnostics, probes, root, tmp_base)

        # State 4: corrupted_input (truncated JSON, NaN, duplicate key, digest tamper)
        _probe_corrupted_material(_owner, diagnostics, probes, tmp_base, b_root, plan_path)

        # State 5: unknown_schema_version (plan v999, catalog v999, verification-scope v999)
        _probe_unknown_record_versions(_owner, diagnostics, probes, b_root, built, plan_path, plan_doc)

        # Anti-downgrade probes: stripping origins, manifest, or commit trace MUST block!
        _probe_failed_downgrade_attempts(_owner, diagnostics, probes, root, tmp_base, b_root, built)

    if cache_key is not None:
        stored_probe = (_owner.copy.deepcopy(probes), _owner.copy.deepcopy(diagnostics[diag_start:]))
        with _owner._ALIGN_CACHE_LOCK:
            if len(_owner._FIVE_STATE_PROBE_CACHE) >= 32:
                _owner._FIVE_STATE_PROBE_CACHE.clear()
            _owner._FIVE_STATE_PROBE_CACHE[cache_key] = stored_probe
    all_ok = migration_doc_ok and all(p.get("ok") is True for p in probes.values())
    return {
        "ok": all_ok,
        "live_probes_executed": True,
        "legacy_a_bounded_to_frozen_scope": bool(probes["legacy_a_format"]["ok"]),
        "anti_downgrade_verified": bool(probes["anti_downgrade"]["ok"]),
        "migration_doc": {
            "path": _owner.MIGRATION_DOC_PATH,
            "ok": migration_doc_ok,
            "missing_sections": missing_sections,
        },
        "states": probes,
        "diagnostics": diagnostics,
    }
