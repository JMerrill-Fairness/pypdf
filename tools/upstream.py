"""
The files pypdf copies, unchanged, from other projects, and where each comes from.

Each file is pinned by the SHA-256 of its bytes. ``tests/test_codecs_data.py`` checks the committed files
against these pins without a network; this script fetches each file from its source and checks the
source against them too.

    python -m tools.upstream          # fetch each source and fail if it differs from its pin or its copy
    python -m tools.upstream --write  # fetch each source, check it against its pin, and write the copy
"""

from __future__ import annotations

import argparse
import hashlib
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

AGL_COMMIT = "4036a9ca80a62f64f9de4f7321a9a045ad0ecfd6"
GNFUL_COMMIT = "3cd467e6ff9d7b3f6484d3460c5e79ab4713cbb1"

# The path of each copy, from the repository's root, with the URL it is copied from and its SHA-256.
SOURCES: dict[str, tuple[str, str]] = {
    "pypdf/_codecs/data/glyphlist.txt": (
        f"https://raw.githubusercontent.com/adobe-type-tools/agl-aglfn/{AGL_COMMIT}/glyphlist.txt",
        "a3b2f61ced9f3644cc0d4ecde5c59df34ca286c689d9484a43a710a81c466789",
    ),
    "pypdf/_codecs/data/glyphNamesToUnicode.txt": (
        (
            f"https://raw.githubusercontent.com/LettError/glyphNameFormatter/{GNFUL_COMMIT}"
            "/Lib/glyphNameFormatter/names/glyphNamesToUnicode.txt"
        ),
        "3e742db8655c8abce3c1dc7d04eea4e5e766baec3ae051ad624beb11552d9606",
    ),
    "tools/sources/Core14_AFMs.zip": (
        "https://download.macromedia.com/pub/developer/opentype/tech-notes/Core14_AFMs.zip",
        "8c892c3c49553cfd2d2a27c4495b4bb12e2875115be7fd127ed3876df19d8654",
    ),
}


def sha256(data: bytes) -> str:
    """The SHA-256 of the bytes, in hexadecimal."""
    return hashlib.sha256(data).hexdigest()


def fetch(url: str) -> bytes:
    """The bytes at the URL."""
    with urllib.request.urlopen(url) as response:  # noqa: S310 (the URLs are the constants above)
        data: bytes = response.read()
    return data


def main() -> None:
    """Fetch each source and check it, or with --write write each copy."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--write", action="store_true", help="write each copy from its source")
    arguments = parser.parse_args()
    problems = []
    for path, (url, digest) in SOURCES.items():
        data = fetch(url)
        if sha256(data) != digest:
            problems.append(f"{url} has SHA-256 {sha256(data)}, not the pinned {digest}")
        elif arguments.write:
            (ROOT / path).write_bytes(data)
        elif (ROOT / path).read_bytes() != data:
            problems.append(f"{path} differs from {url}")
    if problems:
        sys.exit("\n".join(problems))


if __name__ == "__main__":
    main()
