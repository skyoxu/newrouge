"""Run Gemini with the existing isolated process rules."""

from __future__ import annotations

from pathlib import Path


def run(m, backend_name, root, prompt, output_last_message, timeout_sec, output_schema):
    exe = m._find_gemini_executable()
    if not exe:
        return 127, "gemini executable not found in PATH\n", ["gemini"]
    model = m._resolve_gemini_model(root)
    exe_stem = Path(str(exe).replace("\\", "/")).stem.casefold()
    is_agy = exe_stem in {"agy", "antigravity-cli"} or exe_stem.startswith("agy_") or "_agy_" in exe_stem

    schema: dict[str, object] | None = None
    effective_prompt = prompt
    if output_schema is not None:
        try:
            loaded_schema = m.codec.strict_json_loads(output_schema.read_text(encoding="utf-8"))
        except (OSError, m.codec.CodecError) as exc:
            return 1, f"gemini-cli output schema could not be loaded: {exc}\n", [backend_name]
        if not isinstance(loaded_schema, dict):
            return 1, "gemini-cli output schema must be a JSON object\n", [backend_name]
        schema = loaded_schema
        effective_prompt = (
            prompt.rstrip()
            + "\n\nReturn ONLY valid JSON matching this JSON Schema (no Markdown code fences):\n"
            + m.json.dumps(schema, ensure_ascii=False, separators=(",", ":"))
            + "\n"
        )
    cmd, child_env = _command_env(m, exe, is_agy, model, schema)
    rc, result = _run_child(m, cmd, child_env, effective_prompt, is_agy, schema, timeout_sec)
    if rc is None:
        return result
    return _persist_output(m, rc, result, schema, cmd, output_last_message)



def _command_env(m, exe, is_agy, model, schema):
    if is_agy:
        args = [
            "--sandbox",
            "--disable-slash-commands",
            "--model",
            model,
            "--input-format",
            "stream-json",
            "--output-format",
            "stream-json",
        ]
        if schema is not None:
            args.extend(["--json-schema", "../schema.json"])
    else:
        args = [
            "-m",
            model,
            "--approval-mode",
            "plan",
            "--output-format",
            "json",
            "--raw-output",
            "--accept-raw-output-risk",
            "--skip-trust",
        ]
    if exe.casefold().endswith(".py"):
        cmd = [m.sys.executable, "-B", exe, *args]
    else:
        cmd = [exe, *args]

    child_env = dict(m.os.environ)
    if not m._is_paid_api_allowed():
        scrub_upper = {key.upper() for key in m._SC_SCRUBBED_GEMINI_ENV_KEYS}
        child_env = {
            key: val
            for key, val in child_env.items()
            if key not in m._SC_SCRUBBED_GEMINI_ENV_KEYS and key.upper() not in scrub_upper
        }
    child_env["NO_COLOR"] = "1"
    child_env["CI"] = "1"
    child_env["PYTHONDONTWRITEBYTECODE"] = "1"
    if m.os.name != "nt":
        path_parts = [p for p in str(child_env.get("PATH") or "").split(m.os.pathsep) if p]
        for extra_dir in (str(Path(exe).resolve().parent), "/usr/local/bin", "/usr/bin", "/bin"):
            if extra_dir and Path(extra_dir).is_dir() and extra_dir not in path_parts:
                path_parts.append(extra_dir)
        child_env["PATH"] = m.os.pathsep.join(path_parts)
    return cmd, child_env



def _run_child(m, cmd, child_env, effective_prompt, is_agy, schema, timeout_sec):
    temp_dir: tempfile.TemporaryDirectory[str] | None = None
    proc: subprocess.Popen[str] | None = None
    stdout: str | None = None
    try:
        temp_dir = m.tempfile.TemporaryDirectory(prefix="newrouge-sc-gemini-")
        try:
            empty_cwd, stdin_text = _isolated_invocation(
                m, temp_dir, child_env, effective_prompt, is_agy, schema,
            )
            proc = m.subprocess.Popen(
                cmd,
                stdin=m.subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="ignore",
                cwd=str(empty_cwd),
                env=child_env,
                stdout=m.subprocess.PIPE,
                stderr=m.subprocess.STDOUT,
            )
            try:
                stdout, _ = proc.communicate(input=stdin_text, timeout=timeout_sec)
            except m.subprocess.TimeoutExpired:
                m._kill_timed_out_proc(proc)
                return None, (124, "gemini exec timeout\n", cmd)
        except Exception as exc:  # noqa: BLE001
            return None, (1, f"gemini exec failed to start: {exc}\n", cmd)
        finally:
            if proc is not None:
                if proc.poll() is None:
                    m._kill_timed_out_proc(proc)
                for pipe_name in ("stdin", "stdout", "stderr"):
                    pipe_obj = getattr(proc, pipe_name, None)
                    if pipe_obj is not None and not pipe_obj.closed:
                        try:
                            pipe_obj.close()
                        except OSError:
                            pass
    finally:
        if temp_dir is not None:
            try:
                m._cleanup_sc_temp_dir(temp_dir)
            except BaseException:
                pass
    return proc.returncode or 0, stdout


