"""
The glyph table and the core font metrics, read from data files, against pypdf 7.2.0.

pypdf 7.2.0 wrote both tables as Python literals. ``tests/data/pypdf-7.2.0`` holds those two modules,
gzipped, as the 7.2.0 wheel on PyPI holds them: each test of a fixture first checks it against the hash
that the wheel's RECORD gives. The modules are read with ``ast``; nothing in them is run.
"""

import ast
import base64
import gzip
import hashlib
import sys
from collections.abc import Callable
from types import FrameType, ModuleType
from typing import Any

import pytest

from pypdf._codecs import adobe_glyphs
from pypdf._codecs.core_font_metrics import CORE_FONT_METRICS
from pypdf.generic._font import CoreFontMetrics, FontDescriptor
from tools import build_core_font_metrics, upstream

from . import PROJECT_ROOT, TESTS_ROOT

FIXTURES = TESTS_ROOT / "data" / "pypdf-7.2.0"

# From pypdf-7.2.0.dist-info/RECORD in pypdf-7.2.0-py3-none-any.whl, whose SHA-256 is
# 5edb9b033dd55cecead9303370e6854c1a3b979669bde1c46024cde0228405b1.
RECORD = {
    "adobe_glyphs.py": "aaxORupQQJ7kbLDHbjWigLZ6pg8G9_5eqDKiNJxykj4",
    "core_font_metrics.py": "27JsrJo5URJGIV7ZDOCUJyWfBm6LBWeq7v3OWzoF8h8",
}

# Trace events a do-nothing tracer may count while a loader runs, whatever the size of its data.
MAX_TRACE_EVENTS = 500


def wheel_module(name: str) -> ast.Module:
    """A module of the 7.2.0 wheel, parsed, once its bytes are checked against the wheel's RECORD."""
    source = gzip.decompress((FIXTURES / f"{name}.gz").read_bytes())
    digest = base64.urlsafe_b64encode(hashlib.sha256(source).digest()).rstrip(b"=").decode()
    assert digest == RECORD[name]
    return ast.parse(source.decode("utf-8"))


def literal(node: ast.expr) -> Any:
    """The value of a literal of the 7.2.0 modules, the font metrics' constructor calls included."""
    if isinstance(node, ast.Call):
        assert isinstance(node.func, ast.Name)
        assert not node.args
        constructor = {"CoreFontMetrics": CoreFontMetrics, "FontDescriptor": FontDescriptor}[node.func.id]
        return constructor(**{keyword.arg: literal(keyword.value) for keyword in node.keywords})
    if isinstance(node, ast.Dict):
        assert None not in node.keys
        return {literal(key): literal(value) for key, value in zip(node.keys, node.values, strict=True)}  # type: ignore[arg-type]
    if isinstance(node, ast.Tuple):
        return tuple(literal(element) for element in node.elts)
    return ast.literal_eval(node)


def old_adobe_glyphs() -> dict[str, str]:
    tree = wheel_module("adobe_glyphs.py")
    assignment, complete, call = tree.body
    assert isinstance(assignment, ast.Assign)
    table: dict[str, str] = literal(assignment.value)
    # What _complete() added, as 7.2.0 wrote it.
    assert isinstance(complete, ast.FunctionDef)
    assert complete.name == "_complete"
    assert ast.unparse(complete.body) == (
        "for i in range(256):\n    adobe_glyphs[f'/a{i}'] = chr(i)\nadobe_glyphs['/.notdef'] = '□'"
    )
    assert ast.unparse(call) == "_complete()"
    for i in range(256):
        table[f"/a{i}"] = chr(i)
    table["/.notdef"] = "□"
    return table


def old_core_font_metrics() -> dict[str, CoreFontMetrics]:
    tree = wheel_module("core_font_metrics.py")
    imports, assignment, *aliases = tree.body
    assert ast.unparse(imports) == "from pypdf.generic._font import CoreFontMetrics, FontDescriptor"
    assert isinstance(assignment, ast.AnnAssign)
    assert assignment.value is not None
    metrics: dict[str, CoreFontMetrics] = literal(assignment.value)
    for alias in aliases:
        # CORE_FONT_METRICS["Arial"] = CORE_FONT_METRICS["Helvetica"]
        assert isinstance(alias, ast.Assign)
        (target,) = alias.targets
        assert isinstance(target, ast.Subscript)
        assert isinstance(alias.value, ast.Subscript)
        metrics[literal(target.slice)] = metrics[literal(alias.value.slice)]
    return metrics


def typed(items: Any) -> list[tuple[type, Any, type, Any]]:
    """Each key and value with its type, in order, so that 600 and 600.0 differ."""
    return [(type(key), key, type(value), value) for key, value in items]


def test_adobe_glyphs_are_those_of_7_2_0():
    old = old_adobe_glyphs()
    assert type(adobe_glyphs) is dict
    assert typed(adobe_glyphs.items()) == typed(old.items())


