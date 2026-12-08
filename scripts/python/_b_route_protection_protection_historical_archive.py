"""Protection historical archive."""

from __future__ import annotations

from pathlib import Path


def _historical(_owner, root: Path, path: str, raw_files: dict[str, bytes], diagnostics: list[dict]) -> dict:
    result = {"path": path, "raw_digest": None, "integrity_verified": False,
              "current_proof": False, "input_comparison": [], "diagnostics": []}
    try:
        data = _owner._read(root, path)
        raw_files[path] = data
        result["raw_digest"] = _owner.codec.raw_digest(data)
        report = _owner.codec.strict_json_loads(data)
        _owner._inventory_identity(report)
        result["integrity_verified"] = True
        result["content_identity"] = report["content_identity"]
        result["original_adoptable"] = report.get("adoptable") is True
        result["original_diagnostics"] = _owner.copy.deepcopy(report.get("diagnostics", []))
        for original, row in _owner._inventory_rows(report).items():
            try:
                current = _owner._read(root, original)
                if original in raw_files and raw_files[original] != current:
                    diagnostics.append(_owner._diagnostic(_owner.codec.ReasonCode.FILE_CHANGED, original,
                        _owner.codec.raw_digest(raw_files[original]), _owner.codec.raw_digest(current)))
                raw_files.setdefault(original, current)
                actual = _owner.codec.raw_digest(current)
                state = "unchanged" if row["raw_sha256"] == actual else "changed"
                result["input_comparison"].append({"path": original, "expected_raw_digest": row["raw_sha256"],
                    "current_raw_digest": actual, "state": state})
            except _owner.codec.CodecError as error:
                if original in raw_files:
                    diagnostics.append(_owner._diagnostic(_owner.codec.ReasonCode.FILE_CHANGED, original,
                        _owner.codec.raw_digest(raw_files[original]), error.diagnostic.reason_code.value))
                elif error.diagnostic.reason_code != _owner.codec.ReasonCode.FILE_NOT_FOUND:
                    diagnostics.append(error.diagnostic.to_dict())
                result["input_comparison"].append({"path": original, "expected_raw_digest": row["raw_sha256"],
                    "current_raw_digest": None, "state": "missing-or-unreadable", "diagnostic": error.diagnostic.to_dict()})
    except _owner.codec.CodecError as error:
        diagnostic = error.diagnostic.to_dict()
        result["diagnostics"].append(diagnostic)
        diagnostics.append(diagnostic)
    return result
