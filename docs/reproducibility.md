# Reproducibility model

"Reproducible" here means something concrete: a reader can take the archive,
re-run the computation, and obtain byte-identical scientific outputs (up to
floating-point formatting) or a clear explanation of why not.

## What is recorded

`xrdrefine.provenance.Manifest` writes a JSON document with:

| Field | Content |
|---|---|
| `inputs` | absolute path, byte size and SHA-256 of every input file |
| `environment` | Python, platform, xrdrefine, numpy, scipy, matplotlib versions |
| `environment.fullprof` | executable path and SHA-256 |
| `parameters` | every numeric/string choice made by the analysis |
| `outputs` | SHA-256 of every produced artefact |
| `created_utc` | UTC timestamp of the run |

## What is guaranteed

* The same input bytes and the same parameter dictionary produce the same
  result on the same environment.
* Deterministic operations never depend on wall-clock time or unseeded RNG.
  The simulator's Poisson noise uses an explicit `seed`.
* A changed input is detected: `xrdrefine verify manifest.json` returns a
  non-zero exit code.

## What is *not* guaranteed

* Bit-identical output across different BLAS/LAPACK builds or CPU
  architectures (floating-point reduction order can differ in the last bits).
* Identical behaviour after a FullProf upgrade; that is why the binary hash
  is recorded.
* Reproducibility of a GUI step that was performed by hand.  If a number came
  from Jade's GUI, the manifest should say so explicitly rather than pretend
  it was computed.

## Archive recipe

```
study/
├── data/            raw patterns (unchanged)
├── scripts/         analysis script(s)
├── manifest.json    provenance record
├── reproduce.py     auto-generated hash checker
├── figures/         publication figures
└── README.md        what was done, in prose
```

## Reproducing on another machine

```bash
python -m pip install xrdrefine==0.1.0
python reproduce.py            # verifies inputs
python scripts/analyse.py      # re-runs, writes manifest.new.json
```

Compare `manifest.json` and `manifest.new.json`; the `outputs` hashes should
match for deterministic stages.
