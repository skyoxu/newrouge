"""Protection archived membership."""

from __future__ import annotations

from _b_route_protection_archived_inventory_membership import _read_archived_inventory_members
from _b_route_protection_archived_read_diagnostics import _verify_archived_inventory_diagnostics


def _archive_closure(_owner, report: dict, rows: dict, reader: _ArchivedReferences) -> None:
    """Recheck declared read membership and owner-required failures, archive only."""
    epics = report["epics"]
    raw_epics = reader.read(epics, "epics")
    header = {}
    try:
        header = _owner.inventory.frontmatter(raw_epics) if raw_epics is not None else {}
        if header.get("status") != "final":
            raise ValueError("Epics status must be final")
        sources = header.get("inputDocuments")
        if type(sources) is not list or len(sources) != 10:
            raise ValueError("Epics must declare ten canonical sources")
        seen = set()
        for path in sources:
            _owner.inventory.canonical_path(path)
            if path.casefold() in seen or _owner.Path(path).suffix.lower() not in _owner.inventory.SUPPORTED_SUFFIXES:
                raise ValueError("Canonical sources must be distinct and supported")
            seen.add(path.casefold())
            data = reader.read(path, "canonical-source")
            if data is not None:
                data.decode("utf-8-sig")
                if _owner.Path(path).suffix.lower() == ".json":
                    _owner.inventory.strict_json(data)
    except (ValueError, UnicodeError, TypeError):
        reader.diagnostic("invalid-epics", epics, "Archived epics declaration is invalid")
    expected = {"canonical_inputs": header.get("inputDocuments"),
                "declared_code_baseline": header.get("codeBaselineCommit"),
                "declared_input_snapshot": header.get("inputSnapshotCommit")}
    if not _owner._same_json({key: report.get(key) for key in expected}, expected):
        _owner._fail(_owner.codec.ReasonCode.DIGEST_MISMATCH, epics, "source declarations from original epics bytes", "different inventory declarations")

    _read_archived_inventory_members(_owner, report, reader)
    _verify_archived_inventory_diagnostics(_owner, report, reader, rows)
