"""Pattern readers.

``load_pattern`` is the single entry point: it dispatches on the file
extension and returns a :class:`~xrdrefine.pattern.Pattern`.  Explicit
loaders stay importable for code that knows exactly what it has.
"""

from __future__ import annotations

import os
from typing import Optional

from ..pattern import Pattern
from .fullprof import PrfData, prf_to_pattern, read_prf
from .text import load_dat, load_xy

SUPPORTED_EXTENSIONS = {
    ".xy": "generic text (2theta, intensity[, sigma])",
    ".txt": "generic text",
    ".csv": "generic text",
    ".dat": "FullProf .dat or generic text",
    ".prn": "generic text",
    ".xrdml": "PANalytical XML",
    ".ras": "Rigaku text",
    ".prf": "FullProf calculated profile",
}

UNSUPPORTED_EXTENSIONS = {
    ".raw": "Bruker binary -- export to text/xrdml first",
    ".brml": "Bruker zip/xml -- export to text/xrdml first",
    ".uxd": "Bruker binary -- export to text/xrdml first",
}


def load_pattern(
    path: str,
    *,
    x_kind: str = "2theta",
    wavelength: Optional[float] = None,
) -> Pattern:
    """Load a powder pattern, dispatching on the file extension."""
    if not os.path.isfile(path):
        raise FileNotFoundError(path)
    ext = os.path.splitext(path)[1].lower()

    if ext == ".xrdml":
        from .xrdml import load_xrdml

        return load_xrdml(path)
    if ext == ".ras":
        from .rigaku import load_ras

        return load_ras(path)
    if ext == ".prf":
        return prf_to_pattern(read_prf(path))
    if ext in UNSUPPORTED_EXTENSIONS:
        raise NotImplementedError(f"{ext}: {UNSUPPORTED_EXTENSIONS[ext]}")
    if ext == ".dat":
        return load_dat(path, wavelength=wavelength) if wavelength else load_dat(path)
    return load_xy(path, x_kind=x_kind, wavelength=wavelength)


__all__ = [
    "SUPPORTED_EXTENSIONS",
    "UNSUPPORTED_EXTENSIONS",
    "PrfData",
    "load_dat",
    "load_pattern",
    "load_xy",
    "prf_to_pattern",
    "read_prf",
]
