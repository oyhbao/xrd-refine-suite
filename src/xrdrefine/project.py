"""The FullProf project bundle and the WinPLOTR-style multicolumn export.

A complete refinement leaves four files that a collaborator needs:
``.pcr`` (control), ``.cif`` (structure), ``.sum`` (results) and ``.hkl``
(reflections).  This module collects them, and reproduces the data table the
WinPLOTR step produces:

* ``2theta``, ``Yobs``, ``Ycalc``, ``Yobs-Ycalc`` and the background from
  ``.prf``;
* the Bragg positions from ``.hkl``.

That table is exactly what the Origin figure needs: 2-theta as X, observed
and calculated as Y, the residual as Y, and the Bragg positions as a
separate X column for the tick marks.
"""

from __future__ import annotations

import csv
import json
import os
import re
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence

from .io.fullprof import PrfData, read_prf
from .provenance import sha256_file
from .rietveld.summary import RietveldResult


@dataclass
class Reflection:
    h: int
    k: int
    l: int
    multiplicity: int
    d: float
    two_theta: float
    fwhm: float
    f2: float
    sf2: float
    phase: str = "phase1"


_PHASE_HEADER = re.compile(r"Phase No\.:\s*(\d+)")


def read_hkl_phases(path: str | os.PathLike) -> Dict[str, List[Reflection]]:
    """Parse a multi-phase ``.hkl`` into ``{phase: [reflections]}``.

    Phases are keyed ``phase1``, ``phase2`` ... to match the keys used by the
    ``.sum`` parser, so cells, atoms, fractions and Bragg positions line up
    without relying on a free-text phase name.
    """
    phases: Dict[str, List[Reflection]] = {}
    current = "phase1"
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            header = _PHASE_HEADER.search(line)
            if header:
                current = f"phase{int(header.group(1))}"
                phases.setdefault(current, [])
                continue
            stripped = line.strip()
            if not stripped or stripped.startswith("!") or "reflections" in stripped.lower():
                continue
            parts = stripped.split()
            if len(parts) < 9:
                continue
            try:
                h, k, l = (int(float(parts[i])) for i in range(3))
                multiplicity = int(float(parts[3]))
                sin_over_lambda = float(parts[4])
                two_theta = float(parts[5])
                fwhm = float(parts[6])
                f2 = float(parts[7])
                sf2 = float(parts[8])
            except ValueError:
                continue
            d = 1.0 / (2.0 * sin_over_lambda) if sin_over_lambda > 0 else float("nan")
            phases.setdefault(current, []).append(
                Reflection(h, k, l, multiplicity, d, two_theta, fwhm, f2, sf2, current)
            )
    return phases


def read_hkl(path: str | os.PathLike) -> List[Reflection]:
    """Parse FullProf's ``.hkl`` reflection list (all phases, flattened)."""
    phases = read_hkl_phases(path)
    if not phases:
        return []
    if len(phases) == 1:
        return next(iter(phases.values()))
    flat: List[Reflection] = []
    for reflections in phases.values():
        flat.extend(reflections)
    return flat


def build_columns(
    prf: PrfData,
    reflections: Sequence[Reflection],
) -> Dict[str, List[float]]:
    """Build the multicolumn table (WinPLOTR equivalent)."""
    columns: Dict[str, List[float]] = {
        "2theta": prf.two_theta.tolist(),
        "Yobs": prf.y_obs.tolist(),
        "Ycalc": prf.y_calc.tolist(),
        "Yobs-Ycalc": prf.y_diff.tolist(),
    }
    if prf.background is not None:
        columns["Backg"] = prf.background.tolist()
    columns["Bragg-position"] = [r.two_theta for r in reflections]
    columns["Bragg-d"] = [r.d for r in reflections]
    return columns


def write_multicolumns(
    path: str | os.PathLike,
    prf: PrfData,
    reflections: Sequence[Reflection],
    *,
    title: str = "xrdrefine multicolumns export (WinPLOTR compatible)",
) -> Path:
    """Write the multi-column file consumed by Origin.

    The profile block and the Bragg block have different lengths, so they are
    written as two labelled sections; Origin imports the profile columns as
    one worksheet and the Bragg positions as a second (X) column.
    """
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(f"# {title}\n")
        fh.write("# section=profile\n")
        header = ["2theta", "Yobs", "Ycalc", "Yobs-Ycalc"]
        if prf.background is not None:
            header.append("Backg")
        fh.write("\t".join(header) + "\n")
        n = prf.n_points
        for i in range(n):
            row = [
                f"{prf.two_theta[i]:.5f}",
                f"{prf.y_obs[i]:.3f}",
                f"{prf.y_calc[i]:.3f}",
                f"{prf.y_diff[i]:.3f}",
            ]
            if prf.background is not None:
                row.append(f"{prf.background[i]:.3f}")
            fh.write("\t".join(row) + "\n")
        fh.write("# section=bragg\n")
        fh.write("phase\t2theta\td\th\tk\tl\tmult\n")
        for r in reflections:
            fh.write(
                f"{r.phase}\t{r.two_theta:.5f}\t{r.d:.5f}\t{r.h}\t{r.k}\t{r.l}\t{r.multiplicity}\n"
            )
    return target


