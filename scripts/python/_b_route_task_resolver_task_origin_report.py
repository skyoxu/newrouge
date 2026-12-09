"""Task resolver task origin report."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _reserve_contained_task_report_path(_owner, root_path, report_rel):
    try:
        _owner.inventory.canonical_path(report_rel, allow_logs=True)
    except (TypeError, ValueError):
        _owner._fail(
            _owner.codec.ReasonCode.UNSAFE_PATH,
            stage=_owner.codec.Stage.PATH,
            expected="canonical repository-relative POSIX path under logs/ci/",
            actual=report_rel,
            resume_ref=str(report_rel),
        )
    if not report_rel.startswith("logs/ci/") or not report_rel.endswith(".json"):
        _owner._fail(
            _owner.codec.ReasonCode.UNSAFE_PATH,
            stage=_owner.codec.Stage.PATH,
            expected="new logs/ci/<...>.json report path",
            actual=report_rel,
            resume_ref=report_rel,
        )
    try:
        target = _owner.inventory.safe_input(root_path, report_rel, allow_logs=True)
    except (OSError, ValueError) as error:
        _owner._fail(
            _owner.codec.ReasonCode.UNSAFE_PATH,
            stage=_owner.codec.Stage.PATH,
            expected="safe contained report path under logs/ci/",
            actual=type(error).__name__,
            resume_ref=report_rel,
        )
    if target.exists():
        _owner._fail(
            _owner.codec.ReasonCode.CONFLICT,
            stage=_owner.codec.Stage.PATH,
            expected="nonexistent report path (never overwrite existing report)",
            actual=report_rel,
            resume_ref=report_rel,
        )
    try:
        current = root_path
        for part in report_rel.split("/")[:-1]:
            current = current / part
            current.mkdir(exist_ok=True)
            _owner.inventory.no_reparse(current)
        target = _owner.inventory.safe_input(root_path, report_rel, allow_logs=True)
    except _owner.codec.CodecError:
        raise
    except (OSError, ValueError) as error:
        _owner._fail(
            _owner.codec.ReasonCode.UNSAFE_PATH,
            stage=_owner.codec.Stage.PATH,
            expected="safe contained report directory under logs/ci/",
            actual=type(error).__name__,
            resume_ref=report_rel,
        )
    if target.exists():
        _owner._fail(
            _owner.codec.ReasonCode.CONFLICT,
            stage=_owner.codec.Stage.PATH,
            expected="nonexistent report path",
            actual=report_rel,
            resume_ref=report_rel,
        )
    return target


def write_report(_owner, root: Path | str, report_rel: str, payload: dict[str, Any]) -> str:
    """Explicit opt-in report writer under logs/ci/; never overwrites existing files."""
    root_path = _owner._validate_root(Path(root))
    target = _reserve_contained_task_report_path(_owner, root_path, report_rel)
    output_payload = _owner.deepcopy(payload)
    output_payload["report_path"] = report_rel
    serialized = (_owner.json.dumps(output_payload, ensure_ascii=True, allow_nan=False, indent=2) + "\n").encode("utf-8")
    temporary = target.with_name(f".{target.name}.{_owner.uuid.uuid4().hex}.tmp")
    created_temp = False
    try:
        with temporary.open("xb") as stream:
            created_temp = True
            stream.write(serialized)
            stream.flush()
            _owner.os.fsync(stream.fileno())
        try:
            _owner.os.link(temporary, target)
        except FileExistsError:
            raise
        except OSError:
            if target.exists():
                raise FileExistsError(report_rel)
            with target.open("xb") as stream:
                stream.write(serialized)
                stream.flush()
                _owner.os.fsync(stream.fileno())
    except OSError as error:
        _owner._fail(
            _owner.codec.ReasonCode.CONFLICT,
            stage=_owner.codec.Stage.PATH,
            expected="exclusive atomic report write",
            actual=type(error).__name__,
            resume_ref=report_rel,
        )
    finally:
        if created_temp:
            temporary.unlink(missing_ok=True)
    return report_rel
