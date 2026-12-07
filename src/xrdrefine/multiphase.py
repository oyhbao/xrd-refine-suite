"""Professional handling of multi-phase Rietveld data.

A multi-phase control file is easy to break in ways that a single-phase file
is not: two phases can share a refinement code (which FullProf silently ties
together), a preferred-orientation factor can be left at an absurd value, or
one phase can start with a scale so far off that the fit diverges.  This
module provides

* a *sanitising* edit that gives every phase its own scale and cell codes and
  neutralises runaway preferred orientation;
* a per-phase summary (weight fraction, cell, atoms, Bragg R, reflection
  count) and a consistency check on the fractions;
* the Rwp comparison needed to justify a second phase.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from .pcref import PcrDocument
from .rietveld.summary import RietveldResult


@dataclass
class PhaseSummary:
    name: str
    fraction_percent: Optional[float]
    bragg_r: Optional[float]
    cell: Dict[str, float] = field(default_factory=dict)
    atoms: int = 0
    n_reflections: int = 0

    def to_dict(self) -> Dict[str, object]:
        return {
            "name": self.name,
            "fraction_percent": self.fraction_percent,
            "bragg_r": self.bragg_r,
            "cell": self.cell,
            "n_atoms": self.atoms,
            "n_reflections": self.n_reflections,
        }


def profile_block_indices(doc: PcrDocument) -> List[int]:
    return [i for i, line in enumerate(doc.lines) if "Profile Parameters" in line]


def cell_line_indices(doc: PcrDocument, after: int) -> tuple:
    for j in range(after, min(after + 30, len(doc.lines))):
        if "a          b         c" in doc.lines[j]:
            return j + 1, j + 2
    raise LookupError("cell block not found after the profile block")


def pref_line_indices(doc: PcrDocument, after: int) -> tuple:
    for j in range(after, min(after + 30, len(doc.lines))):
        if "Pref1" in doc.lines[j]:
            return j + 1, j + 2
    raise LookupError("preferred-orientation block not found")


def sanitise_multi_phase(
    doc: PcrDocument,
    *,
    ncy: int = 20,
    refine_scale: bool = True,
    refine_cell: bool = True,
) -> PcrDocument:
    """Give each phase independent scale/cell codes and neutral Pref1.

    FullProf treats a repeated non-zero code as a constraint, so two phases
    that both inherit ``11.00`` are effectively coupled.  This edit assigns a
    unique code block per phase and resets any runaway preferred orientation
    to 1.0 (neutral).
    """
    blocks = profile_block_indices(doc)
    if len(blocks) < 2:
        raise ValueError("this file does not look multi-phase")

    next_code = 11
    for index, block in enumerate(blocks):
        scale_values = block + 2
        scale_codes = block + 3
        code = next_code if refine_scale else 0.0
        doc.replace_token_text(scale_codes, 0, f"{code:.2f}")
        next_code += 10

        if refine_cell:
            _, cell_codes = cell_line_indices(doc, block)
            for token_index in range(3):
                doc.replace_token_text(cell_codes, token_index, f"{next_code:.2f}")
                next_code += 10

        pref_values, pref_codes = pref_line_indices(doc, block)
        try:
            doc.replace_tokens(pref_values, [1.0])
        except Exception:
            pass
        doc.replace_token_text(pref_codes, 0, "0.00")

    doc.set_ncy(ncy)
    return doc


def constrain_phase_cell(
    doc: PcrDocument,
    phase_index: int,
    cell: tuple,
    *,
    refine: bool = False,
) -> PcrDocument:
    """Fix (or release) one phase's cell to a literature/reference value.

    A minor phase with a freely refined cell can drift far from the published
    structure and absorb background misfit, which inflates the apparent phase
    fraction.  Fixing the cell to the literature value and refining only the
    scale/atoms is the defensible default.
    """
    blocks = profile_block_indices(doc)
    if phase_index >= len(blocks):
        raise IndexError(f"phase {phase_index} does not exist")
    values_line, codes_line = cell_line_indices(doc, blocks[phase_index])
    a, b, c, alpha, beta, gamma = cell
    doc.replace_tokens(values_line, [a, b, c, alpha, beta, gamma])
    if refine:
        return doc
    for token_index in range(6):
        doc.replace_token_text(codes_line, token_index, "0.00")
    return doc


def phase_summaries(
    result: RietveldResult,
    reflections_by_phase: Optional[Dict[str, List]] = None,
) -> List[PhaseSummary]:
    reflections_by_phase = reflections_by_phase or {}
    summaries: List[PhaseSummary] = []
    for name, cell in result.cells.items():
        summaries.append(
            PhaseSummary(
                name=name,
                fraction_percent=result.phase_fractions.get(name),
                bragg_r=result.bragg_r.get(name),
                cell=cell,
                atoms=len(result.atoms.get(name, [])),
                n_reflections=len(reflections_by_phase.get(name, [])),
            )
        )
    return summaries


def fraction_check(result: RietveldResult, tolerance: float = 0.5) -> Dict[str, object]:
    """Verify that the Rietveld weight fractions sum to 100 %."""
    total = sum(result.phase_fractions.values())
    return {
        "sum_percent": total,
        "ok": abs(total - 100.0) <= tolerance if result.phase_fractions else False,
        "n_phases": len(result.phase_fractions),
    }


def rwp_gain(single_phase: Optional[float], multi_phase: Optional[float]) -> Dict[str, object]:
    """Quantify the Rwp improvement that justifies the extra phase."""
    if not single_phase or not multi_phase:
        return {"single": single_phase, "multi": multi_phase, "gain_percent": None}
    gain = 100.0 * (single_phase - multi_phase) / single_phase
    return {
        "single": single_phase,
        "multi": multi_phase,
        "gain_percent": gain,
        "decision": "second phase supported" if gain > 0.1 else "second phase not supported",
    }


__all__ = [
    "PhaseSummary",
    "cell_line_indices",
    "constrain_phase_cell",
    "fraction_check",
    "phase_summaries",
    "pref_line_indices",
    "profile_block_indices",
    "rwp_gain",
    "sanitise_multi_phase",
]
