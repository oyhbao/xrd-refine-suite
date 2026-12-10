"""Reproducible staged refinement for a two-phase FullProf control file.

Usage::

    python staged_refine.py BASE.pcr DATA.dat WORKDIR

The script releases parameters in the order used in the group's manual
workflow and records the weighted Rwp after each stage:

1. zero + background;
2. cell parameters (all phases);
3. shared U/V/W profile (Caglioti);
4. Asy1 asymmetry;
5. atomic Biso.

Every stage writes a self-contained ``sample.pcr`` / ``sample.dat`` pair in
its own directory, so any stage can be re-run or inspected independently.
The Rwp values are read from FullProf's ``.sum`` (weighted), never recomputed.
"""

from __future__ import annotations

import os
import re
import shutil
import sys
import tempfile

from xrdrefine.pcref import PcrDocument
from xrdrefine.rietveld.runner import FullProfRunner


def _setc(doc: PcrDocument, line: int, token: int, value: int) -> None:
    spans = doc.token_spans(doc.lines[line])
    start, end = spans[token]
    doc.replace_token_text(line, token, str(value)[: end - start])


class Coder:
    def __init__(self) -> None:
        self.next = 11

    def __call__(self) -> int:
        value = self.next
        self.next += 1
        return value


def stage_background(doc: PcrDocument, coder: Coder) -> None:
    index = doc.find_line_regex(r"Zero\s+Code")
    _setc(doc, index + 1, 1, coder())
    bg = doc.find_line_regex(r"Background coefficients")
    for k in range(6):
        _setc(doc, bg + 2, k, coder())


def stage_cells(doc: PcrDocument, coder: Coder) -> None:
    for block in [i for i, l in enumerate(doc.lines) if "Profile Parameters" in l]:
        for j in range(block, block + 30):
            if "a          b         c" in doc.lines[j]:
                for k in range(3):
                    _setc(doc, j + 2, k, coder())
                break


def stage_profile(doc: PcrDocument, coder: Coder) -> None:
    shared = None
    for block in [i for i, l in enumerate(doc.lines) if "Profile Parameters" in l]:
        for j in range(block, block + 30):
            if "U         V          W" in doc.lines[j]:
                if shared is None:
                    shared = [coder(), coder(), coder()]
                for k in range(3):
                    _setc(doc, j + 2, k, shared[k])
                break


def stage_asymmetry(doc: PcrDocument, coder: Coder) -> None:
    for block in [i for i, l in enumerate(doc.lines) if "Profile Parameters" in l]:
        for j in range(block, block + 30):
            if "Pref1" in doc.lines[j]:
                _setc(doc, j + 2, 2, coder())
                break


def stage_biso(doc: PcrDocument, coder: Coder) -> None:
    labels = re.compile(r"^\s*(BI|FE|O1|Ba1|Ti1)\s+")
    for i, line in enumerate(doc.lines):
        if labels.match(line):
            _setc(doc, i + 1, 3, coder())


STAGES = [
    ("s1_background", stage_background),
    ("s2_cells", stage_cells),
    ("s3_profile", stage_profile),
    ("s4_asymmetry", stage_asymmetry),
    ("s5_biso", stage_biso),
]


def run(base_pcr: str, data: str, workdir: str, ncy: int = 30) -> None:
    os.makedirs(workdir, exist_ok=True)
    current = base_pcr
    for name, edit in STAGES:
        stage_dir = os.path.join(workdir, name)
        os.makedirs(stage_dir, exist_ok=True)
        doc = PcrDocument.load(current)
        edit(doc, Coder())
        doc.set_ncy(ncy)
        pcr = os.path.join(stage_dir, "sample.pcr")
        doc.write(pcr)
        shutil.copy2(data, os.path.join(stage_dir, "sample.dat"))
        result = FullProfRunner(timeout=1800).run(pcr, workdir=stage_dir)
        r = result.result
        print(f"{name}: success={result.success} Rwp={r.rwp if r else None}")
        current = pcr


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    run(sys.argv[1], sys.argv[2], sys.argv[3])
