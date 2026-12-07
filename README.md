# xrdrefine

**Reproducible, publication-grade XRD refinement — the missing glue between MDI Jade, FullProf and Origin.**

[![tests](https://github.com/oyhbao/xrd-refine-suite/actions/workflows/ci.yml/badge.svg)](https://github.com/oyhbao/xrd-refine-suite/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.9%2B-blue.svg)](https://www.python.org)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

Laboratory XRD refinement usually lives in three disconnected GUIs: **Jade**
for background/peaks/phase search, **FullProf** for Rietveld, **Origin** for
the figure.  The numbers are real, but the path that produced them is
implicit and therefore hard to defend in a referee report.

`xrdrefine` makes that path explicit:

* every step is a named function with explicit parameters;
* every output carries its uncertainty;
* every run can emit a SHA-256 provenance manifest plus a reproduction
  script;
* figures are generated at publication resolution with the observed /
  calculated / difference convention reviewers expect.

---

## What it does

| Capability | Module | Status |
|---|---|---|
| Read Bruker/Rigaku/PANalytical/FullProf/text patterns | `xrdrefine.io` | stable (text, `.xrdml`, `.ras`, FullProf `.dat`/`.prf`) |
| SNIP & polynomial background, K-alpha2 stripping, smoothing | `xrdrefine.preprocess` | stable |
| Noise-aware peak search | `xrdrefine.peaks` | stable |
| Pseudo-Voigt fitting with e.s.d. | `xrdrefine.peaks` | stable |
| Scherrer / Williamson-Hall / Caglioti | `xrdrefine.size_strain` | stable |
| Cell refinement from indexed peaks | `xrdrefine.lattice` | stable |
| FullProf control files, execution, `.sum` parsing | `xrdrefine.rietveld` | stable runner & parser; `.pcr` writer verified to run |
| Forward model (structure → pattern) | `xrdrefine.simulate` | stable for validation |
| Publication figures | `xrdrefine.plotting` | stable |
| Origin-ready export + LabTalk script | `xrdrefine.export` | stable |
| Provenance manifest + reproduction script | `xrdrefine.provenance` | stable |

Bruker `.raw` / `.brml` are **not** parsed natively: the containers are
proprietary and could not be validated against a reference file, so the
library fails loudly and tells you to export text or `.xrdml` instead.  A
half-verified binary parser would be worse than none.

---

## Install

```bash
git clone https://github.com/oyhbao/xrd-refine-suite.git
cd xrd-refine-suite
python -m pip install -e ".[dev]"
```

FullProf is optional; the Rietveld runner finds `fp2k.exe` automatically or
accepts an explicit path (`FULLPROF_EXE`).

---

## Quick start

```python
from xrdrefine import load_pattern, analyze_pattern

pattern = load_pattern("BFO_H1.dat.dat")
report = analyze_pattern(
    pattern,
    background="snip",
    instrument_u=0.008, instrument_v=-0.004, instrument_w=0.006,
)

print(report.williamson_hall["size_A"], report.williamson_hall["strain"])
```

Run a FullProf control file and parse the result:

```python
from xrdrefine.rietveld import FullProfRunner

run = FullProfRunner().run("BFO_H1.pcr", workdir=".")
print(run.result.rwp, run.result.cells)
```

Command line:

```bash
xrdrefine info  BFO_H1.dat.dat
xrdrefine analyze BFO_H1.dat.dat -o report.json
xrdrefine plot  BFO_H1.prf -o figure.png
xrdrefine refine BFO_H1.pcr --workdir .
```

---

## The Jade → FullProf → Origin workflow, made auditable

The repository ships a step-by-step SOP in
[`docs/workflow-jade-fullprof-origin.md`](docs/workflow-jade-fullprof-origin.md)
and a Chinese version in [`docs/sop-zh.md`](docs/sop-zh.md).  The mapping is:

| Manual step | GUI | Reproducible replacement |
|---|---|---|
| Background | Jade `Fit Background` | `preprocess.snip_background` / `polynomial_background` |
| Peak search | Jade `Find Peaks` | `peaks.find_peaks` (noise-aware) |
| Profile fit | Jade `Fit Peak Profile` | `peaks.fit_peak` (with e.s.d.) |
| Size & strain | Jade `Size & Strain Plot` | `size_strain.williamson_hall` |
| Rietveld | FullProf GUI | `rietveld.FullProfRunner` + `.sum` parser |
| Final figure | Origin | `plotting.plot_rietveld` or `export.write_rietveld_for_origin` |

Jade's Plus modules (WPF refinement, cell refinement, Easy Quant) are
licence-gated; `xrdrefine` replaces those specific calculations rather than
trying to drive the GUI.

---

## Validation

`python benchmarks/run_selfcheck.py` writes
[`reports/selfcheck.md`](reports/selfcheck.md).  Representative results:

| Level | true D | recovered D | err | true strain | recovered | err |
|---|---:|---:|---:|---:|---:|---:|
| peak | 300 Å | 300.0 Å | 0.0 % | 0.0010 | 0.001000 | 0.0 % |
| pattern | 300 Å | 300.4 Å | +0.1 % | 0.0010 | 0.001000 | 0.0 % |
| pattern | 600 Å | 575.9 Å | −4.0 % | 0.0006 | 0.000513 | −14.5 % |

The limitations are stated in the report rather than hidden: very large
crystallites and heavily overlapping peaks must go through Rietveld, not
line-broadening analysis.

`tests/` contains 41 unit and integration tests, including a
symmetry-operator closure check for every registered space group and an
`f0(0) = Z` check for every tabulated X-ray form factor.

---

## Reproducibility contract

```python
from xrdrefine.provenance import Manifest

m = Manifest(kind="bfo_williamson_hall", parameters={"background": "snip", "iterations": 60})
m.add_input("BFO_H1.dat.dat")
m.write("manifest.json")
m.reproduce_script(".")
```

The manifest records input hashes, the exact package/numpy/scipy versions,
the FullProf binary hash and all parameters.  `xrdrefine verify
manifest.json` re-checks every input.

---

## Agent skill

`skill/xrd-refinement/SKILL.md` is a DeepSeek Harness skill that makes an
agent follow this workflow automatically whenever a refinement task appears
("精修", Rietveld, FullProf, Jade, cell parameters, crystallite size, Rwp …).
Install it by copying the folder into your skills directory:

```bash
cp -r skill/xrd-refinement ~/.dsh/skills/
```

The skill encodes the hard rules: load the toolkit first, report
uncertainties, respect the validity range of line-broadening analysis, and
emit a reproducibility manifest for anything that goes into a paper.

---

## Citing

If this toolkit contributes to a publication, please cite it via
[`CITATION.cff`](CITATION.cff).  FullProf itself must be cited separately
(Rodríguez-Carvajal, *Physica B* **192**, 55, 1993).

## License

MIT.  See [LICENSE](LICENSE).
