"""Core unit tests: data handling, preprocessing, peaks and crystallography."""

from __future__ import annotations

import json
import math
import os

import numpy as np
import pytest

from xrdrefine import symmetry
from xrdrefine import scattering
from xrdrefine.lattice import Cell, d_spacing, refine_cell, two_theta_from_hkl
from xrdrefine.pattern import CU_KA1, Pattern
from xrdrefine.peaks import find_peaks, fit_peak, pseudo_voigt, voigt_area
from xrdrefine.preprocess import polynomial_background, snip_background, strip_ka2
from xrdrefine.size_strain import scherrer_size, williamson_hall
from xrdrefine.simulate import ceria, powder_pattern


# ----------------------------------------------------------------------
# Pattern
# ----------------------------------------------------------------------
def test_pattern_sorts_and_deduplicates():
    x = np.array([30.0, 10.0, 20.0, 20.0])
    y = np.array([3.0, 1.0, 2.0, 4.0])
    pat = Pattern(x, y)
    assert list(pat.two_theta) == [10.0, 20.0, 30.0]
    assert list(pat.intensity) == [1.0, 3.0, 3.0]


def test_pattern_rejects_mismatched_lengths():
    with pytest.raises(ValueError):
        Pattern(np.arange(10.0), np.arange(9.0))


def test_pattern_bragg_round_trip():
    pat = Pattern(np.array([20.0]), np.array([1.0]))
    theta = np.deg2rad(10.0)
    assert pat.d_spacing()[0] == pytest.approx(CU_KA1 / (2 * np.sin(theta)), rel=1e-12)


def test_pattern_subset_and_normalise():
    pat = Pattern(np.linspace(10, 90, 101), np.linspace(1, 101, 101))
    sub = pat.subset(20, 30)
    assert sub.two_theta.min() >= 20 and sub.two_theta.max() <= 30
    norm = pat.normalized("max")
    assert norm.intensity.max() == pytest.approx(1.0)


# ----------------------------------------------------------------------
# IO
# ----------------------------------------------------------------------
def test_load_xy_with_header_and_comments(tmp_path):
    path = tmp_path / "p.xy"
    path.write_text(
        "# comment\n2theta intensity\n10.00 100\n10.02 120\n10.04 130\n", encoding="utf-8"
    )
    from xrdrefine.io import load_xy

    pat = load_xy(str(path))
    assert pat.n_points == 3
    assert pat.two_theta[0] == pytest.approx(10.00)


def test_load_xy_decimal_comma(tmp_path):
    path = tmp_path / "p.csv"
    path.write_text("10,5;100\n10,6;110\n", encoding="utf-8")
    from xrdrefine.io import load_xy

    pat = load_xy(str(path))
    assert pat.two_theta[0] == pytest.approx(10.5)
    assert pat.intensity[0] == pytest.approx(100.0)


def test_load_fullprof_dat_header(tmp_path):
    path = tmp_path / "d.dat"
    path.write_text("10.0\t90.0\n10.02\t54\n10.04\t62\n", encoding="utf-8")
    from xrdrefine.io.text import load_dat

    pat = load_dat(str(path))
    assert pat.n_points == 2
    assert pat.metadata["dat_header_kind"] == "range"


# ----------------------------------------------------------------------
# Preprocessing
# ----------------------------------------------------------------------
def test_snipe_recovers_constant_background():
    y = np.full(400, 50.0)
    y[200] = 5000.0
    bg = snip_background(y, iterations=30)
    # Away from the spike the background must follow the constant level.
    assert np.allclose(bg[:150], 50.0, atol=5.0)
    assert np.allclose(bg[-100:], 50.0, atol=5.0)


def test_polynomial_background_ignores_peak():
    x = np.linspace(10, 90, 800)
    baseline = 10 + 0.01 * (x - 10)
    y = baseline.copy()
    y[400] += 1000.0
    bg = polynomial_background(x, y, order=3, n_iter=20)
    assert abs(bg[400] - baseline[400]) < 5.0