def results_dict(result: RietveldResult, reflections: Sequence[Reflection]) -> Dict[str, object]:
    """Publication-oriented summary of one refinement, phase by phase."""
    by_phase: Dict[str, List[Reflection]] = {}
    for reflection in reflections:
        by_phase.setdefault(reflection.phase, []).append(reflection)

    phases = []
    for name, cell in result.cells.items():
        phases.append(
            {
                "name": name,
                "cell": cell,
                "atoms": [atom.__dict__ for atom in result.atoms.get(name, [])],
                "fraction_percent": result.phase_fractions.get(name),
                "bragg_r": result.bragg_r.get(name),
                "n_reflections": len(by_phase.get(name, [])),
            }
        )

    payload: Dict[str, object] = {
        "Rwp": result.rwp,
        "Rp": result.rp,
        "Rexp": result.rexp,
        "chi2": result.chi2,
        "GoF": result.gof,
        "n_refined": result.n_refined,
        "phase_count": result.phase_count or len(phases),
        "n_reflections": len(reflections),
        "cells": result.cells,
        "atoms": {
            phase: [atom.__dict__ for atom in atoms] for phase, atoms in result.atoms.items()
        },
        "phase_fractions": result.phase_fractions,
        "bragg_r": result.bragg_r,
        "profile": result.profile,
        "phases": phases,
        "warnings": result.warnings,
        "errors": result.errors,
    }
    return payload


def write_results_csv(path: str | os.PathLike, payload: Dict[str, object]) -> Path:
    """Flatten the result dictionary into a two-column CSV."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    rows: List[tuple] = []

    def add(prefix: str, value) -> None:
        if isinstance(value, dict):
            for key, item in value.items():
                add(f"{prefix}.{key}" if prefix else str(key), item)
        elif isinstance(value, (list, tuple)):
            for index, item in enumerate(value):
                add(f"{prefix}[{index}]", item)
        else:
            rows.append((prefix, value))

    add("", payload)
    with open(target, "w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["quantity", "value"])
        for name, value in rows:
            writer.writerow([name, value])
    return target


ARTIFACT_SUFFIXES = (".pcr", ".cif", ".sum", ".hkl", ".dat", ".prf", ".out")


def collect_artifacts(
    workdir: str | os.PathLike,
    stem: str,
    outdir: str | os.PathLike,
) -> Dict[str, object]:
    """Copy the FullProf four-piece set (plus profile/out) into a project folder."""
    workdir = Path(workdir)
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    copied: Dict[str, object] = {}
    for suffix in ARTIFACT_SUFFIXES:
        source = workdir / f"{stem}{suffix}"
        if not source.is_file():
            continue
        target = outdir / source.name
        shutil.copy2(source, target)
        copied[suffix] = {
            "file": target.name,
            "bytes": target.stat().st_size,
            "sha256": sha256_file(target),
        }
    manifest = {
        "schema": "xrdrefine.project/1",
        "stem": stem,
        "source_workdir": str(workdir),
        "project_dir": str(outdir),
        "artifacts": copied,
    }
    with open(outdir / "project_manifest.json", "w", encoding="utf-8", newline="\n") as fh:
        json.dump(manifest, fh, indent=2, sort_keys=True)
    return manifest


def load_project(workdir: str | os.PathLike, stem: str) -> tuple:
    """Load ``.prf`` and ``.hkl`` for a completed FullProf run."""
    workdir = Path(workdir)
    prf = read_prf(str(workdir / f"{stem}.prf"))
    reflections = read_hkl(str(workdir / f"{stem}.hkl"))
    return prf, reflections


__all__ = [
    "Reflection",
    "build_columns",
    "collect_artifacts",
    "load_project",
    "read_hkl",
    "results_dict",
    "write_multicolumns",
    "write_results_csv",
]
