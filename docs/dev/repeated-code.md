# Data written as code

Some of pypdf's tables were written as Python literals. pypdf 7.2.0's `adobe_glyphs` was a dict display
of 17,173 lines, and its `CORE_FONT_METRICS` was 4,450 lines of `CoreFontMetrics(...)` calls. Untraced,
CPython builds them in a few milliseconds. Under a tracer, such as the one `coverage run` installs, it
takes seconds: on each trace event CPython reads the line table of the running code object, and a module
of one huge statement has a huge line table. Importing pypdf under coverage took 7 to 27 seconds,
depending on the machine and its load, which every test run of a project that imports pypdf paid.

This page lists each such table and each repeated block, says what became of it, and gives what
importing each module costs.

## How the instances are found

`tools/find_repeated.py` reads pypdf's modules with `ast` and lists two kinds of instance.

- *Data written as code*: a module-level assignment of 50 lines or more whose value is a literal (a dict,
  list, tuple or set display, or nested constructor calls) with only constants as leaves.
- *A repeated block*: three or more consecutive statements, or three or more sibling functions or
  methods, that are the same code once their constants, and the functions' names, are replaced by
  placeholders.

```bash
python -m tools.find_repeated                          # the working tree
python -m tools.find_repeated --rev 7.2.0 --decisions  # pypdf 7.2.0, with what became of each
```

## What pypdf 7.2.0 held

| File | Kind | Scope | What | Lines | Line count | Leaves or repeats | Outcome |
|---|---|---|---|---|---|---|---|
| `pypdf/_codecs/adobe_glyphs.py` | data | (module) | `adobe_glyphs` | 126–17298 | 17173 | 34294 | converted: data/glyphlist.txt, data/glyphNamesToUnicode.txt and data/tex_glyphs.txt |
| `pypdf/_codecs/core_font_metrics.py` | data | (module) | `CORE_FONT_METRICS` | 19–4468 | 4450 | 8566 | converted: data/core_font_metrics.json |
| `pypdf/_codecs/core_font_metrics.py` | statements | (module) | `CORE_FONT_METRICS['Arial'] = CORE_FONT_METRICS['Helvetica']` | 4472–4483 | 12 | 12 | converted: the aliases in the JSON file |
| `pypdf/_codecs/pdfdoc.py` | data | (module) | `_pdfdoc_encoding` | 5–262 | 258 | 256 | left: 256 entries, one escaped code point a line, so each line is the character of its code; under coverage it imports in under 0.5 ms. A data file would hold the same 256 lines and add a loader. |
| `pypdf/_codecs/std.py` | data | (module) | `_std_encoding` | 1–258 | 258 | 256 | left: 256 entries, one escaped code point a line, so each line is the character of its code; under coverage it imports in under 0.5 ms. A data file would hold the same 256 lines and add a loader. |
| `pypdf/_codecs/symbol.py` | data | (module) | `_symbol_encoding` | 59–316 | 258 | 256 | left: 256 entries, one escaped code point a line, so each line is the character of its code; under coverage it imports in under 0.5 ms. A data file would hold the same 256 lines and add a loader. resources/afm_to_dataclass.py writes it from Symbol.afm. |
| `pypdf/_codecs/zapfding.py` | data | (module) | `_zapfding_encoding` | 58–315 | 258 | 256 | left: 256 entries, one escaped code point a line, so each line is the character of its code; under coverage it imports in under 0.5 ms. A data file would hold the same 256 lines and add a loader. resources/afm_to_dataclass.py writes it from ZapfDingbats.afm. |
| `pypdf/generic/_data_structures.py` | statements | TreeObject.empty_tree | `if NameObject('/Count') in self:` | 1058–1063 | 6 | 3 | left: three two-line statements; a loop over the three names would be as long, and runs on call. |
| `pypdf/generic/_data_structures.py` | statements | Destination.__init__ | `if len(args) < 1:` | 1909–1914 | 6 | 3 | left: three two-line statements, each with its own comment; a loop would drop the comments. |
| `pypdf/generic/_data_structures.py` | functions | Destination | `left, right, top, bottom` | 2005–2023 | 19 | 4 | left: each is a public property with its own docstring and type, which Sphinx and mypy read; a table and a loop would need a descriptor factory, longer and harder to read than the repetition. It runs on call, not at import. |
| `pypdf/generic/_rectangle.py` | functions | RectangleObject | `left, bottom, right, top` | 45–75 | 31 | 4 | left: each is a public property with its own docstring and type, which Sphinx and mypy read; a table and a loop would need a descriptor factory, longer and harder to read than the repetition. It runs on call, not at import. |
| `pypdf/xmp.py` | functions | XmpInformation | `dc_contributor, dc_language, dc_publisher, dc_relation, dc_subject,...` | 383–521 | 139 | 6 | left: each is a public property with its own docstring and type, which Sphinx and mypy read; a table and a loop would need a descriptor factory, longer and harder to read than the repetition. It runs on call, not at import. |
| `pypdf/xmp.py` | functions | XmpInformation | `dc_coverage, dc_format, dc_identifier, dc_source` | 392–494 | 103 | 4 | left: each is a public property with its own docstring and type, which Sphinx and mypy read; a table and a loop would need a descriptor factory, longer and harder to read than the repetition. It runs on call, not at import. |
| `pypdf/xmp.py` | functions | XmpInformation | `dc_description, dc_rights, dc_title` | 428–512 | 85 | 3 | left: each is a public property with its own docstring and type, which Sphinx and mypy read; a table and a loop would need a descriptor factory, longer and harder to read than the repetition. It runs on call, not at import. |
| `pypdf/xmp.py` | functions | XmpInformation | `pdf_keywords, pdf_pdfversion, pdf_producer` | 527–548 | 22 | 3 | left: each is a public property with its own docstring and type, which Sphinx and mypy read; a table and a loop would need a descriptor factory, longer and harder to read than the repetition. It runs on call, not at import. |
| `pypdf/xmp.py` | functions | XmpInformation | `xmp_create_date, xmp_modify_date, xmp_metadata_date` | 554–583 | 30 | 3 | left: each is a public property with its own docstring and type, which Sphinx and mypy read; a table and a loop would need a descriptor factory, longer and harder to read than the repetition. It runs on call, not at import. |

