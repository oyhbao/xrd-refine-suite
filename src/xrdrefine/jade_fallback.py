"""Jade fallback: what to do when FullProf cannot refine perfectly.

The laboratory rule is: FullProf first; if the fit is not publication-grade
(high Rwp, structured residual, a low-angle amorphous hump that the
background model cannot absorb), go back to Jade, clean the pattern there
(background, peak search, profile fit, residual control), save the cleaned
two-column pattern, and feed it back.

This module does not pretend to run Jade.  It judges *when* the fallback is
needed, writes the Jade input and a checklist, and imports the cleaned
pattern that Jade produces.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

from .engines import jade as jade_engine
from .io import load_pattern
from .pattern import Pattern
from .rietveld.summary import RietveldResult


@dataclass
class JadeDecision:
    needed: bool
    reasons: List[str] = field(default_factory=list)
    recommended_steps: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, object]:
        return {
            "needed": self.needed,
            "reasons": self.reasons,
            "recommended_steps": self.recommended_steps,
        }


DEFAULT_STEPS = [
    "Open Jade and read the generated two-column pattern.",
    "Analyze -> Fit Background (F4): 6-8 terms; make sure the low-angle hump is captured.",
    "Analyze -> Find Peaks (F2): threshold 3-5, min height 10-20, min distance 0.1-0.2 deg.",
    "Analyze -> Fit Peak Profile (F3): pseudo-Voigt; refine 2theta, FWHM and area.",
    "Inspect the residual; adjust the background or exclude regions with an artefact.",
    "File -> Save -> Primary pattern as *.txt: this is the cleaned 2theta/intensity pair.",
    "Return the cleaned txt to xrdrefine and re-run FullProf on it.",
]


def assess(
    result: Optional[RietveldResult],
    *,
    rwp_threshold: float = 15.0,
    gof_threshold: float = 2.0,
) -> JadeDecision:
    """Decide whether the FullProf fit needs the Jade fallback."""
    reasons: List[str] = []
    if result is None:
        return JadeDecision(True, ["no FullProf result was parsed"], DEFAULT_STEPS)
    if result.rwp > rwp_threshold:
        reasons.append(f"Rwp = {result.rwp:.2f} % exceeds the {rwp_threshold:.1f} % gate")
    if result.chi2 > gof_threshold:
        reasons.append(f"GoF = {result.chi2:.2f} exceeds the {gof_threshold:.1f} gate")
    hard = [e for e in result.errors if e]
    if hard:
        reasons.append("FullProf reported: " + "; ".join(hard[:2]))
    return JadeDecision(bool(reasons), reasons, DEFAULT_STEPS if reasons else [])


def prepare(
    pattern: Pattern,
    workdir: str | Path,
    *,
    jade_exe: str = jade_engine.JADE_DEFAULT,
    launch: bool = False,
) -> Dict[str, object]:
    """Write the Jade input and a checklist for the operator."""
    workdir = Path(workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    input_path = jade_engine.write_input(pattern, workdir / "jade_input.txt")
    checklist = workdir / "jade_checklist.md"
    lines = [
        "# Jade fallback checklist",
        "",
        f"Input: `{input_path.name}` (two columns, LF endings, no BOM).",
        "",
        "1. File -> Read -> Pattern, open the input file.",
        "2. Options -> Wavelength: Cu K-alpha1 1.54056 / K-alpha2 1.54439 (ratio 0.5).",
        "3. Analyze -> Fit Background (F4): 6-8 terms; the 10-25 deg amorphous hump must be captured.",
        "4. Analyze -> Find Peaks (F2): threshold 3-5, min height 10-20, min distance 0.1-0.2 deg.",
        "5. Analyze -> Fit Peak Profile (F3): pseudo-Voigt, refine 2theta/FWHM/area.",
        "6. Inspect the residual; adjust the background or exclude artefact regions.",
        "7. File -> Save -> Primary pattern as *.txt  (the cleaned 2theta/intensity pair).",
        "8. Return that txt to xrdrefine; re-run FullProf on the cleaned data.",
        "",
        "Do not use Jade's Plus-only modules unless licensed; the fallback only needs",
        "background + peak search + profile fit, which are available in Jade 6.5 basic.",
    ]
    checklist.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    launched = False
    if launch:
        jade_engine.launch(input_path, exe=jade_exe)
        launched = True
    return {
        "input": str(input_path),
        "checklist": str(checklist),
        "launched": launched,
    }


def import_clean_pattern(path: str | Path, *, wavelength: float = 1.54056) -> Pattern:
    """Load the cleaned two-column pattern exported from Jade."""
    return load_pattern(str(path), x_kind="2theta", wavelength=wavelength)


__all__ = [
    "DEFAULT_STEPS",
    "JadeDecision",
    "assess",
    "import_clean_pattern",
    "prepare",
]
