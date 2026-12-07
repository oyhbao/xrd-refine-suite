"""Bruker binary formats.

Bruker's ``.raw`` (v3/v4) and ``.brml`` containers are proprietary binary
formats.  Rather than ship a half-verified parser that could silently
mis-read a pattern, this module fails loudly and tells the user exactly how
to export interoperable text from the instrument software.  The rest of the
toolkit then handles the text transparently.
"""

from __future__ import annotations

import os

_GUIDANCE = (
    "Bruker {ext} files are not parsed natively because the container layout is "
    "proprietary and cannot be validated without a reference file. Export the "
    "scan from the instrument software as a two- or three-column text file "
    "(.xy/.csv/.txt) or as .xrdml, then call xrdrefine.io.load_pattern(). "
    "This keeps every published number traceable to a readable input."
)


def load_brml(path: str):
    if not os.path.isfile(path):
        raise FileNotFoundError(path)
    raise NotImplementedError(_GUIDANCE.format(ext=".brml"))


def load_raw(path: str):
    if not os.path.isfile(path):
        raise FileNotFoundError(path)
    raise NotImplementedError(_GUIDANCE.format(ext=".raw"))
