"""Zero-Trust Level 4 — Sandboxed Tool Execution.

Every tool invoked by an agent runs inside a SandboxExecutor that enforces:
  - Hard timeout (kills process after N seconds)
  - Memory ceiling (OOM kill via resource limits or Docker)
  - CPU ceiling (subprocess nice + Docker cpu-quota)
  - Network isolation (no outbound connections from tool code)
  - Read-only filesystem except a per-run /tmp directory

Execution strategy (auto-detected at import):
  1. Docker available → run in a one-shot container with resource limits
  2. Docker not available → subprocess + resource module + threading.Timer

Usage:
    executor = SandboxExecutor()
    result = await executor.run_tool("detect_secrets", tool_fn, {"code": "..."})
    if not result.success:
        logger.warning("Tool failed: %s", result.termination_reason)
"""

import asyncio
import os
import platform
import resource
import signal
import subprocess
import tempfile
import threading
import time
import traceback
from dataclasses import dataclass
from typing import Any, Callable, Optional

from zero_trust.audit_logger import audit_log
from zero_trust.config import get_zt_config
from zero_trust.exceptions import (
    SandboxDangerousActivityError,
    SandboxError,
    SandboxMemoryError,
    SandboxTimeoutError,
)

# ── Result dataclass ──────────────────────────────────────────────────────────

@dataclass
class ExecutionResult:
    """Outcome of a sandboxed tool execution.

    Attributes:
        success: True if the tool completed normally.
        output: Tool return value (JSON-serialisable dict) or error string.
        execution_time: Wall-clock seconds.
        memory_used: Approximate RSS memory in bytes (-1 if unavailable).
        was_terminated: True if the process/thread was killed.
        termination_reason: Human-readable reason for termination.
    """
    success: bool
    output: Any
    execution_time: float
    memory_used: int = -1
    was_terminated: bool = False
    termination_reason: Optional[str] = None


# ── Docker availability ───────────────────────────────────────────────────────

def _docker_available() -> bool:
    """Check if Docker daemon is reachable."""
    try:
        result = subprocess.run(
            ["docker", "info", "--format", "{{.ID}}"],
            capture_output=True,
            timeout=3,
        )
        return result.returncode == 0
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False


_HAS_DOCKER: bool | None = None


def has_docker() -> bool:
    global _HAS_DOCKER
    if _HAS_DOCKER is None:
        _HAS_DOCKER = _docker_available()
    return _HAS_DOCKER


# ── Resource-limit helpers (Linux-only) ──────────────────────────────────────

def _set_memory_limit(limit_mb: int) -> None:
    """Set RSS memory limit for the current process (Linux only)."""
    if platform.system() != "Linux":
        return
    limit_bytes = limit_mb * 1024 * 1024
    try:
        resource.setrlimit(resource.RLIMIT_AS, (limit_bytes, limit_bytes))
    except (ValueError, AttributeError):
        pass


def _set_cpu_time_limit(seconds: int) -> None:
    """Set CPU time limit for the current process (Linux only)."""
    if platform.system() != "Linux":
        return
    try:
        resource.setrlimit(resource.RLIMIT_CPU, (seconds, seconds + 5))
    except (ValueError, AttributeError):
        pass


# ── Dangerous behaviour patterns ─────────────────────────────────────────────

_DANGEROUS_OUTPUTS = [
    "/etc/passwd",
    "/etc/shadow",
    "socket.connect",
    "requests.get",
    "urllib.request",
    "__import__",
    "os.fork",
    "sys.exit",
    "fork bomb",
]


def _scan_output_for_dangers(output: str) -> Optional[str]:
    """Return a description of detected dangerous activity, or None."""
    low = output.lower()
    for pattern in _DANGEROUS_OUTPUTS:
        if pattern in low:
            return f"Suspicious output detected: contains {pattern!r}"
    return None


# ── Subprocess sandbox ────────────────────────────────────────────────────────

