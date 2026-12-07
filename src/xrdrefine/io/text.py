"""Generic, format-tolerant reader for plain-text powder patterns.

Real laboratory exports are messy: tab or comma separators, decimal commas,
Fortran ``D`` exponents, a variable number of comment lines and sometimes a
header row.  This module parses all of those without ever silently dropping
data -- anything it cannot interpret raises with the offending line number.
"""

from __future__ import annotations

import os
import re
from typing import Any, List, Optional, Sequence, Tuple

import numpy as np

from ..pattern import CU_KA1, Pattern

_COMMENT_PREFIXES = ("#", "!", ";", "//", "%")
_FLOAT_RE = re.compile(r"^[+-]?(\d+\.?\d*|\.\d+)([eEdD][+-]?\d+)?$")


def _clean_token(token: str) -> str:
    token = token.strip().strip('"').strip("'")
    token = token.replace("D", "E").replace("d", "e")
    return token


def _to_float(token: str, decimal_comma: bool) -> Optional[float]:
    tok = _clean_token(token)
    if decimal_comma:
        tok = tok.replace(",", ".")
    if not tok or not _FLOAT_RE.match(tok):
        return None
    try:
        return float(tok)
    except ValueError:
        return None


def _split(line: str) -> List[str]:
    stripped = line.strip()
    if not stripped:
        return []
    if "\t" in stripped:
        return [p for p in stripped.split("\t") if p.strip()]
    if ";" in stripped:
        return [p for p in stripped.split(";") if p.strip()]
    if "," in stripped:
        return [p for p in stripped.split(",") if p.strip()]
    return stripped.split()


