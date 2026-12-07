"""Run FullProf's console executable in a controlled working directory.

The runner never guesses: it checks that the executable exists, runs it with
stdin closed (so it can never hang waiting for a keystroke), captures stdout
and stderr, enforces a timeout and verifies that the expected output files
were produced before parsing them.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import time
from dataclasses import dataclass, field
from typing import List, Optional

from .summary import RietveldResult, parse_sum

DEFAULT_CANDIDATES = (
    os.environ.get("FULLPROF_EXE"),
    r"C:\FullProf_Suite\fp2k.exe",
    r"C:\FullProf_Suite\wfp2k.exe",
    "fp2k",
)


def find_fullprof() -> Optional[str]:
    """Locate a FullProf console executable, or return ``None``."""
    for candidate in DEFAULT_CANDIDATES:
        if not candidate:
            continue
        if os.path.isfile(candidate):
            return candidate
        found = shutil.which(candidate)
        if found:
            return found
    return None


def file_sha256(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


@dataclass
class FullProfRun:
    """Record of one FullProf invocation."""

    success: bool
    exit_code: Optional[int]
    stdout: str
    stderr: str
    duration_s: float
    pcr_path: str
    dat_path: str
    sum_path: str
    prf_path: str
    out_path: str
    executable: str
    executable_version: str = ""
    result: Optional[RietveldResult] = None
    errors: List[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "success": self.success,
            "exit_code": self.exit_code,
            "duration_s": self.duration_s,
            "executable": self.executable,
            "executable_version": self.executable_version,
            "result": self.result.to_dict() if self.result else None,
            "errors": self.errors,
        }


def _probe_version(executable: str) -> str:
    """FullProf prints a banner but has no ``--version``; hash is the identity."""
    try:
        return f"sha256:{file_sha256(executable)}"
    except OSError:
        return "unknown"


class FullProfRunner:
    """Thin, reproducible wrapper around ``fp2k.exe``."""

    def __init__(
        self,
        executable: Optional[str] = None,
        *,
        timeout: float = 180.0,
    ) -> None:
        self.executable = executable or find_fullprof()
        if not self.executable:
            raise FileNotFoundError(
                "FullProf console executable not found. Set FULLPROF_EXE or pass "
                "executable=... (for example C:/FullProf_Suite/fp2k.exe)."
            )
        if not os.path.isfile(self.executable):
            resolved = shutil.which(self.executable)
            if not resolved:
                raise FileNotFoundError(self.executable)
            self.executable = resolved
        self.timeout = timeout
        self.version = _probe_version(self.executable)

    def run(self, pcr_path: str, *, workdir: Optional[str] = None) -> FullProfRun:
        if not os.path.isfile(pcr_path):
            raise FileNotFoundError(pcr_path)
        workdir = os.path.abspath(workdir or os.path.dirname(pcr_path))
        stem = os.path.splitext(os.path.basename(pcr_path))[0]

        expected = {
            ext: os.path.join(workdir, f"{stem}{ext}") for ext in (".sum", ".prf", ".out")
        }
        # Remove stale artefacts so a failed run can never be mistaken for success.
        for path in expected.values():
            if os.path.exists(path):
                os.remove(path)

        started = time.perf_counter()
        try:
            completed = subprocess.run(
                [self.executable, os.path.basename(pcr_path)],
                cwd=workdir,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=self.timeout,
                check=False,
            )
            stdout = completed.stdout.decode("utf-8", errors="replace")
            stderr = completed.stderr.decode("utf-8", errors="replace")
            code: Optional[int] = completed.returncode
        except subprocess.TimeoutExpired as exc:
            stdout = (exc.stdout or b"").decode("utf-8", errors="replace")
            stderr = f"timeout after {self.timeout} s"
            code = None

        duration = time.perf_counter() - started
        missing = [ext for ext, path in expected.items() if not os.path.isfile(path)]
        errors: List[str] = []
        if missing:
            errors.append(f"missing FullProf output: {', '.join(missing)}")
        upper = stdout.upper()
        if "ERROR READING THE PCR" in upper or "PROGRAM INTERRUPTED" in upper:
            for line in stdout.splitlines():
                if "ERROR" in line.upper() or "line:" in line.lower():
                    errors.append(line.strip())

        result: Optional[RietveldResult] = None
        if os.path.isfile(expected[".sum"]):
            result = parse_sum(expected[".sum"])
            errors.extend(result.errors)

        # Completion is judged by the presence of parsed reliability factors
        # and the absence of hard errors; not every FullProf build writes the
        # literal string "Normal end".
        success = not errors and result is not None

        return FullProfRun(
            success=success,
            exit_code=code,
            stdout=stdout,
            stderr=stderr,
            duration_s=duration,
            pcr_path=pcr_path,
            dat_path=os.path.join(workdir, f"{stem}.dat"),
            sum_path=expected[".sum"],
            prf_path=expected[".prf"],
            out_path=expected[".out"],
            executable=self.executable,
            executable_version=self.version,
            result=result,
            errors=errors,
        )


def write_dat(pattern, path: str, *, include_sigma: bool = False) -> str:
    """Write a FullProf ``.dat`` file from a :class:`~xrdrefine.pattern.Pattern`.

    The header is ``<2theta_min> <2theta_max>``; rows are ``2theta intensity``
    optionally followed by a standard uncertainty.

    Fields are written at **fixed width** because FullProf infers a Fortran
    format from the first data line and then applies it to every line; a
    variable-width (or tab-separated) file makes larger values silently
    truncate (for example 1340 being read as 13.4).
    """
    lo, hi = pattern.two_theta_range
    lines = [f"{lo:10.4f}{hi:10.4f}"]
    sigma = pattern.sigma
    for i, (x, y) in enumerate(zip(pattern.two_theta, pattern.intensity)):
        if include_sigma:
            s = float(sigma[i]) if sigma is not None else max(float(y), 1.0) ** 0.5
            lines.append(f"{x:10.4f}{y:12.2f}{s:12.2f}")
        else:
            lines.append(f"{x:10.4f}{y:12.2f}")
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines) + "\n")
    return path