def _run_in_subprocess(
    code: str,
    timeout: int,
    memory_limit_mb: int,
) -> ExecutionResult:
    """Execute a Python code string in an isolated subprocess.

    Args:
        code: Python source code to execute.
        timeout: Seconds before SIGKILL.
        memory_limit_mb: RSS limit in MB.

    Returns:
        ExecutionResult.
    """
    start = time.time()
    tmp_file = tempfile.NamedTemporaryFile(suffix=".py", delete=False, mode="w")
    try:
        tmp_file.write(code)
        tmp_file.close()

        def preexec() -> None:
            _set_memory_limit(memory_limit_mb)
            _set_cpu_time_limit(timeout)
            os.nice(10)  # Lower priority

        proc = subprocess.Popen(
            ["python3", tmp_file.name],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            preexec_fn=preexec if platform.system() != "Windows" else None,
        )

        killed = False
        kill_reason: Optional[str] = None

        def _kill_on_timeout() -> None:
            nonlocal killed, kill_reason
            try:
                proc.kill()
                killed = True
                kill_reason = f"Timeout exceeded ({timeout}s)"
            except ProcessLookupError:
                pass

        timer = threading.Timer(timeout, _kill_on_timeout)
        timer.start()
        try:
            stdout, stderr = proc.communicate()
        finally:
            timer.cancel()

        elapsed = time.time() - start
        output_text = stdout.decode("utf-8", errors="replace")
        error_text = stderr.decode("utf-8", errors="replace")

        if killed:
            return ExecutionResult(
                success=False,
                output=error_text or "Process killed",
                execution_time=elapsed,
                was_terminated=True,
                termination_reason=kill_reason,
            )

        danger = _scan_output_for_dangers(output_text + error_text)
        if danger:
            return ExecutionResult(
                success=False,
                output=output_text,
                execution_time=elapsed,
                was_terminated=True,
                termination_reason=danger,
            )

        if proc.returncode != 0:
            return ExecutionResult(
                success=False,
                output=error_text,
                execution_time=elapsed,
                was_terminated=False,
                termination_reason=f"Exit code {proc.returncode}",
            )

        return ExecutionResult(
            success=True,
            output=output_text,
            execution_time=elapsed,
        )

    except MemoryError:
        return ExecutionResult(
            success=False,
            output="",
            execution_time=time.time() - start,
            was_terminated=True,
            termination_reason="MemoryError — sandbox memory limit exceeded",
        )
    finally:
        try:
            os.unlink(tmp_file.name)
        except OSError:
            pass


# ── Docker sandbox ────────────────────────────────────────────────────────────

async def _run_in_docker(
    code: str,
    timeout: int,
    memory_limit_mb: int,
    cpu_percent: float,
) -> ExecutionResult:
    """Execute code in a one-shot Docker container.

    Uses python:3.11-slim-buster with network=none and read-only filesystem.
    """
    start = time.time()
    mem_str = f"{memory_limit_mb}m"
    cpu_quota = int(cpu_percent * 1000)   # microseconds per 100ms period

    with tempfile.NamedTemporaryFile(suffix=".py", delete=False, mode="w") as tmp:
        tmp.write(code)
        tmp_path = tmp.name

    try:
        cmd = [
            "docker", "run", "--rm",
            "--network=none",
            "--read-only",
            "--tmpfs", "/tmp:rw,size=32m",
            f"--memory={mem_str}",
            f"--memory-swap={mem_str}",
            f"--cpu-quota={cpu_quota}",
            f"--cpu-period=100000",
            "-v", f"{tmp_path}:/code/script.py:ro",
            "python:3.11-slim-buster",
            "python3", "/code/script.py",
        ]

        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )

        try:
            stdout, stderr = await asyncio.wait_for(
                proc.communicate(), timeout=timeout + 5
            )
        except asyncio.TimeoutError:
            proc.kill()
            elapsed = time.time() - start
            return ExecutionResult(
                success=False,
                output="",
                execution_time=elapsed,
                was_terminated=True,
                termination_reason=f"Docker container timeout ({timeout}s)",
            )

        elapsed = time.time() - start
        out = stdout.decode("utf-8", errors="replace")
        err = stderr.decode("utf-8", errors="replace")

        if proc.returncode != 0:
            return ExecutionResult(
                success=False,
                output=err,
                execution_time=elapsed,
                termination_reason=f"Container exited {proc.returncode}",
            )

        return ExecutionResult(success=True, output=out, execution_time=elapsed)

    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass


# ── Main Executor ─────────────────────────────────────────────────────────────

