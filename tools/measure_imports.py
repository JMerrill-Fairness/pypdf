"""
Measure what importing pypdf costs, untraced and under coverage, in a given Python environment.

Run it once against an environment with pypdf 7.2.0 and once against one with this branch, everything
else the same, and compare. Each measure is the median of ``--runs`` fresh interpreters. Timing lives
here, never in the test suite.

    python -m tools.measure_imports --python /path/to/venv/bin/python [--runs 5]

The environment needs coverage installed. Its bytecode should be compiled, so that neither version pays
for compiling its modules.
"""

from __future__ import annotations

import argparse
import json
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path

# Each probe prints one JSON object on its last line of output.
IMPORT = """
import json, time
start = time.perf_counter()
import pypdf
print(json.dumps({"seconds": time.perf_counter() - start}))
"""

MEMORY = """
import json, resource, sys
import pypdf
peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
# ru_maxrss is in bytes on macOS and in kilobytes on Linux.
print(json.dumps({"max_rss_mb": peak / (1 << 20) if sys.platform == "darwin" else peak / (1 << 10)}))
"""

LOOKUPS = """
import json, time
from pypdf._codecs import adobe_glyphs
from pypdf._codecs.core_font_metrics import CORE_FONT_METRICS
names = sorted(adobe_glyphs)[::97]
fonts = [(name, sorted(metrics.character_widths)) for name, metrics in sorted(CORE_FONT_METRICS.items())]
pairs = [(name, key) for name, keys in fonts for key in keys[::7]]
glyph_names = (names * (1_000_000 // len(names) + 1))[:1_000_000]
metric_pairs = (pairs * (1_000_000 // len(pairs) + 1))[:1_000_000]
start = time.perf_counter()
for name in glyph_names:
    adobe_glyphs[name]
glyphs = time.perf_counter() - start
start = time.perf_counter()
for font, key in metric_pairs:
    CORE_FONT_METRICS[font].character_widths[key]
metrics = time.perf_counter() - start
print(json.dumps({"glyph_lookups_seconds": glyphs, "metric_lookups_seconds": metrics}))
"""

# The modules that hold an instance of tools/find_repeated.py's inventory.
MODULES = (
    "pypdf._codecs.adobe_glyphs",
    "pypdf._codecs.core_font_metrics",
    "pypdf._codecs.pdfdoc",
    "pypdf._codecs.std",
    "pypdf._codecs.symbol",
    "pypdf._codecs.zapfding",
    "pypdf.generic._data_structures",
    "pypdf.generic._rectangle",
    "pypdf.xmp",
)


def _run(python: str, script: str, *, coverage: bool, workdir: Path) -> tuple[dict[str, float], dict[str, float]]:
    """The probe's JSON and the self time of each module in MODULES from ``-X importtime``, in seconds."""
    path = workdir / "probe.py"
    path.write_text(script, encoding="utf-8")
    command = [python, "-X", "importtime"]
    if coverage:
        command += ["-m", "coverage", "run", f"--data-file={workdir / '.coverage'}"]
    command.append(str(path))
    result = subprocess.run(command, cwd=workdir, capture_output=True, text=True, check=True)  # noqa: S603
    selves: dict[str, float] = {}
    for line in result.stderr.splitlines():
        # import time: self [us] | cumulative | imported package
        if line.startswith("import time:") and line.count("|") == 2:
            self_time, _, name = line.removeprefix("import time:").split("|")
            if name.strip() in MODULES:
                selves[name.strip()] = int(self_time) / 1e6
    return json.loads(result.stdout.splitlines()[-1]), selves


def measure(python: str, runs: int) -> dict[str, float]:
    """The median of each measure over ``runs`` fresh interpreters."""
    samples: dict[str, list[float]] = {}

    def add(key: str, value: float) -> None:
        samples.setdefault(key, []).append(value)

    with tempfile.TemporaryDirectory() as directory:
        workdir = Path(directory)
        for _ in range(runs):
            for coverage in (False, True):
                label = "coverage" if coverage else "untraced"
                probe, selves = _run(python, IMPORT, coverage=coverage, workdir=workdir)
                add(f"import pypdf, {label} (s)", probe["seconds"])
                for module in MODULES:
                    add(f"{module}, {label}, -X importtime self (s)", selves.get(module, float("nan")))
            memory, _ = _run(python, MEMORY, coverage=False, workdir=workdir)
            add("max RSS after import pypdf (MB)", memory["max_rss_mb"])
            lookups, _ = _run(python, LOOKUPS, coverage=False, workdir=workdir)
            add("1,000,000 adobe_glyphs lookups (s)", lookups["glyph_lookups_seconds"])
            add("1,000,000 CORE_FONT_METRICS widths lookups (s)", lookups["metric_lookups_seconds"])
    return {key: statistics.median(values) for key, values in samples.items()}


def main() -> None:
    """Print the medians as JSON."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--python", default=sys.executable, help="the interpreter of the environment to measure")
    parser.add_argument("--runs", type=int, default=5)
    arguments = parser.parse_args()
    print(json.dumps(measure(arguments.python, arguments.runs), indent=1))  # noqa: T201


if __name__ == "__main__":
    main()
