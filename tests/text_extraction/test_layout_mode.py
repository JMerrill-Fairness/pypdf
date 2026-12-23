"""Tests for layout mode extraction."""
import pytest

from pypdf import PdfReader
from pypdf.generic import ArrayObject, DecodedStreamObject, DictionaryObject, NameObject, NullObject, NumberObject
from tests.test_text_extraction import _page_with_form_xobject, _page_with_helvetica


@pytest.mark.timeout(5)  # Before: 2 minutes
def test_add_tm__matrix_multiplications() -> None:
    n = 16_000
    content = b"BT /F1 12 Tf " + b"1 1 Td (x) Tj " * n + b"ET"
    data = _page_with_helvetica(content)

    reader = PdfReader(data)
    page = reader.pages[0]

    assert page.extract_text(extraction_mode="layout") == "x" * n


@pytest.mark.timeout(5)
def test_extra_operands_before_tm_are_tolerated() -> None:
    """Extra operands left on the stack before `Tm` must not overflow the transform (#4283).

    A matrix operator consumes the 6 operands nearest to it, so the layout output must
    match the equivalent stream carrying only those 6 operands.
    """
    extra = _page_with_helvetica(b"BT /F1 12 Tf 72 720 1 0 0 1 100 600 Tm (TmText) Tj ET")
    clean = _page_with_helvetica(b"BT /F1 12 Tf 1 0 0 1 100 600 Tm (TmText) Tj ET")

    assert PdfReader(extra).pages[0].extract_text(extraction_mode="layout") == PdfReader(
        clean
    ).pages[0].extract_text(extraction_mode="layout")


@pytest.mark.timeout(5)
def test_extra_operands_before_cm_are_tolerated() -> None:
    """Extra operands left on the stack before `cm` must not overflow the transform."""
    extra = _page_with_helvetica(
        b"BT /F1 12 Tf 5 5 1 0 0 1 100 600 cm 1 0 0 1 0 0 Tm (CmText) Tj ET"
    )
    clean = _page_with_helvetica(b"BT /F1 12 Tf 1 0 0 1 100 600 cm 1 0 0 1 0 0 Tm (CmText) Tj ET")

    assert PdfReader(extra).pages[0].extract_text(extraction_mode="layout") == PdfReader(
        clean
    ).pages[0].extract_text(extraction_mode="layout")


def test_layout_mode_applies_a_page_level_cm() -> None:
    """
    Layout mode applies a cm that is not between q and Q to the text after it.

    cm changes the current transformation matrix until the end of the page
    (ISO 32000-2:2020, 8.4.4). Left ends at 92 in Helvetica 12, and Right
    starts at 272, so spaces separate the two words.
    """
    page = PdfReader(
        _page_with_helvetica(
            b"BT /F1 12 Tf 72 700 Td (Left) Tj ET 1 0 0 1 200 0 cm BT /F1 12 Tf 72 700 Td (Right) Tj ET"
        )
    ).pages[0]

    words = page.extract_text(extraction_mode="layout").split(" ")
    assert (words[0], words[-1]) == ("Left", "Right")
    assert len(words) > 20


def test_layout_mode_places_the_text_of_form_xobjects() -> None:
    """
    Layout mode extracts the text of a form XObject where the form puts it on the page.

    The form is drawn with its /Matrix and the current transformation matrix
    at its Do (ISO 32000-2:2020, 8.10.1): scaled by 2 and moved down by 40,
    its string at (36, 350) lands at (72, 660), below the string of the page.
    """
    page = PdfReader(
        _page_with_form_xobject(
            page_content=b"BT /F1 12 Tf 72 700 Td (Page) Tj ET q 1 0 0 1 0 -40 cm /Fx Do Q",
            form_matrix=[2, 0, 0, 2, 0, 0],
            form_content=b"BT /F1 6 Tf 36 350 Td (Form) Tj ET",
        )
    ).pages[0]

    assert page.extract_text(extraction_mode="layout") == "Page\n\n\nForm"


