"""
List pypdf's data written as code and its repeated blocks.

*Data written as code* is a module-level literal (a dict, list, tuple or set display, or nested
constructor calls such as ``CoreFontMetrics(...)``) of 50 lines or more, all of whose leaves are
constants.

A *repeated block* is three or more consecutive statements, or three or more sibling functions or
methods, that become the same code once their literal constants (and, for functions, their names)
are replaced by placeholders.

    python -m tools.find_repeated                 # the working tree, as a Markdown table
    python -m tools.find_repeated --rev 7.2.0     # a git revision
    python -m tools.find_repeated --rev 7.2.0 --decisions   # with what became of each instance
"""

from __future__ import annotations

import argparse
import ast
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterator

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = "pypdf"
MIN_DATA_LINES = 50
MIN_REPEATS = 3


@dataclass(frozen=True)
class Instance:
    path: str
    kind: str  # "data", "statements" or "functions"
    scope: str  # the module, class or function whose body holds it
    name: str  # the assigned name, or what repeats
    first_line: int
    last_line: int
    count: int  # leaves for data, repetitions for blocks

    @property
    def lines(self) -> int:
        return self.last_line - self.first_line + 1


def _is_constant(node: ast.expr) -> bool:
    if isinstance(node, ast.Constant):
        return True
    return isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)) and _is_constant(node.operand)


def _leaves(node: ast.expr) -> int | None:
    """The number of constant leaves of a literal, or None if the literal has a leaf that is no constant."""
    if _is_constant(node):
        return 1
    children: list[ast.expr | None]
    if isinstance(node, ast.Dict):
        children = [*node.keys, *node.values]
    elif isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        children = list(node.elts)
    elif isinstance(node, ast.Call) and isinstance(node.func, (ast.Name, ast.Attribute)):
        children = [*node.args, *(keyword.value for keyword in node.keywords)]
    else:
        return None
    total = 0
    for child in children:
        if child is None:  # a ** unpacking in a dict display
            return None
        count = _leaves(child)
        if count is None:
            return None
        total += count
    return total


class _Placeholders(ast.NodeTransformer):
    """Replace each constant, and the name of each function, by a placeholder."""

    def visit_Constant(self, node: ast.Constant) -> ast.Constant:
        return ast.Constant(value="?")

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.FunctionDef:
        self.generic_visit(node)
        node.name = "?"
        return node

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> ast.AsyncFunctionDef:
        self.generic_visit(node)
        node.name = "?"
        return node


def _shape(node: ast.AST) -> str:
    copy = ast.parse(ast.unparse(node)).body[0]
    return ast.dump(_Placeholders().visit(copy))


def _bodies(node: ast.AST, scope: str) -> Iterator[tuple[str, list[ast.stmt]]]:
    """Each list of statements in a module, with the name of the scope that holds it."""
    for field in ("body", "orelse", "finalbody"):
        body = getattr(node, field, None)
        if isinstance(body, list) and body and isinstance(body[0], ast.stmt):
            yield scope, body
            for child in body:
                inner = scope
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    inner = f"{scope}.{child.name}" if scope else child.name
                yield from _bodies(child, inner)
    for handler in getattr(node, "handlers", []):
        yield from _bodies(handler, scope)


def _first_line(node: ast.stmt) -> int:
    decorators: list[ast.expr] = getattr(node, "decorator_list", [])
    return min([node.lineno, *(decorator.lineno for decorator in decorators)])


def _end_line(node: ast.stmt) -> int:
    return node.end_lineno or node.lineno


def _data(path: str, tree: ast.Module) -> Iterator[Instance]:
    for statement in tree.body:
        if isinstance(statement, ast.Assign):
            targets, value = statement.targets, statement.value
        elif isinstance(statement, ast.AnnAssign) and statement.value is not None:
            targets, value = [statement.target], statement.value
        else:
            continue
        lines = _end_line(statement) - statement.lineno + 1
        if lines < MIN_DATA_LINES or _is_constant(value):
            continue
        leaves = _leaves(value)
        if leaves is None:
            continue
        name = ", ".join(ast.unparse(target) for target in targets)
        yield Instance(path, "data", "", name, statement.lineno, _end_line(statement), leaves)


def _runs(path: str, scope: str, body: list[ast.stmt]) -> Iterator[Instance]:
    shapes = [_shape(statement) for statement in body]
    start = 0
    while start < len(body):
        end = start + 1
        while end < len(body) and shapes[end] == shapes[start]:
            end += 1
        if end - start >= MIN_REPEATS and not isinstance(body[start], (ast.FunctionDef, ast.AsyncFunctionDef)):
            what = ast.unparse(body[start]).splitlines()[0]
            yield Instance(
                path, "statements", scope, what, _first_line(body[start]), _end_line(body[end - 1]), end - start
            )
        start = end


def _siblings(path: str, scope: str, body: list[ast.stmt]) -> Iterator[Instance]:
    groups: dict[str, list[ast.FunctionDef | ast.AsyncFunctionDef]] = {}
    for statement in body:
        if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef)):
            groups.setdefault(_shape(statement), []).append(statement)
    for functions in groups.values():
        if len(functions) >= MIN_REPEATS:
            names = ", ".join(function.name for function in functions)
            yield Instance(
                path,
                "functions",
                scope,
                names,
                _first_line(functions[0]),
                _end_line(functions[-1]),
                len(functions),
            )


