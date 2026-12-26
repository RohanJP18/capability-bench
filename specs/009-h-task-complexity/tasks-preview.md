# Ten historical repairs | H V5.1

These are the solver requests from the corrected development study. Each problem uses a different project. The runner supplies the package source and keeps the grader separate. See the [results](results.md) for actual solve times and outcomes.

To rebuild the workspaces from the repository root with Python 3.12 and Git, set `PYTHONPATH=.` and run the following commands. The first fetches ten public histories. The second checks the original task IDs and public package hashes and writes a new directory.

```sh
python -m tools.prepare_lg3_source_inputs --mode preview
python -m tools.lg3_h_v5 public-preview ./h-preview
```

Open `TASK.md` beside each `source/` directory. Historical license files accompany the previews. The private checks and answers stay outside the workspaces.

**Review note** The trials exposed ambiguity in tasks 7, 8 and 9. This page preserves what the agents saw. Run `python -m tools.lg3_h_v5 review-preview ./h-review` for the three clarified requests with separate public IDs and no grades. See the [fairness review](results.md#fairness-review).

## 1. Dotted key depth in TOML

**Core, 10 minutes** | [hukkin/tomli](https://github.com/hukkin/tomli) | `be62cdd2e728`

Tomli accepts dotted keys of unbounded depth. The maximum number of parts is the Python recursion limit. Apply it independently to each key, including table headers, arrays of tables and inline tables. An enclosing table does not contribute to the depth of an individual key. Quoted dots stay inside a single part. For example 'a.b' in quotes is one part. Accept a key exactly at the limit. Above it raise RecursionError with the message "TOML key has more than the allowed N parts", substituting the numeric limit for N.

Edit only src/tomli/_parser.py. Preserve existing behavior outside this request. Automated checks include the upstream suite and additional contract cases. Use only the supplied source snapshot. No network or external dependencies. Finish within 600 seconds.

## 2. Malformed terminal title commands

**Core, 10 minutes** | [tartley/colorama](https://github.com/tartley/colorama) | `96a7deebff8a`

Colorama can interrupt output when a terminal title command is missing its title field. An incomplete OSC sequence must leave surrounding plain text readable and later writes usable. In strip mode remove the incomplete control sequence and color controls without swallowing adjacent text. For example, a missing title followed by red text and reset should leave the text. When conversion is enabled with a terminal backend, keep valid title updates for commands 0 and 2. Ignore missing arguments, invalid terminators and unsupported commands.

Edit only colorama/ansi.py, colorama/ansitowin32.py. Preserve existing behavior outside this request. Automated checks include the upstream suite and additional contract cases. Use only the supplied source snapshot. No network or external dependencies. Finish within 600 seconds.

## 3. Unicode lookalikes in national identifiers

**Advanced, 20 minutes** | [python-validators/validators](https://github.com/python-validators/validators) | `0653696aa343`

The Finnish and French SSN validators and the Indian Aadhar and PAN validators accept Unicode lookalikes. Allow only ASCII digits and ASCII whitespace in their numeric and space fields. Retain valid local syntax, current decisions and error conventions. For example a fullwidth digit replacing a valid ASCII digit is invalid. Return True for accepted inputs and a false-valued ValidationError for rejected inputs. Preserve existing optional arguments and current date and checksum behavior.

Edit only src/validators/i18n/fi.py, src/validators/i18n/fr.py, src/validators/i18n/ind.py. Preserve existing behavior outside this request. Automated checks include the upstream suite and additional contract cases. Use only the supplied source snapshot. No network or external dependencies. Finish within 1200 seconds.

## 4. Inline comments and legacy mode

**Core, 10 minutes** | [pytest-dev/iniconfig](https://github.com/pytest-dev/iniconfig) | `6368c7606b0f`

IniConfig currently treats inline comments as data. Support IniConfig.parse(path, data=text, strip_inline_comments=True). By default strip comments beginning with # or ; even without preceding spaces, on both assignment and continuation lines. For example x=2;old becomes 2. Accept both = and : separators, remove whitespace before comments, keep empty values, and separate continued lines with newlines. Preserve typed access and original section and option line numbers. Both the existing constructor and the new method with stripping disabled retain literal inline comments.

Edit only src/iniconfig/__init__.py, src/iniconfig/_parse.py. Preserve existing behavior outside this request. Automated checks include the upstream suite and additional contract cases. Use only the supplied source snapshot. No network or external dependencies. Finish within 600 seconds.

## 5. Multiline HTML and escaped entities

**Core, 10 minutes** | [pallets/markupsafe](https://github.com/pallets/markupsafe) | `21b16ebf6a76`

Markup.striptags leaves parts of multiline tags and comments in the returned text. Remove whole tags and comments even across line breaks and when comments contain >. Preserve adjacent text, collapse whitespace and unescape entities as before. For example `a<!-- x -->b` should become ab. Trim the ends, collapse internal whitespace to single spaces and decode entities exactly once. Escaped markup remains visible as text.

Edit only src/markupsafe/__init__.py. Preserve existing behavior outside this request. Automated checks include the upstream suite and additional contract cases. Use only the supplied source snapshot. No network or external dependencies. Finish within 600 seconds.

## 6. Frequency ties during cache eviction

**Advanced, 20 minutes** | [tkem/cachetools](https://github.com/tkem/cachetools) | `fa652eb77518`

Cachetools | LFU eviction order | H5 v1

When entries have equal use counts, LFUCache sometimes drops the most recently
used one. With capacity two, insert A then B, read B then A, and insert C.
B should leave and A and C should remain.

Evict the least frequently used entry. Break ties by evicting the one used
least recently. Insertion counts as one use. Successful reads and overwrites
each count as another use. Membership checks do not count. Deletion and clear
discard usage history. Reinsertion starts fresh. Apply this rule both when
making room and when returning a key and value from popitem().

Change only the LFUCache class in src/cachetools/__init__.py. Keep the public
API, sizing behavior, other classes and tests intact.

Runtime is measured on one Python 3.12 worker separately from coding time.
Fill caches of 16, 256 and 4096 distinct integer keys at unit size. Read every
fourth key in insertion order. Time 2048 pairs of popitem() and insertion of a
fresh key, including recording returned pairs. Exclude setup and result checks.
Use one warmup and five fresh runs per size. Measure process CPU time in ns.
At 4096 entries the median cost must be below 20 microseconds per pair.
Hold if fewer than four runs agree beyond a 10% margin or the fourth fastest
time exceeds 1.5 times the second fastest. Smaller sizes are diagnostic.


Edit only src/cachetools/__init__.py. Preserve existing behavior outside this request. Automated checks include the upstream suite and additional contract cases. Use only the supplied source snapshot. No network or external dependencies. Finish within 1200 seconds.

## 7. Header spelling across HTTP forwarding

**Advanced, 20 minutes** | [python-hyper/h11](https://github.com/python-hyper/h11) | `7669ef78b983`

h11 loses original header name casing on the wire. Preserve each supplied spelling and the order of duplicates when sending and forwarding requests, responses and trailers. Keep case-insensitive lookup and lowercase byte names during iteration. On requests send Host first, preserving its spelling. For example, X-Tag and x-tag must retain their separate spellings. Preserve unrelated fields during automatic reframing. Use Transfer-Encoding: chunked and Connection: close when generating those fields. Preserve existing protocol validation.

Edit only h11/_connection.py, h11/_headers.py, h11/_writers.py. Preserve existing behavior outside this request. Automated checks include the upstream suite and additional contract cases. Use only the supplied source snapshot. No network or external dependencies. Finish within 1200 seconds.

## 8. Fallback paths in queries

**Advanced, 20 minutes** | [jmespath/jmespath.py](https://github.com/jmespath/jmespath.py) | `3b635aca174f`

JMESPath rejects the infix keyword or. Allow chained fallback expressions over paths. For example a or b evaluated against an object with only b equal to 3 returns 3. Evaluate the next expression against the original data if a lookup fails, preserve successful values and allow identifiers such as order. Preserve non-null values even if false or empty. Keep the public ast.ORExpression(first, remaining).search(data) interface usable directly. Return None when no expression succeeds. Evaluate left to right. Keep the lexer interface compatible. In 'origin or next' the token types are IDENTIFIER, OR, IDENTIFIER.

Edit only jmespath/ast.py, jmespath/lexer.py, jmespath/parser.py. Preserve existing behavior outside this request. Automated checks include the upstream suite and additional contract cases. Use only the supplied source snapshot. No network or external dependencies. Finish within 1200 seconds.

## 9. Prerelease eligibility across version ranges

**Core, 10 minutes** | [pypa/packaging](https://github.com/pypa/packaging) | `d9c4dab28047`

Packaging loses prerelease policy when combining version ranges. Preserve explicit opt-in within the contributing intervals through union, intersection, subtraction and filtering. For example, removing then re-adding a stable-only minor interval keeps previews off there. Complement clears opt-in, even on double complement. A literal preview pin, including ===, must not opt in neighboring builds.

Apply default fallback over the whole combined range. If no final release matches, emit explicitly admitted previews before deferred ones, preserving input order within each group. Keep duplicates, key functions, iterators, epochs and empty ranges working. Honor explicit overrides. Combining incompatible configured policies raises ValueError containing "different".

Keep equality and hashing sensitive to policy. Subset and disjointness compare membership. Expose the effective opt-in intervals for compatibility as VersionRange._pre_region, a tuple in the same format as _bounds, clipped to membership. It is empty when nothing opts in. Preserve the existing APIs for specifiers, conversion, ranges and filtering.

Edit only src/packaging/_ranges.py, src/packaging/ranges.py, src/packaging/specifiers.py. Preserve existing behavior outside this request. Automated checks include the upstream suite and additional contract cases. Use only the supplied source snapshot. No network or external dependencies. Finish within 600 seconds.

## 10. Undecodable filenames and error messages

**Core, 10 minutes** | [pallets/click](https://github.com/pallets/click) | `231fc865fa13`

Click can leak surrogate escapes when displaying filenames. For bytes, strings with filesystem surrogates and path-like values show valid text and replace undecodable sequences with U+FFFD, including errors and shortened basenames. For example an isolated byte 0xff in a path should display as a single replacement character. Preserve original paths for I/O and error hints. Apply this to format_filename, Path, eager and lazy File conversion, and FileError.format_message(). Accept path-like objects returning bytes or text. Preserve original exception attributes, single quotes around the displayed name, system explanations, and the default 'unknown error' hint.

Edit only src/click/_compat.py, src/click/exceptions.py, src/click/types.py, src/click/utils.py. Preserve existing behavior outside this request. Automated checks include the upstream suite and additional contract cases. Use only the supplied source snapshot. No network or external dependencies. Finish within 600 seconds.
