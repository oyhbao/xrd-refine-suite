"""Data vault: guarantee that the original measurement is never modified.

Every workflow in this package starts by registering the raw file with the
vault.  Registration records its SHA-256, size and mtime; all computation then
runs on a *staged copy* inside a working directory.  At the end,
:meth:`DataVault.verify` re-hashes the originals and produces a written proof
that they are byte-identical.

The vault also refuses to hand out a writable path that points at a
registered original, which turns "I accidentally overwrote the raw data" from
a silent disaster into an exception.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional


def sha256_file(path: str | os.PathLike) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


@dataclass
class VaultRecord:
    """Identity of one registered original file."""

    original: Path
    sha256: str
    size: int
    mtime_ns: int
    staged: Optional[Path] = None

    def to_dict(self) -> Dict[str, object]:
        return {
            "original": str(self.original),
            "sha256": self.sha256,
            "size": self.size,
            "mtime_ns": self.mtime_ns,
            "staged": str(self.staged) if self.staged else None,
        }


@dataclass
class VaultReport:
    unchanged: bool
    checked_utc: str
    records: List[Dict[str, object]] = field(default_factory=list)
    issues: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, object]:
        return {
            "unchanged": self.unchanged,
            "checked_utc": self.checked_utc,
            "records": self.records,
            "issues": self.issues,
        }


class VaultViolation(RuntimeError):
    """Raised when code tries to write to a registered original."""


class DataVault:
    """Read-only registry of originals plus a staging area for working copies."""

    def __init__(self, workdir: str | os.PathLike) -> None:
        self.workdir = Path(workdir).resolve()
        self.workdir.mkdir(parents=True, exist_ok=True)
        self.records: List[VaultRecord] = []
        self._by_path: Dict[Path, VaultRecord] = {}

    # ------------------------------------------------------------------
    def register(self, path: str | os.PathLike) -> VaultRecord:
        """Register a file as untouchable and return its identity record."""
        original = Path(path).resolve()
        if not original.is_file():
            raise FileNotFoundError(original)
        stat = original.stat()
        record = VaultRecord(
            original=original,
            sha256=sha256_file(original),
            size=stat.st_size,
            mtime_ns=stat.st_mtime_ns,
        )
        self.records.append(record)
        self._by_path[original] = record
        return record

    # ------------------------------------------------------------------
    def stage(self, record: VaultRecord, name: Optional[str] = None) -> Path:
        """Copy an original into the working directory and verify the copy."""
        if record.staged is not None and record.staged.exists():
            return record.staged
        target = self.workdir / (name or record.original.name)
        if target.exists():
            raise FileExistsError(
                f"staged file already exists: {target} (use a fresh workdir)"
            )
        shutil.copy2(record.original, target)
        if sha256_file(target) != record.sha256:
            raise VaultViolation(
                f"staged copy does not match the original: {target}"
            )
        # On POSIX an extra read-only bit is cheap insurance.  On Windows the
        # read-only attribute makes ordinary cleanup fail, and the write guard
        # already prevents accidental modification, so it is skipped there.
        if os.name != "nt":
            try:
                os.chmod(target, 0o444)
            except OSError:  # pragma: no cover
                pass
        record.staged = target
        return target

    # ------------------------------------------------------------------
    def guard(self, path: str | os.PathLike) -> Path:
        """Return ``path``, refusing if it is (or aliases) a registered original."""
        candidate = Path(path).resolve()
        if candidate in self._by_path:
            raise VaultViolation(
                f"refusing to write to a registered original: {candidate}"
            )
        for record in self.records:
            try:
                if candidate.exists() and os.path.samefile(candidate, record.original):
                    raise VaultViolation(
                        f"refusing to write to a registered original: {candidate}"
                    )
            except OSError:  # pragma: no cover - samefile needs both to exist
                continue
        return candidate

    # ------------------------------------------------------------------
    def write_json(self, name: str, payload: Dict[str, object]) -> Path:
        """Write a JSON artefact into the workdir (never beside the original)."""
        target = self.guard(self.workdir / name)
        with open(target, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(payload, fh, indent=2, sort_keys=True, ensure_ascii=False)
        return target

    # ------------------------------------------------------------------
    def verify(self) -> VaultReport:
        """Re-hash every original and report whether anything changed."""
        issues: List[str] = []
        records: List[Dict[str, object]] = []
        for record in self.records:
            current = record.original
            entry = record.to_dict()
            if not current.exists():
                issues.append(f"original disappeared: {current}")
                entry["status"] = "missing"
            else:
                actual = sha256_file(current)
                if actual != record.sha256:
                    issues.append(
                        f"original changed: {current} (sha256 {record.sha256[:12]} -> {actual[:12]})"
                    )
                    entry["status"] = "changed"
                else:
                    entry["status"] = "unchanged"
            records.append(entry)
        return VaultReport(
            unchanged=not issues,
            checked_utc=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            records=records,
            issues=issues,
        )

    def assert_untouched(self) -> None:
        report = self.verify()
        if not report.unchanged:
            raise VaultViolation("; ".join(report.issues))

    # ------------------------------------------------------------------
    def manifest(self) -> Dict[str, object]:
        report = self.verify()
        return {
            "schema": "xrdrefine.vault/1",
            "workdir": str(self.workdir),
            "records": [r.to_dict() for r in self.records],
            "verification": report.to_dict(),
            "unchanged": report.unchanged,
        }
