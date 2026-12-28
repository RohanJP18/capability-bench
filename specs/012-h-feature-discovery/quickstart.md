# Operator runbook | H8

**Development only.** Use the Python 3.12 environment at the repository root. The commands here exercise discovery, independent solution construction and control verification. See [measured results](results.md) for current coverage. The scored experiment remains closed.

## Verify implementation locally

```sh
export PYTHONPATH=. PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONDONTWRITEBYTECODE=1
PKG=experiments/full_application_rl/v13/local_generation_v3
TEST=tests/full_application_rl/v13/local_generation_v3
.venv/bin/python -m pytest -q "$TEST"/test_h8_*.py
.venv/bin/python -m pytest -q tests/full_application_rl/v13
.venv/bin/python -m ruff check "$PKG"/h8_*.py "$TEST"/test_h8_*.py tools/lg3_h8.py tools/lg3_h8_guest.py
.venv/bin/python -m ruff format --check "$PKG"/h8_*.py "$TEST"/test_h8_*.py tools/lg3_h8.py tools/lg3_h8_guest.py
git diff --check
```

Run the Docker integration checks with `H8_GUEST_TESTS=1`. Require the real offline guest and the pinned image. Check the collected test inventory and log any skips. A mock-only run cannot close integration work. Do not execute incoming project code on the host.

## Prepare and inspect

Use a new private directory for each producer revision. The local checkout needs the H5 bare mirrors, V12 image and dependency archive, and H6 locked wheels. Additional development sources need their H8 private registration and bare mirrors. A fresh clone alone cannot reproduce these runs. The prepare command downloads and verifies pure Python wheels. Only the offline guest imports the dependencies.

```sh
ROOT=results/full-application-rl/v13/local-generation-v3/h-v8
RUN="$ROOT/development-001"
.venv/bin/python -m tools.lg3_h8 prepare
cat > "$RUN.json" <<'JSON'
{"origins":["ubernostrum/webcolors","more-itertools/more-itertools"],"limit_bytes":536870912,"per_project":2,"builder_attempts":2}
JSON
.venv/bin/python -m tools.lg3_h8 preflight --run "$RUN" --config "$RUN.json"
.venv/bin/python -m tools.lg3_h8 generate --run "$RUN" --phase smoke --limit-seeds 10000
.venv/bin/python -m tools.lg3_h8 status --run "$RUN"
.venv/bin/python -m tools.lg3_h8 inspect --run "$RUN" --public --position 1
.venv/bin/python -m tools.lg3_h8 replay --run "$RUN"
```

Preflight accepts registered development origins and optional reserved origins, a byte allowance, a draft count per project and an independent builder allowance. The default builder allowance is zero. It binds the image, code digest, project pins and reserved manifest. No held-out source is loaded. Generate twice with the same seed limit to check idempotence. A successful generation can produce zero qualifying tasks. Inspect uses a one-based index and shows public source and ticket only. These are development drafts. Do not publish them.

## Run the complete development command

For an automatic development run use an unused output directory, the above configuration format and a positive builder allowance. The following local command is the path exercised by the fresh multi-family experiment. The pinned inputs must already be provisioned. Keep the checkout stable through the final replay.

```sh
.venv/bin/python -m tools.lg3_h8 pipeline --run "$ROOT/repetition-001" --config "$ROOT/development-02.json" --phase smoke --limit-seeds 10000
```

The command preflights, generates, attempts eligible drafts in order, verifies returned alternatives, replays evidence and prints the development report. It can finish with fewer verified tasks than requested or required. The seed flag is a ceiling. Compare the output with the [measured counts](results.md).

This reconstructs the original input list. The generator, syntax index and guest have changed. The same input on current code is a new experiment. It can choose a different draft at position 3 or assign a different project to the last builder. Use recorded evidence replay to recover the original decisions.

```json
{"origins":["rspeer/ordered-set","ubernostrum/webcolors","more-itertools/more-itertools","scrapy/w3lib","marshmallow-code/marshmallow"],"per_project":2,"builder_attempts":4,"limit_bytes":536870912}
```

## Screen before assigning builders