def test_strip_ka2_recovers_pure_ka1_profile():
    # At high angle the K-alpha1 / K-alpha2 separation is large enough to
    # resolve, so the corrected curve can be compared with the pure K-alpha1
    # model rather than with a heuristic threshold.
    x = np.arange(70.0, 110.0, 0.01)
    l1, l2 = 1.54056, 1.54439

    def gauss(center, fwhm, amp):
        t = (x - center) / fwhm
        return amp * np.exp(-4 * np.log(2) * t**2)

    center1 = 90.0
    theta = np.deg2rad(center1 / 2)
    center2 = 2 * np.rad2deg(np.arcsin(l2 / l1 * np.sin(theta)))
    pure_ka1 = gauss(center1, 0.08, 1000.0)
    observed = pure_ka1 + 0.5 * gauss(center2, 0.08, 1000.0)
    corrected = strip_ka2(Pattern(x, observed))
    deviation = np.max(np.abs(corrected.intensity - pure_ka1))
    assert deviation < 0.03 * 1000.0


# ----------------------------------------------------------------------
# Peaks
# ----------------------------------------------------------------------
def test_pseudo_voigt_area_matches_numerical_integral():
    # Integrate far enough that the Lorentzian tails are negligible.
    from scipy.integrate import trapezoid

    x = np.linspace(-200, 200, 400001)
    for eta in (0.0, 0.5, 1.0):
        y = pseudo_voigt(x, 0.0, 0.8, eta, 2.0)
        numeric = trapezoid(y, x)
        analytic = voigt_area(0.8, eta, 2.0)
        assert numeric == pytest.approx(analytic, rel=2e-3)


def test_fit_peak_recovers_known_parameters():
    x = np.arange(20.0, 40.0, 0.01)
    truth = dict(center=30.0, fwhm=0.25, eta=0.4, amplitude=1200.0)
    rng = np.random.default_rng(0)
    y = pseudo_voigt(x, **truth) + rng.normal(0, 2.0, x.size)
    fit = fit_peak(Pattern(x, y), 30.0)
    assert fit.center == pytest.approx(30.0, abs=0.01)
    assert fit.fwhm == pytest.approx(0.25, rel=0.05)
    assert fit.eta == pytest.approx(0.4, abs=0.1)
    assert fit.center_esd > 0


def test_find_peaks_counts_known_lines():
    x = np.arange(20.0, 60.0, 0.02)
    y = np.full_like(x, 30.0)
    for center in (25.0, 35.0, 45.0):
        y += pseudo_voigt(x, center, 0.15, 0.5, 800.0)
    y = np.random.default_rng(1).poisson(y).astype(float)
    indices = find_peaks(Pattern(x, y), prominence_sigma=5.0)
    found = [float(x[i]) for i in indices]
    # Every known line must be detected; noise may add a few extras.
    for center in (25.0, 35.0, 45.0):
        assert any(abs(pos - center) < 0.1 for pos in found), (center, found)


# ----------------------------------------------------------------------
# Size / strain
# ----------------------------------------------------------------------
def test_scherrer_matches_formula():
    size = scherrer_size(0.2, 30.0, CU_KA1, K=0.9)
    beta = np.deg2rad(0.2)
    theta = np.deg2rad(15.0)
    assert size == pytest.approx(0.9 * CU_KA1 / (beta * np.cos(theta)), rel=1e-12)


def test_williamson_hall_recovers_synthetic_size_and_strain():
    from xrdrefine.peaks import PeakFit

    wavelength = CU_KA1
    true_size = 300.0
    true_strain = 0.001
    peaks = []
    for center in (20.0, 30.0, 40.0, 50.0, 60.0, 70.0):
        theta = np.deg2rad(center / 2)
        beta = 0.9 * wavelength / (true_size * np.cos(theta)) + 4 * true_strain * np.tan(theta)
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
    assert wh.size_A == pytest.approx(true_size, rel=0.02)
    assert wh.strain == pytest.approx(true_strain, rel=0.15)


# ----------------------------------------------------------------------
# Lattice
# ----------------------------------------------------------------------
def test_cubic_d_spacing():
    cell = Cell(5.411, 5.411, 5.411)
    assert d_spacing((1, 1, 1), cell) == pytest.approx(5.411 / math.sqrt(3))


