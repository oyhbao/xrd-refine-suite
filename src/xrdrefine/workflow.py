"""High-level analysis workflow: the auditable Jade equivalent.

``analyze_pattern`` chains the individual steps that researchers usually
perform by hand in Jade -- background, peak search, pseudo-Voigt fitting,
Williamson-Hall -- and returns a single, JSON-serialisable report.  Every
intermediate artefact can be exported, so the numbers in a paper can be
re-derived from the raw file.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence

import numpy as np

from . import peaks as peaks_mod
from .pattern import Pattern
from .preprocess import remove_background, smooth, strip_ka2
from .size_strain import (
    caglioti_fit,
    correct_instrumental,
    instrument_corrected_peaks,
    scherrer_size,
    williamson_hall,
)


@dataclass
class AnalysisReport:
    """Result of :func:`analyze_pattern`."""

    pattern_summary: Dict[str, Any] = field(default_factory=dict)
    background: Dict[str, Any] = field(default_factory=dict)
    peaks: List[Dict[str, Any]] = field(default_factory=list)
    williamson_hall: Optional[Dict[str, Any]] = None
    caglioti: Optional[Dict[str, Any]] = None
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "pattern": self.pattern_summary,
            "background": self.background,
            "peaks": self.peaks,
            "williamson_hall": self.williamson_hall,
            "caglioti": self.caglioti,
            "warnings": self.warnings,
        }


def analyze_pattern(
    pattern: Pattern,
    *,
    background: str = "snip",
    snip_iterations: int = 40,
    poly_order: int = 6,
    strip_ka2_flag: bool = False,
    smooth_window: Optional[int] = None,
    prominence_sigma: float = 5.0,
    height_sigma: float = 3.0,
    min_distance_deg: float = 0.08,
    instrument_fwhm_deg: float = 0.0,
    instrument_u: float = 0.0,
    instrument_v: float = 0.0,
    instrument_w: float = 0.0,
    K: float = 0.9,
) -> AnalysisReport:
    """Run the standard peak-analysis chain and return a report.

    Instrumental broadening is removed **before** the size/strain analysis.
    Either give a constant ``instrument_fwhm_deg`` or the Caglioti
    ``instrument_u/v/w`` coefficients measured on a standard (LaB6, Si); the
    latter is the physically correct choice for a laboratory diffractometer
    because the instrumental width depends on 2-theta.
    """
    report = AnalysisReport()
    report.pattern_summary = {
        "n_points": pattern.n_points,
        "two_theta_range": list(pattern.two_theta_range),
        "step": pattern.step,
        "wavelength": pattern.wavelength,
        "max_intensity": float(np.max(pattern.intensity)),
        "noise_estimate": pattern.noise_level(),
        "source": pattern.metadata.get("source"),
    }

    working = pattern
    if strip_ka2_flag:
        working = strip_ka2(working)
    corrected, bg = remove_background(
        working,
        method=background,
        **({"iterations": snip_iterations} if background == "snip" else {"order": poly_order}),
    )
    if smooth_window:
        corrected = smooth(corrected, window=smooth_window)
    report.background = {
        "method": background,
        "mean": float(np.mean(bg)),
        "median": float(np.median(bg)),
    }

    indices = peaks_mod.find_peaks(
        corrected,
        prominence_sigma=prominence_sigma,
        height_sigma=height_sigma,
        min_distance_deg=min_distance_deg,
    )
    if len(indices) < 3:
        report.warnings.append("fewer than three peaks found; size/strain skipped")
        return report

    fits = peaks_mod.fit_all_peaks(corrected, indices)
    fits = peaks_mod.select_reliable_peaks(fits)
    if len(fits) < 3:
        report.warnings.append("fewer than three reliable peaks after filtering")
        return report

    report.peaks = peaks_mod.peak_report(fits, corrected.wavelength)

    # Remove instrumental broadening before any size/strain interpretation.
    corrected_peaks = fits
    if instrument_fwhm_deg > 0:
        corrected_peaks = instrument_corrected_peaks(fits, instrument_fwhm_deg)
    elif any(v != 0.0 for v in (instrument_u, instrument_v, instrument_w)):
        from dataclasses import replace

        corrected_peaks = []
        for peak in fits:
            t = np.tan(np.deg2rad(peak.center / 2.0))
            fwhm_inst = float(np.sqrt(max(instrument_u * t**2 + instrument_v * t + instrument_w, 0.0)))
            corrected_peaks.append(replace(peak, fwhm=correct_instrumental(peak.fwhm, fwhm_inst)))

    wh = williamson_hall(corrected_peaks, corrected.wavelength, K=K)
    report.williamson_hall = wh.to_dict()
    report.williamson_hall["scherrer_median_A"] = float(
        np.median([scherrer_size(p.fwhm, p.center, corrected.wavelength, K=K) for p in fits])
    )

    if len(fits) >= 3:
        cag = caglioti_fit(fits)
        report.caglioti = {
            "U": cag.U,
            "V": cag.V,
            "W": cag.W,
            "r_squared": cag.r_squared,
        }
    return report
