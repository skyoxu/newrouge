"""Segmented requests envelope originals."""

from __future__ import annotations


def _verify_envelope_original_segments(_owner, value):
    catalog = {}
    for row in value["citation_catalog"]:
        ident = _owner._reference(row)
        if ident in catalog:
            _owner._fail("duplicate_citation_catalog_segment")
        catalog[ident] = row
    segments = {}
    for row in value["original_segments"]:
        _owner._closed(row, {"segment_id", "text"}, "original_segment_fields")
        ident = _owner._text(row["segment_id"], "segment_id")
        if ident in segments or type(row["text"]) is not str:
            _owner._fail("original_segment_duplicate_or_text")
        segments[ident] = row["text"].encode("utf-8", errors="strict")
    refs = []
    for row in value["segment_refs"]:
        ident = _owner._reference(row)
        if ident not in catalog or _owner._identity(row) != _owner._identity(catalog[ident]):
            _owner._fail("segment_citation_catalog_binding")
        if (ident not in segments or len(segments[ident]) != row["end"] - row["start"]
                or _owner._raw_digest(segments[ident]) != row["raw_digest"]):
            _owner._fail("segment_bytes_binding")
        refs.append(ident)
    if refs != list(segments) or len(set(refs)) != len(refs):
        _owner._fail("segment_order_or_coverage")
    globals_seen = set()
    for row in value["global_constraints"]:
        _owner._closed(row, {"material_id", "raw_digest", "text"}, "global_fields")
        ident = _owner._text(row["material_id"], "global_material_id")
        if ident in globals_seen or type(row["text"]) is not str:
            _owner._fail("global_duplicate_or_text")
        globals_seen.add(ident)
        if _owner._raw_digest(row["text"].encode("utf-8", errors="strict")) != row["raw_digest"]:
            _owner._fail("global_bytes_binding")
        matches = [ref for ref in catalog.values() if ref["material_id"] == ident]
        if (len(matches) != 1 or matches[0]["start"] != 0
                or matches[0]["end"] != len(row["text"].encode("utf-8"))
                or matches[0]["raw_digest"] != row["raw_digest"]):
            _owner._fail("global_complete_citation_binding")