def test_refine_cell_recovers_cubic_a():
    true = Cell(5.411, 5.411, 5.411)
    hkls = [(1, 1, 1), (2, 0, 0), (2, 2, 0), (3, 1, 1), (2, 2, 2), (4, 0, 0)]
    two_thetas = [two_theta_from_hkl(h, true, CU_KA1) for h in hkls]
    result = refine_cell(hkls, two_thetas, CU_KA1, system="cubic", initial=Cell(5.5, 5.5, 5.5))
    assert result.cell.a == pytest.approx(5.411, abs=1e-4)
    assert result.rms_two_theta < 1e-6


# ----------------------------------------------------------------------
# Symmetry and scattering
# ----------------------------------------------------------------------
@pytest.mark.parametrize(
    "group,xyz,expected",
    [
        ("F m -3 m", (0, 0, 0), 4),
        ("F m -3 m", (0.25, 0.25, 0.25), 8),
        ("R -3 c", (0, 0, 0.25), 6),
        ("R -3 c", (0.1, 0, 0.25), 18),
        ("P b n m", (0.1, 0.2, 0.25), 4),
        ("P n m a", (0.1, 0.25, 0.2), 4),
        ("P 2_1/c", (0.1, 0.2, 0.3), 4),
        ("F d -3 m", (0, 0, 0), 8),
    ],
)
def test_wyckoff_multiplicities(group, xyz, expected):
    assert symmetry.multiplicity(group, xyz) == expected


@pytest.mark.parametrize(
    "group", ["F m -3 m", "R -3 c", "P b n m", "P n m a", "P 2_1/c", "F d -3 m"]
)
def test_space_group_operators_are_closed(group):
    assert symmetry.is_closed(group)


def test_scattering_factor_at_zero_equals_z():
    for element, z in (("O", 8), ("Si", 14), ("Ce", 58), ("Bi", 83)):
        assert scattering.f0(element, 0.0) == pytest.approx(z, abs=0.05)


# ----------------------------------------------------------------------
# Simulation
# ----------------------------------------------------------------------
def test_ceria_simulation_positions_and_absences():
    result = powder_pattern(ceria(5.4110), two_theta_range=(10, 90), step=0.02, poisson=False)
    by_hkl = {(r.h, r.k, r.l): r for r in result.reflections}
    # 111 is allowed, 110 is forbidden by the F lattice.
    allowed = [r for r in result.reflections if abs(r.two_theta - 28.55) < 0.2]
    assert allowed and abs(allowed[0].two_theta - 28.55) < 0.2
    forbidden = [r for r in result.reflections if abs(r.two_theta - 23.5) < 0.05]
    assert all(r.intensity == 0.0 for r in forbidden)


# ----------------------------------------------------------------------
# Provenance and export
# ----------------------------------------------------------------------
def test_manifest_detects_changed_input(tmp_path):
    from xrdrefine.provenance import Manifest, verify_manifest

    data = tmp_path / "input.xy"
    data.write_text("10 1\n11 2\n", encoding="utf-8")
    manifest = Manifest(kind="test", parameters={"a": 1})
    manifest.add_input(str(data))
    path = manifest.write(str(tmp_path / "manifest.json"))
    assert verify_manifest(path)
    data.write_text("10 1\n11 3\n", encoding="utf-8")
    assert not verify_manifest(path)


def test_origin_export_round_trip(tmp_path):
    from xrdrefine.export import write_origin_ascii

    path = write_origin_ascii(
        str(tmp_path / "o.txt"),
        {"x": [1.0, 2.0, 3.0], "y": [4.0, 5.0, 6.0]},
        title="t",
    )
    text = open(path, encoding="utf-8").read()
    assert "# t" in text
    assert "x\ty" in text


def test_analyze_pattern_on_synthetic(tmp_path):
    from xrdrefine.workflow import analyze_pattern

    result = powder_pattern(
        ceria(), two_theta_range=(20, 80), step=0.02, scale=0.002, background=[0, 0, 0, 0, 20], seed=3
    )
    report = analyze_pattern(result.pattern, background="snip", prominence_sigma=4.0)
    assert len(report.peaks) >= 4
    assert report.williamson_hall is not None
    assert report.williamson_hall["size_A"] > 0