The four encodings stay as code. Each line of them is one character, at the index of its code, so the
module reads as the table it is, and under coverage each imports in under 0.5 ms. The properties stay as
code because Sphinx and mypy read each one's docstring and type.

## What is left

| File | Kind | Scope | What | Lines | Line count | Leaves or repeats |
|---|---|---|---|---|---|---|
| `pypdf/_codecs/pdfdoc.py` | data | (module) | `_pdfdoc_encoding` | 5–262 | 258 | 256 |
| `pypdf/_codecs/std.py` | data | (module) | `_std_encoding` | 1–258 | 258 | 256 |
| `pypdf/_codecs/symbol.py` | data | (module) | `_symbol_encoding` | 59–316 | 258 | 256 |
| `pypdf/_codecs/zapfding.py` | data | (module) | `_zapfding_encoding` | 58–315 | 258 | 256 |
| `pypdf/generic/_data_structures.py` | statements | TreeObject.empty_tree | `if NameObject('/Count') in self:` | 1058–1063 | 6 | 3 |
| `pypdf/generic/_data_structures.py` | statements | Destination.__init__ | `if len(args) < 1:` | 1909–1914 | 6 | 3 |
| `pypdf/generic/_data_structures.py` | functions | Destination | `left, right, top, bottom` | 2005–2023 | 19 | 4 |
| `pypdf/generic/_rectangle.py` | functions | RectangleObject | `left, bottom, right, top` | 45–75 | 31 | 4 |
| `pypdf/xmp.py` | functions | XmpInformation | `dc_contributor, dc_language, dc_publisher, dc_relation, dc_subject,...` | 383–521 | 139 | 6 |
| `pypdf/xmp.py` | functions | XmpInformation | `dc_coverage, dc_format, dc_identifier, dc_source` | 392–494 | 103 | 4 |
| `pypdf/xmp.py` | functions | XmpInformation | `dc_description, dc_rights, dc_title` | 428–512 | 85 | 3 |
| `pypdf/xmp.py` | functions | XmpInformation | `pdf_keywords, pdf_pdfversion, pdf_producer` | 527–548 | 22 | 3 |
| `pypdf/xmp.py` | functions | XmpInformation | `xmp_create_date, xmp_modify_date, xmp_metadata_date` | 554–583 | 30 | 3 |

