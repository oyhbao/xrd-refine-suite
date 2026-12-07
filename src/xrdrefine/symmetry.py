"""Crystallographic symmetry operations.

The operator database is generated once from spglib's implementation of the
International Tables (Hall symbols) and embedded as JSON, so the toolkit has
**no runtime dependency** on spglib while still using exact, audited
operators rather than hand-transcribed ones.

The test suite verifies every registered group by the multiplicity of known
Wyckoff positions (Ce 4a and O 8c in Fm-3m, Bi 6a and O 18e in R-3c, the 4c
site of Pbnm, ...), which catches missing or transposed operators far more
reliably than visual inspection of a table.

Supported groups (Hermann-Mauguin, standard or common alternative setting):
P1, P-1, P2_1, C2, C2/m, P2_1/c, C2/c, Pna2_1, Pnma/Pbnm/Pmnb/Pcmn,
Cmcm, P4/nmm, I4/mmm, R-3m, R-3c, P6_3mc, P6_3/mmc, Pm-3m, Fm-3m, Fd-3m,
Im-3m.  Any other group can be added with :func:`register_space_group`.
"""

from __future__ import annotations

import json
import os
from functools import lru_cache
from typing import Dict, List, Sequence, Tuple

import numpy as np

Op = Tuple[np.ndarray, np.ndarray]  # (3x3 rotation, 3 fractional translation)

_DB_PATH = os.path.join(os.path.dirname(__file__), "data", "space_groups.json")

_REGISTRY: Dict[str, List[Op]] = {}


def _normalise(symbol: str) -> str:
    return "".join(symbol.split()).lower().replace("_", "")


@lru_cache(maxsize=1)
def _database() -> Dict[str, dict]:
    with open(_DB_PATH, "r", encoding="utf-8") as fh:
        return json.load(fh)["groups"]


def _decode(entry: dict) -> List[Op]:
    ops: List[Op] = []
    for op in entry["operations"]:
        rot = np.asarray(op["r"], dtype=int).reshape(3, 3)
        trans = np.asarray(op["t"], dtype=float)
        ops.append((rot, trans))
    return ops


def register_space_group(symbol: str, ops: Sequence[Op]) -> None:
    """Register or override a space group by its Hermann-Mauguin symbol."""
    if not ops:
        raise ValueError("an operator list is required")
    _REGISTRY[_normalise(symbol)] = list(ops)


def space_group_ops(symbol: str) -> List[Op]:
    """Return the symmetry operators for a Hermann-Mauguin symbol.

    The lookup ignores spaces, underscores and case, so ``"R-3c"``,
    ``"R 3 c"`` and ``"R -3 c"`` all resolve to the same group.
    """
    key = _normalise(symbol)
    if key in _REGISTRY:
        return _REGISTRY[key]
    db = _database()
    if key not in db:
        raise KeyError(
            f"space group {symbol!r} is not in the embedded database; supported: "
            + ", ".join(supported_space_groups())
            + ". Use register_space_group() to add explicit operators."
        )
    return _decode(db[key])


def supported_space_groups() -> List[str]:
    """Display symbols of every group available without registration."""
    db = _database()
    return sorted(entry["symbol"] for entry in db.values())


def supported_space_group_keys() -> List[str]:
    """Normalised keys usable with :func:`space_group_ops`."""
    return sorted(set(_REGISTRY) | set(_database()))


def space_group_info(symbol: str) -> dict:
    """Number, standard symbol and setting of a group."""
    key = _normalise(symbol)
    db = _database()
    if key not in db:
        raise KeyError(symbol)
    entry = db[key]
    return {
        "number": entry["number"],
        "symbol": entry["symbol"],
        "setting": entry["choice"],
        "hall_number": entry["hall_number"],
        "n_operations": len(entry["operations"]),
    }


def apply_op(op: Op, xyz: Sequence[float]) -> np.ndarray:
    """Apply one symmetry operator to a fractional coordinate."""
    rot, trans = op
    return rot @ np.asarray(xyz, dtype=float) + np.asarray(trans, dtype=float)


def wrap_fractional(p: np.ndarray, decimals: int = 6) -> np.ndarray:
    """Wrap fractional coordinates into ``[0, 1)`` with fixed rounding."""
    q = np.mod(np.asarray(p, dtype=float), 1.0)
    q[np.isclose(q, 1.0, atol=1e-9)] = 0.0
    return np.round(q, decimals)


def orbit(ops: Sequence[Op], xyz: Sequence[float], decimals: int = 6) -> List[np.ndarray]:
    """Unique symmetry-equivalent positions of a site (its Wyckoff orbit)."""
    seen = set()
    out: List[np.ndarray] = []
    for op in ops:
        p = wrap_fractional(apply_op(op, xyz), decimals)
        key = tuple(p.tolist())
        if key not in seen:
            seen.add(key)
            out.append(p)
    return out


def multiplicity(symbol: str, xyz: Sequence[float]) -> int:
    """Wyckoff multiplicity of a site (a useful self-check)."""
    return len(orbit(space_group_ops(symbol), xyz))


def is_closed(symbol: str, tol: float = 1e-4) -> bool:
    """Check that the operators form a closed set on a general position.

    This is the strongest cheap validation of a symmetry table: composing any
    operator with any orbit member must land back on the orbit.
    """
    ops = space_group_ops(symbol)
    probe = np.asarray([0.137, 0.271, 0.413])
    orb = np.asarray(orbit(ops, probe))
    for op in ops:
        for q in orb:
            r = wrap_fractional(apply_op(op, q))
            delta = np.abs(((orb - r + 0.5) % 1.0) - 0.5)
            if float(np.min(np.max(delta, axis=1))) > tol:
                return False
    return True
