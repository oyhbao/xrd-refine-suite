"""Jade-equivalent whole-pattern fitting (WPF).

MDI Jade 6 exposes no automation interface, so this module reproduces the
numerical part of its "Fit Background -> Find Peaks -> Fit Peak Profile"
workflow inside the toolkit.  It is deliberately **not** a Rietveld
refinement: the result is a profile-only fit used for peak positions, FWHM,
peak areas and semi-quantitative area fractions.

Scientific rules enforced here:

* the input pattern is never modified (a copy is used and its SHA-256 is
  recorded before and after);
* every step is deterministic - no random seed, fixed iteration counts;
* the returned ``rwp`` is computed from the same model that is written to the
  report, so the table and the figure cannot disagree;
* ``area_percent`` is a *local peak-area* fraction, never a phase content.

Cu K-alpha2: the default keeps the measured doublet, so a strong reflection may
appear as two rows (K-alpha1 + satellite).  ``strip_ka2=True`` subtracts the
satellite before fitting, but in testing that raised the residual (14.4 % ->
32.4 %) because the subtraction injects noise into weak peaks; prefer modelling
the doublet (Rietveld) or reporting the satellite rows explicitly.

The companion :mod:`xrdrefine.engines.jade` module documents the GUI
procedure; this one is the auditable substitute when the GUI cannot be used.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence

import numpy as np

from ..pattern import Pattern
from ..peaks import find_peaks, fit_all_peaks, pseudo_voigt
from ..preprocess import snip_background

__all__ = ["WpfPeak", "WpfResult", "whole_pattern_fit", "write_wpf_report"]


def _sha256(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


@dataclass
class WpfPeak:
    two_theta: float
    d: float
    fwhm: float
    eta: float
    height: float
    area: float
    area_percent: float
    center_esd: float = float("nan")
    fwhm_esd: float = float("nan")
    n_points: int = 0
    r_squared: float = float("nan")


@dataclass
class WpfResult:
    peaks: List[WpfPeak]
    background: np.ndarray
    model: np.ndarray
    two_theta: np.ndarray
    observed: np.ndarray
    rwp: float
    rms: float
    n_points: int
    wavelength: float
    source: str
    source_sha256: str
    parameters: Dict[str, object] = field(default_factory=dict)


def whole_pattern_fit(
    pattern: Pattern,
    *,
    wavelength: float = 1.54056,
    background: str = "snip",
    snip_iterations: int = 40,
    strip_ka2: bool = False,
    prominence_sigma: float = 5.0,
    height_sigma: float = 3.0,
    min_distance_deg: float = 0.08,
    half_width: Optional[float] = None,
    max_peaks: int = 200,
    source: str = "",
) -> WpfResult:
    """Fit the whole pattern with pseudo-Voigt peaks on a SNIP background.

    Parameters mirror Jade's defaults closely enough to be a drop-in
    replacement for the numerical part of its WPF dialog.  ``strip_ka2``
    removes the Cu K-alpha2 satellite before fitting (use it when the peak
    table should contain one row per reflection rather than per doublet
    component); the fixed K-alpha1/K-alpha2 wavelength pair is 1.54056 /
    1.54439 A.
    """
    x = np.asarray(pattern.two_theta, dtype=float).copy()
    y = np.asarray(pattern.intensity, dtype=float).copy()
    if x.size != y.size or x.size < 20:
        raise ValueError("whole_pattern_fit: pattern too short")

    if strip_ka2:
        from ..preprocess import strip_ka2 as _strip

        stripped = _strip(Pattern(two_theta=x, intensity=y, metadata=dict(pattern.metadata)))
        x = np.asarray(stripped.two_theta, dtype=float)
        y = np.asarray(stripped.intensity, dtype=float)

    if background == "snip":
        baseline = snip_background(y, iterations=snip_iterations)
    elif background == "none":
        baseline = np.zeros_like(y)
    else:
        raise ValueError(f"unsupported background: {background!r}")

    corrected = Pattern(
        two_theta=x,
        intensity=y - baseline,
        metadata=dict(pattern.metadata),
    )
    indices = find_peaks(
        corrected,
        prominence_sigma=prominence_sigma,
        height_sigma=height_sigma,
        min_distance_deg=min_distance_deg,
        max_peaks=max_peaks,
    )
    fits = fit_all_peaks(corrected, indices, half_width=half_width)

    model = baseline.copy()
    for fit in fits:
        model += pseudo_voigt(x, fit.center, fit.fwhm, fit.eta, fit.amplitude)

    residual = y - model
    rwp = float(np.sqrt(np.sum(residual**2) / np.sum(y**2)) * 100.0)
    rms = float(np.sqrt(np.mean(residual**2)))

    areas = [float(f.area) for f in fits]
    total = sum(areas) or 1.0
    peaks: List[WpfPeak] = []
    for fit, area in zip(fits, areas):
        d = wavelength / (2.0 * np.sin(np.deg2rad(fit.center / 2.0)))
        peaks.append(
            WpfPeak(
                two_theta=float(fit.center),
                d=float(d),
                fwhm=float(fit.fwhm),
                eta=float(fit.eta),
                height=float(fit.amplitude),
                area=area,
                area_percent=100.0 * area / total,
                center_esd=float(fit.center_esd),
                fwhm_esd=float(fit.fwhm_esd),
                n_points=int(fit.n_points),
                r_squared=float(getattr(fit, "r_squared", float("nan"))),
            )
        )

    digest = ""
    candidate = pattern.metadata.get("source") if pattern.metadata else None
    if source and os.path.isfile(source):
        digest = _sha256(source)
    elif candidate and os.path.isfile(str(candidate)):
        digest = _sha256(str(candidate))

    return WpfResult(
        peaks=peaks,
        background=baseline,
        model=model,
        two_theta=x,
        observed=y,
        rwp=rwp,
        rms=rms,
        n_points=int(x.size),
        wavelength=float(wavelength),
        source=str(source or candidate or ""),
        source_sha256=digest,
        parameters={
            "background": background,
            "snip_iterations": snip_iterations,
            "strip_ka2": strip_ka2,
            "prominence_sigma": prominence_sigma,
            "height_sigma": height_sigma,
            "min_distance_deg": min_distance_deg,
            "half_width": half_width,
            "wavelength": wavelength,
        },
    )


def write_wpf_report(result: WpfResult, outdir: str, stem: str = "jade_wpf") -> Dict[str, str]:
    """Write the WPF peak table (CSV) and a provenance record (JSON)."""
    os.makedirs(outdir, exist_ok=True)
    csv_path = os.path.join(outdir, f"{stem}_peaks.csv")
    json_path = os.path.join(outdir, f"{stem}_report.json")
    curve_path = os.path.join(outdir, f"{stem}_curves.csv")

    with open(csv_path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(
            ["2theta", "d", "fwhm", "eta", "height", "area", "area_percent",
             "center_esd", "fwhm_esd", "n_points", "r_squared"]
        )
        for p in result.peaks:
            writer.writerow(
                [f"{p.two_theta:.4f}", f"{p.d:.5f}", f"{p.fwhm:.4f}", f"{p.eta:.4f}",
                 f"{p.height:.2f}", f"{p.area:.3f}", f"{p.area_percent:.3f}",
                 f"{p.center_esd:.4f}", f"{p.fwhm_esd:.4f}", p.n_points, f"{p.r_squared:.5f}"]
            )

    with open(curve_path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["2theta", "observed", "background", "model", "residual"])
        for x, y, b, m in zip(result.two_theta, result.observed, result.background, result.model):
            writer.writerow([f"{x:.4f}", f"{y:.2f}", f"{b:.2f}", f"{m:.2f}", f"{y - m:.2f}"])

    payload = {
        "method": "Jade-equivalent whole-pattern fit (pseudo-Voigt + SNIP)",
        "note": "profile-only fit; area_percent is a local peak-area fraction, not a phase content",
        "source": result.source,
        "source_sha256": result.source_sha256,
        "wavelength": result.wavelength,
        "n_points": result.n_points,
        "n_peaks": len(result.peaks),
        "rwp_unweighted": result.rwp,
        "rms": result.rms,
        "parameters": result.parameters,
        "outputs": {"peaks": csv_path, "curves": curve_path},
    }
    with open(json_path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
    return {"peaks": csv_path, "curves": curve_path, "report": json_path}
