# Changelog

All notable changes are documented here.  The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [0.2.0] — 2026-12-07

### Changed — the architecture now follows the laboratory reality

Refinement is no longer re-implemented in Python.  The package is a
**conductor** for the three programs that already do the physics.

- Added `xrdrefine.vault`: SHA-256 registry, read-only staging, write guard
  and before/after verification.  A workflow that would touch a raw file now
  raises `VaultViolation`.
- Added `xrdrefine.pcref`: exact-column editing of FullProf `.pcr` files.
  Values that do not fit their original column span raise instead of shifting
  the file, and the template itself can never be overwritten.
- Added `xrdrefine.engines.fullprof`: stage a known-good control file, run
  `fp2k.exe`, parse `.sum`/`.prf`.
- Added `xrdrefine.engines.jade`: Jade-safe input writer, operator launch,
  peak-table import and the verified menu-by-menu procedure.  The missing
  COM interface is documented rather than worked around.
- Added `xrdrefine.engines.origin`: Origin COM automation for the
  observed/calculated/difference figure, with an explicit ASCII + LabTalk
  fallback that is never described as an automated figure.
- Added `xrdrefine.pipeline.run_joint_workflow`: vault → Jade → FullProf →
  Origin, with a joint manifest and a mandatory integrity check.
- Added `xrdrefine.update`: release check, documented update plan, optional
  execution.
- CLI: `xrdrefine joint`, `xrdrefine update`.
- FullProf success is now judged by parsed reliability factors plus the
  absence of hard errors; statistical warnings are reported separately.

### Validation

- Joint workflow exercised on FullProf's own LaB6 lab-X-ray example
  (Rwp ≈ 21.4 %), with the vault proving the source file is byte-identical.
- 52 tests, including vault tampering, PCR column preservation and the joint
  pipeline.

## [0.1.0] — 2026-12-07

### Added

- Pattern container, tolerant readers (text, FullProf `.dat`/`.prf`,
  PANalytical `.xrdml`, Rigaku `.ras`), SNIP/polynomial backgrounds,
  Rackinger K-alpha2 stripping.
- Noise-aware peak search and pseudo-Voigt fitting with e.s.d.
- Scherrer, Williamson-Hall and Caglioti analyses.
- Cell refinement for all seven crystal systems.
- Embedded spglib-derived symmetry database (35 settings) with closure and
  Wyckoff checks; embedded Waasmaier-Kirfel form factors validated by
  `f0(0) = Z`.
- Forward diffraction model for validation.
- FullProf control-file writer, runner and `.sum` parser.
- Origin-ready export, publication figures, provenance manifests, CLI.
- 41 tests and a ground-truth self-check benchmark.

### Known limitations

- Bruker `.raw`/`.brml` are not parsed natively (deliberate).
- Line-broadening cross-checks are unreliable above ~1 µm or for heavily
  overlapping peaks; use Rietveld there.
