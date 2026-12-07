"""PANalytical ``.xrdml`` reader (XML, namespace tolerant)."""

from __future__ import annotations

import os
import xml.etree.ElementTree as ET
from typing import List, Optional

import numpy as np

from ..pattern import CU_KA1, Pattern


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _findall(root: ET.Element, name: str) -> List[ET.Element]:
    return [el for el in root.iter() if _local(el.tag) == name]


def _first(root: ET.Element, name: str) -> Optional[ET.Element]:
    for el in root.iter():
        if _local(el.tag) == name:
            return el
    return None


def _text_of(el: Optional[ET.Element]) -> Optional[str]:
    if el is None or el.text is None:
        return None
    return el.text.strip()


def load_xrdml(path: str) -> Pattern:
    """Load a PANalytical ``.xrdml`` measurement.

    Supports both explicit ``<position>`` lists and the compact
    ``<startPosition>/<endPosition>/<commonStepSize>`` form, and picks the
    ``2Theta`` scan axis when several are present.
    """
    if not os.path.isfile(path):
        raise FileNotFoundError(path)
    root = ET.parse(path).getroot()

    # --- wavelength -------------------------------------------------
    wavelength = CU_KA1
    for el in root.iter():
        if _local(el.tag) == "usedWavelength":
            for child in el:
                if _local(child.tag).lower().startswith("kalpha1") and child.text:
                    try:
                        wavelength = float(child.text)
                    except ValueError:
                        pass

    # --- scan axis --------------------------------------------------
    scan_axis = None
    for el in _findall(root, "scan"):
        pos = _first(el, "positions")
        axis = (pos.attrib.get("axis", "") if pos is not None else "").lower()
        if "2theta" in axis or "theta" in axis:
            scan_axis = el
            break
    if scan_axis is None:
        raise ValueError(f"{path}: no 2Theta scan found in the .xrdml file")

    positions_el = _first(scan_axis, "positions")
    intensities_el = None
    for name in ("intensities", "counts", "cps"):
        intensities_el = _first(scan_axis, name)
        if intensities_el is not None:
            break
    if positions_el is None or intensities_el is None:
        raise ValueError(f"{path}: malformed .xrdml scan (positions or intensities missing)")

    units = positions_el.attrib.get("unit", "deg")
    start = _text_of(_first(positions_el, "startPosition"))
    end = _text_of(_first(positions_el, "endPosition"))
    step = _text_of(_first(positions_el, "commonStepSize"))

    if start is not None and end is not None and step is not None:
        a, b, c = float(start), float(end), float(step)
        n = int(round((b - a) / c)) + 1 if c > 0 else 0
        if n <= 0:
            raise ValueError(f"{path}: non-positive scan step in .xrdml")
        x = a + c * np.arange(n, dtype=float)
    else:
        values = [
            float(el.text)
            for el in positions_el
            if _local(el.tag) == "position" and el.text
        ]
        if not values:
            raise ValueError(f"{path}: empty .xrdml position list")
        x = np.asarray(values, dtype=float)

    children = [el for el in list(intensities_el) if el.text and el.text.strip()]
    if children:
        y = np.asarray([float(el.text) for el in children], dtype=float)
    else:
        # Some writers put a single per-step count directly in the element.
        tokens = (intensities_el.text or "").replace(",", " ").split()
        y = np.asarray([float(t) for t in tokens], dtype=float)

    if y.size != x.size:
        raise ValueError(f"{path}: {x.size} positions but {y.size} intensities")

    if units.lower().startswith("rad"):
        x = np.rad2deg(x)

    return Pattern(
        x,
        y,
        None,
        {
            "source": os.path.abspath(path),
            "format": "xrdml",
            "x_kind": "2theta",
            "wavelength": wavelength,
        },
    )
