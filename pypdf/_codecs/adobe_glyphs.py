"""
The Unicode characters of glyph names, read from three lists in ``pypdf/_codecs/data``.

- ``glyphlist.txt``: the Adobe Glyph List, as published at
  https://github.com/adobe-type-tools/agl-aglfn/blob/4036a9ca80a62f64f9de4f7321a9a045ad0ecfd6/glyphlist.txt
  with its licence in its header.
- ``glyphNamesToUnicode.txt``: LettError's Glyph Name Formatted Unicode List (GNFUL), as published at
  https://github.com/LettError/glyphNameFormatter/blob/3cd467e6ff9d7b3f6484d3460c5e79ab4713cbb1/Lib/glyphNameFormatter/names/glyphNamesToUnicode.txt
  with its licence, and the Unicode licence of the data it is built from, in ``glyphNamesToUnicode.LICENSE.txt``.
- ``tex_glyphs.txt``: names from TeX fonts and old names, mapped by hand for pypdf.

``python -m tools.upstream`` fetches the first two again and checks that they are unchanged.

The lists are read with calls into C alone, so reading them costs a line tracer, such as coverage's, a
handful of events whatever their length. pypdf 7.2.0 held them as one dict literal of 17,173 lines, which
took 17 to 24 seconds to import under coverage.
"""

import re
from codecs import utf_16_be_decode
from collections.abc import Callable, Iterable
from itertools import islice, repeat

from ._data import read_data

# A comment line, with the line end before it. The literal start lets the regex engine skip to each one.
_COMMENT = re.compile(r"\n#[^\n]*")
# A code point that parts the entries while a whole column is decoded at once: a noncharacter, which no
# glyph name maps to.
_ENTRY_END = "FFFF"


def _bmp_characters(code_points: list[str]) -> Iterable[str]:
    """
    The characters of each entry: its code points in four hexadecimal digits each, separated by spaces.

    This is the Adobe Glyph List's format, so every code point is one UTF-16 code unit, and the whole column
    decodes at once. bytes.fromhex() refuses a code point of any other length. The decoder is called
    directly: bytes.decode("utf-16-be") would first import its codec module.
    """
    utf16 = bytes.fromhex(f" {_ENTRY_END} ".join(code_points))
    return utf_16_be_decode(utf16, "strict", True)[0].split(chr(int(_ENTRY_END, 16)))


def _characters(code_points: list[str]) -> Iterable[str]:
    """The characters of each entry: its code points in hexadecimal, one or more, separated by spaces."""
    # One stream of the characters of every entry, cut into each entry's share by its count of code points.
    characters = map(chr, map(int, " ".join(code_points).split(), repeat(16)))
    counts = map(len, map(str.split, code_points))
    return map("".join, map(islice, repeat(characters), counts))


def _character(code_points: list[str]) -> Iterable[str]:
    """The character of each entry: one code point in hexadecimal. int() refuses an entry of two or more."""
    return map(chr, map(int, code_points, repeat(16)))


def _read(name: str, separator: str, decode: Callable[[list[str]], Iterable[str]]) -> dict[str, str]:
    """
    The glyph names of a list, each with a leading slash, and their characters, in the list's order.

    Each line of the list that is not a comment is a glyph name, the separator, and the code points of the
    name's characters in hexadecimal. The whole list is cut at its line ends and separators in one pass, so
    the list may hold no blank line, and no separator in a name or in the code points: else the names and
    the code points would not alternate, and decoding a name as code points would fail.
    """
    text = _COMMENT.sub("", "\n" + read_data(name).decode("utf-8")).rstrip("\n")
    fields = text.replace("\n", "\n/").replace(separator, "\n").split("\n")
    return dict(zip(fields[1::2], decode(fields[2::2]), strict=True))


def _load() -> dict[str, str]:
    glyphs = _read("glyphlist.txt", ";", _bmp_characters)
    adobe = glyphs.copy()
    # GNFUL also lists names of the Adobe Glyph List, some of them with other characters. Add the names
    # it alone has, in its order, and keep the Adobe Glyph List's characters for the others.
    glyphs.update(_read("glyphNamesToUnicode.txt", " ", _character))
    glyphs.update(adobe)
    glyphs.update(_read("tex_glyphs.txt", ";", _characters))
    glyphs.update(zip(map("/a{}".format, range(256)), map(chr, range(256)), strict=True))
    glyphs["/.notdef"] = "□"
    return glyphs


adobe_glyphs: dict[str, str] = _load()
