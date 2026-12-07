"""Figure themes.

The default theme is taken from the Rietveld figures in the group's target
journal style (Small 2025, Figure 2c-g):

===========  ==========================================
observed     black open circles
calculated   red line
difference   blue line (displaced below the pattern)
Bragg #1     yellow ticks
Bragg #2     green ticks
===========  ==========================================

The same palette is used by the Origin automation and by the matplotlib
fallback, so a figure looks the same whichever renderer produced it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class Theme:
    name: str
    observed_color: str
    calculated_color: str
    difference_color: str
    bragg_colors: List[str] = field(default_factory=list)
    observed_symbol: int = 2          # Origin: 2 = circle
    observed_symbol_size: int = 3
    observed_open: bool = True
    calculated_width: float = 1.2
    difference_width: float = 1.0

    def bragg_color(self, index: int) -> str:
        if not self.bragg_colors:
            return "#F2C200"
        return self.bragg_colors[index % len(self.bragg_colors)]


#: Palette matched to the published Rietveld figures in the target journal.
PAPER = Theme(
    name="paper-small-2025",
    observed_color="#000000",
    calculated_color="#E00000",
    difference_color="#1F4EBA",
    bragg_colors=["#F2C200", "#2E9E44", "#7B2D8E", "#0E7C86"],
    observed_symbol=2,
    observed_symbol_size=3,
    observed_open=True,
    calculated_width=1.2,
    difference_width=1.0,
)

#: Colour-blind-safe alternative.
ACCESSIBLE = Theme(
    name="accessible",
    observed_color="#000000",
    calculated_color="#D55E00",
    difference_color="#0072B2",
    bragg_colors=["#E69F00", "#009E73", "#CC79A7", "#56B4E9"],
)

#: Style used in the group's BFO manuscript: green R3C, purple Pbnm.
BFO = Theme(
    name="paper-bfo",
    observed_color="#000000",
    calculated_color="#E00000",
    difference_color="#1F4EBA",
    bragg_colors=["#2E9E44", "#7B2D8E"],
    observed_symbol=2,
    observed_symbol_size=3,
    observed_open=True,
)

THEMES: Dict[str, Theme] = {PAPER.name: PAPER, ACCESSIBLE.name: ACCESSIBLE, BFO.name: BFO}


def get(name: Optional[str] = None) -> Theme:
    if name is None:
        return PAPER
    if name not in THEMES:
        raise KeyError(f"unknown theme {name!r}; available: {', '.join(THEMES)}")
    return THEMES[name]


__all__ = ["ACCESSIBLE", "BFO", "PAPER", "THEMES", "Theme", "get"]
