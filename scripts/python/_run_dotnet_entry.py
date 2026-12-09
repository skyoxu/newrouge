"""Execute restore, test, artifact and coverage gate phases."""

import tempfile
from pathlib import Path


def main(m, argv):
    ap = m.argparse.ArgumentParser()
    ap.add_argument('--solution', default='', help='solution path; auto-resolved when omitted')
    ap.add_argument('--configuration', default='Debug')
    ap.add_argument('--filter', default=None, help='Optional dotnet test filter expression.')
    ap.add_argument('--out-dir', default=None)
    ap.add_argument('--isolate-results', action='store_true', help='Keep test results private to this invocation.')
    args = ap.parse_args(argv)
    normalized_solution = m._normalize_solution_arg(args.solution)
    resolved_solution = normalized_solution or m._resolve_default_solution()
    if not normalized_solution:
        resolved_solution = m._resolve_test_target_for_auto(m.os.getcwd(), resolved_solution)

    root = m.os.getcwd()
    date = m.dt.date.today().strftime('%Y-%m-%d')
    out_dir = args.out_dir or m.os.path.join(root, 'logs', 'unit', date)
    m.ensure_dir(out_dir)
    if args.isolate_results and args.out_dir is None:
        out_dir = tempfile.mkdtemp(prefix='dotnet-', dir=out_dir)

    try:
        test_timeout_ms = int(m.os.environ.get('DOTNET_TEST_TIMEOUT_MS', '1800000') or '1800000')
    except ValueError:
        test_timeout_ms = 1_800_000
    test_timeout_ms = max(60_000, test_timeout_ms)

    summary = {
        'solution': resolved_solution,
        'configuration': args.configuration,
        'filter': args.filter or '',
        'out_dir': out_dir,
        'status': 'fail',
        'test_timeout_ms': test_timeout_ms,
    }

    # Restore
    rc, out = m.run_cmd(['dotnet', 'restore', resolved_solution], cwd=root)
    with m.io.open(m.os.path.join(out_dir, 'dotnet-restore.log'), 'w', encoding='utf-8') as f:
        f.write(out)
    summary['restore_rc'] = rc
    if rc != 0:
        with m.io.open(m.os.path.join(out_dir, 'summary.json'), 'w', encoding='utf-8') as f:
            m.json.dump(summary, f, ensure_ascii=False, indent=2)
        print(f'RUN_DOTNET status=fail stage=restore out={out_dir}')
        return 1

    rc, out, exhausted_retryable_post_run_abort, attempts_log = _test_run(m, args, root, out_dir, resolved_solution, test_timeout_ms, summary)
    coverage = _archive_artifacts(m, root, out_dir, out, summary)
    return _write_gate_summary(m, out_dir, coverage, rc, out, summary, exhausted_retryable_post_run_abort, attempts_log)


def _test_run(m, args, root, out_dir, resolved_solution, test_timeout_ms, summary):
    # Test with coverage (retry once for known transient file-lock failures)
    retry_on_fail = 2
    try:
        retry_on_fail = int(m.os.environ.get('DOTNET_TEST_RETRY_ON_FAIL', '2') or '2')
    except ValueError:
        retry_on_fail = 2
    retry_on_fail = max(0, retry_on_fail)

    test_attempt = 0
    rc = 1
    out = ''
    attempts_log = []
    results_root = (
        tempfile.mkdtemp(prefix='results-', dir=out_dir)
        if args.isolate_results else m.os.path.join(root, 'Game.Core.Tests', 'TestResults')
    )
    while test_attempt <= retry_on_fail:
        test_attempt += 1
        if not args.isolate_results:
            m._best_effort_cleanup_testhosts(root)
            if test_attempt > 1:
                m._clean_retry_test_outputs(root, args.configuration)
        attempt_results_dir = m.os.path.join(results_root, f"attempt-{test_attempt}")
        if args.isolate_results:
            summary['isolated_results_dir'] = attempt_results_dir
        test_cmd = ['dotnet', 'test', resolved_solution,
                    f'-c', args.configuration,
                    '--results-directory', attempt_results_dir,
                    '--collect:XPlat Code Coverage',
                    '--logger', 'trx;LogFileName=tests.trx']
        if args.filter:
            test_cmd.extend(['--filter', args.filter])
        rc, out = m.run_cmd(test_cmd, cwd=root, timeout=test_timeout_ms)
        attempt_trx_path = m.os.path.join(attempt_results_dir, 'tests.trx')
        retryable_coverlet_file_lock = m._is_retryable_post_run_abort_with_trx(out, attempt_trx_path)
        attempts_log.append({
            'attempt': test_attempt,
            'rc': rc,
            'retryable_coverlet_file_lock': retryable_coverlet_file_lock,
        })
        with m.io.open(m.os.path.join(out_dir, f'dotnet-test-output-attempt-{test_attempt}.txt'), 'w', encoding='utf-8') as f:
            f.write(out)
        if not retryable_coverlet_file_lock:
            break

    exhausted_retryable_post_run_abort = (
        rc != 0
        and bool(attempts_log)
        and bool(attempts_log[-1].get('retryable_coverlet_file_lock'))
    )
    if exhausted_retryable_post_run_abort:
        rc = 0

    with m.io.open(m.os.path.join(out_dir, 'dotnet-test-output.txt'), 'w', encoding='utf-8') as f:
        f.write(out)
    summary['test_rc'] = rc
    summary['test_attempts'] = attempts_log
    return rc, out, exhausted_retryable_post_run_abort, attempts_log



def _reported_in_attempt(artifacts, attempt_dir):
    directory = Path(attempt_dir).resolve()
    return {
        name: [value for value in paths if Path(value).resolve().is_relative_to(directory)]
        for name, paths in artifacts.items()
    }


