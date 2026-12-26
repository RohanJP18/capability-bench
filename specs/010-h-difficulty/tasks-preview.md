# The ten tasks in the H6 pilot

These requests accompany actual source snapshots from ten different projects. The text below comes from the solver packages. Each title is an editorial label. The solver gets the request and the Python source. The grading tests and reference implementation stay separate.

[Results](results.md) | [Method](plan.md) | [Acceptance criteria](spec.md)

To open the workspaces, run these commands from the repository root in the prepared Python 3.12 environment.

```sh
python -m tools.prepare_lg3_source_inputs --mode h6
python -m tools.lg3_h_v6 public-preview ./h6-preview
```

Each directory contains `TASK.md`, its historical notices and a `source/` tree. Use the ID prefix below to find a particular directory.

## 1. Bound TOML dotted keys at the recursion limit

**Core, 10 minutes** | [hukkin/tomli](https://github.com/hukkin/tomli) | `be62cdd2e728`

Tomli accepts dotted keys of unbounded depth. The maximum number of parts is the Python recursion limit. Apply it independently to each key, including table headers, arrays of tables and inline tables. An enclosing table does not contribute to the depth of an individual key. Quoted dots stay inside a single part. For example 'a.b' in quotes is one part. Accept a key exactly at the limit. Above it raise RecursionError with the message "TOML key has more than the allowed N parts", substituting the numeric limit for N.

Edit only src/tomli/\_parser.py. Preserve existing behavior outside this request. Automated checks include the upstream suite and additional contract cases. Use only the supplied source snapshot. No network or external dependencies. Finish within 600 seconds.

## 2. Keep terminal output readable after malformed title commands

**Core, 10 minutes** | [tartley/colorama](https://github.com/tartley/colorama) | `96a7deebff8a`

Colorama can interrupt output when a terminal title command is missing its title field. An incomplete OSC sequence must leave surrounding plain text readable and later writes usable. In strip mode remove the incomplete control sequence and color controls without swallowing adjacent text. For example, a missing title followed by red text and reset should leave the text. When conversion is enabled with a terminal backend, keep valid title updates for commands 0 and 2. Ignore missing arguments, invalid terminators and unsupported commands.

Edit only colorama/ansi.py, colorama/ansitowin32.py. Preserve existing behavior outside this request. Automated checks include the upstream suite and additional contract cases. Use only the supplied source snapshot. No network or external dependencies. Finish within 600 seconds.

## 3. Parse inline comments without changing legacy behavior

**Core, 10 minutes** | [pytest-dev/iniconfig](https://github.com/pytest-dev/iniconfig) | `6368c7606b0f`

IniConfig currently treats inline comments as data. Support IniConfig.parse(path, data=text, strip\_inline\_comments=True). By default strip comments beginning with # or ; even without preceding spaces, on both assignment and continuation lines. For example x=2;old becomes 2. Accept both = and : separators, remove whitespace before comments, keep empty values, and separate continued lines with newlines. Preserve typed access and original section and option line numbers. Both the existing constructor and the new method with stripping disabled retain literal inline comments.

Edit only src/iniconfig/\_\_init\_\_.py, src/iniconfig/\_parse.py. Preserve existing behavior outside this request. Automated checks include the upstream suite and additional contract cases. Use only the supplied source snapshot. No network or external dependencies. Finish within 600 seconds.

## 4. Remove multiline markup and decode text once

**Core, 10 minutes** | [pallets/markupsafe](https://github.com/pallets/markupsafe) | `21b16ebf6a76`

Markup.striptags leaves parts of multiline tags and comments in the returned text. Remove whole tags and comments even across line breaks and when comments contain &gt;. Preserve adjacent text, collapse whitespace and unescape entities as before. For example a&lt;!-- x --&gt;b should become ab. Trim the ends, collapse internal whitespace to single spaces and decode entities exactly once. Escaped markup remains visible as text.

Edit only src/markupsafe/\_\_init\_\_.py. Preserve existing behavior outside this request. Automated checks include the upstream suite and additional contract cases. Use only the supplied source snapshot. No network or external dependencies. Finish within 600 seconds.

## 5. Evict tied cache entries efficiently after updates

**Advanced, 20 minutes** | [tkem/cachetools](https://github.com/tkem/cachetools) | `fa652eb77518`

Cachetools | LFU eviction order | H6 v1

When entries have equal use counts, LFUCache sometimes drops the most recently
used one. With capacity two, insert A then B, read B then A, and insert C.
B should leave and A and C should remain.

Evict the least frequently used entry. Break ties by evicting the one used
least recently. Insertion counts as one use. Successful reads and overwrites
each count as another use. Membership checks do not count. Deletion and clear
discard usage history. Reinsertion starts fresh. Apply this rule both when
making room and when returning a key and value from popitem().

Change only the LFUCache class in src/cachetools/\_\_init\_\_.py. Keep the public
API, sizing behavior, other classes and tests intact.

Runtime is measured on one Python 3.12 worker separately from coding time.
Fill caches of 16, 256 and 4096 distinct integer keys at unit size. Read every
fourth key in insertion order. Time 2048 pairs of popitem() and insertion of a
fresh key, including recording returned pairs. Exclude setup and result checks.
Use one warmup and five fresh runs per size. Measure process CPU time in ns.
At 4096 entries the median cost must be below 20 microseconds per pair.
Hold if fewer than four runs agree beyond a 10% margin or the fourth fastest
time exceeds 1.5 times the second fastest. Smaller sizes are diagnostic.

For the 2048-pair workload at 4096, repeat the full block (warmup and five
fresh runs) 5 times. Average corresponding run times across blocks,
rounding down to whole ns, to get five samples for the rules above.

Also measure the first evictions after updates. Use the same capacities and
unit sizes. In each workload the integer keys form an increasing arithmetic
progression starting in [0, 2^24), with odd step from 3 through 999. Index
from zero. Start each round by filling a fresh cache with value -key.
Read the keys at indices 3, 7, 11, ... twice each. For each index 7, 15,
23, ... delete the key and immediately reinsert it with value -key. Then
visit all indices in reverse, overwriting odd indices with key + 1 and
reading even indices.

Time 8 consecutive popitem() calls (record each result), followed by 8
insertions of the next fresh keys with value -key. Count this burst as
8 pairs. Sum the process CPU nanoseconds for 32 such bursts per run.
Exclude all setup, updates and checks. Check the reads, returned pairs,
size and remaining contents. After one full warmup, take one fresh round
from each of five measured runs in turn until every run has 32 rounds.
At 4096 entries the median burst cost per pair must be below 24 times
the median cost per pair of a fixed grading baseline on the 2048-pair
workload at 4096. Calibrate once before solving on the same worker image
and round the limit down to whole ns after multiplying. Apply the same
margin and dispersion rules to this separate limit.
Both workloads must pass. Smaller sizes are diagnostic.


Edit only src/cachetools/\_\_init\_\_.py. Preserve existing behavior outside this request. Automated checks include the upstream suite and additional contract cases. Use only the supplied source snapshot. No network or external dependencies. Finish within 1200 seconds.

## 6. Carry hook defaults from registration through dispatch

**Advanced, 20 minutes** | [pytest-dev/pluggy](https://github.com/pytest-dev/pluggy) | `9bc6c40cc19d`

Pluggy rejects plugins that require a parameter declared with a default in the hook specification. Accept them whether the plugin or the spec is registered first. Still reject required parameters absent from the spec. For example, with a spec send(item, copies=2), an implementation send(item, copies) should receive 2 when called with only item. Honor multiple positional-or-keyword defaults independently. Explicit arguments override spec defaults, including falsey values such as None, False, 0 and the empty string. Apply these rules to direct hook calls, call\_extra (including temporary methods), and call\_historic for current plugins and later replay. Keep implementations that take fewer arguments working. An implementation's own optional parameters still use its own defaults even when the caller supplies a value.

Edit only src/pluggy/\_hooks.py, src/pluggy/\_manager.py. Preserve existing behavior outside this request. Automated checks include the upstream suite and additional contract cases. Use only the supplied source snapshot. No network or external dependencies. Finish within 1200 seconds.

## 7. Preserve header spelling and ordering across HTTP hops

**Advanced, 20 minutes** | [python-hyper/h11](https://github.com/python-hyper/h11) | `7669ef78b983`

h11 loses original header name casing on the wire. Preserve each supplied spelling and the order of duplicates when sending and forwarding requests, responses and trailers. Keep case-insensitive lookup and lowercase byte names during iteration. On requests send Host first, preserving its spelling. For example, X-Tag and x-tag must retain their separate spellings. Preserve unrelated fields during automatic reframing. Use Transfer-Encoding: chunked and Connection: close when generating those fields. Preserve existing protocol validation.

Preserve Host-first ordering when write\_headers is called directly as well as when a request is sent. Keep the supplied spelling in both cases.

Edit only h11/\_connection.py, h11/\_headers.py, h11/\_writers.py. Preserve existing behavior outside this request. Automated checks include the upstream suite and additional contract cases. Use only the supplied source snapshot. No network or external dependencies. Finish within 1200 seconds.

## 8. Separate required network prefixes from host bit checks

**Core, 10 minutes** | [python-validators/validators](https://github.com/python-validators/validators) | `c6a211248a46`

The IPv4 and IPv6 validators conflate requiring a CIDR prefix with rejecting host bits. Support the same independent keyword options on both validators. With cidr=True (the default), accept bare addresses and networks. strict=True requires exactly one prefix separator. host\_bit=False rejects addresses with nonzero host bits inside a network. host\_bit defaults to True. For example, 192.0.2.15/24 passes with strict=True and fails when host\_bit=False. With cidr=False, accept only a single address and ignore both options. Reject invalid prefixes and mismatched address families through the existing false-valued ValidationError. Preserve the True result on success and all other APIs.

Edit only src/validators/\_\_init\_\_.py, src/validators/ip\_address.py. Preserve existing behavior outside this request. Automated checks include the upstream suite and additional contract cases. Use only the supplied source snapshot. No network or external dependencies. Finish within 600 seconds.

## 9. Carry prerelease policy through version range operations

**Advanced, 20 minutes** | [pypa/packaging](https://github.com/pypa/packaging) | `d9c4dab28047`

Packaging loses prerelease policy when combining version ranges. Preserve explicit opt-in within the contributing intervals through union, intersection, subtraction and filtering. For example, removing then re-adding a stable-only minor interval keeps previews off there. Complement clears opt-in, even on double complement. A literal preview pin, including ===, must not opt in neighboring builds.

Apply default fallback over the whole combined range. If no final release matches, emit explicitly admitted previews before deferred ones, preserving input order within each group. Keep duplicates, key functions, iterators, epochs and empty ranges working. Honor explicit overrides. Combining incompatible configured policies raises ValueError containing "different".

Keep equality and hashing sensitive to policy. Subset and disjointness compare membership. Expose the effective opt-in intervals for compatibility as VersionRange.\_pre\_region, a tuple in the same format as \_bounds, clipped to membership. It is empty when nothing opts in. Preserve the existing APIs for specifiers, conversion, ranges and filtering.

An explicitly configured prerelease policy overrides the opt-in region. Keep that region empty under a configured policy and match SpecifierSet. Membership includes arbitrary non-version strings when admitted by full(). Account for those strings in subset checks. Complementing full retains its arbitrary flag while empty for the round trip. Union of two empty ranges retains that flag, intersection at empty clears it, and widening cannot reactivate an inert flag. A difference that removes nothing preserves its left operand exactly. A difference that shrinks the bounds drops arbitrary admission. Preserve canonical equality at the minimum version 0.dev0 under union and double complement, subject to the stated prerelease rules.

Edit only src/packaging/\_ranges.py, src/packaging/ranges.py, src/packaging/specifiers.py. Preserve existing behavior outside this request. Automated checks include the upstream suite and additional contract cases. Use only the supplied source snapshot. No network or external dependencies. Finish within 1200 seconds.

## 10. Display undecodable filenames consistently

**Core, 10 minutes** | [pallets/click](https://github.com/pallets/click) | `231fc865fa13`

Click can leak surrogate escapes when displaying filenames. For bytes, strings with filesystem surrogates and path-like values show valid text and replace undecodable sequences with U+FFFD, including errors and shortened basenames. For example an isolated byte 0xff in a path should display as a single replacement character. Preserve original paths for I/O and error hints. Apply this to format\_filename, Path, eager and lazy File conversion, and FileError.format\_message(). Accept path-like objects returning bytes or text. Preserve original exception attributes, single quotes around the displayed name, system explanations, and the default 'unknown error' hint.

Edit only src/click/\_compat.py, src/click/exceptions.py, src/click/types.py, src/click/utils.py. Preserve existing behavior outside this request. Automated checks include the upstream suite and additional contract cases. Use only the supplied source snapshot. No network or external dependencies. Finish within 600 seconds.
