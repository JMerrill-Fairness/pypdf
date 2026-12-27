"""
Build ``pypdf/_codecs/data/core_font_metrics.json`` from the AFM files of the 14 Adobe core fonts.

The AFM files come from ``tools/sources/Core14_AFMs.zip``, a copy of
https://download.macromedia.com/pub/developer/opentype/tech-notes/Core14_AFMs.zip that
``python -m tools.upstream`` checks. Each glyph name is turned into its character through the Adobe
Glyph List, as ``resources/afm_to_dataclass.py`` did when it wrote ``core_font_metrics.py`` for pypdf
7.2.0. The fonts share three lists of characters and nine rows of widths, so the file holds each of them
once, and each font names its list and its row.

    python -m tools.build_core_font_metrics           # write the file
    python -m tools.build_core_font_metrics --check   # fail if the file differs from what would be written
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import textwrap
from pathlib import Path
from typing import Any
from zipfile import ZipFile

from pypdf._codecs.adobe_glyphs import adobe_glyphs
from pypdf.constants import FontFlags

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "tools" / "sources" / "Core14_AFMs.zip"
TARGET = ROOT / "pypdf" / "_codecs" / "data" / "core_font_metrics.json"
FONT_URL = "https://download.macromedia.com/pub/developer/opentype/tech-notes/Core14_AFMs.zip"

# The aliases of table H.3 on pp. 1109-1110 of the PDF 1.7 reference: each is the same object as its font.
ALIASES = {
    "Arial": "Helvetica",
    "Arial,Italic": "Helvetica-Oblique",
    "Arial,Bold": "Helvetica-Bold",
    "Arial,BoldItalic": "Helvetica-BoldOblique",
    "CourierNew": "Courier",
    "CourierNew,Italic": "Courier-Oblique",
    "CourierNew,Bold": "Courier-Bold",
    "CourierNew,BoldItalic": "Courier-BoldOblique",
    "TimesNewRoman": "Times-Roman",
    "TimesNewRoman,Italic": "Times-Italic",
    "TimesNewRoman,Bold": "Times-Bold",
    "TimesNewRoman,BoldItalic": "Times-BoldItalic",
}


def _number(text: str) -> int | float:
    """A number of an AFM file as a Python literal reads it: 629 is an int, -9.5 a float."""
    return float(text) if re.search(r"[.eE]", text) else int(text)


def _character_metrics(line: str) -> tuple[int, int, str]:
    """The code, width and glyph name of a ``C`` line: ``C integer ; WX number ; N name ; ...``."""
    code, width, name = -1, -1, "dummy"
    for pair in line.split(";"):
        if not pair.strip():
            continue
        key, value = pair.strip().split(" ", maxsplit=1)
        if key == "C":
            code = int(value)
        if key == "WX":
            width = int(value)
        if key == "N":
            name = value
    return code, width, name


def read_font(afm: str) -> dict[str, Any]:
    """
    The descriptor, copyright notices and widths of one AFM file.

    AFM specification: https://adobe-type-tools.github.io/font-tech-notes/pdfs/5004.AFM_Spec.pdf
    """
    # The values a field takes when the file lacks it, as resources/afm_to_dataclass.py set them.
    descriptor: dict[str, Any] = {
        "name": "",
        "family": "",
        "weight": "",
        "ascent": 0.0,
        "descent": 0.0,
        "cap_height": 0.0,
        "x_height": 0.0,
        "italic_angle": 0.0,
        "bbox": [0, 0, 0, 0],
    }
    flags = 0
    copyrights: set[str] = set()
    widths: dict[str, int] = {}
    for line in afm.splitlines():
        if " " not in line:
            continue
        key, value = line.split(" ", maxsplit=1)
        if key == "FontName":
            descriptor["name"] = value
            if "Times" in value:
                flags |= FontFlags.SERIF
        elif key == "FamilyName":
            descriptor["family"] = value
        elif key == "Weight":
            descriptor["weight"] = value
        elif key == "Ascender":
            descriptor["ascent"] = _number(value)
        elif key == "Descender":
            descriptor["descent"] = _number(value)
        elif key == "CapHeight":
            descriptor["cap_height"] = _number(value)
        elif key == "XHeight":
            descriptor["x_height"] = _number(value)
        elif key == "ItalicAngle":
            descriptor["italic_angle"] = _number(value)
            if value != "0":
                flags |= FontFlags.ITALIC
        elif key == "IsFixedPitch" and value.lower() == "true":
            flags |= FontFlags.FIXED_PITCH
        elif key == "FontBBox":
            descriptor["bbox"] = [float(number) for number in value.split(" ")[:4]]
        elif key == "EncodingScheme":
            flags |= FontFlags.SYMBOLIC if value == "FontSpecific" else FontFlags.NONSYMBOLIC
        elif key == "Notice" and value.startswith("Copyright"):
            # "Comment" lines repeat what "Notice" lines say. Some lack the space after a full stop.
            copyrights.add(re.sub(r"\.([A-Z])", r".  \1", value))
        elif key == "C":
            _, width, name = _character_metrics(line)
            widths[adobe_glyphs[f"/{name}"]] = width
        elif key == "CH":
            raise NotImplementedError(line)
        if " " in widths:
            # The default width comes right after the space, as pypdf 7.2.0 added it.
            fixed = (flags & FontFlags.FIXED_PITCH) == FontFlags.FIXED_PITCH
            widths["default"] = widths[" "] if fixed else 2 * widths[" "]
    order = ["name", "family", "weight", "ascent", "descent", "cap_height", "x_height", "italic_angle"]
    return {
        "copyright": sorted(copyrights),
        "descriptor": {**{field: descriptor[field] for field in order}, "flags": flags, "bbox": descriptor["bbox"]},
        "widths": widths,
    }


def _notice(readme: str) -> list[str]:
    title = readme.split("<title>", 1)[1].split("</title>", 1)[0]
    text = readme.split('<td width="300">', 1)[1].split("<font color", 1)[0]
    return [
        f"This file is based upon the 14 core AFM files provided by Adobe/Macromedia at {FONT_URL}",
        "Modified for pypdf: tools/build_core_font_metrics.py keeps each font's descriptor and the width of",
        "each glyph, with each glyph name turned into its character through the Adobe Glyph List.",
        "The original copyright follows:",
        "",
        title,
        "",
        *textwrap.wrap(text=text, width=95),
    ]


def build(source: Path = SOURCE) -> str:
    """The text of the JSON file, built from the zip of AFM files."""
    fonts: dict[str, dict[str, Any]] = {}
    readme = ""
    with ZipFile(source) as archive:
        for name in archive.namelist():
            data = archive.read(name).decode("utf-8")
            if name.lower().endswith(".afm"):
                font = read_font(data)
                fonts[font["descriptor"]["name"]] = font
            else:
                readme = data
    keys: list[list[str]] = []
    rows: list[list[int]] = []
    entries: dict[str, dict[str, Any]] = {}
    for name, font in fonts.items():
        characters, widths = list(font["widths"]), list(font["widths"].values())
        if characters not in keys:
            keys.append(characters)
        if widths not in rows:
            rows.append(widths)
        entries[name] = {
            "copyright": font["copyright"],
            "descriptor": font["descriptor"],
            "keys": keys.index(characters),
            "widths": rows.index(widths),
        }
    document = {"notice": _notice(readme), "keys": keys, "widths": rows, "fonts": entries, "aliases": ALIASES}
    return json.dumps(document, indent=1) + "\n"


def main() -> None:
    """Write the file, or with --check fail if it differs from what would be written."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="fail if the file differs from what would be written")
    arguments = parser.parse_args()
    text = build()
    if arguments.check:
        if TARGET.read_text(encoding="utf-8") != text:
            sys.exit(f"{TARGET} differs from what tools/build_core_font_metrics.py builds")
        return
    TARGET.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
