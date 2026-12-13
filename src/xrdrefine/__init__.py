"""xrdrefine -- reproducible, publication-grade XRD refinement.

The package is organised around a small number of explicit objects:

``Pattern``
    a scan axis plus counts (and optional uncertainties);
``preprocess``
    background subtraction, K-alpha2 stripping, smoothing;
``peaks``
    peak search and pseudo-Voigt profile fitting with e.s.d.;
``size_strain``
    Scherrer, Williamson-Hall and Caglioti analysis;
``lattice``
    cell-parameter refinement;
``rietveld``
    FullProf control-file handling, execution and ``.sum`` parsing;
``simulate``
    an independent forward model used for validation;
``provenance``
    hashed manifests and auto-generated reproduction scripts.

Typical use::

    from xrdrefine import load_pattern, analyze_pattern

    pattern = load_pattern("sample.xy")
    report = analyze_pattern(pattern, background="snip")

"""

from ._version import __version__
from .io import load_pattern, load_xy, read_prf
from .lattice import Cell, d_spacing, refine_cell, two_theta_from_hkl
from .pattern import CU_KA1, CU_KA2, Pattern
from .pcref import PcrDocument
from .peaks import PeakFit, find_peaks, fit_all_peaks, fit_peak, pseudo_voigt
from .pipeline import JointResult, run_joint_workflow
from .preprocess import polynomial_background, remove_background, snip_background, strip_ka2
from .report import deconvolve, region_residuals, sum_summary, three_panel, write_components
from .size_strain import caglioti_fit, scherrer_size, williamson_hall
from .vault import DataVault, VaultViolation
from .workflow import AnalysisReport, analyze_pattern

__all__ = [
    "CU_KA1",
    "CU_KA2",
    "AnalysisReport",
    "Cell",
    "DataVault",
    "JointResult",
    "Pattern",
    "PcrDocument",
    "PeakFit",
    "VaultViolation",
    "__version__",
    "analyze_pattern",
    "caglioti_fit",
    "d_spacing",
    "deconvolve",
    "find_peaks",
    "fit_all_peaks",
    "fit_peak",
    "load_pattern",
    "load_xy",
    "polynomial_background",
    "pseudo_voigt",
    "read_prf",
    "refine_cell",
    "region_residuals",
    "remove_background",
    "run_joint_workflow",
    "scherrer_size",
    "snip_background",
    "strip_ka2",
    "sum_summary",
    "three_panel",
    "two_theta_from_hkl",
    "williamson_hall",
    "write_components",
]
