"""
Read the data files in ``pypdf/_codecs/data``.

The files are read through the loader that imported this package, as :func:`pkgutil.get_data` reads
them, so they are found in a zip archive as well as on disk. ``importlib.resources`` would do the same,
but its pathlib calls cost a line tracer, such as coverage's, about 130 events a file, against about 15
here.
"""

from os import path
from typing import TYPE_CHECKING, Protocol, cast

if TYPE_CHECKING:

    class _ResourceLoader(Protocol):
        def get_data(self, path: str) -> bytes: ...


_LOADER = cast("_ResourceLoader", __spec__.loader)
# A string, as the loader takes it, ending in a separator, so that a name is added with a concatenation.
_DIRECTORY = path.join(path.dirname(__file__), "data", "")  # noqa: PTH118, PTH120


def read_data(name: str) -> bytes:
    """The bytes of the data file ``name``."""
    return _LOADER.get_data(_DIRECTORY + name)
