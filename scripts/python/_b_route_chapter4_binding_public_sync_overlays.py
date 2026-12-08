"""Chapter4 binding public sync overlays."""

from __future__ import annotations


def _read_overlay_preimage(_owner, root, item, rel, saved_by_path):
    if rel in saved_by_path:
        saved_row = saved_by_path[rel]
        before_raw = _owner._decode_b64(saved_row["before_base64"])
        disk_now = _owner._read_bytes(root, rel)
        _owner._require(
            _owner.codec.raw_digest(disk_now) == saved_row["after_sha256"],
            saved_row["after_sha256"],
            _owner.codec.raw_digest(disk_now),
            _owner.codec.ReasonCode.INPUT_STALE,
            entity_id=rel,
            resume_ref=rel,
            return_stage="4",
        )
    else:
        before_raw = _owner._read_bytes(root, rel, optional=True)
        if "expected_before_sha256" in item:
            actual_before = _owner.codec.raw_digest(before_raw) if before_raw is not None else None
            _owner._require(
                actual_before == item["expected_before_sha256"],
                item["expected_before_sha256"],
                actual_before,
                _owner.codec.ReasonCode.INPUT_STALE,
                entity_id=rel,
                resume_ref=rel,
                return_stage="4",
            )
    return before_raw


def _render_overlay(_owner, rel, item, before_raw):
    if before_raw is not None:
        _owner._require(
            isinstance(item.get("scaffold_update"), dict),
            "sha256-guarded scaffold_update for existing overlay markdown merge",
            rel,
            _owner.codec.ReasonCode.SEMANTIC_ERROR,
            entity_id=rel,
            resume_ref=rel,
            return_stage="4",
        )
        current_md = before_raw.decode("utf-8", errors="strict")
        scaffold = _owner.deepcopy(item["scaffold_update"])
        if not str(scaffold.get("expected_sha256") or "").strip():
            _owner._fail(
                _owner.codec.ReasonCode.MISSING_REQUIRED_FIELD,
                "expected_sha256 in scaffold_update for existing overlay",
                rel,
                entity_id=rel,
                resume_ref=rel,
                return_stage="4",
            )
        try:
            merged_md = _owner.overlay_patch.apply_scaffold_update_to_existing_markdown(
                current_markdown=current_md,
                scaffold_update=scaffold,
            )
        except ValueError as err:
            code = (
                _owner.codec.ReasonCode.INPUT_STALE
                if "hash drifted" in str(err).lower()
                else _owner.codec.ReasonCode.CONFLICT
            )
            _owner._fail(
                code,
                "clean sha256-guarded overlay markdown merge preserving tables/prose/code",
                str(err),
                entity_id=rel,
                resume_ref=rel,
                return_stage="4",
            )
        after_text = merged_md if merged_md.endswith("\n") else merged_md + "\n"
    else:
        _owner._require(
            isinstance(item.get("content"), str) and bool(item["content"].strip()),
            "nonempty UTF-8 markdown content for new overlay page",
            rel,
            _owner.codec.ReasonCode.MISSING_REQUIRED_FIELD,
            entity_id=rel,
            resume_ref=rel,
            return_stage="4",
        )
        after_text = item["content"].replace("\r\n", "\n").replace("\r", "\n")
        if not after_text.endswith("\n"):
            after_text += "\n"
    return after_text


def _prepare_overlay_files(_owner, root, overlays_changes, saved_by_path, virtual_files, sync_entries):
    for item in overlays_changes:
        rel = _owner.codec.validate_reference_path(item["path"])
        _owner._require(
            _owner._OVERLAY_PATH_RE.fullmatch(rel) is not None,
            "docs/architecture/overlays/<PRD-ID>/08/<page>.md",
            rel,
            _owner.codec.ReasonCode.INVALID_REFERENCE,
            entity_id=rel,
            resume_ref=rel,
            return_stage="4",
        )
        before_raw = _read_overlay_preimage(_owner, root, item, rel, saved_by_path)
        after_text = _render_overlay(_owner, rel, item, before_raw)
        after_raw = after_text.encode("utf-8")
        if rel in saved_by_path:
            _owner._require(
                _owner.codec.raw_digest(after_raw) == saved_by_path[rel]["after_sha256"],
                saved_by_path[rel]["after_sha256"],
                _owner.codec.raw_digest(after_raw),
                _owner.codec.ReasonCode.INPUT_STALE,
                entity_id=rel,
                resume_ref=rel,
                return_stage="4",
            )
        virtual_files[rel] = after_raw
        sync_entries.append(
            {
                "path": rel,
                "kind": "overlay",
                "before_sha256": _owner.codec.raw_digest(before_raw) if before_raw is not None else None,
                "before_base64": _owner._encode_b64(before_raw),
                "after_sha256": _owner.codec.raw_digest(after_raw),
                "after_base64": _owner._encode_b64(after_raw),
            }
        )


def _validate_post_sync_overlays(_owner, root, virtual_files, contract_paths_modified):
    all_overlay_texts: dict[str, str] = {}
    for md_path in _owner.validate_contracts.find_overlay_docs(root):
        rel = md_path.relative_to(root).as_posix()
        if rel in virtual_files:
            all_overlay_texts[rel] = virtual_files[rel].decode("utf-8", errors="strict")
        else:
            all_overlay_texts[rel] = md_path.read_text(encoding="utf-8")
    for rel, raw in virtual_files.items():
        if _owner._OVERLAY_PATH_RE.fullmatch(rel):
            all_overlay_texts[rel] = raw.decode("utf-8", errors="strict")

    for rel in sorted(p for p in virtual_files if _owner._OVERLAY_PATH_RE.fullmatch(p)):
        md_text = all_overlay_texts[rel]
        for ref in _owner.validate_overlay_execution.extract_backtick_paths(md_text):
            if not _owner.validate_overlay_execution.should_check_path(ref):
                continue
            exists = (ref in virtual_files) or (root / ref).exists()
            _owner._require(
                exists,
                f"existing referenced path {ref} in overlay {rel}",
                ref,
                _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
                entity_id=rel,
                resume_ref=rel,
                return_stage="4",
            )

    if contract_paths_modified:
        referenced_contracts: set[str] = set()
        pattern = _owner.re.compile(r"`(Game\.Core/Contracts/[^`]+?\.cs)`")
        for md_text in all_overlay_texts.values():
            for match in pattern.findall(md_text):
                referenced_contracts.add(str(match).replace("\\", "/"))
        for cpath in contract_paths_modified:
            _owner._require(
                cpath in referenced_contracts,
                f"overlay 08 backlink for contract {cpath}",
                cpath,
                _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
                entity_id=cpath,
                resume_ref=cpath,
                return_stage="4",
            )