Use a new directory with a zero builder allowance to see what is available. The screened option ties each interaction to a test inside the seed prefix. It permits smaller groups only if the component calls happened together in that same test. The source record retains attempted cuts, seed bindings and rejection reasons before the draft cap. The default unscreened search still permits inspection of incomplete drafts.

```sh
SCAN="$ROOT/inspect-001"
cat > "$SCAN.json" <<'JSON'
{"origins":["jpvanhal/inflection","more-itertools/more-itertools","rspeer/ordered-set","scrapy/w3lib","ubernostrum/webcolors","mahmoud/boltons"],"per_project":4,"screened":true,"builder_attempts":0,"limit_bytes":536870912}
JSON
.venv/bin/python -m tools.lg3_h8 preflight --run "$SCAN" --config "$SCAN.json"
.venv/bin/python -m tools.lg3_h8 generate --run "$SCAN" --limit-seeds 10000
.venv/bin/python -m tools.lg3_h8 inspect --run "$SCAN" --public --position 1
.venv/bin/python -m tools.lg3_h8 replay --run "$SCAN"
```

For the separate deeper search, the original input to `nested-01` was the following. A fresh pipeline invocation with this allowance spends up to two new builder attempts. Inspecting the stored run requires none.

```json
{"nested":true,"origins":["ubernostrum/webcolors","more-itertools/more-itertools","scrapy/w3lib","rspeer/ordered-set","pytoolz/toolz","jpvanhal/inflection","python-humanize/humanize","joowani/binarytree","mewwts/addict","jmespath/jmespath.py"],"per_project":2,"builder_attempts":2,"limit_bytes":536870912}
```

## Check for previous exposure

Pass every relevant earlier H8 development ledger separately. Missing, duplicated or interrupted inputs invalidate the comparison. The comparison replays each ledger and reconstructs the checked spans, normalized changes and public predicates. An earlier draft can exclude an entire linked group, even if no builder attempted it. A report without prior paths only compares within that run. This command cannot certify that H7 or unlisted prior work has been accounted for. The reported number of ranked tasks is before exposure filtering. Use the separate filtered counts for matching.

```sh
.venv/bin/python -m tools.lg3_h8 overlap --run "$ROOT/screened-01" --prior "$ROOT/development-02" --prior "$ROOT/nested-01"
.venv/bin/python -m tools.lg3_h8 report --run "$ROOT/nested-01" --prior "$ROOT/development-02" --public
.venv/bin/python -m tools.lg3_h8 freeze --run "$ROOT/nested-01" --phase pilot --prior "$ROOT/development-02"
```

The final command should exit nonzero with eight B and two D pairs missing. It performs no agent work.

## Reconstruct cumulative behavior

```sh
.venv/bin/python -m tools.lg3_h8 stage-replay --parent "$ROOT/nested-01" --run "$ROOT/boundary-01"
.venv/bin/python -m tools.lg3_h8 stage-check --parent "$ROOT/nested-01" --run "$ROOT/boundary-repetition-001"
```

The first command rechecks existing receipts. The second requires an unused directory outside the parent, the registered snapshots and the offline guest. It reconstructs each ranked feature in dependency order and runs the entire suite twice per prefix. It must keep all prior successes and exercise each new operation. It does not launch agents, generate staged disclosures or promote the parent.

## Check independent solutions

The next command launches real isolated construction attempts with the inherited H7 runner and current approved budget. It consumes the configured allowance in draft order. A builder sees public source and requirements only. This is construction evidence, separate from an evaluated draw.

```sh
.venv/bin/python -m tools.lg3_h8 construct --run "$RUN"
.venv/bin/python -m tools.lg3_h8 replay --run "$RUN" --phase all
.venv/bin/python -m tools.lg3_h8 report --run "$RUN"
.venv/bin/python -m tools.lg3_h8 freeze --run "$RUN" --phase pilot
```

For debugging a development fixture, use `build --position N` then `verify --position N`, each with the same `--run`. Manual position selection cannot contribute to the automatic scale target. Each position has a single builder reservation. Changes to the worker or generator require a new campaign. A verified feature and a ranked, mechanism-supported candidate are distinct counts.

