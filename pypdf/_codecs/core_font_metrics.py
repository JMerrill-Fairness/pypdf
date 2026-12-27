"""
The metrics of the 14 core fonts of PDF, read from ``pypdf/_codecs/data/core_font_metrics.json``.

``python -m tools.build_core_font_metrics`` builds that file from the 14 core AFM files provided by
Adobe/Macromedia at https://download.macromedia.com/pub/developer/opentype/tech-notes/Core14_AFMs.zip,
whose ReadMe the file holds under ``notice``.

The fonts share three lists of characters and nine rows of widths, which the file holds once each. The
aliases of table H.3 on pp. 1109-1110 of the PDF 1.7 reference are the same objects as their fonts.
"""

import json
from functools import partial
from typing import Any

from pypdf.generic._font import CoreFontMetrics, FontDescriptor

from ._data import read_data


def _font(keys: list[list[str]], rows: list[list[int]], font: dict[str, Any]) -> CoreFontMetrics:
    descriptor = font["descriptor"]
    descriptor["bbox"] = tuple(descriptor["bbox"])
    return CoreFontMetrics(
        font_descriptor=FontDescriptor(**descriptor),
        character_widths=dict(zip(keys[font["keys"]], rows[font["widths"]], strict=True)),
    )


def _load() -> dict[str, CoreFontMetrics]:
    data = json.loads(read_data("core_font_metrics.json"))
    fonts = data["fonts"]
    metrics = dict(zip(fonts, map(partial(_font, data["keys"], data["widths"]), fonts.values()), strict=True))
    aliases = data["aliases"]
    metrics.update(zip(aliases, map(metrics.__getitem__, aliases.values()), strict=True))
    return metrics


CORE_FONT_METRICS: dict[str, CoreFontMetrics] = _load()