def test_layout_mode_string_moves_the_text_position() -> None:
    """
    In layout mode, a string shown with Tj starts where the string before it ended.

    Each shown glyph moves the text position by its width (ISO 32000-2:2020,
    9.4.4). C ends at 96.7 in Helvetica 12; D is 30 points to the right of
    the start of the line, at 102, so about two spaces of 3.3 points follow C.
    """
    page = PdfReader(_page_with_helvetica(b"BT /F1 12 Tf 72 700 Td (A) Tj (B) Tj (C) Tj 30 0 Td (D) Tj ET")).pages[0]

    assert page.extract_text(extraction_mode="layout") == "ABC  D"


def test_layout_mode_restores_the_text_state_at_q() -> None:
    """
    In layout mode, Q restores the text state parameters that were set after q.

    The text state parameters are part of the graphics state (ISO 32000-2:2020,
    8.4.1 and 9.3.1), so the character spacing of 20 ends at Q.
    """
    page = PdfReader(
        _page_with_helvetica(
            b"BT /F1 12 Tf 72 700 Td q 20 Tc Q (Hello) Tj ET BT /F1 12 Tf 72 680 Td (Hello) Tj ET"
        )
    ).pages[0]

    assert page.extract_text(extraction_mode="layout") == "Hello\nHello"


@pytest.mark.parametrize(
    "matrix",
    [
        pytest.param(None, id="missing"),
        pytest.param(NullObject(), id="null"),
        pytest.param(ArrayObject([NumberObject(2)] * 5), id="five-numbers"),
        pytest.param(ArrayObject([NameObject("/A")] * 6), id="names"),
    ],
)
def test_layout_mode_form_xobject_without_a_valid_matrix(matrix: ArrayObject | NullObject | None) -> None:
    """
    Layout mode places the text of a form XObject without a valid /Matrix.

    The default is the identity matrix (ISO 32000-2:2020, Table 93).
    """
    page = PdfReader(
        _page_with_form_xobject(
            page_content=b"BT /F1 12 Tf 72 700 Td (Page) Tj ET /Fx Do",
            form_matrix=[1, 0, 0, 1, 0, 0],
            form_content=b"BT /F1 12 Tf 72 688 Td (Form) Tj ET",
        )
    ).pages[0]
    form = page["/Resources"]["/XObject"]["/Fx"]
    del form["/Matrix"]
    if matrix is not None:
        form[NameObject("/Matrix")] = matrix

    assert page.extract_text(extraction_mode="layout") == "Page\nForm"


def test_layout_mode_places_the_text_of_a_form_xobject_in_a_form_xobject() -> None:
    """
    Layout mode combines the matrices of nested form XObjects.

    Each form is placed by its /Matrix and the matrix at its Do (ISO
    32000-2:2020, 8.10.1). The inner form is moved down by 6 twice, so its
    string at 700 is 12 below the string of the page.
    """
    page = PdfReader(
        _page_with_form_xobject(
            page_content=b"BT /F1 12 Tf 72 700 Td (Page) Tj ET /Outer Do",
            form_matrix=[1, 0, 0, 1, 0, -6],
            form_content=b"BT /F1 12 Tf 72 700 Td (Form) Tj ET",
        )
    ).pages[0]
    xobjects = page["/Resources"]["/XObject"]
    outer = DecodedStreamObject()
    outer.set_data(b"1 0 0 1 0 -6 cm /Fx Do")
    outer[NameObject("/Subtype")] = NameObject("/Form")
    outer[NameObject("/Resources")] = DictionaryObject({NameObject("/XObject"): DictionaryObject(xobjects)})
    xobjects[NameObject("/Outer")] = outer

    assert page.extract_text(extraction_mode="layout") == "Page\nForm"


def test_layout_mode_text_rise() -> None:
    """
    Layout mode puts text with a text rise of a line height on the line above, until Q.

    Ts moves the baseline up (ISO 32000-2:2020, 9.3.7) and is part of the
    graphics state that q saves (9.3.1).
    """
    page = PdfReader(
        _page_with_helvetica(
            b"q 24 Ts BT /F1 12 Tf 72 676 Td (Above) Tj ET Q BT /F1 12 Tf 72 688 Td (Below) Tj ET"
        )
    ).pages[0]

    assert page.extract_text(extraction_mode="layout") == "Above\nBelow"