The pilot check returns a shortfall until eight whole-feature and two performance pairs exist. It checks assignment feasibility only. The future full freeze, solver dispatch, lock, calibration and confirmation commands in the [implementation plan](plan.md) are incomplete. Never interpret an empty queue or a replay exit code of zero as a successful pilot.

## Timing diagnostics

```sh
.venv/bin/python -m tools.lg3_h8 profile --limit-pairs 3
.venv/bin/python -m tools.lg3_h8 profile --replay-profile "$PROFILE_ID"
```

Use the run ID printed by profile. This command looks for historical changes on a previously exposed workload. A speed difference can nominate a candidate. Independent alternatives, exclusive timing, fresh controls and approval of the scored workload are still required.

## Recovery and private evidence

Use `status` during processing. Once the active writer exits, use `resume --run "$RUN"` to account for abandoned reservations, then `replay` to check consistency. Interrupted physical jobs remain spent. Never edit a receipt or relaunch a spent attempt. An interrupted source may need a separate diagnostic edition.

The authoritative ledger is `study.sqlite3`. Content-addressed files are under `artifacts/`. Keep the database, solver transcripts, source trees, tests, private evidence, source registrations and profile folders in the ignored results root. A replay checks recorded evidence without launching agents. Private ledgers and history mirrors remain necessary for reconstruction.

## Reproduce the supply estimate

Run this read-only diagnostic from the same checkout and local source library. It counts static combinations before testing interactions. The parser and call resolver are implementation details of this revision. A different count requires comparing the registered pins, dependency setup and producer digest before interpreting a change in yield. This command never runs project code or accesses confirmation content.

```sh
.venv/bin/python - <<'PY'
import ast
from collections import Counter, defaultdict
from tools.lg3_h8 import h8_contract as contract, h8_controls as controls
from tools.lg3_h8 import h8_extract as extract, h8_sources as sources

totals, projects = Counter(), Counter()
blocked = Counter()
loaded = 0
for origin in sorted(sources.catalog()):
    try:
        snapshot, public, private, _ = sources.load(origin)
    except (ValueError, RuntimeError, OSError) as exc:
        blocked[type(exc).__name__] += 1
        continue
    loaded += 1
    modules, admitted, methods = {}, defaultdict(set), []
    for spans in extract.index_tree(public).values():
        span = spans[0]
        path, name = span["path"], span["name"]
        if any(p.startswith("_") for p in name.split(".")):
            continue
        if path not in modules:
            module = ast.parse(public[path])
            methods_by_line = {(n, f.lineno): f for n, f in contract._definitions(module)}
            modules[path] = module, methods_by_line
        module, definitions = modules[path]
        fn = definitions.get((name, span["line"]))
        if not isinstance(fn, ast.FunctionDef):
            continue
        calls = controls._method_info(module, name, fn)[0]
        calls.update(ast.unparse(c.func) for c in controls._nodes(controls._body(fn))
                     if isinstance(c, ast.Call) and isinstance(c.func, ast.Name))
        methods.append((name, calls))
        admitted["public"].add(name)
        doc = ast.get_docstring(fn) or ""
        if len(doc.split()) >= 4:
            admitted["prose"].add(name)
            args = fn.args.args + fn.args.posonlyargs + fn.args.kwonlyargs
            if fn.returns and all(a.annotation or a.arg in ("self", "cls") for a in args):
                admitted["typed"].add(name)
        if ">>>" in doc:
            try:
                ex = extract.documented(public, [span])["examples"][0]
                contract._check_document(ex["doc"], name, ex["module"])
            except (ValueError, SyntaxError):
                continue
            admitted["examples"].add(name)
    for a, b in [("public", "public"), ("prose", "prose"), ("typed", "typed"),
                 ("examples", "prose"), ("examples", "examples")]:
        n = sum(name in admitted[a] and len((calls & admitted[b]) - {name}) >= 2
                for name, calls in methods)
        totals[a, b] += n
        projects[a, b] += int(n > 0)
print(loaded, dict(blocked))
for pair in sorted(totals):
    print(pair, totals[pair], projects[pair])
PY
```
