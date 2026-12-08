"""Segmented workflow manifest validation."""

from __future__ import annotations


def freeze_manifest(_owner, root, *, run_id, materials, candidates, final_required_segments):
    """Freeze complete original bytes, not semantic qualification.

    materials: exact material_id/path/version/role/candidate_label/boundaries.
    boundaries are the governed owner's semantic atom boundaries, not a tokenizer
    split. This mechanical function cannot approve their semantic correctness.
    """
    _owner._require(type(run_id) is str and _owner.re.fullmatch(r"[A-Za-z0-9_-]{1,64}", run_id), "run_id")
    _owner._require(type(materials) is list and materials, "materials")
    _owner._require(type(candidates) is list and len(candidates) >= 2, "candidates")
    labels, identities, candidate_materials = [], [], []
    for row in candidates:
        _owner._keys(row, "label candidate_id material_ids", "candidate")
        _owner._require(type(row["label"]) is str and _owner.re.fullmatch(r"[A-Z]{1,3}", row["label"]), "candidate.blind_label")
        _owner._require(type(row["candidate_id"]) is str and row["candidate_id"], "candidate.original_identity")
        _owner._strings(row["material_ids"], "candidate.material_ids", empty=True)
        labels.append(row["label"])
        identities.append(row["candidate_id"])
        candidate_materials.extend(row["material_ids"])
    _owner._require(len(set(labels)) == len(labels) and len(set(identities)) == len(identities)
             and len(set(candidate_materials)) == len(candidate_materials), "candidates.unique")
    rows, segments, paths, ids = [], [], set(), set()
    for material in materials:
        _owner._keys(material, "material_id path version role candidate_label boundaries", "material")
        mid = material["material_id"]
        _owner._require(type(mid) is str and _owner.re.fullmatch(r"[A-Za-z0-9_-]{1,64}", mid) and mid not in ids, "material.id")
        _owner._require(type(material["version"]) is str and material["version"], "material.version")
        _owner._require(material["role"] in {"source", "candidate", "global"}, "material.role")
        label = material["candidate_label"]
        _owner._require((material["role"] == "candidate" and label in labels)
                 or (material["role"] != "candidate" and label is None), "material.candidate")
        path = material["path"]
        _owner._require(type(path) is str and path.casefold() not in paths, "material.path_unique")
        raw = _owner._read(root, path)
        raw.decode("utf-8", errors="strict")
        bounds = material["boundaries"]
        _owner._require(type(bounds) is list and len(bounds) >= 2 and all(type(x) is int for x in bounds)
                 and bounds[0] == 0 and bounds[-1] == len(raw)
                 and (all(a < b for a, b in zip(bounds, bounds[1:])) or (not raw and bounds == [0, 0])), "material.complete_partition")
        _owner._require(material["role"] != "global" or len(bounds) == 2, "global.indivisible")
        digest = _owner._raw(raw)
        rows.append({k: _owner.deepcopy(material[k]) for k in ("material_id", "path", "version", "role", "candidate_label")}
                    | {"raw_digest": digest, "byte_length": len(raw)})
        parent = digest
        for order, (start, end) in enumerate(zip(bounds, bounds[1:])):
            part = raw[start:end]
            part.decode("utf-8", errors="strict")
            segment = {"segment_id": mid + "." + str(order), "material_id": mid,
                       "start": start, "end": end, "raw_digest": _owner._raw(part), "order": order,
                       "parent_digest": parent}
            segments.append(segment)
            parent = segment["raw_digest"]
        ids.add(mid)
        paths.add(path.casefold())
    actual_candidates = {row["material_id"] for row in rows if row["role"] == "candidate"}
    _owner._require(set(candidate_materials) == actual_candidates, "candidate.complete_originals")
    by_id = {row["material_id"]: row for row in rows}
    for candidate in candidates:
        _owner._require(all(by_id[mid]["candidate_label"] == candidate["label"] for mid in candidate["material_ids"]), "candidate.mapping")
    required = list(final_required_segments)
    _owner._strings(required, "final_required_segments", empty=True)
    _owner._require(set(required) <= {s["segment_id"] for s in segments}, "final_required_segments.known")
    value = {"schema_version": _owner.MANIFEST, "protocol": _owner.PROTOCOL, "run_id": run_id,
             "materials": rows, "segments": segments, "candidates": _owner.deepcopy(candidates),
             "final_required_segments": required}
    value["manifest_digest"] = _owner._digest(value, "manifest_digest")
    _owner.verify_manifest(root, value)
    return value


