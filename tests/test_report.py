"""Report helpers: weighted Rwp from .sum and the three-panel figure."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from xrdrefine.report import sum_summary, three_panel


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
    assert summary["bragg_R"] == pytest.approx([27.9, 14.6])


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
