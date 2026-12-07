# Self-check report

Generated: 2026-12-07T06:24:52Z

## 1. Peak level (mathematics only)

Pseudo-Voigt peaks whose widths are generated exactly from the
Williamson-Hall model, then fitted back.

| true D (A) | recovered (A) | err % | true strain | recovered | err % | R^2 |
|---:|---:|---:|---:|---:|---:|---:|
| 300 | 300.0 | -0.0 | 0.0010 | 0.001000 | -0.0 | 1.0000 |
| 800 | 800.0 | -0.0 | 0.0005 | 0.000500 | -0.0 | 1.0000 |

## 2. Pattern level (full chain)

Synthetic CeO2 (Fm-3m, a = 5.4110 A) with Poisson noise, processed
blind through SNIP -> peak search -> pseudo-Voigt -> instrumental
correction -> Williamson-Hall.

| true D (A) | recovered (A) | err % | true strain | recovered | err % | peaks | R^2 |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 300 | 300.4 | +0.1 | 0.0010 | 0.001000 | -0.0 | 7 | 0.99 |
| 600 | 575.9 | -4.0 | 0.0006 | 0.000513 | -14.5 | 8 | 0.87 |

## 3. Limitations (stated deliberately)

* For very large crystallites (D > ~1 um) the sample broadening falls
  below the instrumental width and a line-broadening analysis cannot
  recover D; use Rietveld refinement instead.
* For heavily overlapping peaks (FWHM comparable to the peak spacing)
  a single-peak fit is ill-conditioned and W-H becomes unreliable;
  the toolkit's Rietveld path is the correct tool there.
* The K-alpha2 doublet must be stripped (or modelled) before a
  line-broadening analysis; use ``strip_ka2`` or Rietveld.