def test_core_font_metrics_are_those_of_7_2_0():
    old = old_core_font_metrics()
    assert type(CORE_FONT_METRICS) is dict
    assert list(CORE_FONT_METRICS) == list(old)
    for name, metrics in old.items():
        new = CORE_FONT_METRICS[name]
        assert type(new) is CoreFontMetrics
        assert type(new.font_descriptor) is FontDescriptor
        assert typed(vars(new.font_descriptor).items()) == typed(vars(metrics.font_descriptor).items())
        assert [type(number) for number in new.font_descriptor.bbox] == [
            type(number) for number in metrics.font_descriptor.bbox
        ]
        assert type(new.character_widths) is dict
        assert typed(new.character_widths.items()) == typed(metrics.character_widths.items())


def test_core_font_metrics_share_objects_as_7_2_0_does():
    old = old_core_font_metrics()
    names = list(old)
    for first in names:
        for second in names:
            assert (CORE_FONT_METRICS[first] is CORE_FONT_METRICS[second]) == (old[first] is old[second])
            # Each font has its own dict of widths, even where the widths are the same.
            if first != second and old[first] is not old[second]:
                assert CORE_FONT_METRICS[first].character_widths is not CORE_FONT_METRICS[second].character_widths


def trace_events(load: Callable[[], object]) -> int:
    """The trace events a tracer that does nothing counts while ``load`` runs."""
    events = 0

    def tracer(frame: FrameType, event: str, arg: object) -> Callable[..., object]:
        nonlocal events
        events += 1
        return tracer

    previous = sys.gettrace()
    sys.settrace(tracer)
    try:
        load()
    finally:
        sys.settrace(previous)
    return events


def module(name: str) -> ModuleType:
    # pypdf._codecs.adobe_glyphs is the table, which pypdf._codecs imports under the module's name.
    return sys.modules[name]


@pytest.mark.parametrize("name", ["pypdf._codecs.adobe_glyphs", "pypdf._codecs.core_font_metrics"])
def test_loader_costs_a_tracer_few_events(name):
    loaded = {"pypdf._codecs.adobe_glyphs": adobe_glyphs, "pypdf._codecs.core_font_metrics": CORE_FONT_METRICS}[name]
    assert module(name)._load() == loaded
    assert trace_events(module(name)._load) < MAX_TRACE_EVENTS


@pytest.mark.parametrize("path", list(upstream.SOURCES))
def test_copied_file_is_its_pinned_source(path):
    _, digest = upstream.SOURCES[path]
    assert upstream.sha256((PROJECT_ROOT / path).read_bytes()) == digest


def test_core_font_metrics_file_is_what_the_generator_builds():
    built = build_core_font_metrics.build()
    assert build_core_font_metrics.TARGET.read_text(encoding="utf-8") == built


def test_tex_glyphs_add_names_the_other_lists_lack():
    glyphs = module("pypdf._codecs.adobe_glyphs")
    tex = glyphs._read("tex_glyphs.txt", ";", glyphs._characters)
    assert not tex.keys() & glyphs._read("glyphlist.txt", ";", glyphs._bmp_characters).keys()
    assert not tex.keys() & glyphs._read("glyphNamesToUnicode.txt", " ", glyphs._character).keys()


def test_read_keeps_every_code_point_of_an_entry():
    glyphs = module("pypdf._codecs.adobe_glyphs")
    adobe = glyphs._read("glyphlist.txt", ";", glyphs._bmp_characters)
    assert adobe["/dalethatafpatah"] == "\u05d3\u05b2"
    assert adobe["/A"] == "A"
    assert glyphs._read("tex_glyphs.txt", ";", glyphs._characters)["/FFIsmall"] == "ffi"
    assert glyphs._read("glyphNamesToUnicode.txt", " ", glyphs._character)["/rightwardsPushingHand"] == "\U0001faf8"


@pytest.mark.parametrize("decode", ["_bmp_characters", "_characters"])
def test_characters_decode_each_entry_alone(decode):
    characters = getattr(module("pypdf._codecs.adobe_glyphs"), decode)
    assert list(characters(["0041", "05D3 05B2", "0020"])) == ["A", "\u05d3\u05b2", " "]


def test_characters_decode_code_points_past_the_bmp():
    characters = module("pypdf._codecs.adobe_glyphs")._characters
    assert list(characters(["1F557", "0066 0066 0069"])) == ["\U0001f557", "ffi"]


@pytest.mark.parametrize("code_points", [["1F557"], ["0041", "1F557", "0042"]])
def test_bmp_characters_refuse_a_code_point_past_the_bmp(code_points):
    # Python 3.14 words the error otherwise when the odd digit ends the argument.
    with pytest.raises(ValueError, match=r"fromhex\(\) arg"):
        list(module("pypdf._codecs.adobe_glyphs")._bmp_characters(code_points))


def test_character_refuses_an_entry_of_two_code_points():
    with pytest.raises(ValueError, match="invalid literal"):
        list(module("pypdf._codecs.adobe_glyphs")._character(["0066 0069"]))
