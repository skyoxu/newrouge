"""Create and resume a reviewed multi-file apply."""

from pathlib import Path
from typing import Any, Callable


def create_journal(
    m,
    root: Path,
    path: Path,
    targets: dict[Path, Any],
    authority: dict[str, Any],
    result: dict[str, Any],
    *,
    mutable_json_keys: dict[Path, list[str]] | None,
) -> dict[str, Any]:
    entries = []
    for target, payload in targets.items():
        raw = m.json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
        before_bytes = target.read_bytes() if target.is_file() else None
        entries.append({"path": m.relative(root, target),
            "before_sha256": "sha256:" + m.hashlib.sha256(before_bytes).hexdigest() if before_bytes is not None else None,
            "before_base64": m.base64.b64encode(before_bytes).decode() if before_bytes is not None else None,
            "after_sha256": m.text_sha(raw), "payload": payload})
        entries[-1]["mutable_json_keys_after_complete"] = (mutable_json_keys or {}).get(target, [])
    journal = {"schema_version": "newrouge.planning-apply-journal.v1", "status": "pending",
        "authority_inputs": authority, "entries": entries, "result": result}
    m.atomic_json(path, journal)
    return journal


def resume_journal(m, root: Path, path: Path, writer: Callable) -> dict[str, Any]:
    journal = m.load_json(path, {})
    if not isinstance(journal, dict) or journal.get("schema_version") != "newrouge.planning-apply-journal.v1":
        raise ValueError("invalid planning apply journal")
    if journal.get("status") not in ("pending", "complete"):
        raise ValueError("invalid planning journal status")
    if not isinstance(journal.get("result"), dict) or not isinstance(journal.get("authority_inputs"), dict):
        raise ValueError("invalid planning journal envelope")
    if not isinstance(journal.get("entries"), list):
        raise ValueError("invalid planning journal entries")
    entries = journal["entries"]
    identities = set()
    for row in entries:
        if not isinstance(row, dict) or not isinstance(row.get("path"), str) or not row["path"]:
            raise ValueError("invalid planning journal target")
        identity = m.os.path.normcase(str(m.repo_path(root, row["path"])))
        if identity in identities:
            raise ValueError("duplicate planning journal target")
        identities.add(identity)
        if "before_sha256" not in row or "before_base64" not in row:
            raise ValueError("missing planning journal before image")
        before, encoded = row["before_sha256"], row["before_base64"]
        if before is None:
            if encoded is not None:
                raise ValueError("invalid planning journal before image")
        else:
            if not isinstance(before, str) or not isinstance(encoded, str):
                raise ValueError("invalid planning journal before image")
            try:
                original = m.base64.b64decode(encoded, validate=True)
            except ValueError as error:
                raise ValueError("invalid planning journal before image") from error
            if "sha256:" + m.hashlib.sha256(original).hexdigest() != before:
                raise ValueError("planning journal before image identity changed")
        mutable = row.get("mutable_json_keys_after_complete", [])
        if not isinstance(mutable, list) or any(not isinstance(key, str) for key in mutable):
            raise ValueError("invalid planning journal mutable keys")
    # Validate the entire transaction before replacing any file. Subsequent user
    # changes are never treated as writes made by this transaction.
    for rel, expected in journal["authority_inputs"].items():
        if m.os.path.normcase(str(m.repo_path(root, rel))) in identities:
            continue
        target = m.repo_path(root, rel)
        actual = m.normalized_file_sha(target) if target.is_file() else None
        raw_actual = m.file_sha(target) if target.is_file() else None
        if actual != expected and raw_actual != expected:
            raise ValueError(f"planning recovery input drift:{rel}")
    for row in entries:
        if "payload" not in row or not isinstance(row.get("after_sha256"), str):
            raise ValueError("invalid planning journal entry payload")
        if m.text_sha(m.json.dumps(row["payload"], ensure_ascii=False, indent=2) + "\n") != row["after_sha256"]:
            raise ValueError("planning journal payload identity changed")
        target = m.repo_path(root, row["path"])
        actual = m.file_sha(target) if target.is_file() else None
        allowed = {row["after_sha256"]} if journal["status"] == "complete" else {row["before_sha256"], row["after_sha256"]}
        mutable = row.get("mutable_json_keys_after_complete", [])
        if actual not in allowed and journal["status"] == "complete" and mutable and target.is_file():
            try:
                import _b_route_codec as codec
                current = codec.strict_json_loads(target.read_bytes())
            except (OSError, ValueError, codec.CodecError):
                current = None
            if isinstance(current, dict) and isinstance(row["payload"], dict):
                expected = dict(row["payload"])
                for key in mutable:
                    current.pop(key, None)
                    expected.pop(key, None)
                if m.canonical_sha(current) == m.canonical_sha(expected):
                    continue
        if actual not in allowed:
            raise ValueError(f"planning recovery target drift:{row['path']}")
    if journal["status"] == "complete":
        return journal["result"]
    for row in entries:
        target = m.repo_path(root, row["path"])
        if not target.is_file() or m.file_sha(target) != row["after_sha256"]:
            writer(target, row["payload"])
    journal["status"] = "complete"
    m.atomic_json(path, journal)
    return journal["result"]
