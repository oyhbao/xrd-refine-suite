"""Parser for FullProf ``.sum`` output.

The ``.sum`` file is free-form text whose layout changes slightly between
FullProf versions, so every value is located by a labelled regex rather than
by line number.  The parser prefers the reliability factors computed on the
points that carry Bragg intensity (the physically meaningful set for a
Rietveld fit) and falls back to the conventional ones when that section is
absent.
"""

from __future__ import annotations

import math
import os
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional

_NUMBER = r"[-+]?\d+(?:\.\d*)?(?:[EeDd][-+]?\d+)?"


def _to_float(token: str) -> Optional[float]:
    try:
        return float(token.replace("D", "E").replace("d", "e"))
    except ValueError:
        return None


@dataclass
class AtomRecord:
    label: str
    x: float
    y: float
    z: float
    biso: float
    occ: float
    mult: Optional[int] = None


@dataclass
class RietveldResult:
    """Everything a publication needs from one FullProf run."""

    rp: float = float("nan")
    rwp: float = float("nan")
    rexp: float = float("nan")
    chi2: float = float("nan")
    gof: float = float("nan")
    rp_bragg: float = float("nan")
    rwp_bragg: float = float("nan")
    rexp_bragg: float = float("nan")
    chi2_bragg: float = float("nan")
    n_refined: int = 0
    phase_count: int = 0
    cells: Dict[str, Dict[str, float]] = field(default_factory=dict)
    atoms: Dict[str, List[AtomRecord]] = field(default_factory=dict)
    phase_fractions: Dict[str, float] = field(default_factory=dict)
    bragg_r: Dict[str, float] = field(default_factory=dict)
    profile: Dict[str, float] = field(default_factory=dict)
    success: bool = True
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "rp": self.rp,
            "rwp": self.rwp,
            "rexp": self.rexp,
            "chi2": self.chi2,
            "gof": self.gof,
            "rp_bragg": self.rp_bragg,
            "rwp_bragg": self.rwp_bragg,
            "rexp_bragg": self.rexp_bragg,
            "chi2_bragg": self.chi2_bragg,
            "n_refined": self.n_refined,
            "phase_count": self.phase_count,
            "cells": self.cells,
            "atoms": {
                phase: [a.__dict__ for a in records] for phase, records in self.atoms.items()
            },
            "phase_fractions": self.phase_fractions,
            "bragg_r": self.bragg_r,
            "profile": self.profile,
            "success": self.success,
            "errors": self.errors,
            "warnings": self.warnings,
        }


_R_FACTORS = re.compile(
    r"=>\s*Rp:\s*(" + _NUMBER + r")\s+Rwp:\s*(" + _NUMBER + r")\s+"
    r"Rexp:\s*(" + _NUMBER + r")\s+Chi2:\s*(" + _NUMBER + r")"
)
_CELL_LINE = re.compile(r"^\s*(" + _NUMBER + r")\s+(" + _NUMBER + r")\s*$")
_ATOM_LINE = re.compile(
    r"^\s*(\S+)\s+("
    + _NUMBER
    + r")\(\s*("
    + _NUMBER
    + r")\)\s+("
    + _NUMBER
    + r")\(\s*("
    + _NUMBER
    + r")\)\s+("
    + _NUMBER
    + r")\(\s*("
    + _NUMBER
    + r")\)\s+("
    + _NUMBER
    + r")\(\s*("
    + _NUMBER
    + r")\)\s+("
    + _NUMBER
    + r")\(\s*("
    + _NUMBER
    + r")\)(?:\s+(\d+))?"
)
_FRACTION = re.compile(r"Fract\(%\):\s*(" + _NUMBER + r")")
_BRAGG_R = re.compile(r"Bragg R-factor:\s*(" + _NUMBER + r")")
_HALFWIDTH = re.compile(r"^\s*(" + _NUMBER + r")\s+(" + _NUMBER + r")\s*$")


_HARD_ERROR = re.compile(
    r"(error reading|program interrupted|=>\s*stop\b|fatal error|cannot open|"
    r"no reflections found|not a fullprof)",
    re.IGNORECASE,
)
_WARNING_LINE = re.compile(
    r"(systematic error|accuracy|warning|not yet reached|conv\.)", re.IGNORECASE
)


