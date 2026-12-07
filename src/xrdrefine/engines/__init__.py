"""Bridges to the three desktop programs.

The division of labour is deliberate and strict:

* **FullProf** performs every crystallographic calculation.  The Python layer
  only prepares a staged control file, invokes ``fp2k.exe`` and parses the
  ``.sum`` / ``.prf`` it produces.
* **Jade** is a closed, GUI-only VB6 program with no COM interface.  It is
  bridged through files (a Jade-safe pattern, its exported peak tables) and an
  explicit, documented procedure.  Nothing in this package pretends to
  re-implement Jade's proprietary algorithms.
* **Origin** is automated through its COM interface when available, with a
  text + LabTalk fallback so a figure can always be produced.
"""

from . import fullprof, jade, origin

__all__ = ["fullprof", "jade", "origin"]