def scan(path: str, source: str) -> list[Instance]:
    """The data written as code and the repeated blocks of one module."""
    tree = ast.parse(source, filename=path)
    found = list(_data(path, tree))
    for scope, body in _bodies(tree, ""):
        found.extend(_runs(path, scope, body))
        found.extend(_siblings(path, scope, body))
    return sorted(found, key=lambda instance: (instance.path, instance.first_line, instance.kind))


def sources(revision: str | None) -> Iterator[tuple[str, str]]:
    """The path and text of each module under pypdf/, in the working tree or at a git revision."""
    if revision is None:
        for file in sorted((ROOT / PACKAGE).rglob("*.py")):
            yield file.relative_to(ROOT).as_posix(), file.read_text(encoding="utf-8")
        return
    listing = subprocess.run(  # noqa: S603 (git, with a revision the caller names)
        ["git", "ls-tree", "-r", "--name-only", revision, "--", PACKAGE],  # noqa: S607
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    for path in sorted(listing.split()):
        if path.endswith(".py"):
            yield path, subprocess.run(  # noqa: S603 (git, with a revision the caller names)
                ["git", "show", f"{revision}:{path}"],  # noqa: S607
                cwd=ROOT,
                check=True,
                capture_output=True,
                text=True,
            ).stdout


def inventory(revision: str | None) -> list[Instance]:
    """Every instance in pypdf/, in the working tree or at a git revision."""
    found: list[Instance] = []
    for path, source in sources(revision):
        found.extend(scan(path, source))
    return found


_KEEP_PROPERTIES = (
    "left: each is a public property with its own docstring and type, which Sphinx and mypy read; a table "
    "and a loop would need a descriptor factory, longer and harder to read than the repetition. It runs on "
    "call, not at import."
)
_KEEP_ENCODING = (
    "left: 256 entries, one escaped code point a line, so each line is the character of its code; under "
    "coverage it imports in under 0.5 ms. A data file would hold the same 256 lines and add a loader."
)

# What became of each instance found in pypdf 7.2.0, by its file and the start of what it names.
DECISIONS: dict[tuple[str, str], str] = {
    ("pypdf/_codecs/adobe_glyphs.py", "adobe_glyphs"): (
        "converted: data/glyphlist.txt, data/glyphNamesToUnicode.txt and data/tex_glyphs.txt"
    ),
    ("pypdf/_codecs/core_font_metrics.py", "CORE_FONT_METRICS["): "converted: the aliases in the JSON file",
    ("pypdf/_codecs/core_font_metrics.py", "CORE_FONT_METRICS"): "converted: data/core_font_metrics.json",
    ("pypdf/_codecs/pdfdoc.py", "_pdfdoc_encoding"): _KEEP_ENCODING,
    ("pypdf/_codecs/std.py", "_std_encoding"): _KEEP_ENCODING,
    ("pypdf/_codecs/symbol.py", "_symbol_encoding"): (
        _KEEP_ENCODING + " resources/afm_to_dataclass.py writes it from Symbol.afm."
    ),
    ("pypdf/_codecs/zapfding.py", "_zapfding_encoding"): (
        _KEEP_ENCODING + " resources/afm_to_dataclass.py writes it from ZapfDingbats.afm."
    ),
    ("pypdf/generic/_data_structures.py", "if NameObject('/Count')"): (
        "left: three two-line statements; a loop over the three names would be as long, and runs on call."
    ),
    ("pypdf/generic/_data_structures.py", "if len(args) < 1"): (
        "left: three two-line statements, each with its own comment; a loop would drop the comments."
    ),
    ("pypdf/generic/_data_structures.py", "left, right, top, bottom"): _KEEP_PROPERTIES,
    ("pypdf/generic/_rectangle.py", "left, bottom, right, top"): _KEEP_PROPERTIES,
    ("pypdf/xmp.py", "dc_"): _KEEP_PROPERTIES,
    ("pypdf/xmp.py", "pdf_"): _KEEP_PROPERTIES,
    ("pypdf/xmp.py", "xmp_"): _KEEP_PROPERTIES,
}


def decision(instance: Instance) -> str:
    """What became of an instance, or an empty string if DECISIONS does not say."""
    for (path, start), outcome in DECISIONS.items():
        if instance.path == path and instance.name.startswith(start):
            return outcome
    return ""


def table(found: list[Instance], *, decisions: bool = False) -> str:
    """The instances as a Markdown table, with what became of each if ``decisions``."""
    rows = [
        "| File | Kind | Scope | What | Lines | Line count | Leaves or repeats |" + (" Outcome |" if decisions else ""),
        "|---|---|---|---|---|---|---|" + ("---|" if decisions else ""),
    ]
    for instance in found:
        what = instance.name.replace("|", "\\|").replace("`", "'")
        if len(what) > 70:
            what = what[:67] + "..."
        rows.append(
            f"| `{instance.path}` | {instance.kind} | {instance.scope or '(module)'} | `{what}` "
            f"| {instance.first_line}–{instance.last_line} | {instance.lines} | {instance.count} |"
            + (f" {decision(instance)} |" if decisions else "")
        )
    return "\n".join(rows)


def main() -> None:
    """Print the inventory of the working tree or of a git revision."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--rev", help="scan this git revision instead of the working tree")
    parser.add_argument("--decisions", action="store_true", help="add what became of each instance")
    arguments = parser.parse_args()
    print(table(inventory(arguments.rev), decisions=arguments.decisions))  # noqa: T201


if __name__ == "__main__":
    main()
