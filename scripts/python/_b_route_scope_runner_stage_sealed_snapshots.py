"""Scope runner stage sealed snapshots."""

from __future__ import annotations

from pathlib import Path
import _b_route_scope_runner_stage_sealed_inventory as _stage_sealed_inventory


def _stage_sealed_protection_artifacts(_owner, sealed_log_refs, _stage_verified_file):
    for rel_log, expected_dg in sorted(sealed_log_refs.items()):
        raw = _stage_verified_file(rel_log, expected_dg)
        if raw is None or not rel_log.endswith(".json"):
            continue
        try:
            doc = _owner.codec.strict_json_loads(raw)
        except _owner.codec.CodecError:
            continue
        if isinstance(doc, dict) and doc.get("schema_version") == "newrouge.b-route-protection-snapshot.v3":
            parent_rel = rel_log.rsplit("/", 1)[0] + "/" if "/" in rel_log else ""
            inv_ref = doc.get("inventory")
            inv_dg = (
                inv_ref.get("raw_digest")
                if isinstance(inv_ref, dict) and isinstance(inv_ref.get("raw_digest"), str)
                else None
            )
            _stage_verified_file(parent_rel + "inventory.json", inv_dg)
            _stage_verified_file(parent_rel + "report.json", None)
            raw_files = doc.get("raw_files")
            if isinstance(raw_files, list):
                for row in raw_files:
                    if (
                        isinstance(row, dict)
                        and row.get("exists") is True
                        and isinstance(row.get("artifact"), str)
                        and row["artifact"]
                    ):
                        row_dg = row.get("raw_digest") if isinstance(row.get("raw_digest"), str) else None
                        _stage_verified_file(parent_rel + row["artifact"], row_dg)


def _stage_sealed_b_route_log_refs(_owner, root: Path, execution_root: Path) -> None:
    """Stage digest-verified sealed logs/** files referenced by committed B-route records into snapshot."""
    b_route_dir = execution_root / "docs" / "planning" / "b-route"
    if not b_route_dir.is_dir():
        return
    sealed_log_refs = _stage_sealed_inventory._collect_sealed_log_authorities(_owner, b_route_dir)

    def _stage_verified_file(rel_path: str, expected_raw_digest: str | None) -> bytes | None:
        try:
            src = _owner.safe_path(root, rel_path)
            dst = _owner.safe_path(execution_root, rel_path)
        except Exception:
            return None
        if not src.is_file():
            return None
        try:
            raw = src.read_bytes()
        except OSError:
            return None
        if (
            isinstance(expected_raw_digest, str)
            and expected_raw_digest.startswith("sha256:")
            and _owner.codec.raw_digest(raw) != expected_raw_digest
        ):
            return None
        if not dst.exists():
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(raw)
        return raw

    _stage_sealed_protection_artifacts(_owner, sealed_log_refs, _stage_verified_file)