def _isolated_invocation(m, temp_dir, child_env, effective_prompt, is_agy, schema):
    sandbox_root = Path(temp_dir.name).resolve()
    empty_cwd = sandbox_root / "empty_cwd"
    empty_cwd.mkdir(parents=True, exist_ok=True)
    sys_settings_path = sandbox_root / "system-settings.json"
    isolated_settings = {
        "tools": {"core": [], "allowed": []},
        "mcpServers": {},
        "security": {"folderTrust": {"enabled": False}},
    }
    sys_settings_path.write_text(
        m.json.dumps(isolated_settings, ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )
    child_env["GEMINI_CLI_SYSTEM_SETTINGS_PATH"] = str(sys_settings_path)
    stdin_text = effective_prompt
    if is_agy:
        agy_home = sandbox_root / "agy_home"
        agy_cfg = agy_home / ".gemini" / "antigravity-cli"
        agy_cfg.mkdir(parents=True, exist_ok=True)
        for home_cand in (
            str(m.os.environ.get("HOME") or ""),
            str(m.os.environ.get("USERPROFILE") or ""),
        ):
            if not home_cand:
                continue
            tok_src = Path(home_cand) / ".gemini" / "antigravity-cli" / "antigravity-oauth-token"
            if tok_src.is_file():
                tok_dst = agy_cfg / "antigravity-oauth-token"
                tok_dst.write_bytes(tok_src.read_bytes())
                try:
                    m.os.chmod(tok_dst, 0o600)
                except OSError:
                    pass
                break
        (agy_cfg / "settings.json").write_text(
            m.json.dumps({"toolPermission": "request-review"}) + "\n",
            encoding="utf-8",
        )
        child_env["HOME"] = str(agy_home)
        child_env["USERPROFILE"] = str(agy_home)
        if schema is not None:
            (sandbox_root / "schema.json").write_text(
                m.json.dumps(schema, ensure_ascii=False, separators=(",", ":")) + "\n",
                encoding="utf-8",
            )
        stdin_text = (
            m.json.dumps(
                {"event": "user", "message": {"content": effective_prompt}},
                ensure_ascii=False,
                separators=(",", ":"),
            )
            + "\n"
        )
    return empty_cwd, stdin_text



def _persist_output(m, rc, stdout, schema, cmd, output_last_message):
    if rc == 0:
        extracted = m._extract_gemini_cli_text(stdout or "")
        if schema is not None:
            stripped = extracted.strip()
            if not stripped:
                return 1, "gemini-cli returned empty output for schema request\n", cmd
            if (
                stripped.startswith("```")
                or stripped.startswith("~~~")
                or stripped.endswith("```")
                or stripped.endswith("~~~")
            ):
                return 1, "gemini-cli returned forbidden markdown fence for schema output\n", cmd
            try:
                parsed = m.codec.strict_json_loads(stripped)
            except m.codec.CodecError as exc:
                return 1, f"gemini-cli returned invalid JSON for schema output: {exc}\n", cmd
            try:
                import jsonschema  # type: ignore

                jsonschema.Draft202012Validator(schema).validate(parsed)
            except Exception as exc:  # noqa: BLE001
                return 1, f"gemini-cli output failed JSON Schema validation: {exc}\n", cmd
            output_last_message.parent.mkdir(parents=True, exist_ok=True)
            output_last_message.write_text(stripped + "\n", encoding="utf-8")
        elif extracted:
            output_last_message.parent.mkdir(parents=True, exist_ok=True)
            output_last_message.write_text(extracted.rstrip() + "\n", encoding="utf-8")
    return rc, stdout or "", cmd
