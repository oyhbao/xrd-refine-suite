# Changelog

All notable changes to this project are documented here.  The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [0.1.0] — 2026-12-07

### Added

- `Pattern` data container with Bragg helpers, noise estimation and
  duplicate-angle merging.
- Format-tolerant readers for two/three-column text (including decimal-comma
  exports), FullProf `.dat` and `.prf`, PANalytical `.xrdml` and Rigaku
  `.ras`.
- SNIP and iterative-polynomial backgrounds, Rachinger K-alpha2 stripping,
  Savitzky-Golay smoothing.
- Noise-aware peak search and bounded pseudo-Voigt fitting with analytic
  covariance-based e.s.d.
- Scherrer, Williamson-Hall and Caglioti analyses, with explicit
  instrumental-broadening correction.
- Cell-parameter refinement for all seven crystal systems.
- Embedded, spglib-derived symmetry database (35 settings) with closure and
  Wyckoff-multiplicity verification.
- Embedded Waasmaier-Kirfel X-ray form factors validated by `f0(0) = Z`.
- Forward diffraction model (structure → pattern) for validation.
- FullProf control-file rendering, subprocess runner and `.sum` parser.
- Origin-ready ASCII export and LabTalk script generation.
- Publication-style Rietveld figures and pattern plots.
- SHA-256 provenance manifests and auto-generated reproduction scripts.
- CLI: `info`, `analyze`, `plot`, `refine`, `verify`.
- Self-check benchmark with peak-level and pattern-level ground-truth
  recovery, plus an explicit limitations section.
- 41 unit/integration tests.

### Known limitations

- Bruker `.raw`/`.brml` are not parsed natively (documented, deliberate).
- The `.pcr` writer is verified to run and to refine scale, background,
  cell and profile parameters, but complex multi-phase anisotropic schedules
  still benefit from a hand-tuned control file.
- Line-broadening analysis is unreliable for crystallites above ~1 µm or for
  heavily overlapping peaks; use the Rietveld path there.