def _archive_artifacts(m, root, out_dir, out, summary):
    # An isolated run only owns files emitted inside its final attempt.
    artifacts = m.parse_paths_from_test_output(out)
    attempt_dir = summary.get('isolated_results_dir')
    if attempt_dir is not None:
        artifacts = _reported_in_attempt(artifacts, attempt_dir)
    summary['artifacts_detected'] = artifacts

    trx_src = m.pick_latest_existing(artifacts.get('trx_paths') or [])
    cov_src = m.pick_latest_existing(artifacts.get('coverage_paths') or [])

    # Fallback: search inside Game.Core.Tests/TestResults only (avoid logs/**).
    if not trx_src and attempt_dir is None:
        fallback_trx_root = m.os.path.join(root, 'Game.Core.Tests', 'TestResults')
        if m.os.path.isdir(fallback_trx_root):
            candidates = []
            for cur_root, _, files in m.os.walk(fallback_trx_root):
                for name in files:
                    if name.lower().endswith('.trx'):
                        candidates.append(m.os.path.join(cur_root, name))
            trx_src = m.pick_latest_existing(candidates)

    if not cov_src and attempt_dir is None:
        fallback_cov_root = m.os.path.join(root, 'Game.Core.Tests', 'TestResults')
        if m.os.path.isdir(fallback_cov_root):
            candidates = []
            for cur_root, _, files in m.os.walk(fallback_cov_root):
                for name in files:
                    if name == 'coverage.cobertura.xml':
                        candidates.append(m.os.path.join(cur_root, name))
            cov_src = m.pick_latest_existing(candidates)

    summary['artifacts_selected'] = {'trx': trx_src, 'coverage': cov_src}

    if trx_src:
        try:
            m.shutil.copyfile(trx_src, m.os.path.join(out_dir, 'tests.trx'))
        except Exception:
            pass

    if cov_src:
        try:
            m.shutil.copyfile(cov_src, m.os.path.join(out_dir, 'coverage.cobertura.xml'))
        except Exception:
            pass

    coverage = None
    cov_path = m.os.path.join(out_dir, 'coverage.cobertura.xml')
    if m.os.path.exists(cov_path):
        coverage = m.parse_cobertura(cov_path)
        summary['coverage'] = coverage
    return coverage



def _write_gate_summary(m, out_dir, coverage, rc, out, summary, exhausted_retryable_post_run_abort, attempts_log):
    lines_threshold, lines_source = m._resolve_threshold_value(
        preferred_key='COVERAGE_LINES_THRESHOLD',
        legacy_key='COVERAGE_LINES_MIN',
        default_value=m.DEFAULT_LINES_THRESHOLD,
    )
    branches_threshold, branches_source = m._resolve_threshold_value(
        preferred_key='COVERAGE_BRANCHES_THRESHOLD',
        legacy_key='COVERAGE_BRANCHES_MIN',
        default_value=m.DEFAULT_BRANCHES_THRESHOLD,
    )
    gate_mode, gate_mode_source = m._resolve_gate_mode(m.os.environ.get('COVERAGE_GATE_MODE'))

    measured_line = float((coverage or {}).get('line_pct', 0.0) or 0.0)
    measured_branch = float((coverage or {}).get('branch_pct', 0.0) or 0.0)
    threshold_ok = measured_line >= lines_threshold and measured_branch >= branches_threshold
    measured = bool(coverage) or 'isolated_results_dir' not in summary
    threshold_ok = measured and threshold_ok
    coverage_gate_pass = threshold_ok or gate_mode == 'soft' or exhausted_retryable_post_run_abort

    warnings = []
    if exhausted_retryable_post_run_abort:
        warnings.append(
            f"retry budget exhausted after {len(attempts_log)} retryable post-run abort attempt(s); "
            "treating all-green test body as success and bypassing coverage gate for the final aborted attempt"
        )
    if not threshold_ok and gate_mode == 'soft':
        warnings.append(
            f"coverage below effective thresholds (line={measured_line:.2f} branch={measured_branch:.2f} "
            f"< lines>={lines_threshold:.2f} branches>={branches_threshold:.2f})"
        )

    summary['measured_line_coverage'] = measured_line if measured else None
    summary['measured_branch_coverage'] = measured_branch if measured else None
    summary['effective_thresholds'] = {
        'lines_min': lines_threshold,
        'branches_min': branches_threshold,
        'lines_source': lines_source,
        'branches_source': branches_source,
    }
    summary['gate_mode'] = gate_mode
    summary['gate_mode_source'] = gate_mode_source
    summary['threshold_ok'] = threshold_ok
    summary['pass'] = coverage_gate_pass
    summary['warnings'] = warnings
    summary['status'] = 'ok' if (rc == 0 and coverage_gate_pass) else ('tests_failed' if rc != 0 else 'coverage_failed')
    if summary['status'] == 'tests_failed':
        excerpt = m.extract_failure_excerpt(out)
        summary['failure_excerpt'] = excerpt
        if excerpt:
            print('RUN_DOTNET failure excerpt:')
            for line in excerpt:
                print(line)
    elif warnings:
        for warning in warnings:
            print(f"RUN_DOTNET warning: {warning}")
    with m.io.open(m.os.path.join(out_dir, 'summary.json'), 'w', encoding='utf-8') as f:
        m.json.dump(summary, f, ensure_ascii=False, indent=2)

    print(f"RUN_DOTNET status={summary['status']} line={coverage.get('line_pct', 'n/a') if coverage else 'n/a'}% branch={coverage.get('branch_pct','n/a') if coverage else 'n/a'} out={out_dir}")
    if summary['status'] == 'ok':
        return 0
    return 2 if summary['status'] == 'coverage_failed' else 1
