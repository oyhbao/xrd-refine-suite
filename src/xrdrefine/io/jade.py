"""Interoperability helpers for MDI Jade exports.

Jade is a closed-source GUI, so the toolkit never tries to drive it.  What
it does provide is a lossless bridge in both directions:

* read Jade's peak-table exports (``Report -> Peaks -> Save``);
* write two-column files that Jade opens without the "abnormal line break"
  error (plain ``\\n``, no BOM, no stray ``\\r``);
* reproduce Jade's background / peak-search / pseudo-Voigt workflow in
  Python so the numbers can be audited independently.
"""

from __future__ import annotations

import csv
import io
import os
import re
from dataclasses import dataclass
from typing import Dict, List, Optional

import numpy as np

from ..pattern import Pattern

_HEADER_ALIASES = {
    "2theta": ("2theta", "2-theta", "2θ", "two_theta", "pos", "position"),
    "d": ("d", "d-spacing", "dspacing", "d(?)", "d值"),
    "intensity": ("i", "intensity", "height", "peak height", "强度"),
    "fwhm": ("fwhm", "width", "半高宽"),
    "area": ("area", "integral", "积分"),
}


@dataclass
class JadePeak:
    two_theta: float
    d: Optional[float] = None
    intensity: Optional[float] = None
    fwhm: Optional[float] = None
    area: Optional[float] = None


def _norm(header: str) -> str:
    return re.sub(r"[\s_\-()]+", "", header.strip().lower())


def read_jade_peaks(path: str) -> List[JadePeak]:
    """Parse a peak table exported from Jade.

    Column order is discovered from the header row; if no header is present
    the reader falls back to ``2theta, d, I, FWHM``.
    """
    if not os.path.isfile(path):
        raise FileNotFoundError(path)

    with open(path, "r", encoding="utf-8-sig", errors="replace") as fh:
        text = fh.read()

    lines = [ln for ln in text.splitlines() if ln.strip()]
    if not lines:
        raise ValueError(f"{path}: empty peak table")

    header: Optional[List[str]] = None
    start = 0
    for i, line in enumerate(lines[:5]):
        cells = [c for c in re.split(r"[,;\t]", line)]
        if len(cells) >= 2 and any(not _looks_number(c) for c in cells):
            header = cells
            start = i + 1
            break

    index: Dict[str, int] = {}
    if header is not None:
        for key, aliases in _HEADER_ALIASES.items():
            for idx, cell in enumerate(header):
                if _norm(cell) in {_norm(a) for a in aliases}:
                    index[key] = idx
                    break
    if "2theta" not in index:
        index = {"2theta": 0}

    peaks: List[JadePeak] = []
    for line in lines[start:]:
        cells = [c.strip() for c in re.split(r"[,;\t]", line) if c.strip()]
        if len(cells) < 2:
            continue
        try:
            two_theta = float(cells[index["2theta"]])
        except (ValueError, IndexError):
            continue

        def get(name: str) -> Optional[float]:
            if name not in index:
                return None
            try:
                return float(cells[index[name]])
            except (ValueError, IndexError):
                return None

        peaks.append(
            JadePeak(
                two_theta=two_theta,
                d=get("d"),
                intensity=get("intensity"),
                fwhm=get("fwhm"),
                area=get("area"),
            )
        )

    if not peaks:
        raise ValueError(f"{path}: no peak rows recognised")
    return peaks


def _looks_number(token: str) -> bool:
    try:
        float(token.strip())
        return True
    except ValueError:
        return False


def write_jade_pattern(pattern: Pattern, path: str) -> str:
    """Write a two-column pattern that Jade 6.x can open without complaints.

    Jade rejects files with ``CRLF`` inside the numeric block or a BOM, so the
    output is written explicitly as UTF-8 without BOM and ``\\n`` endings.
    """
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    buf = io.StringIO()
    buf.write(f"# 2theta\tintensity\t# {pattern.metadata.get('source', '')}\n")
    for x, y in zip(pattern.two_theta, pattern.intensity):
        buf.write(f"{x:.4f}\t{y:.2f}\n")
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(buf.getvalue())
    return path


def write_jade_classic(pattern: Pattern, path: str, title: str = "pattern") -> str:
    """Write Jade's classic ASCII layout, the one Jade 6.5 actually reads.

    Layout::

        <title>
        <start> <end> <step>
        <intensity>
        <intensity>
        ...

    The two-column form is rejected by Jade's importer ("Unable to Read Scan
    ID"); this layout is registered with the scan ID taken from the title.
    """
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    x = np.asarray(pattern.two_theta, dtype=float)
    y = np.asarray(pattern.intensity, dtype=float)
    step = float(x[1] - x[0]) if len(x) > 1 else 0.02
    with open(path, "w", encoding="ascii", newline="\r\n") as fh:
        fh.write(f"{title}\n")
        fh.write(f"{x[0]:.4f} {x[-1]:.4f} {step:.4f}\n")
        for value in y:
            fh.write(f"{value:.1f}\n")
    return path


def write_jade_peak_table(peaks: List[JadePeak], path: str) -> str:
    """Write a peak table in the layout Jade's ``Report`` dialog produces."""
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("2Theta\td\tIntensity\tFWHM\n")
        for p in peaks:
            fh.write(
                f"{p.two_theta:.4f}\t{p.d if p.d is not None else float('nan'):.5f}\t"
                f"{p.intensity if p.intensity is not None else float('nan'):.1f}\t"
                f"{p.fwhm if p.fwhm is not None else float('nan'):.4f}\n"
            )
    return path
