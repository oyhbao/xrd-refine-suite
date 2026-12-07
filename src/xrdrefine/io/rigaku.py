"""Rigaku ``.ras`` (text) reader."""

from __future__ import annotations

import os
from typing import List, Optional

import numpy as np

from ..pattern import CU_KA1, Pattern


def load_ras(path: str) -> Pattern:
    """Load a Rigaku ``.ras`` text export.

    The ``*RAS_HEADER`` block carries key/value metadata and the data follow
    ``*RAS_DATA_START`` as whitespace-separated ``2theta intensity`` rows.
    """
    if not os.path.isfile(path):
        raise FileNotFoundError(path)

    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        lines = fh.read().splitlines()

    wavelength: Optional[float] = None
    in_meta = False
    data_start: Optional[int] = None
    meta: dict = {}

    for i, line in enumerate(lines):
        stripped = line.strip()
        upper = stripped.upper()
        if upper.startswith("*RAS_HEADER_START"):
            in_meta = True
            continue
        if upper.startswith("*RAS_HEADER_END"):
            in_meta = False
            continue
        if upper.startswith("*RAS_DATA_START"):
            data_start = i + 1
            break
        if in_meta and "," in stripped:
            key, _, value = stripped.partition(",")
            meta[key.strip().upper()] = value.strip()
            if "WAVELENGTH" in key.upper():
                try:
                    wavelength = float(value.strip())
                except ValueError:
                    pass

    if data_start is None:
        raise ValueError(f"{path}: missing *RAS_DATA_START marker")

    rows: List[List[float]] = []
    for line in lines[data_start:]:
        parts = line.replace(",", " ").split()
        try:
            vals = [float(p) for p in parts]
        except ValueError:
            break
        if len(vals) >= 2:
            rows.append(vals[:2])

    if not rows:
        raise ValueError(f"{path}: no numeric rows after *RAS_DATA_START")

    matrix = np.asarray(rows, dtype=float)
    return Pattern(
        matrix[:, 0],
        matrix[:, 1],
        None,
        {
            "source": os.path.abspath(path),
            "format": "ras",
            "x_kind": "2theta",
            "wavelength": wavelength or CU_KA1,
            "ras_header": meta,
        },
    )