def parse_sum(path: str) -> RietveldResult:
    """Parse a FullProf ``.sum`` file into a :class:`RietveldResult`."""
    if not os.path.isfile(path):
        raise FileNotFoundError(path)
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        text = fh.read()
    lines = text.splitlines()
    result = RietveldResult()

    # --- reliability factors ----------------------------------------
    # FullProf prints two blocks: the conventional full-pattern R factors
    # first, then the subset of points carrying Bragg contributions.  The
    # conventional block is the Rwp that must be quoted.
    for line in lines:
        m = _R_FACTORS.search(line)
        if m:
            result.rp, result.rwp, result.rexp, result.chi2 = (
                float(v) for v in m.groups()
            )
            result.gof = result.chi2
            break

    # Bragg-contribution subset (second block) kept separately
    markers = [i for i, line in enumerate(lines) if "BRAGG CONTRIBUTIONS" in line.upper()]
    if markers:
        for line in lines[markers[0]:]:
            m = _R_FACTORS.search(line)
            if m:
                result.rp_bragg, result.rwp_bragg, result.rexp_bragg, result.chi2_bragg = (
                    float(v) for v in m.groups()
                )
                break

    m = re.search(r"Number of global\s+refined parameters:\s*(\d+)", text)
    if m:
        result.n_refined = int(m.group(1))

    # --- phase names -------------------------------------------------
    phase_names: List[str] = []
    for line in lines:
        m = re.search(r"Data for PHASE number:\s*\d+\s+(.*?)\s*$", line)
        if m:
            phase_names.append(m.group(1).strip())
    if not phase_names:
        declared = 0
        for line in lines:
            m = re.search(r"=>\s*Phase No\.\s*(\d+)", line)
            if m:
                declared = max(declared, int(m.group(1)))
        phase_names = [f"phase{i + 1}" for i in range(declared)]

    def _phase_name(index: int) -> str:
        if index < len(phase_names):
            return phase_names[index]
        return f"phase{index + 1}"

    # --- cell parameters (one block per phase) ------------------------
    cell_starts = [i for i, line in enumerate(lines) if "Cell parameters" in line]
    for index, start in enumerate(cell_starts):
        values: List[float] = []
        esds: List[float] = []
        for line in lines[start + 1 : start + 14]:
            m = _CELL_LINE.match(line)
            if m:
                values.append(float(m.group(1)))
                esds.append(float(m.group(2)))
            if len(values) == 6:
                break
        if len(values) != 6:
            continue
        result.cells[_phase_name(index)] = {
            "a": values[0],
            "b": values[1],
            "c": values[2],
            "alpha": values[3],
            "beta": values[4],
            "gamma": values[5],
            "a_esd": esds[0],
            "b_esd": esds[1],
            "c_esd": esds[2],
            "alpha_esd": esds[3],
            "beta_esd": esds[4],
            "gamma_esd": esds[5],
        }

    # --- atomic parameters (one block per phase) ---------------------
    atom_starts = [i for i, line in enumerate(lines) if "ATOM PARAMETERS" in line.upper()]
    for index, start in enumerate(atom_starts):
        records: List[AtomRecord] = []
        for line in lines[start + 1 :]:
            stripped = line.strip()
            if not stripped:
                if records:
                    break
                continue
            if stripped.startswith("=>") or stripped.startswith("Name"):
                if records:
                    break
                continue
            m = _ATOM_LINE.match(line)
            if not m:
                if records:
                    break
                continue
            label = m.group(1)
            x, y, z, biso, occ = (float(m.group(k)) for k in (2, 4, 6, 8, 10))
            mult = int(m.group(12)) if m.group(12) else None
            records.append(AtomRecord(label, x, y, z, biso, occ, mult))
        if records:
            result.atoms[_phase_name(index)] = records

    # --- phase fractions and Bragg R (one line per phase) -----------
    fraction_values = _FRACTION.findall(text)
    for index, value in enumerate(fraction_values):
        result.phase_fractions[_phase_name(index)] = float(value)
    bragg_values = [
        m.group(1)
        for m in (
            _BRAGG_R.search(line)
            for line in lines
            if "Bragg R-factor" in line and "Weighted Average" not in line
        )
        if m
    ]
    for index, value in enumerate(bragg_values):
        result.bragg_r[_phase_name(index)] = float(value)
    result.phase_count = max(
        len(result.cells), len(result.atoms), len(result.phase_fractions), len(phase_names)
    )

    # --- profile -----------------------------------------------------
    hw_idx = None
    for i, line in enumerate(lines):
        if "Halfwidth parameters" in line:
            hw_idx = i
            break
    if hw_idx is not None:
        vals: List[float] = []
        for line in lines[hw_idx + 1 : hw_idx + 6]:
            m = _HALFWIDTH.match(line)
            if m:
                vals.append(float(m.group(1)))
            if len(vals) == 3:
                break
        if len(vals) == 3:
            result.profile.update({"U": vals[0], "V": vals[1], "W": vals[2]})

    m = re.search(r"Eta\(p-v\) or m\(p-vii\)\s*:\s*(" + _NUMBER + r")", text)
    if m:
        result.profile["eta"] = float(m.group(1))

    # --- health ------------------------------------------------------
    # FullProf does not always print "Normal end" (not every build writes it
    # into the .sum), so completion is judged from the parsed result plus the
    # absence of hard errors.  Statistical warnings are recorded separately.
    result.warnings = []
    for line in lines:
        stripped = line.strip()
        if _HARD_ERROR.search(stripped):
            result.errors.append(stripped)
        elif _WARNING_LINE.search(stripped):
            result.warnings.append(stripped)
    if not math.isfinite(result.rwp):
        result.errors.append("no reliability factors could be parsed from the .sum")
    result.success = not result.errors
    return result


def rwp_summary(result: RietveldResult) -> str:
    """One-line publication-ready quality statement."""
    return (
        f"Rwp = {result.rwp:.2f} %, Rp = {result.rp:.2f} %, "
        f"Rexp = {result.rexp:.2f} %, GoF = {result.chi2:.2f}"
    )
