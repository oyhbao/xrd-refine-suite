"""X-ray atomic form factors.

The coefficients are the Waasmaier-Kirfel (1995) eleven-parameter fit,
embedded as JSON so that a simulation never depends on network access or on
a third-party crystallography package.  The file is validated in the test
suite by checking ``f0(0) == Z`` for every element.
"""

from __future__ import annotations

import json
import os
from functools import lru_cache
from typing import Dict, List

import numpy as np

_DATA_PATH = os.path.join(os.path.dirname(__file__), "data", "scattering_factors.json")


@lru_cache(maxsize=1)
def _table() -> Dict[str, Dict]:
    with open(_DATA_PATH, "r", encoding="utf-8") as fh:
        payload = json.load(fh)
    return payload["elements"]


def available_elements() -> List[str]:
    """Element symbols with a tabulated form factor."""
    return sorted(_table().keys())


def f0(element: str, s) -> np.ndarray:
    """Coherent X-ray form factor in electrons.

    ``s = sin(theta) / lambda`` in inverse Angstrom.  Accepts scalars or
    arrays and returns an array of the same shape.
    """
    table = _table()
    key = element.strip().capitalize()
    if key not in table:
        raise KeyError(
            f"no X-ray form factor for {element!r}; available: {', '.join(available_elements())}"
        )
    entry = table[key]
    a = np.asarray(entry["a"], dtype=float)
    b = np.asarray(entry["b"], dtype=float)
    c = float(entry["c"])

    s_arr = np.asarray(s, dtype=float)
    # f(s) = sum_i a_i exp(-b_i s^2) + c
    result = np.tensordot(np.exp(-np.outer(s_arr.ravel() ** 2, b)), a, axes=1)
    result = result.reshape(s_arr.shape) + c
    if np.isscalar(s) or s_arr.ndim == 0:
        return np.asarray(result).reshape(())
    return result


def f0_at_zero(element: str) -> float:
    """Electron count implied by the fit at s = 0 (sanity check)."""
    entry = _table()[element.strip().capitalize()]
    return float(np.sum(entry["a"]) + entry["c"])
