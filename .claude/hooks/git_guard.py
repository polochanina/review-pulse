"""PreToolUse hook for shell commands that Claude Code runs.

- `git push`: run lint, format check and unit tests; block the push if any of them fails.
- `git commit`: always ask the user to approve, even when shell commands are auto-allowed.

Stdlib only. Set REVIEWPULSE_PYTHON to choose the interpreter for the checks
(default: the project's .venv).
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path(__file__).resolve().parents[2])

# Matches `git commit`, `git -C dir push`, `git -c k=v commit`, but not `git log --grep commit`.
GIT_COMMAND = re.compile(
    r"\bgit(?:\.exe)?"
    r"""(?:\s+(?:-[Cc]\s+(?:"[^"]*"|'[^']*'|\S+)|--?[\w-]+(?:=\S+)?))*"""
    r"\s+(commit|push)(?![\w-])"
)

CHECKS = [
    ("ruff", ["check", "."]),
    ("ruff", ["format", "--check", "."]),
    ("pytest", ["-q"]),
]
CHECK_TIMEOUT_S = 100  # three checks must fit inside the hook timeout in settings.json


def decide(decision: str, reason: str) -> None:
    output = {
        "hookEventName": "PreToolUse",
        "permissionDecision": decision,
        "permissionDecisionReason": reason,
    }
    print(json.dumps({"hookSpecificOutput": output}))


def find_python(module: str) -> str | None:
    """First interpreter that has `module`: REVIEWPULSE_PYTHON, then .venv, then this one."""
    candidates = [
        os.environ.get("REVIEWPULSE_PYTHON"),
        str(ROOT / ".venv" / "Scripts" / "python.exe"),
        str(ROOT / ".venv" / "bin" / "python"),
        sys.executable,
    ]
    for python in candidates:
        if python and Path(python).exists():
            probe = subprocess.run([python, "-c", f"import {module}"], capture_output=True)
            if probe.returncode == 0:
                return python
    return None


def run_checks() -> str | None:
    """Return None if every check passes, otherwise a description of the first failure."""
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
    for module, args in CHECKS:
        name = " ".join([module, *args])
        python = find_python(module)
        if python is None:
            return f"`{name}` could not run: no interpreter has {module} installed."
        try:
            result = subprocess.run(
                [python, "-m", module, *args],
                cwd=ROOT,
                env=env,
                capture_output=True,
                encoding="utf-8",
                errors="replace",
                timeout=CHECK_TIMEOUT_S,
            )
        except subprocess.TimeoutExpired:
            return f"`{name}` timed out after {CHECK_TIMEOUT_S}s."
        if result.returncode != 0:
            return f"`{name}` failed:\n{(result.stdout + result.stderr)[-3000:]}"
    return None


def main() -> None:
    command = json.load(sys.stdin).get("tool_input", {}).get("command", "")
    actions = set(GIT_COMMAND.findall(command))

    if "push" in actions:
        failure = run_checks()
        if failure:
            decide("deny", f"Push blocked, fix this first. {failure}")
            return

    if "commit" in actions:
        decide("ask", "git commit needs your manual approval.")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:  # fail closed: exit code 2 blocks the command
        print(f"git_guard hook crashed: {error!r}", file=sys.stderr)
        sys.exit(2)
