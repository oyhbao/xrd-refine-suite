"""Readers for FullProf's native output files (``.prf`` and ``.dat``)."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import List, Optional

import numpy as np

from ..pattern import CU_KA1, Pattern

_NUM = re.compile(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eEdD][+-]?\d+)?")


def _floats(line: str) -> List[float]:
    return [float(m.group(0).replace("D", "E").replace("d", "e")) for m in _NUM.finditer(line)]


@dataclass
class PrfData:
    """Parsed FullProf ``.prf`` (observed / calculated / difference)."""

    title: str
    two_theta: np.ndarray
    y_obs: np.ndarray
    y_calc: np.ndarray
    y_diff: np.ndarray
    background: Optional[np.ndarray]
    wavelength: Optional[float]

    @property
    def n_points(self) -> int:
        return int(self.two_theta.size)

    def rwp(self) -> float:
        w = 1.0 / np.maximum(self.y_obs, 1.0)
        num = np.sum(w * (self.y_obs - self.y_calc) ** 2)
        den = np.sum(w * self.y_obs**2)
        return float(100.0 * np.sqrt(num / den))


def read_prf(path: str) -> PrfData:
    """Read a FullProf ``.prf`` profile file.

    The column order is discovered from the header row rather than assumed,
    because FullProf writes different trailing columns depending on the run
    mode.
    """
    if not os.path.isfile(path):
        raise FileNotFoundError(path)

    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        lines = fh.read().splitlines()

    if len(lines) < 4:
        raise ValueError(f"{path}: too short to be a .prf file")

    title = lines[0].rstrip()
    wavelength: Optional[float] = None
    for line in lines[1:4]:
        vals = _floats(line)
        if len(vals) >= 3 and 0.5 < vals[2] < 3.0:
            wavelength = float(vals[2])
            break

    header_idx = None
    for i, line in enumerate(lines[:15]):
        low = line.lower()
        if "yobs" in low and ("2theta" in low or "tof" in low):
            header_idx = i
            break
    if header_idx is None:
        raise ValueError(f"{path}: could not locate the .prf column header")

    header = re.split(r"[\t ]+", lines[header_idx].strip())
    names = [h.strip() for h in header if h.strip()]

    rows: List[List[float]] = []
    for line in lines[header_idx + 1 :]:
        stripped = line.strip()
        if not stripped or not stripped[0].isdigit():
            continue
        values: List[float] = []
        for token in re.split(r"[\t ]+", stripped):
            try:
                values.append(float(token))
            except ValueError:
                break
        if len(values) < 3:
            continue
        rows.append(values)

    if not rows:
        raise ValueError(f"{path}: no numeric rows after the header")

    width = min(len(r) for r in rows)
    matrix = np.asarray([r[:width] for r in rows], dtype=float)

    def column(candidate: str, default: Optional[int]) -> Optional[int]:
        for i, name in enumerate(names[:width]):
            if name.lower() == candidate.lower():
                return i
        return default

    ix = column("2theta", 0)
    iy = column("yobs", 1)
    ic = column("ycal", 2)
    idf = column("yobs-ycal", 3)
    ibg = column("backg", 4)

    two_theta = matrix[:, ix if ix is not None else 0]
    y_obs = matrix[:, iy if iy is not None else 1]
    y_calc = matrix[:, ic if ic is not None else 2]
    y_diff = matrix[:, idf] if idf is not None else y_obs - y_calc
    backg = matrix[:, ibg] if ibg is not None and ibg < width else None

    return PrfData(title, two_theta, y_obs, y_calc, y_diff, backg, wavelength)


def prf_to_pattern(prf: PrfData) -> Pattern:
    """Wrap the observed profile of a ``.prf`` as a :class:`Pattern`."""
    return Pattern(
        prf.two_theta,
        prf.y_obs,
        None,
        {
            "source": "fullprof-prf",
            "wavelength": prf.wavelength or CU_KA1,
            "x_kind": "2theta",
            "title": prf.title,
        },
    )
