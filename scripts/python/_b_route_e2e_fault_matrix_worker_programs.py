"""Worker programs."""

_WIN_MSVCRT_LOCK_HOLDER_CODE = r"""
import msvcrt
import os
from pathlib import Path
import sys
import time

lock_path = Path(sys.argv[1])
ready_path = Path(sys.argv[2])
lock_path.parent.mkdir(parents=True, exist_ok=True)
fd = os.open(str(lock_path), os.O_CREAT | os.O_RDWR, 0o600)
if os.fstat(fd).st_size == 0:
    os.write(fd, b"0")
os.lseek(fd, 0, os.SEEK_SET)
msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
ready_path.write_text(f"LOCKED:{os.getpid()}\n", encoding="utf-8")
while True:
    time.sleep(0.05)
"""

_STAGE_CHILD_RUNNER_CODE = r"""
import json
import os
from pathlib import Path
import sys

scripts_py = sys.argv[1]
scripts_sc = sys.argv[2]
root = Path(sys.argv[3]).resolve()
action = sys.argv[4]
op_id = sys.argv[5]
arg_extra = sys.argv[6]
crash_at = sys.argv[7]
ready_file = sys.argv[8]

for p in (scripts_py, scripts_sc):
    if p not in sys.path:
        sys.path.insert(0, p)

import _b_route_chapter4_binding as ch4
import _b_route_codec as codec
import _b_route_commit as commit
import _planning_apply_journal as journal

if crash_at and crash_at != "NONE":
    def _fault_checkpoint(name):
        if name == crash_at:
            if ready_file and ready_file != "NONE":
                Path(ready_file).write_text(f"CRASHING:{name}:{os.getpid()}\n", encoding="utf-8")
            os._exit(73)
    commit._checkpoint = _fault_checkpoint

    if crash_at in ("mid_prepare_write", "mid_reserve_write"):
        _orig_op_write = journal._operation_write
        _orig_append_event = ch4.append_event
        _op_write_reached = [False]

        def _hooked_op_write(*args, **kwargs):
            _op_write_reached[0] = True
            return _orig_op_write(*args, **kwargs)

        def _hooked_append_event(*args, **kwargs):
            if _op_write_reached[0]:
                if ready_file and ready_file != "NONE":
                    Path(ready_file).write_text(f"CRASHING:{crash_at}:{os.getpid()}\n", encoding="utf-8")
                os._exit(73)
            return _orig_append_event(*args, **kwargs)

        journal._operation_write = _hooked_op_write
        ch4.append_event = _hooked_append_event

try:
    if action == "prepare":
        res = ch4.prepare(root, operation_id=op_id, request_ref=arg_extra)
    elif action == "reserve":
        res = ch4.reserve(root, operation_id=op_id)
    elif action in ("apply", "verify", "publish"):
        res = commit.execute(root, operation_id=op_id, stage=action)
    elif action == "recover":
        res = commit.recover(root, operation_id=op_id)
    else:
        raise ValueError(f"unsupported action: {action}")
    print(json.dumps(res, ensure_ascii=True, allow_nan=False))
    raise SystemExit(0)
except codec.CodecError as err:
    print(json.dumps({"ok": False, "status": "blocked", "diagnostic": err.diagnostic.to_dict()}, ensure_ascii=True))
    raise SystemExit(2)
"""

_PARALLEL_WORKER_CODE = r"""
from pathlib import Path
import sys

sys.dont_write_bytecode = True
scripts_py = sys.argv[1]
scripts_sc = sys.argv[2]
mode = sys.argv[3]
out_file = Path(sys.argv[4])
extra = sys.argv[5:]

for p in (scripts_py, scripts_sc):
    if p not in sys.path:
        sys.path.insert(0, p)

import _b_route_e2e_fault_matrix as m

res = m._dispatch_parallel_worker(mode, extra)
out_file.parent.mkdir(parents=True, exist_ok=True)
out_file.write_bytes(m._encoded_json(res))
"""