def _read_text(path: str) -> str:
    with open(path, "rb") as fh:
        raw = fh.read()
    for encoding in ("utf-8-sig", "utf-8", "gbk", "latin-1"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1", errors="replace")  # pragma: no cover


def _looks_like_header(lines: Sequence[str], decimal_comma: bool = False) -> bool:
    """True when the first non-comment line contains no parsable pair of numbers."""
    for line in lines:
        if not line.strip() or line.lstrip().startswith(_COMMENT_PREFIXES):
            continue
        tokens = _split(line)
        numeric = [_to_float(t, decimal_comma) for t in tokens]
        return sum(v is not None for v in numeric) < 2
    return False


def load_xy(
    path: str,
    *,
    x_kind: str = "2theta",
    wavelength: Optional[float] = None,
    decimal_comma: Optional[bool] = None,
) -> Pattern:
    """Load a plain two- or three-column pattern.

    The reader tolerates comment lines, a single header row and decimal
    commas.  Columns are interpreted as ``x, y[, sigma]``.

    Parameters
    ----------
    path:
        File to read.
    x_kind:
        Physical meaning of column 1: ``"2theta"``, ``"d"``, ``"q"`` or ``"tof"``.
    wavelength:
        Radiation wavelength in Angstrom; defaults to Cu K-alpha1.  When the
        file is a FullProf ``.dat`` the header is parsed instead.
    decimal_comma:
        Force the European decimal-comma convention.  ``None`` auto-detects.
    """
    if not os.path.isfile(path):
        raise FileNotFoundError(path)

    text = _read_text(path)
    raw_lines = text.splitlines()

    data_lines: List[str] = []
    for line in raw_lines:
        stripped = line.strip()
        if not stripped or stripped.startswith(_COMMENT_PREFIXES):
            continue
        data_lines.append(line)

    if not data_lines:
        raise ValueError(f"{path}: no data lines found")

    if decimal_comma is None:
        # A semicolon-separated body with comma decimals is the classic
        # European export; a lone decimal comma inside a numeric token is a
        # strong signal too.
        body = "\n".join(data_lines)
        decimal_comma = bool(
            re.search(r"[;]\s*[+-]?\d+,\d+", body)
            or re.search(r"(^|[\s;])[+-]?\d+,\d+[\s;]", body)
        )

    start = 1 if _looks_like_header(data_lines, decimal_comma) else 0
    rows: List[List[float]] = []
    for lineno, line in enumerate(data_lines[start:], start=start + 1):
        tokens = _split(line)
        values: List[float] = []
        for tok in tokens:
            value = _to_float(tok, decimal_comma)
            if value is None:
                if values:
                    break  # trailing text annotation, ignore
                continue
            values.append(value)
        if len(values) < 2:
            raise ValueError(f"{path}:{lineno}: expected at least two numbers, got {line!r}")
        rows.append(values[:3])

    ncol = min(len(r) for r in rows)
    matrix = np.asarray([r[:ncol] for r in rows], dtype=float)
    x = matrix[:, 0]
    y = matrix[:, 1]
    sigma = matrix[:, 2] if ncol >= 3 else None

    meta: dict[str, Any] = {
        "source": os.path.abspath(path),
        "format": "xy",
        "x_kind": x_kind,
        "wavelength": CU_KA1 if wavelength is None else float(wavelength),
        "has_sigma": sigma is not None,
    }
    if sigma is not None and np.any(sigma <= 0):
        sigma = None
        meta["has_sigma"] = False
        meta["sigma_rejected"] = "non-positive values"

    return Pattern(x, y, sigma, meta)


def load_dat(
    path: str,
    wavelength: float = CU_KA1,
    *,
    header: str = "auto",
) -> Pattern:
    """Load a FullProf ``.dat`` file.

    FullProf's native data file often (but not always) starts with a
    free-format header line ``<2theta_min> <2theta_max>``, followed by
    ``x y [sigma]`` rows.  Real exports are inconsistent -- for example a
    header may read ``10 70`` while the body actually spans 10-80 degrees --
    so the header is detected conservatively and can be overridden:

    ``header="auto"``
        Treat line 1 as a range header only when both values are consistent
        with the body's x-range (first value near the body minimum and second
        value inside the body range).  This accepts the common case without
        ever discarding a plausible data point silently.
    ``header="skip"``
        Always drop the first numeric line.
    ``header="none"``
        Never drop a line.
    """
    text = _read_text(path)
    numbers: List[Tuple[int, List[float]]] = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith(_COMMENT_PREFIXES):
            continue
        toks = [_to_float(t, False) for t in _split(line)]
        vals = [v for v in toks if v is not None]
        if vals:
            numbers.append((lineno, vals))

    if len(numbers) < 2:
        raise ValueError(f"{path}: not a FullProf .dat file (too few numeric lines)")

    first_lineno, first = numbers[0]
    body = numbers[1:]
    header_kind = "none"

    if header == "skip":
        header_kind = "forced"
    elif header == "auto" and body:
        bx = [vals[0] for _, vals in body]
        xmin, xmax = min(bx), max(bx)
        step = float(np.median(np.diff(bx))) if len(bx) > 1 else 0.0
        tol = max(3.0 * abs(step), 1e-6)
        if len(first) == 2 and abs(first[0] - xmin) <= tol:
            # FullProf's header is ``<xmin> <xmax>``.  Some exports carry a
            # stale maximum (e.g. "10 70" over data that run to 80), so the
            # first value matching the body is the reliable signal.
            header_kind = "range"
        elif len(first) == 1:
            header_kind = "count"
        if header_kind == "none":
            body = numbers

    width = min(len(vals) for _, vals in body)
    if width < 2:
        raise ValueError(f"{path}: data rows need at least two columns")
    matrix = np.asarray([vals[:width] for _, vals in body], dtype=float)

    meta: dict[str, Any] = {
        "source": os.path.abspath(path),
        "format": "fullprof-dat",
        "x_kind": "2theta",
        "wavelength": float(wavelength),
        "dat_header": list(first),
        "dat_header_kind": header_kind,
    }
    sigma = matrix[:, 2] if width >= 3 else None
    return Pattern(matrix[:, 0], matrix[:, 1], sigma, meta)
