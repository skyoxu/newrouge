"""Segmented requests candidate projection."""

from __future__ import annotations

import _b_route_segmented_requests_json_serialization as _json_serialization


def _candidate_json(_owner, value, label):
    """Validate syntax while retaining the original JSON string byte-for-byte."""
    raw = _owner._text(value, label).encode("utf-8", errors="strict")
    parsed = _json_serialization._decode_segmented_json(_owner, value, boundary="candidate")
    _owner._json_text(parsed).encode("utf-8", errors="strict")
    return raw


def _candidate_products(_owner, value):
    """Check literal product carriage, never source/schema/semantic authority."""
    if value["candidate_contract"] is not None and type(value["candidate_contract"]) is not dict:
        _owner._fail("candidate_contract")
    if type(value["candidate_products"]) is not list:
        _owner._fail("candidate_products")
    labels, identities = set(), set()
    for row in value["candidate_products"]:
        _owner._closed(row, {"candidate_label", "candidate_id", "stage", "content_digest", "slots", "object_domain",
            "review_result_digests"}, "candidate_product_fields")
        label = _owner._text(row["candidate_label"], "candidate_label")
        ident = _owner._text(row["candidate_id"], "candidate_id")
        if (label not in value["candidate_labels"] or label in labels or ident in identities
                or ident != _owner._identity({"plan_digest": value["plan_digest"], "blind_label": label})):
            _owner._fail("candidate_product_identity")
        labels.add(label)
        identities.add(ident)
        expected_stage = {"generation": "generation-fragments", "synthesis": "synthesis-inputs",
            "independent-review": "assembled-original", "selection": "assembled-original"}[value["phase"]]
        if row["stage"] != expected_stage:
            _owner._fail("candidate_product_stage")
        if row["stage"] == "assembled-original":
            _owner._digest(row["content_digest"], "candidate_content_digest")
        elif row["content_digest"] is not None:
            _owner._fail("unassembled_candidate_content_digest")
        if type(row["object_domain"]) is not dict or type(row["slots"]) is not list:
            _owner._fail("candidate_product_domain_or_slots")
        _owner._strings(row["review_result_digests"], "candidate_review_results", empty=True)
        for digest in row["review_result_digests"]:
            _owner._digest(digest, "candidate_review_digest")
        slots = set()
        for slot in row["slots"]:
            _owner._closed(slot, {"slot_id", "target", "value_json", "raw_digest", "generation_value_json",
                "generation_raw_digest", "generation_result_digest", "synthesis_result_digest"}, "candidate_slot_fields")
            slot_id = _owner._text(slot["slot_id"], "candidate_slot_id")
            if slot_id in slots:
                _owner._fail("duplicate_candidate_slot")
            slots.add(slot_id)
            _owner._text(slot["target"], "candidate_slot_target")
            raw = _owner._candidate_json(slot["value_json"], "candidate_slot_json")
            for field in ("raw_digest", "generation_raw_digest", "generation_result_digest"):
                _owner._digest(slot[field], "candidate_slot_" + field)
            if row["stage"] == "generation-fragments" and slot["synthesis_result_digest"] is not None:
                _owner._fail("generation_fragment_has_synthesis")
            if row["stage"] == "assembled-original" or slot["synthesis_result_digest"] is not None:
                _owner._digest(slot["synthesis_result_digest"], "candidate_slot_synthesis_result_digest")
            if _owner._raw_digest(raw) != slot["raw_digest"]:
                _owner._fail("candidate_slot_raw_binding")
            unchanged = slot["generation_raw_digest"] == slot["raw_digest"]
            if slot["synthesis_result_digest"] is None and not unchanged:
                _owner._fail("unsynthesized_slot_changed_generation")
            if unchanged:
                if slot["generation_value_json"] is not None:
                    _owner._fail("unchanged_slot_has_generation_copy")
            else:
                if slot["generation_value_json"] is None:
                    _owner._fail("changed_slot_missing_generation_json")
                original = _owner._candidate_json(slot["generation_value_json"], "candidate_generation_json")
                if _owner._raw_digest(original) != slot["generation_raw_digest"]:
                    _owner._fail("candidate_generation_raw_binding")
