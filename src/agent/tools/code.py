from __future__ import annotations

import os
import shlex
import subprocess
import sys
from pathlib import Path

from agent.config import load_yaml
from agent.security.paths import resolve_in_sandbox, workspace_root


def run_python(code: str = "", path: str = "") -> str:
    cfg = load_yaml("tools.yaml")
    timeout = int(cfg.get("python_timeout_sec") or 30)
    cwd = workspace_root()
    env = _safe_env(cwd)
    if path:
        target = resolve_in_sandbox(path, must_exist=True)
        command = [sys.executable, str(target)]
    else:
        if not code.strip():
            return "Provide code or path."
        command = [sys.executable, "-c", code]
    return _run(command, cwd=cwd, env=env, timeout=timeout)


def run_command(command: str) -> str:
    cfg = load_yaml("tools.yaml")
    timeout = int(cfg.get("command_timeout_sec") or 30)
    allowed = set(cfg.get("allowed_commands") or ["python", "ls"])
    parts = shlex.split(command)
    if not parts:
        return "Empty command."
    binary = Path(parts[0]).name
    if binary not in allowed:
        return f"Command not allowed: {binary}. Allowed: {', '.join(sorted(allowed))}"
    cwd = workspace_root()
    return _run([binary, *parts[1:]], cwd=cwd, env=_safe_env(cwd), timeout=timeout)


def _safe_env(cwd: Path) -> dict[str, str]:
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin:/opt/homebrew/bin"),
        "HOME": str(cwd),
        "LANG": os.environ.get("LANG", "en_US.UTF-8"),
        "PYTHONUNBUFFERED": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    return env


def _run(command: list[str], *, cwd: Path, env: dict[str, str], timeout: int) -> str:
    try:
        completed = subprocess.run(
            command,
            cwd=str(cwd),
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return f"Timed out after {timeout}s."
    except FileNotFoundError:
        return f"Executable not found: {command[0]}"
    output = (completed.stdout or "") + (completed.stderr or "")
    output = output.strip() or "(no output)"
    if len(output) > 12000:
        output = output[:12000] + "\n… truncated …"
    if completed.returncode != 0:
        return f"exit {completed.returncode}\n{output}"
    return output