def verify_manifest(_owner, root, manifest):
    _owner._keys(manifest, "schema_version protocol run_id materials segments candidates final_required_segments manifest_digest", "manifest")
    _owner._require(manifest["schema_version"] == _owner.MANIFEST and manifest["protocol"] == _owner.PROTOCOL
             and manifest["manifest_digest"] == _owner._digest(manifest, "manifest_digest"), "manifest.identity")
    materials, segments = manifest["materials"], manifest["segments"]
    _owner._require(type(materials) is list and materials and type(segments) is list and segments, "manifest.materials")
    seen, paths, all_ids = set(), set(), []
    for row in materials:
        _owner._keys(row, "material_id path version role candidate_label raw_digest byte_length", "manifest.material")
        _owner._require(type(row["material_id"]) is str and _owner.re.fullmatch(r"[A-Za-z0-9_-]{1,64}", row["material_id"])
                 and type(row["path"]) is str and type(row["version"]) is str and row["version"]
                 and row["role"] in {"source", "candidate", "global"}, "manifest.material_types")
        _owner._require(row["material_id"] not in seen and row["path"].casefold() not in paths, "manifest.unique")
        seen.add(row["material_id"])
        paths.add(row["path"].casefold())
        raw = _owner._read(root, row["path"])
        _owner._require(type(row["byte_length"]) is int and len(raw) == row["byte_length"]
                 and _owner._raw(raw) == row["raw_digest"], "manifest.original_changed")
        raw.decode("utf-8", errors="strict")
        parts = [s for s in segments if s.get("material_id") == row["material_id"]]
        _owner._require(parts and (row["role"] != "global" or len(parts) == 1), "manifest.partition")
        end, parent = 0, row["raw_digest"]
        for order, part in enumerate(parts):
            _owner._keys(part, "segment_id material_id start end raw_digest order parent_digest", "segment")
            _owner._require(type(part["start"]) is int and type(part["end"]) is int and type(part["order"]) is int
                     and part["order"] == order and part["start"] == end
                     and (end < part["end"] <= len(raw) or (not raw and len(parts) == 1 and order == 0 and part["end"] == 0))
                     and part["parent_digest"] == parent
                     and part["segment_id"] == row["material_id"] + "." + str(order), "segment.order_parent_range")
            original = raw[end:part["end"]]
            original.decode("utf-8", errors="strict")
            _owner._require(_owner._raw(original) == part["raw_digest"], "segment.original_bytes")
            end, parent = part["end"], part["raw_digest"]
            all_ids.append(part["segment_id"])
        _owner._require(end == len(raw), "segment.omission")
    _owner._require(len(all_ids) == len(set(all_ids)) == len(segments), "segment.unknown_or_duplicate")
    _owner._require([s["segment_id"] for s in segments] == all_ids, "segment.inventory_order")
    candidates = manifest["candidates"]
    _owner._require(type(candidates) is list and len(candidates) >= 2, "manifest.candidates")
    labels, candidate_ids, mids = [], [], []
    by_id = {m["material_id"]: m for m in materials}
    for candidate in candidates:
        _owner._keys(candidate, "label candidate_id material_ids", "manifest.candidate")
        _owner._require(type(candidate["label"]) is str and _owner.re.fullmatch(r"[A-Z]{1,3}", candidate["label"])
                 and type(candidate["candidate_id"]) is str and candidate["candidate_id"], "manifest.candidate_identity")
        _owner._strings(candidate["material_ids"], "manifest.candidate_materials", empty=True)
        _owner._require(all(mid in by_id and by_id[mid]["role"] == "candidate"
                     and by_id[mid]["candidate_label"] == candidate["label"] for mid in candidate["material_ids"]), "manifest.candidate_mapping")
        labels.append(candidate["label"])
        candidate_ids.append(candidate["candidate_id"])
        mids.extend(candidate["material_ids"])
    _owner._require(len(set(labels)) == len(labels) and len(set(candidate_ids)) == len(candidate_ids)
             and len(set(mids)) == len(mids) and set(mids) == {m["material_id"] for m in materials if m["role"] == "candidate"}
             and all(m["candidate_label"] is None for m in materials if m["role"] != "candidate"), "manifest.candidate_complete")
    _owner._strings(manifest["final_required_segments"], "manifest.final_required_segments", empty=True)
    _owner._require(set(manifest["final_required_segments"]) <= set(all_ids), "manifest.final_required_segments")
    return _owner.deepcopy(manifest)