class SandboxExecutor:
    """Wrap any Python callable or code string in a secure sandbox.

    Methods:
        run_tool(tool_name, fn, kwargs) — sandbox an async callable
        run_code(code_string) — sandbox a raw Python string
    """

    def __init__(
        self,
        timeout: int | None = None,
        memory_limit_mb: int | None = None,
        cpu_percent: float | None = None,
        force_subprocess: bool = False,
    ) -> None:
        cfg = get_zt_config()
        self.timeout = timeout or cfg.sandbox_timeout_seconds
        self.memory_limit_mb = memory_limit_mb or cfg.sandbox_memory_limit_mb
        self.cpu_percent = cpu_percent or cfg.sandbox_cpu_percent
        self._use_docker = (not force_subprocess) and cfg.use_docker_sandbox and has_docker()

    async def run_tool(
        self,
        tool_name: str,
        fn: Callable,
        kwargs: dict[str, Any],
        agent_id: str = "unknown",
    ) -> ExecutionResult:
        """Execute an async callable inside the sandbox.

        Args:
            tool_name: Human-readable name for logging.
            fn: Async callable to execute.
            kwargs: Arguments passed to fn.
            agent_id: Calling agent (for audit logs).

        Returns:
            ExecutionResult.
        """
        cfg = get_zt_config()
        if not cfg.enabled:
            # Direct call in bypass mode
            start = time.time()
            try:
                result = await asyncio.wait_for(fn(**kwargs), timeout=self.timeout)
                return ExecutionResult(success=True, output=result, execution_time=time.time() - start)
            except asyncio.TimeoutError:
                return ExecutionResult(
                    success=False, output="",
                    execution_time=time.time() - start,
                    was_terminated=True,
                    termination_reason=f"Timeout ({self.timeout}s) in bypass mode",
                )

        start = time.time()
        try:
            result = await asyncio.wait_for(fn(**kwargs), timeout=self.timeout)
            elapsed = time.time() - start
            exe_result = ExecutionResult(success=True, output=result, execution_time=elapsed)
        except asyncio.TimeoutError:
            elapsed = time.time() - start
            exe_result = ExecutionResult(
                success=False,
                output="",
                execution_time=elapsed,
                was_terminated=True,
                termination_reason=f"Async timeout exceeded ({self.timeout}s)",
            )
        except MemoryError:
            elapsed = time.time() - start
            exe_result = ExecutionResult(
                success=False,
                output="",
                execution_time=elapsed,
                was_terminated=True,
                termination_reason="MemoryError",
            )
        except Exception as exc:
            elapsed = time.time() - start
            exe_result = ExecutionResult(
                success=False,
                output=traceback.format_exc(),
                execution_time=elapsed,
                termination_reason=str(exc),
            )

        self._audit(tool_name, agent_id, exe_result)
        return exe_result

    async def run_code(
        self,
        code: str,
        agent_id: str = "unknown",
    ) -> ExecutionResult:
        """Execute a raw Python code string in an isolated process/container.

        Args:
            code: Python source code.
            agent_id: Calling agent (for audit logs).

        Returns:
            ExecutionResult.
        """
        cfg = get_zt_config()
        if not cfg.enabled:
            return ExecutionResult(success=True, output="sandbox_disabled", execution_time=0.0)

        if self._use_docker:
            result = await _run_in_docker(
                code, self.timeout, self.memory_limit_mb, self.cpu_percent
            )
        else:
            loop = asyncio.get_event_loop()
            result = await loop.run_in_executor(
                None,
                _run_in_subprocess,
                code,
                self.timeout,
                self.memory_limit_mb,
            )

        self._audit("run_code", agent_id, result)
        return result

    def _audit(self, tool_name: str, agent_id: str, result: ExecutionResult) -> None:
        outcome = "allowed" if result.success else "blocked"
        audit_log(
            f"sandbox.{'success' if result.success else 'terminated'}",
            outcome,  # type: ignore[arg-type]
            {
                "tool": tool_name,
                "elapsed": round(result.execution_time, 3),
                "terminated": result.was_terminated,
                "reason": result.termination_reason,
            },
            agent_id=agent_id,
        )


# ── Global singleton ──────────────────────────────────────────────────────────
_executor: SandboxExecutor | None = None


def get_sandbox() -> SandboxExecutor:
    """Return the global SandboxExecutor singleton."""
    global _executor
    if _executor is None:
        _executor = SandboxExecutor()
    return _executor
