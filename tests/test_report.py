"""Report helpers: weighted Rwp, region comparison, deconvolution, figures."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from xrdrefine.io.jade import write_jade_classic
from xrdrefine.pattern import Pattern
from xrdrefine.report import (
    deconvolve,
    region_residuals,
    sum_summary,
    three_panel,
    write_components,
)


SAMPLE_SUM = """\
 =>  R-factors (not corrected for background) for Pattern:  1
 => Rp:  22.5     Rwp:  30.4     Rexp:   29.98 Chi2:  1.03      L.S. refinement
 => Conventional Rietveld R-factors for Pattern:  1
 => Rp:  38.5     Rwp:  43.1     Rexp:   42.44 Chi2:  1.03
 => Bragg R-factor:   27.9       Vol:  382.323( 0.000)  Fract(%):   35.47( 0.94)
 => Bragg R-factor:   14.6       Vol:   63.581( 0.000)  Fract(%):   64.53( 1.24)
"""


def test_sum_summary_reads_weighted_rwp_and_fractions(tmp_path):
    path = tmp_path / "sample.sum"
    path.write_text(SAMPLE_SUM, encoding="utf-8")
    summary = sum_summary(str(path))
    assert summary["Rwp"] == pytest.approx(30.4)
    assert summary["Chi2"] == pytest.approx(1.03)
    assert summary["fractions"] == pytest.approx([35.47, 64.53])
    assert summary["fraction_esd"] == pytest.approx([0.94, 1.24])
    assert summary["bragg_R"] == pytest.approx([27.9, 14.6])


def test_sum_summary_ignores_weighted_average(tmp_path):
    path = tmp_path / "sample.sum"
    path.write_text(
        SAMPLE_SUM + " Weighted Average Bragg R-factor:    21.00\n",
        encoding="utf-8",
    )
    summary = sum_summary(str(path))
    assert len(summary["fractions"]) == 2
    assert summary["bragg_R"] == pytest.approx([27.9, 14.6])


def test_region_residuals_ranks_regions(tmp_path):
    x = np.linspace(20, 70, 2000)
    o = np.exp(-((x - 32.0) ** 2) / 0.02) * 400 + 10
    c = o.copy()
    c[(x > 38) & (x < 40)] *= 0.5
    stats = region_residuals(x, o, c, regions={"main": (30.5, 32.5), "weak": (38.0, 40.0)})
    assert stats["main"]["rwp_unweighted"] < 1.0
    assert stats["weak"]["rwp_unweighted"] > 10.0
    assert stats["weak"]["max_abs_residual"] > 1.0


def test_deconvolve_recovers_two_components():
    x = np.linspace(30.5, 32.5, 400)
    y = (
        300 * np.exp(-4 * np.log(2) * ((x - 31.45) / 0.25) ** 2)
        + 90 * np.exp(-4 * np.log(2) * ((x - 31.9) / 0.25) ** 2)
        + 5
        + np.random.default_rng(0).normal(0, 1.0, x.size)
    )
    result = deconvolve(x, y, n_peaks=2, window=(30.5, 32.5))
    centers = sorted(c.center for c in result.components)
    assert centers[0] == pytest.approx(31.45, abs=0.03)
    assert centers[1] == pytest.approx(31.90, abs=0.03)
    assert result.rwp < 5.0
    assert abs(sum(c.area_percent for c in result.components) - 100.0) < 1e-6


def test_write_components(tmp_path):
    x = np.linspace(30.5, 32.5, 300)
    y = 200 * np.exp(-4 * np.log(2) * ((x - 31.5) / 0.3) ** 2) + 3
    result = deconvolve(x, y, n_peaks=1, window=(30.5, 32.5))
    out = write_components(str(tmp_path / "comp.csv"), result)
    text = Path(out).read_text(encoding="utf-8")
    assert "center_deg" in text
    assert text.count("\n") >= 2


def test_jade_classic_layout(tmp_path):
    x = np.arange(10.0, 80.0, 0.02)
    y = np.linspace(100, 200, x.size)
    pattern = Pattern(two_theta=x, intensity=y)
    out = write_jade_classic(pattern, str(tmp_path / "classic.txt"), title="BFO-BT")
    lines = Path(out).read_text(encoding="ascii").splitlines()
    assert lines[0] == "BFO-BT"
    assert lines[1].split()[0] == "10.0000"
    assert len(lines) == x.size + 2


def test_three_panel_writes_png(tmp_path):
    x = np.linspace(20, 70, 2000)
    o = np.exp(-((x - 32.0) ** 2) / 0.02) * 400 + 10
    c = o * 0.95
    out = tmp_path / "fig.png"
    result = three_panel(
        x,
        o,
        c,
        bragg={"R3C": [22.3, 31.6, 39.0], "PM3M": [22.1, 31.5, 38.8]},
        rwp=30.4,
        out=str(out),
        title="(a) R3C + PM3M",
    )
    assert Path(result).is_file()
    assert Path(result).stat().st_size > 1000
