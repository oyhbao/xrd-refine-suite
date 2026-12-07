"""Exact-column editing of FullProf ``.pcr`` control files.

FullProf reads its control file with fixed-format Fortran, so every value has
to stay inside the column span it originally occupied.  This module never
rebuilds a line from tokens: it locates each token's character span and
overwrites that span, padding on the left.  A value that does not fit raises
instead of silently shifting the rest of the line.

This is the mechanism the toolkit uses to drive the *real* refinement
software: the physics stays in FullProf, while the parameters are changed
reproducibly and the original template is never touched.
"""

from __future__ import annotations

import os
import re
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Sequence

_TOKEN = re.compile(r"\S+")


class PcrFormatError(ValueError):
    """Raised when a value cannot be written inside its original column span."""


@dataclass
class PcrDocument:
    """A loaded ``.pcr`` that can be edited in place at exact columns."""

    lines: List[str]
    source: Optional[Path] = None

    # ------------------------------------------------------------------
    @classmethod
    def load(cls, path: str | os.PathLike) -> "PcrDocument":
        source = Path(path).resolve()
        with open(source, "rb") as fh:
            raw = fh.read()
        text = raw.decode("utf-8", errors="replace")
        return cls(lines=text.splitlines(), source=source)

    # ------------------------------------------------------------------
    def find_line(self, needle: str, start: int = 0) -> int:
        """Index of the first line containing ``needle`` (case-sensitive)."""
        for index in range(start, len(self.lines)):
            if needle in self.lines[index]:
                return index
        raise LookupError(f"{needle!r} not found in the control file")

    def find_line_regex(self, pattern: str, start: int = 0) -> int:
        compiled = re.compile(pattern)
        for index in range(start, len(self.lines)):
            if compiled.search(self.lines[index]):
                return index
        raise LookupError(f"/{pattern}/ not found in the control file")

    # ------------------------------------------------------------------
    @staticmethod
    def token_spans(line: str) -> List[tuple]:
        return [(m.start(), m.end()) for m in _TOKEN.finditer(line)]

    @staticmethod
    def token_values(line: str) -> List[str]:
        return [m.group(0) for m in _TOKEN.finditer(line)]

    def replace_tokens(self, line_index: int, values: Sequence[float], *, decimals: int = 6) -> str:
        """Replace the leading numeric tokens of a line, preserving columns."""
        line = self.lines[line_index]
        spans = self.token_spans(line)
        if len(values) > len(spans):
            raise PcrFormatError(
                f"line {line_index + 1} has {len(spans)} tokens but {len(values)} values were given"
            )
        chars = list(line)
        for (start, end), value in zip(spans, values):
            text = f"{float(value):.{decimals}f}"
            width = end - start
            if len(text) > width:
                raise PcrFormatError(
                    f"line {line_index + 1}: value {text!r} needs {len(text)} columns "
                    f"but only {width} are available"
                )
            chars[start:end] = list(text.rjust(width))
        updated = "".join(chars)
        self.lines[line_index] = updated
        return updated

    def replace_token_text(self, line_index: int, token_index: int, text: str) -> str:
        line = self.lines[line_index]
        spans = self.token_spans(line)
        start, end = spans[token_index]
        width = end - start
        if len(text) > width:
            raise PcrFormatError(
                f"line {line_index + 1}: {text!r} does not fit in {width} columns"
            )
        chars = list(line)
        chars[start:end] = list(text.rjust(width))
        updated = "".join(chars)
        self.lines[line_index] = updated
        return updated

    # ------------------------------------------------------------------
    def cell_line_index(self) -> int:
        return self.find_line_regex(r"a\s+b\s+c\s+alpha")

    def get_cell(self) -> dict:
        index = self.cell_line_index()
        tokens = self.token_values(self.lines[index + 1])
        names = ("a", "b", "c", "alpha", "beta", "gamma")
        return {name: float(token) for name, token in zip(names, tokens)}

    def set_cell(
        self,
        *,
        a: Optional[float] = None,
        b: Optional[float] = None,
        c: Optional[float] = None,
        alpha: Optional[float] = None,
        beta: Optional[float] = None,
        gamma: Optional[float] = None,
    ) -> dict:
        index = self.cell_line_index() + 1
        current = self.get_cell()
        values = [
            current["a"] if a is None else a,
            current["b"] if b is None else b,
            current["c"] if c is None else c,
            current["alpha"] if alpha is None else alpha,
            current["beta"] if beta is None else beta,
            current["gamma"] if gamma is None else gamma,
        ]
        self.replace_tokens(index, values)
        return self.get_cell()

    # ------------------------------------------------------------------
    def set_zero(self, value: float) -> None:
        index = self.find_line_regex(r"Zero\s+Code")
        self.replace_tokens(index + 1, [value], decimals=5)

    def set_wavelengths(self, lambda1: float, lambda2: float, ratio: float) -> None:
        index = self.find_line_regex(r"Lambda1\s+Lambda2")
        self.replace_tokens(index + 1, [lambda1, lambda2, ratio], decimals=6)

    def set_ncy(self, ncy: int) -> None:
        index = self.find_line_regex(r"NCY\s+Eps") + 1
        line = self.lines[index]
        spans = self.token_spans(line)
        start, end = spans[0]
        text = str(int(ncy))
        if len(text) <= end - start:
            self.replace_token_text(index, 0, text)
        else:
            # The NCY block is read list-directed, so widening the first field
            # is safe; the remaining fields keep their order.
            self.lines[index] = line[:start] + text + line[end:]

    # ------------------------------------------------------------------
    def write(self, path: str | os.PathLike) -> Path:
        """Write the edited document to ``path`` (never back to the template)."""
        target = Path(path)
        if self.source is not None and target.resolve() == self.source:
            raise PcrFormatError(
                "refusing to overwrite the control-file template; write to a staging copy"
            )
        target.parent.mkdir(parents=True, exist_ok=True)
        with open(target, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("\n".join(self.lines) + "\n")
        return target

    def stage_copy(self, workdir: str | os.PathLike, name: Optional[str] = None) -> Path:
        """Copy the original template into ``workdir`` under ``name``."""
        if self.source is None:
            raise ValueError("this document has no source file to copy")
        target = Path(workdir) / (name or self.source.name)
        if target.resolve() == self.source:
            raise PcrFormatError("staging target is the template itself")
        shutil.copy2(self.source, target)
        return target
