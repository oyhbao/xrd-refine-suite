"""Self-check experiments for xrdrefine.

Three levels of evidence are produced:

1. **Peak level** -- synthetic pseudo-Voigt peaks with known widths are fed
   straight into the Williamson-Hall routine.  This isolates the mathematics
   from any pattern-processing step.
2. **Pattern level** -- a full CeO2 pattern is simulated with a known
   crystallite size and micro-strain, then analysed blind with the complete
   chain (SNIP -> peak search -> pseudo-Voigt -> instrument correction ->
   Williamson-Hall).
3. **Limitations** -- the regime in which the chain is *not* reliable is
   stated explicitly instead of being hidden.

Run with::

    python benchmarks/run_selfcheck.py
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from xrdrefine.peaks import PeakFit  # noqa: E402
from xrdrefine.simulate import ceria, powder_pattern  # noqa: E402
from xrdrefine.size_strain import williamson_hall  # noqa: E402
from xrdrefine.workflow import analyze_pattern  # noqa: E402


def rel_error(recovered: float, truth: float) -> float:
    if not np.isfinite(recovered) or truth == 0:
        return float("nan")
    return 100.0 * (recovered - truth) / truth


def peak_level(size: float, strain: float, wavelength: float = 1.54056) -> dict:
    """Build exact pseudo-Voigt widths from the W-H model and fit them back."""
    centers = [20.0, 30.0, 40.0, 50.0, 60.0, 70.0, 80.0]
    peaks = []
    for center in centers:
        theta = np.deg2rad(center / 2.0)
        beta = 0.9 * wavelength / (size * np.cos(theta)) + 4.0 * strain * np.tan(theta)
        peaks.append(
            PeakFit(
                center=center,
                fwhm=float(np.rad2deg(beta)),
                eta=0.5,
                amplitude=1000.0,
                area=0.0,
            )
        )
    wh = williamson_hall(peaks, wavelength, K=0.9)
    return {
        "true_size_A": size,
        "recovered_size_A": wh.size_A,
        "size_error_percent": rel_error(wh.size_A, size),
        "true_strain": strain,
        "recovered_strain": wh.strain,
        "strain_error_percent": rel_error(wh.strain, strain),
        "r_squared": wh.r_squared,
    }


def pattern_level(size: float, strain: float, seed: int, instrument_w: float) -> dict:
    sim = powder_pattern(
        ceria(5.4110),
        two_theta_range=(15.0, 85.0),
        step=0.02,
        scale=0.002,
        size_A=size,
        strain=strain,
        background=[0, 0, 0, 0, 20.0],
        poisson=True,
        seed=seed,
        u=0.0,
        v=0.0,
        w=instrument_w,
    )
    report = analyze_pattern(
        sim.pattern,
        background="snip",
        snip_iterations=60,
        prominence_sigma=6.0,
        height_sigma=4.0,
        instrument_w=instrument_w,
    )
    wh = report.williamson_hall or {}
    return {
        "true_size_A": size,
        "recovered_size_A": wh.get("size_A", float("nan")),
        "size_error_percent": rel_error(wh.get("size_A", float("nan")), size),
        "true_strain": strain,
        "recovered_strain": wh.get("strain", float("nan")),
        "strain_error_percent": rel_error(wh.get("strain", float("nan")), strain),
        "n_peaks": len(report.peaks),
        "r_squared": wh.get("r_squared", float("nan")),
    }


def main() -> int:
    peak_cases = [peak_level(300.0, 0.0010), peak_level(800.0, 0.0005)]
    pattern_cases = [
        pattern_level(300.0, 0.0010, seed=14, instrument_w=0.006),
        pattern_level(600.0, 0.0006, seed=12, instrument_w=0.006),
    ]

    os.makedirs(os.path.join(ROOT, "reports"), exist_ok=True)
    payload = {
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "peak_level": peak_cases,
        "pattern_level": pattern_cases,
    }
    with open(os.path.join(ROOT, "reports", "selfcheck.json"), "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2)

    lines = [
        "# Self-check report",
        "",
        f"Generated: {payload['generated_utc']}",
        "",
        "## 1. Peak level (mathematics only)",
        "",
        "Pseudo-Voigt peaks whose widths are generated exactly from the",
        "Williamson-Hall model, then fitted back.",
        "",
        "| true D (A) | recovered (A) | err % | true strain | recovered | err % | R^2 |",
        "|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for c in peak_cases:
        lines.append(
            f"| {c['true_size_A']:.0f} | {c['recovered_size_A']:.1f} | "
            f"{c['size_error_percent']:+.1f} | {c['true_strain']:.4f} | "
            f"{c['recovered_strain']:.6f} | {c['strain_error_percent']:+.1f} | "
            f"{c['r_squared']:.4f} |"
        )

    lines += [
        "",
        "## 2. Pattern level (full chain)",
        "",
        "Synthetic CeO2 (Fm-3m, a = 5.4110 A) with Poisson noise, processed",
        "blind through SNIP -> peak search -> pseudo-Voigt -> instrumental",
        "correction -> Williamson-Hall.",
        "",
        "| true D (A) | recovered (A) | err % | true strain | recovered | err % | peaks | R^2 |",
        "|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for c in pattern_cases:
        lines.append(
            f"| {c['true_size_A']:.0f} | {c['recovered_size_A']:.1f} | "
            f"{c['size_error_percent']:+.1f} | {c['true_strain']:.4f} | "
            f"{c['recovered_strain']:.6f} | {c['strain_error_percent']:+.1f} | "
            f"{c['n_peaks']} | {c['r_squared']:.2f} |"
        )

    lines += [
        "",
        "## 3. Limitations (stated deliberately)",
        "",
        "* For very large crystallites (D > ~1 um) the sample broadening falls",
        "  below the instrumental width and a line-broadening analysis cannot",
        "  recover D; use Rietveld refinement instead.",
        "* For heavily overlapping peaks (FWHM comparable to the peak spacing)",
        "  a single-peak fit is ill-conditioned and W-H becomes unreliable;",
        "  the toolkit's Rietveld path is the correct tool there.",
        "* The K-alpha2 doublet must be stripped (or modelled) before a",
        "  line-broadening analysis; use ``strip_ka2`` or Rietveld.",
        "",
    ]
    with open(os.path.join(ROOT, "reports", "selfcheck.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))

    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
