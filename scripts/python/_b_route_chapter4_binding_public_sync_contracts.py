"""Chapter4 binding public sync contracts."""

from __future__ import annotations


def _prepare_event_type_constants(
    _owner,
    root,
    event_types_rel,
    existing_event_raw,
    saved_by_path,
    collected_event_constants,
    virtual_files,
    sync_entries,
    contract_paths_modified,
    event_types_map,
):
    if collected_event_constants:
        if event_types_rel in saved_by_path:
            saved_row = saved_by_path[event_types_rel]
            disk_now = _owner._read_bytes(root, event_types_rel)
            _owner._require(
                _owner.codec.raw_digest(disk_now) == saved_row["after_sha256"],
                saved_row["after_sha256"],
                _owner.codec.raw_digest(disk_now),
                _owner.codec.ReasonCode.INPUT_STALE,
                entity_id=event_types_rel,
                resume_ref=event_types_rel,
                return_stage="4",
            )
            before_raw = _owner._decode_b64(saved_row["before_base64"])
            before_text = before_raw.decode("utf-8", errors="strict") if before_raw is not None else None
        else:
            before_raw = existing_event_raw
            before_text = before_raw.decode("utf-8", errors="strict") if before_raw is not None else None
        merged_ev_text = _owner._merge_event_types_source(before_text, collected_event_constants)
        merged_ev_raw = merged_ev_text.encode("utf-8")
        # Rebuild updated event_types_map.
        event_types_map = {
            m.group(1): m.group(2)
            for m in _owner.validate_contracts.EVENT_TYPES_CONST_PATTERN.finditer(merged_ev_text)
        }
        _owner._validate_contract_source(event_types_rel, merged_ev_text, event_types_map)
        if before_raw != merged_ev_raw:
            virtual_files[event_types_rel] = merged_ev_raw
            sync_entries.append(
                {
                    "path": event_types_rel,
                    "kind": "event_types",
                    "before_sha256": _owner.codec.raw_digest(before_raw) if before_raw is not None else None,
                    "before_base64": _owner._encode_b64(before_raw),
                    "after_sha256": _owner.codec.raw_digest(merged_ev_raw),
                    "after_base64": _owner._encode_b64(merged_ev_raw),
                }
            )
    return event_types_map


def _prepare_contract_files(
    _owner,
    root,
    event_types_rel,
    contracts_changes,
    saved_by_path,
    event_types_map,
    virtual_files,
    sync_entries,
    contract_paths_modified,
):
    for item in contracts_changes:
        rel = _owner.codec.validate_reference_path(item["path"])
        _owner._require(
            rel.startswith("Game.Core/Contracts/") and rel.endswith(".cs") and rel != event_types_rel,
            "Game.Core/Contracts/**.cs (distinct from EventTypes.cs)",
            rel,
            _owner.codec.ReasonCode.INVALID_REFERENCE,
            entity_id=rel,
            resume_ref=rel,
            return_stage="4",
        )
        content_text = item["content"].replace("\r\n", "\n").replace("\r", "\n")
        if not content_text.endswith("\n"):
            content_text += "\n"
        _owner._validate_contract_source(rel, content_text, event_types_map)
        after_raw = content_text.encode("utf-8")

        if rel in saved_by_path:
            saved_row = saved_by_path[rel]
            disk_now = _owner._read_bytes(root, rel)
            _owner._require(
                _owner.codec.raw_digest(disk_now) == saved_row["after_sha256"] == _owner.codec.raw_digest(after_raw),
                saved_row["after_sha256"],
                _owner.codec.raw_digest(disk_now),
                _owner.codec.ReasonCode.INPUT_STALE,
                entity_id=rel,
                resume_ref=rel,
                return_stage="4",
            )
            before_raw = _owner._decode_b64(saved_row["before_base64"])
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

        virtual_files[rel] = after_raw
        contract_paths_modified.append(rel)
        sync_entries.append(
            {
                "path": rel,
                "kind": "contract",
                "before_sha256": _owner.codec.raw_digest(before_raw) if before_raw is not None else None,
                "before_base64": _owner._encode_b64(before_raw),
                "after_sha256": _owner.codec.raw_digest(after_raw),
                "after_base64": _owner._encode_b64(after_raw),
            }
        )


def _merge_event_types_source(_owner, existing_text: str | None, additions: list[dict[str, str]]) -> str:
    if existing_text is None:
        base = (
            "namespace Game.Core.Contracts;\n\n"
            "/// <summary>\n"
            "/// Canonical domain and UI event type constants.\n"
            "/// </summary>\n"
            "public static class EventTypes\n"
            "{\n"
            "}\n"
        )
    else:
        base = existing_text.replace("\r\n", "\n").replace("\r", "\n")

    current_map: dict[str, str] = {}
    for match in _owner.validate_contracts.EVENT_TYPES_CONST_PATTERN.finditer(base):
        current_map[match.group(1)] = match.group(2)

    new_lines: list[str] = []
    for item in additions:
        name = item["name"]
        value = item["value"]
        _owner._require(
            _owner._CONST_NAME_RE.fullmatch(name) is not None,
            "valid C# EventTypes constant identifier",
            name,
            _owner.codec.ReasonCode.INVALID_ARGUMENT,
            entity_id=name,
            resume_ref="Game.Core/Contracts/EventTypes.cs",
            return_stage="4",
        )
        _owner._require(
            _owner.validate_contracts.EVENT_TYPE_PATTERN.fullmatch(value) is not None,
            "ADR-0004 EventType pattern (core.*/ui.menu.*/screen.*)",
            value,
            _owner.codec.ReasonCode.SEMANTIC_ERROR,
            entity_id=name,
            resume_ref="Game.Core/Contracts/EventTypes.cs",
            return_stage="4",
        )
        if name in current_map:
            _owner._require(
                current_map[name] == value,
                f"consistent existing EventTypes.{name} value {current_map[name]}",
                value,
                _owner.codec.ReasonCode.CONFLICT,
                entity_id=name,
                resume_ref="Game.Core/Contracts/EventTypes.cs",
                return_stage="4",
            )
            continue
        current_map[name] = value
        new_lines.append(f'    public const string {name} = "{value}";')

    if not new_lines:
        return base if base.endswith("\n") else base + "\n"

    close_idx = base.rfind("}")
    _owner._require(
        close_idx >= 0,
        "closing brace in Game.Core/Contracts/EventTypes.cs",
        "EventTypes.cs",
        _owner.codec.ReasonCode.SEMANTIC_ERROR,
        entity_id="EventTypes",
        resume_ref="Game.Core/Contracts/EventTypes.cs",
        return_stage="4",
    )
    prefix = base[:close_idx].rstrip("\n")
    suffix = base[close_idx:]
    merged = prefix + "\n" + "\n".join(new_lines) + "\n" + suffix
    if not merged.endswith("\n"):
        merged += "\n"
    return merged
