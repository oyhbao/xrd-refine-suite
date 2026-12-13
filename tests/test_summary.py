"""The .sum has two R-factor blocks; the conventional one must win."""

from __future__ import annotations

from pathlib import Path

import pytest

from xrdrefine.rietveld.summary import parse_sum


# FullProf prints the conventional full-pattern block first, then the subset of
# points carrying Bragg contributions.  The conventional value is the Rwp that
# is quoted in a paper.
SAMPLE_SUM = """\
 =>  R-factors (not corrected for background) for Pattern:  1
 => Rp:  22.5     Rwp:  30.4     Rexp:   29.97 Chi2:  1.03      L.S. refinement
 => Conventional Rietveld R-factors for Pattern:  1
 => Rp:  38.5     Rwp:  43.1     Rexp:   42.42 Chi2:  1.03

 ==> RELIABILITY FACTORS FOR POINTS WITH BRAGG CONTRIBUTIONS FOR PATTERN:  1

 => N-P+C:  2648
 =>  R-factors (not corrected for background) for Pattern:  1
 => Rp:  22.2     Rwp:  30.1     Rexp:   28.87 Chi2:  1.08      L.S. refinement
 => Conventional Rietveld R-factors for Pattern:  1
 => Rp:  36.6     Rwp:  41.8     Rexp:   40.15 Chi2:  1.08
"""


def test_conventional_rwp_is_the_primary_value(tmp_path):
    path = tmp_path / "sample.sum"
    path.write_text(SAMPLE_SUM, encoding="utf-8")
    result = parse_sum(str(path))
    assert result.rwp == pytest.approx(30.4)
    assert result.chi2 == pytest.approx(1.03)
    assert result.rwp_bragg == pytest.approx(30.1)
    assert result.chi2_bragg == pytest.approx(1.08)


def test_single_block_sum_still_parses(tmp_path):
    path = tmp_path / "single.sum"
    path.write_text(
        " => Rp:  20.0     Rwp:  25.0     Rexp:   24.0 Chi2:  1.10\n",
        encoding="utf-8",
    )
    result = parse_sum(str(path))
    assert result.rwp == pytest.approx(25.0)
    assert result.rp == pytest.approx(20.0)
