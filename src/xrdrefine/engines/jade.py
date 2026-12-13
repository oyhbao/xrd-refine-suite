"""Jade bridge.

MDI Jade 6 is a closed, GUI-only VB6 application.  It registers no COM
automation server (verified on this machine: no ``Jade.*`` ProgID, no
``Jade`` TypeLib), so there is no supported programmatic interface.

What this bridge does instead:

1. writes a pattern that Jade 6 opens without the "abnormal line break"
   error (UTF-8 without BOM, ``\\n`` endings, two columns);
2. can launch Jade for the operator, optionally with the file argument;
3. reads the peak tables Jade exports (``Report -> Peaks -> Save``);
4. ships the exact menu-by-menu procedure as data, so the human step is
   documented rather than tribal knowledge.

The toolkit deliberately does **not** re-implement Jade's proprietary
algorithms and does not claim to have driven the GUI.
"""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional

from ..io.jade import (
    JadePeak,
    read_jade_peaks,
    write_jade_classic,
    write_jade_pattern,
    write_jade_peak_table,
)
from ..pattern import Pattern

JADE_DEFAULT = os.environ.get(
    "JADE_EXE", r"C:\Program Files (x86)\MDI Jade 6\jade6.exe"
)

#: The procedure verified against MDI Jade 6.5 on this workstation.
JADE_PROCEDURE: List[Dict[str, str]] = [
    {
        "step": "open",
        "menu": "File -> Read -> Pattern",
        "note": "open the generated txt; check 10-80 deg and the strongest peak",
    },
    {
        "step": "wavelength",
        "menu": "Options -> Wavelength",
        "note": "Cu K-alpha1 1.54056 / K-alpha2 1.54439, ratio 0.5",
    },
    {
        "step": "background",
        "menu": "Analyze -> Fit Background (F4)",
        "note": "6-8 term polynomial; check that a low-angle amorphous hump is captured",
    },
    {
        "step": "find_peaks",
        "menu": "Analyze -> Find Peaks (F2)",
        "note": "threshold 3-5, min height 10-20, min distance 0.1-0.2 deg",
    },
    {
        "step": "profile",
        "menu": "Analyze -> Fit Peak Profile (F3)",
        "note": "all peaks, pseudo-Voigt, refine 2theta/FWHM/area, save the report",
    },
    {
        "step": "search_match",
        "menu": "Identify -> Search/Match",
        "note": "elements Bi Fe O, PDF-2 inorganic; overlay candidate cards",
    },
    {
        "step": "export",
        "menu": "Report -> Peaks -> Save",
        "note": "export CSV/TXT so the toolkit can ingest the peak table",
    },
]


def available(exe: str | os.PathLike = JADE_DEFAULT) -> bool:
    return Path(exe).is_file()


def write_input(
    pattern: Pattern,
    path: str | os.PathLike,
    *,
    style: str = "classic",
    title: str = "xrd pattern",
) -> Path:
    """Write a pattern Jade 6 can open.

    ``style="classic"`` (default) writes the title + ``start end step`` +
    one-intensity-per-line layout; this is the only layout Jade 6.5 accepted
    in testing ("Unable to Read Scan ID" otherwise).  ``style="columns"``
    keeps the older two-column file for tools that prefer it.
    """
    target = Path(path)
    if style == "classic":
        write_jade_classic(pattern, str(target), title=title)
    elif style == "columns":
        write_jade_pattern(pattern, str(target))
    else:
        raise ValueError(f"unknown Jade input style: {style!r}")
    return target


def launch(
    path: Optional[str | os.PathLike] = None,
    *,
    exe: str | os.PathLike = JADE_DEFAULT,
    wait: bool = False,
) -> subprocess.Popen:
    """Launch Jade for the operator.

    Whether Jade honours a file argument depends on the build; if it does not,
    the operator opens the generated file manually.  This function never
    claims to have performed the analysis.
    """
    exe = str(exe)
    if not os.path.isfile(exe):
        raise FileNotFoundError(exe)
    args = [exe]
    if path is not None:
        args.append(str(Path(path).resolve()))
    proc = subprocess.Popen(args, cwd=str(Path(exe).parent))
    if wait:
        proc.wait()
    return proc


def read_export(path: str | os.PathLike) -> List[JadePeak]:
    """Read a peak table exported from Jade's ``Report`` dialog."""
    return read_jade_peaks(str(path))


def write_peak_table(peaks: List[JadePeak], path: str | os.PathLike) -> Path:
    target = Path(path)
    write_jade_peak_table(peaks, str(target))
    return target


def procedure() -> List[Dict[str, str]]:
    """The documented Jade procedure (safe to show to a user)."""
    return [dict(item) for item in JADE_PROCEDURE]


__all__ = [
    "JADE_DEFAULT",
    "JADE_PROCEDURE",
    "JadePeak",
    "available",
    "launch",
    "procedure",
    "read_export",
    "write_input",
    "write_peak_table",
]