## Where the converted tables come from

| File | Source | Licence |
|---|---|---|
| `pypdf/_codecs/data/glyphlist.txt` | Adobe's [glyphlist.txt](https://github.com/adobe-type-tools/agl-aglfn), copied unchanged | BSD-3-Clause, in the file's header |
| `pypdf/_codecs/data/glyphNamesToUnicode.txt` | LettError's [glyphNamesToUnicode.txt](https://github.com/LettError/glyphNameFormatter), copied unchanged | BSD-3-Clause, in `glyphNamesToUnicode.LICENSE.txt` |
| `pypdf/_codecs/data/tex_glyphs.txt` | The TeX and old glyph names pypdf mapped by hand, in glyphlist.txt's format | pypdf's |
| `pypdf/_codecs/data/core_font_metrics.json` | Adobe's Core14 AFM files, `tools/sources/Core14_AFMs.zip` | Adobe's, quoted in the file's `notice` |

`python -m tools.upstream` fetches each copied file and checks it against the hash `tools/upstream.py`
pins; `--write` writes the copies. `python -m tools.build_core_font_metrics` writes the JSON from the
AFMs, and `--check` fails when the committed file differs. The tests in `tests/test_codecs_data.py` check
the same hashes, rebuild the JSON, and compare every converted name with its value in the 7.2.0 wheel:
the values, their types, their order, and which of them are the same object.

The loaders read each file with the resource loader of the package's module spec, as
`pkgutil.get_data` does, so they work from a zip archive too. They make C-level calls for each entry,
`dict(zip(...))` over `str.split`, so a tracer sees few events: a test counts under 500 for each loader.

## What importing each module costs

`python -m tools.measure_imports --python ENV/bin/python` runs each probe in a fresh interpreter and
prints the median of five runs. These are each module's own time from `-X importtime`, the modules it
imports left out, on an Apple M4 with Python 3.12.13 and coverage 7.17.5, bytecode compiled, with the
machine's load average at 6.

| Module | 7.2.0 untraced (ms) | 7.2.0 under coverage (ms) | This branch untraced (ms) | This branch under coverage (ms) |
|---|--:|--:|--:|--:|
| `pypdf._codecs.adobe_glyphs` | 2.38 | 6,687 | 4.19 | 4.25 |
| `pypdf._codecs.core_font_metrics` | 0.58 | 352 | 0.36 | 0.75 |
| `pypdf._codecs.pdfdoc` | 0.10 | 0.40 | 0.09 | 0.17 |
| `pypdf._codecs.std` | 0.06 | 0.18 | 0.06 | 0.14 |
| `pypdf._codecs.symbol` | 0.05 | 0.17 | 0.06 | 0.14 |
| `pypdf._codecs.zapfding` | 0.06 | 0.15 | 0.05 | 0.13 |
| `pypdf.generic._data_structures` | 0.55 | 1.30 | 0.60 | 2.42 |
| `pypdf.generic._rectangle` | 0.11 | 0.18 | 0.08 | 0.17 |
| `pypdf.xmp` | 0.54 | 2.69 | 0.35 | 2.71 |

`core_font_metrics` now imports `json`, which 7.2.0's `import pypdf` did not import. That costs about
0.9 ms untraced and is not in the module's own time above. `adobe_glyphs` untraced takes 1.8 ms longer than the literal did; the whole
of `import pypdf` takes the same time within the noise, 37.3 ms against 37.3 ms.