_PROTOCOL_FIXTURE_RUNNER_CODE = r'''
import json
import os
from pathlib import Path
import sys

args = sys.argv[1:]
inv_log = os.environ.get("E2E_FIXTURE_INVOCATIONS", "")
fail_selector = os.environ.get("E2E_FIXTURE_FAIL_SELECTOR", "")
fail_suite = os.environ.get("E2E_FIXTURE_FAIL_SUITE", "")
emit_empty = os.environ.get("E2E_FIXTURE_EMIT_EMPTY", "") == "1"
emit_skipped = os.environ.get("E2E_FIXTURE_EMIT_SKIPPED", "") == "1"
assert_clean = os.environ.get("E2E_FIXTURE_ASSERT_CLEAN", "") == "1"


def log_call(entry):
    if inv_log:
        Path(inv_log).parent.mkdir(parents=True, exist_ok=True)
        with open(inv_log, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry) + "\n")


def check_and_touch_isolated_state(label):
    appdata = Path(os.environ.get("APPDATA", ""))
    localappdata = Path(os.environ.get("LOCALAPPDATA", ""))
    tempdir = Path(os.environ.get("TEMP", ""))
    m1 = appdata / "e2e_mutable_save.txt"
    m2 = localappdata / "e2e_mutable_local.txt"
    m3 = tempdir / "e2e_mutable_temp.txt"
    leaked = m1.exists() or m2.exists() or m3.exists()
    for d in (appdata, localappdata, tempdir):
        d.mkdir(parents=True, exist_ok=True)
    m1.write_text(f"written:{label}\n", encoding="utf-8")
    m2.write_text(f"written:{label}\n", encoding="utf-8")
    m3.write_text(f"written:{label}\n", encoding="utf-8")
    return leaked, str(appdata), str(localappdata), str(tempdir)


if args and args[0] == "test":
    selector = ""
    results_dir = ""
    no_build = "--no-build" in args
    for i, tok in enumerate(args):
        if tok == "--filter" and i + 1 < len(args):
            selector = args[i + 1].removeprefix("FullyQualifiedName~")
        elif tok == "--results-directory" and i + 1 < len(args):
            results_dir = args[i + 1]
    leaked, appdata_s, local_s, temp_s = check_and_touch_isolated_state(selector)
    if not no_build:
        for rel, body in (
            ("Game.Core/bin/Debug/net8.0/Game.Core.dll", b"E2E-CORE-DLL-V1"),
            ("Game.Core/obj/project.assets.json", b'{"version": 3, "targets": {}}\n'),
            ("Game.Core.Tests/bin/Debug/net8.0/Game.Core.Tests.dll", b"E2E-TESTS-DLL-V1"),
            ("Game.Core.Tests/bin/Debug/net8.0/Game.Core.Tests.deps.json", b'{"runtimeTarget": {"name": ".NETCoreApp,Version=v8.0"}}\n'),
            ("Game.Core.Tests/bin/Debug/net8.0/Game.Core.Tests.runtimeconfig.json", b'{"runtimeOptions": {"tfm": "net8.0"}}\n'),
            ("Game.Core.Tests/bin/Debug/net8.0/testhost.dll", b"E2E-TESTHOST-V1"),
            ("Game.Core.Tests/obj/project.assets.json", b'{"version": 3, "targets": {}}\n'),
            ("Game.Core.Tests/obj/Game.Core.Tests.csproj.nuget.dgspec.json", b'{"format": 1}\n'),
        ):
            p = Path(rel)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(body)
    log_call({
        "kind": "dotnet",
        "selector": selector,
        "no_build": no_build,
        "appdata": appdata_s,
        "localappdata": local_s,
        "temp": temp_s,
        "leaked": leaked,
    })
    out = Path(results_dir) / "results.trx"
    out.parent.mkdir(parents=True, exist_ok=True)
    if emit_empty:
        out.write_text('<TestRun><Counters total="0" passed="0" failed="0"/></TestRun>', encoding="utf-8")
        sys.exit(0)
    if emit_skipped:
        out.write_text(
            f'<TestRun><UnitTestResult testName="{selector}.TestCase" outcome="NotExecuted"/>'
            '<Counters total="1" passed="0" failed="0" notExecuted="1"/></TestRun>',
            encoding="utf-8",
        )
        sys.exit(0)
    if (assert_clean and leaked) or (fail_selector and fail_selector == selector):
        out.write_text(
            f'<TestRun><UnitTestResult testName="{selector}.TestCase" outcome="Failed"/>'
            '<Counters total="1" passed="0" failed="1"/></TestRun>',
            encoding="utf-8",
        )
        sys.exit(1)
    out.write_text(
        f'<TestRun><UnitTestResult testName="{selector}.TestCase" outcome="Passed"/>'
        '<Counters total="1" passed="1" failed="0"/></TestRun>',
        encoding="utf-8",
    )
    sys.exit(0)
else:
    add_path = ""
    rd = ""
    prewarm = "--prewarm" in args
    challenge_mode = os.environ.get("MVG_INPUT_CHALLENGE", "") == "disconnect-reward-input"
    for i, tok in enumerate(args):
        if tok == "--add" and i + 1 < len(args):
            add_path = args[i + 1]
        elif tok == "--rd" and i + 1 < len(args):
            rd = args[i + 1]
    suite = Path(add_path).stem
    leaked, appdata_s, local_s, temp_s = check_and_touch_isolated_state(suite)
    if prewarm:
        cache = Path("Tests.Godot/.godot/uid_cache.bin")
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_bytes(b"E2E-PREWARM-V1")
    log_call({
        "kind": "gdunit",
        "suite": suite,
        "prewarm": prewarm,
        "challenge": challenge_mode,
        "appdata": appdata_s,
        "localappdata": local_s,
        "temp": temp_s,
        "leaked": leaked,
    })
    out = Path(rd) / "report_1" / "results.xml"
    out.parent.mkdir(parents=True, exist_ok=True)
    if emit_empty:
        out.write_text(f'<testsuites tests="0"><testsuite name="{suite}" tests="0" failures="0" errors="0" skipped="0"/></testsuites>', encoding="utf-8")
        sys.exit(0)
    if emit_skipped:
        out.write_text(
            f'<testsuites tests="1"><testsuite name="{suite}" tests="1" failures="0" errors="0" skipped="1">'
            f'<testcase name="test_case" classname="{suite}"><skipped/></testcase></testsuite></testsuites>',
            encoding="utf-8",
        )
        sys.exit(0)
    if challenge_mode or (assert_clean and leaked) or (fail_suite and fail_suite == suite):
        out.write_text(
            f'<testsuites tests="1"><testsuite name="{suite}" tests="1" failures="1" errors="0" skipped="0">'
            f'<testcase name="test_case" classname="{suite}"><failure message="failed"/></testcase></testsuite></testsuites>',
            encoding="utf-8",
        )
        sys.exit(1)
    out.write_text(
        f'<testsuites tests="1"><testsuite name="{suite}" tests="1" failures="0" errors="0" skipped="0">'
        f'<testcase name="test_case" classname="{suite}"/></testsuite></testsuites>',
        encoding="utf-8",
    )
    sys.exit(0)
'''
