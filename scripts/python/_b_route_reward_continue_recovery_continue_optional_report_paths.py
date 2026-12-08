"""Continue optional report paths."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _validate_optional_report_path(_owner, root: Path, rel: Any, name: str, *, allowed_suffixes: tuple[str, ...]) -> tuple[str, Path]:
    if type(rel) is not str or not rel.strip() or rel != rel.strip():
        raise _owner.codec.CodecError(_owner.codec.Diagnostic(
            _owner.codec.ReasonCode.INVALID_ARGUMENT,
            _owner.codec.Stage.PATH,
            name,
            f"nonempty repository-relative logs/**/*{allowed_suffixes} path",
            rel,
            None,
        ))
    norm = rel.replace("\\", "/")
    if not (norm.startswith("logs/") and norm.endswith(allowed_suffixes)):
        raise _owner.codec.CodecError(_owner.codec.Diagnostic(
            _owner.codec.ReasonCode.UNSAFE_PATH,
            _owner.codec.Stage.PATH,
            name,
            f"repository-relative logs/**/*{allowed_suffixes} path",
            rel,
            None,
        ))
    target = _owner.reward_core._safe_path(root, norm, allow_logs=True)
    if not target.is_file():
        raise _owner.codec.CodecError(_owner.codec.Diagnostic(
            _owner.codec.ReasonCode.FILE_NOT_FOUND,
            _owner.codec.Stage.PATH,
            norm,
            "existing report file under logs/**",
            "missing",
            norm,
        ))
    return norm, target


def _local_tag(_owner, el: ET.Element) -> str:
    return el.tag.split("}")[-1]


def _suite_name_matches(_owner, candidate: str, required_suite_name: str) -> bool:
    token = candidate.strip()
    if not token:
        return False
    if token == required_suite_name:
        return True
    if (
        token.endswith(f".{required_suite_name}")
        or token.startswith(f"{required_suite_name}.")
        or token.startswith(f"{required_suite_name}::")
    ):
        return True
    if f".{required_suite_name}." in token or f"::{required_suite_name}::" in token:
        return True
    return False


def _collect_json_strings(_owner, obj: Any, out: list[str]) -> None:
    if type(obj) is str:
        text = obj.strip()
        if text:
            out.append(text)
    elif isinstance(obj, dict):
        for val in obj.values():
            _owner._collect_json_strings(val, out)
    elif isinstance(obj, list):
        for item in obj:
            _owner._collect_json_strings(item, out)
