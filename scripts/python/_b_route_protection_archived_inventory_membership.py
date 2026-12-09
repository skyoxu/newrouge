"""Archived inventory membership."""

from __future__ import annotations

def _read_archived_inventory_members(_owner, report, reader):
    source_set = reader.json(_owner.inventory.SOURCE_SET, "source-set")
    projected = report.get("source_set")
    if (type(projected) is not dict or projected.get("path") != _owner.inventory.SOURCE_SET
            or not _owner._same_json(projected.get("document"), source_set)):
        _owner._fail(_owner.codec.ReasonCode.DIGEST_MISMATCH, _owner.inventory.SOURCE_SET, "original source-set document", "different source projection")
    try:
        if (type(source_set) is not dict or source_set.get("schema_version") != "chapter3.source-set.v1"
                or type(source_set.get("active_patterns")) is not list or not source_set["active_patterns"]
                or type(source_set.get("active_sources")) is not list):
            raise ValueError("Invalid source-set declaration")
        for path in source_set["active_sources"]:
            reader.read(path, "declared-active-source")
        for path in projected["resolved_active_sources"]:
            reader.read(path, "resolved-active-source")
        if sorted(source_set["active_sources"]) != sorted(projected["resolved_active_sources"]):
            reader.diagnostic("source-set-mismatch", _owner.inventory.SOURCE_SET, "Declared active_sources differ from resolved active_patterns")
        for retirement in source_set.get("retirements", []):
            reader.read(retirement["path"], "historical-retired-source", required=False)
    except (ValueError, TypeError, KeyError):
        reader.diagnostic("invalid-source-set", _owner.inventory.SOURCE_SET, "Archived source-set declaration is invalid")

    for _category, _responsibility, _difference, _epic, entries in _owner.inventory.GROUPS:
        for path, _symbol in entries:
            reader.read(path, "consumer")
    for path in _owner.inventory.REQUIRED_CHAPTER_SKILLS:
        reader.read(path, "required-chapter-skill")
    for path in (".agents/skills/plan-capabilities/SKILL.md", ".agents/skills/plan-mvg/SKILL.md"):
        reader.read(path, "required-planning-skill")
    for path in ("docs/architecture/ADR_INDEX_GODOT.md", "DELIVERY_PROFILE.md",
                 "docs/workflows/run-protocol.md", "docs/workflows/local-hard-checks.md"):
        reader.read(path, "authority")
    for role, path in report["discovery"]:
        reader.read(path, role)
    for manifest in report["manifests"]:
        reader.read(manifest["path"], "cumulative-manifest")
