"""Segmented runtime runtime installation."""

from __future__ import annotations

from pathlib import Path


def _configured_segmented_runner_script(_owner):
    raw_choice = (
        _owner.os.environ.get('NEWROGUE_SEGMENTED_RUNNER')
        or _owner.os.environ.get('NEWROGUE_PLANE_B_RUNNER')
        or _owner.os.environ.get('NEWROGUE_PLANE_B_PROVIDER')
        or ''
    ).strip()
    if raw_choice in {'gemini', 'gemini-cli', 'gemini_isolated_model_runner.py', 'scripts/python/gemini_isolated_model_runner.py'}:
        return 'gemini_isolated_model_runner.py'
    return 'codex_isolated_model_runner.py'


def _is_official_runner_script(_owner, name):
    try:
        from _isolated_runner_registry import is_official_isolated_runner_name
        return is_official_isolated_runner_name(name)
    except ImportError:
        return Path(name).name in {'codex_isolated_model_runner.py', 'gemini_isolated_model_runner.py'}


def _site_package_paths(_owner, task):
    paths = [str(task / 'story22-tokenizer-deps')]
    for key in ('purelib', 'platlib'):
        candidate = _owner.sysconfig.get_paths().get(key)
        if candidate and candidate not in paths:
            paths.append(candidate)
    for entry in _owner.sys.path:
        if entry and 'site-packages' in entry and entry not in paths:
            paths.append(entry)
    for fallback in (
        r'C:\Users\Administrator\Documents\Codex\2026-11-04\task-2\python-env\Lib\site-packages',
        r'C:\Program Files\Python312\Lib\site-packages',
    ):
        if fallback not in paths:
            paths.append(fallback)
    return paths
