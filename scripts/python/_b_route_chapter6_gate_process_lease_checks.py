"""Chapter6 gate process lease checks."""

from __future__ import annotations

from pathlib import Path


def _get_process_create_time(_owner, pid: int) -> int | None:
    if type(pid) is not int or pid <= 0 or _owner.os.name != "nt":
        return None
    import ctypes

    class _FILETIME(ctypes.Structure):
        _fields_ = [("dwLowDateTime", ctypes.c_uint32), ("dwHighDateTime", ctypes.c_uint32)]

    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return None
    try:
        creation = _FILETIME()
        exit_time = _FILETIME()
        kernel_time = _FILETIME()
        user_time = _FILETIME()
        if not kernel32.GetProcessTimes(
            handle,
            ctypes.byref(creation),
            ctypes.byref(exit_time),
            ctypes.byref(kernel_time),
            ctypes.byref(user_time),
        ):
            return None
        return (int(creation.dwHighDateTime) << 32) | int(creation.dwLowDateTime)
    finally:
        kernel32.CloseHandle(handle)


def _is_pid_alive(_owner, pid: int) -> bool:
    if type(pid) is not int or pid <= 0:
        return False
    if pid == _owner.os.getpid():
        return True
    if _owner.os.name == "nt":
        import ctypes

        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        STILL_ACTIVE = 259
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            return False
        try:
            exit_code = ctypes.c_ulong(0)
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code)):
                return False
            return exit_code.value == STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)
    try:
        _owner.os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False


def _probe_scope_lock_is_held(_owner, root_path: Path, scope_id: str) -> bool:
    """Return True iff the OS byte lock for scope_id is actively held right now (zero mutations if unlocked)."""
    scope_dir_rel = _owner.op_scope.STORE + "/locks/scopes/" + _owner.op_scope._hash(scope_id)
    try:
        scope_dir = _owner.op_scope._safe(root_path, scope_dir_rel)
        lock_file = scope_dir / "capability-coordinator.lock"
        if not scope_dir.is_dir() or not lock_file.is_file():
            return False
        _owner.op_leases._directory(scope_dir)
        _owner.op_leases._lock_file(scope_dir)
    except (_owner.codec.CodecError, ValueError, OSError):
        return False
    try:
        with _owner.coordinator_lock(scope_dir):
            # Lock succeeded non-blocking -> NOT currently held by any parent!
            return False
    except ValueError as exc:
        return str(exc) == "capability_coordinator_busy"
    except OSError:
        return False
