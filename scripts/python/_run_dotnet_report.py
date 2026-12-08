"""Parse artifacts, coverage thresholds and test failure evidence."""


def parse_cobertura(m, path):
    try:
        tree = m.ET.parse(path)
        root = tree.getroot()
        # Cobertura schema with attributes lines-covered/lines-valid etc.
        lc = int(root.attrib.get('lines-covered', '0'))
        lv = int(root.attrib.get('lines-valid', '0'))
        bc = int(root.attrib.get('branches-covered', '0'))
        bv = int(root.attrib.get('branches-valid', '0'))
        line_pct = round((lc*100.0)/lv, 2) if lv > 0 else 0.0
        branch_pct = round((bc*100.0)/bv, 2) if bv > 0 else 0.0
        return {
            'lines_covered': lc,
            'lines_valid': lv,
            'branches_covered': bc,
            'branches_valid': bv,
            'line_pct': line_pct,
            'branch_pct': branch_pct,
        }
    except Exception as e:
        return {'error': str(e)}


def parse_paths_from_test_output(m, output: str):
    """
    Extract artifact paths from `dotnet test` output.

    This avoids accidentally copying stale artifacts from logs/ or previous TestResults runs.
    """
    # Note: output contains Windows paths with single backslashes.
    trx_paths = m.re.findall(r'([A-Za-z]:\\[^\r\n]*?\.trx)', output)
    cov_paths = m.re.findall(r'([A-Za-z]:\\[^\r\n]*?coverage\.cobertura\.xml)', output)
    return {
        'trx_paths': list(dict.fromkeys(trx_paths)),
        'coverage_paths': list(dict.fromkeys(cov_paths)),
    }


def pick_latest_existing(m, paths):
    existing = [p for p in paths if p and m.os.path.exists(p)]
    if not existing:
        return None
    return max(existing, key=lambda p: m.os.path.getmtime(p))


def extract_failure_excerpt(m, output: str, max_lines: int):
    patterns = [
        r"\[xUnit\.net.*\[FAIL\]",
        r"^\s*Failed\s+",
        r"^\s*失败\s+",
        r"^.*error CS\d+.*$",
        r"^.*Error Message:.*$",
        r"^.*堆栈跟踪:.*$",
        r"^.*Stack Trace:.*$",
    ]
    rx = [m.re.compile(p, m.re.IGNORECASE) for p in patterns]
    lines = []
    for line in output.splitlines():
        if any(r.search(line) for r in rx):
            lines.append(line)
            if len(lines) >= max_lines:
                break
    return lines


def _parse_non_negative_float(m, raw: str | None) -> float | None:
    text = str(raw or "").strip()
    if not text:
        return None
    try:
        value = float(text)
    except ValueError:
        return None
    return value if value >= 0.0 else None


def _resolve_threshold_value(m, *, preferred_key: str, legacy_key: str, default_value: float) -> tuple[float, str]:
    preferred_raw = m.os.environ.get(preferred_key)
    preferred = m._parse_non_negative_float(preferred_raw)
    if preferred is not None:
        return preferred, preferred_key
    legacy_raw = m.os.environ.get(legacy_key)
    legacy = m._parse_non_negative_float(legacy_raw)
    if legacy is not None:
        return legacy, legacy_key
    return default_value, "default"


def _resolve_gate_mode(m, raw: str | None) -> tuple[str, str]:
    text = str(raw or "").strip().lower()
    if text in ("soft", "hard"):
        return text, "COVERAGE_GATE_MODE"
    return "hard", "default"
