"""Synthesize faults on resolved caller/helper boundaries in pinned upstream modules."""

import ast

from .experts import OUT, immutable
from .generation import splice, tree
from .provision import database, execute, persist, seal
from .quality import PROBE, grade_pinned
from .sources import REPOS, dump, snapshot_id
from .verification import read


# Each boundary specifies a consumer and producer change independently.
# Columns are function, clean anchor, injected fault, equivalent rewrite and hard negative.
def catalog():
    yield (
        "cut positions",
        "Partition into contiguous slices in increasing cut-count order.",
        ("partitions", "range(1, n)", "range(1, n+1)", "range(1, len(sequence))", "range(2, n)"),
        ("powerset", "range(len(s) + 1)", "range(1,len(s)+1)", "range(0, 1 + len(s))"),
        [
            ("list(m.partitions('ab'))", [[["a", "b"]], [["a"], ["b"]]]),
            (
                "list(m.partitions([1,2,3]))",
                [[[1, 2, 3]], [[1], [2, 3]], [[1, 2], [3]], [[1], [2], [3]]],
            ),
            ("list(m.partitions(iter('a')))", [[["a"]]]),
            ("list(m.powerset([1]))", [(), (1,)]),
            ("list(m.powerset([]))", [()]),
        ],
    )
    yield (
        "atomic separators",
        "Keep a multi-character separator atomic between complete groups.",
        (
            "intersperse",
            "filler = repeat([e])",
            "filler = repeat(e)",
            "filler = repeat((e,))",
            "filler = repeat([e,e])",
        ),
        (
            "flatten",
            "chain.from_iterable(list_of_lists)",
            "chain.from_iterable(islice(list_of_lists,1,None))",
            "(x for group in list_of_lists for x in group)",
        ),
        [
            ("list(m.intersperse('--','abcd',2))", ["a", "b", "--", "c", "d"]),
            ("list(m.intersperse('xy',range(3),2))", [0, 1, "xy", 2]),
            ("list(m.intersperse('x',[],2))", []),
            ("list(m.flatten([[1],[],[2]]))", [1, 2]),
        ],
    )
    yield (
        "overlap cursor",
        "Replace non-overlapping windows without skipping the next unmatched item.",
        (
            "replace",
            "consume(windows, window_size - 1)",
            "consume(windows, window_size)",
            "consume(windows, n=window_size-1)",
            "consume(windows, 0)",
        ),
        (
            "consume",
            "next(islice(iterator, n, n), None)",
            "next(islice(iterator, n, None), None)",
            "deque(islice(iterator,n), maxlen=0)",
        ),
        [
            (
                "list(m.replace('aaabc',lambda *w: w==('a','a'),'X',window_size=2))",
                ["X", "a", "b", "c"],
            ),
            ("list(m.replace('aaab',lambda *w: w==('a','a'),'Z',window_size=2))", ["Z", "a", "b"]),
            ("list(m.replace('bbb',lambda *w: False,'Z',window_size=2))", ["b", "b", "b"]),
            ("(lambda i:(m.consume(i,2),list(i)))(iter(range(4)))", (None, [2, 3])),
        ],
    )
    yield (
        "projection deduplication",
        "Deduplicate repeated values at each recursion depth, retaining first-seen order.",
        (
            "distinct_combinations",
            "enumerate(pool), key=itemgetter(1)",
            "enumerate(pool), key=itemgetter(0)",
            "enumerate(pool), key=lambda t: t[1]",
            "enumerate(pool), key=lambda t: 0",
        ),
        ("unique_everseen", "seen.add(k)", "seen.add(element)", "seen.update((k,))"),
        [
            ("list(m.distinct_combinations('aab',2))", [("a", "a"), ("a", "b")]),
            ("list(m.distinct_combinations('aabb',2))", [("a", "a"), ("a", "b"), ("b", "b")]),
            ("list(m.distinct_combinations('xyz',0))", [()]),
            ("list(m.unique_everseen('AaB',key=str.lower))", ["A", "B"]),
        ],
    )
    yield (
        "row-major product",
        "Group a rectangular product by row and keep column order, including lazy inputs.",
        ("outer_product", "n=len(ys),", "n=max(1,len(ys)-1),", "n=len(tuple(ys)),", "n=len(ys)+1,"),
        ("_batched", "yield batch", "yield tuple(reversed(batch))", "yield tuple(batch)"),
        [
            ("list(m.outer_product(lambda x,y:x+y,[1,2],[10,20]))", [(11, 21), (12, 22)]),
            ("list(m.outer_product(lambda x,y:x*y,[2],iter([3,4,5])))", [(6, 8, 10)]),
            ("list(m.outer_product(lambda x,y:x+y,[],[1]))", []),
            ("list(m.batched('abc',2))", [("a", "b"), ("c",)]),
        ],
    )
    yield (
        "adjacent duplicates",
        "Return all but the first value of each adjacent key group without reordering.",
        (
            "duplicates_justseen",
            "groupby(iterable, key)",
            "groupby(iterable)",
            "groupby(iterable, key=key)",
            "groupby(iterable, lambda x:0)",
        ),
        (
            "flatten",
            "chain.from_iterable(list_of_lists)",
            "chain.from_iterable(islice(list_of_lists,1,None))",
            "(x for group in list_of_lists for x in group)",
        ),
        [
            ("list(m.duplicates_justseen('AaBBc',key=str.lower))", ["a", "B"]),
            ("list(m.duplicates_justseen('AaBcC',key=str.lower))", ["a", "C"]),
            ("list(m.duplicates_justseen('ab'))", []),
            ("list(m.flatten([[1],[3]]))", [1, 3]),
        ],
    )
    yield (
        "deferred chunk caching",
        "Reading chunks out of order must not lose values or change chunk boundaries.",
        (
            "ichunked",
            "islice(iterator, n - 1)",
            "islice(iterator, n)",
            "islice(iterator, 0, n-1)",
            "islice(iterator, max(0,n-2))",
        ),
        (
            "consume",
            "deque(iterator, maxlen=0)",
            "next(iterator, None)",
            "deque(iter(iterator),maxlen=0)",
        ),
        [
            ("list(map(list,list(m.ichunked(range(7),4))))", [[0, 1, 2, 3], [4, 5, 6]]),
            ("list(map(list,list(m.ichunked(range(9),4))))", [[0, 1, 2, 3], [4, 5, 6, 7], [8]]),
            ("list(m.ichunked([],3))", []),
            ("(lambda i:(m.consume(i),list(i)))(iter(range(4)))", (None, [])),
        ],
    )
    yield (
        "long duration rendering",
        "Use 365-day years with grouped thousands for long durations.",
        (
            "naturaldelta",
            "years = delta.days // 365",
            "years = delta.days // 366",
            "years = divmod(delta.days,365)[0]",
            "years = delta.days // 364",
        ),
        (
            "intcomma",
            "thousands_sep = thousands_separator()",
            "thousands_sep = ''",
            "thousands_sep = str(thousands_separator())",
        ),
        [
            ("m.naturaldelta(365*1000*86400)", "1,000 years"),
            ("m.naturaldelta(365*2000*86400)", "2,000 years"),
            ("m.naturaldelta(60)", "a minute"),
            ("m.intcomma(1234)", "1,234"),
        ],
    )
    yield (
        "decimal round trip",
        "Preserve the decimal separator and fractional precision when grouping numbers.",
        (
            "intcomma",
            'orig = orig.replace(".", decimal_sep)',
            'orig = orig.replace(".", "")',
            'orig = orig.replace(".", decimal_sep, 1)',
            'orig = orig.replace(".", "_")',
        ),
        ("decimal_separator", 'sep = "."', 'sep = ":"', "sep = chr(46)"),
        [
            ("m.intcomma(1234.5,2)", "1,234.50"),
            ("m.intcomma(-123.75)", "-123.75"),
            ("m.intcomma(1000)", "1,000"),
            ("m.decimal_separator()", "."),
        ],
    )


def generate():
    out = []
    for label, spec, c, h, fixtures in catalog():
        if c[0] in {"naturaldelta", "intcomma"}:
            repo = "humanize"
            paths = (
                ("src/humanize/time.py", "src/humanize/number.py")
                if c[0] == "naturaldelta"
                else ("src/humanize/number.py", "src/humanize/i18n.py")
            )
            module = "humanize"
        else:
            repo = "more"
            paths = ("more_itertools/more.py", "more_itertools/recipes.py")
            module = "more_itertools"
        root = tree(repo)
        consumer, helper = paths
        source = ast.parse(root[consumer])
        entry = next(n for n in source.body if isinstance(n, ast.FunctionDef) and n.name == c[0])
        alias = h[0].lstrip("_")
        if not any(
            isinstance(x, ast.Call) and isinstance(x.func, ast.Name) and x.func.id == alias
            for x in ast.walk(entry)
        ):
            raise ValueError("no direct call")
        if not any(
            isinstance(n, ast.ImportFrom)
            and n.module == helper.split("/")[-1][:-3]
            and alias in {a.name for a in n.names}
            for n in source.body
        ):
            raise ValueError("no import")

        def state(i, j, root=root, c=c, h=h, paths=paths):
            return {
                p: splice(root[p], v[0], v[1], v[t])
                for v, p, t in zip((c, h), paths, (i, j), strict=True)
                if t != 1
            }

        states = {
            "reference": {},
            "broken": state(2, 2),
            "alternate": state(3, 3),
            "caller_only": state(1, 2),
            "helper_only": state(2, 1),
            "negative": state(4, 1),
        }
        cases = {
            label + "/" + str(i): (module, expr, repr(expected))
            for i, (expr, expected) in enumerate(fixtures)
        }
        # Independent maintenance case protects correct behavior in the same package.
        cases[label + "/stable"] = (
            module,
            "m.intcomma(5)" if repo == "humanize" else "list(m.repeat_each('a',2))",
            "'5'" if repo == "humanize" else "['a', 'a']",
        )
        rev = REPOS[repo][2] or REPOS[repo][1]
        out.append(
            dict(
                id=snapshot_id([repo, rev, states["broken"]]),
                repo=repo,
                revision=rev,
                split="train",
                origin="dependency",
                mechanism=label,
                requirement=spec,
                functions=[c[0], h[0]],
                files=list(paths),
                states=states,
                cases=cases,
            )
        )
    return out


def public(s):
    return dict(
        task=s["id"],
        repository=s["repo"],
        requirement=s["requirement"],
        fixtures=[s["cases"][s["mechanism"] + "/0"]],
    )


def target(profile):
    if profile["profile"] not in {"ceiling", "mixed"}:
        raise ValueError("ungraded profile")
    harder = profile["profile"] == "ceiling"
    return dict(
        functions=3 if harder else 2,
        policy="extend formatting dependency chain"
        if harder
        else "collect two-file boundary faults",
        profile=snapshot_id(profile),
    )


def chain():
    repo = "humanize"
    rev = REPOS[repo][1]
    label = "duration locale propagation"
    cols = [
        (
            "time",
            "naturaldelta",
            "years = delta.days // 365",
            "years = delta.days // 366",
            "years = divmod(delta.days,365)[0]",
        ),
        (
            "number",
            "intcomma",
            "orig = str(value)",
            "orig = str(int(value)+1)",
            "orig = f'{value}'",
        ),
        ("i18n", "thousands_separator", 'sep = ","', 'sep = " "', "sep = chr(44)"),
    ]
    paths = ["src/humanize/" + v[0] + ".py" for v in cols]
    root = tree(repo)
    for i in range(2):
        entry = next(
            f
            for f in ast.parse(root[paths[i]]).body
            if isinstance(f, ast.FunctionDef) and f.name == cols[i][1]
        )
        if not any(
            isinstance(x, ast.Call) and isinstance(x.func, ast.Name) and x.func.id == cols[i + 1][1]
            for x in ast.walk(entry)
        ):
            raise ValueError("edge drift")
    bad = {p: splice(root[p], v[1], v[2], v[3]) for p, v in zip(paths, cols, strict=True)}
    alt = {p: splice(root[p], v[1], v[2], v[4]) for p, v in zip(paths, cols, strict=True)}
    states = dict(
        reference={},
        broken=bad,
        alternate=alt,
        negative={
            paths[0]: splice(root[paths[0]], cols[0][1], cols[0][2], "years = delta.days // 364")
        },
    )
    states.update({"remaining_" + v[1]: {p: bad[p]} for p, v in zip(paths, cols, strict=True)})
    cases = {
        label + "/" + str(i): ("humanize", expr, repr(val))
        for i, (expr, val) in enumerate(
            [
                ("m.naturaldelta(365*1500*86400)", "1,500 years"),
                ("m.naturaldelta(365*2201*86400)", "2,201 years"),
                ("m.thousands_separator()", ","),
                ("m.intcomma(1203)", "1,203"),
                ("m.naturaldelta(60)", "a minute"),
                ("m.intcomma(25.75,2)", "25.75"),
            ]
        )
    }
    return dict(
        id=snapshot_id([repo, rev, bad]),
        repo=repo,
        revision=rev,
        origin="dependency",
        split="train",
        functions=[v[1] for v in cols],
        files=paths,
        mechanism=label,
        states=states,
        cases=cases,
        requirement=(
            "Render whole years with default locale grouping, preserving exact "
            "quantities and sub-year durations."
        ),
    )


def validate(gold, a, b):
    allowed = [
        {"reference", "broken", "alternate", "helper_only", "caller_only", "negative"},
        {
            "reference",
            "broken",
            "alternate",
            "remaining_naturaldelta",
            "remaining_intcomma",
            "remaining_thousands_separator",
            "negative",
        },
    ]
    if a != b or set(a) not in allowed or a["reference"] != gold or a["alternate"] != gold:
        raise ValueError("unstable or failed positive")
    miss = {k: sorted(x for x in gold if o.get(x) != gold[x]) for k, o in a.items()}
    for name in set(a) - {"reference", "alternate"}:
        if (
            a[name].keys() != gold.keys()
            or not any(k.endswith("/1") for k in miss[name])
            or len(miss[name]) == len(gold)
        ):
            raise ValueError("missing negative or interaction: " + name)
    if not any(k.endswith("/0") for k in miss["broken"]) or a["negative"] == a["broken"]:
        raise ValueError("public or negative")
    return miss


def observe(task):
    base = tree(task["repo"])
    files = {**base, "states.json": dump(task["states"])}
    code = "CASES=" + repr({k: v[:2] for k, v in task["cases"].items()}) + "\n" + PROBE
    script = (
        "probe="
        + repr(code)
        + "\n"
        + r"""
import json,subprocess,sys
from pathlib import Path
states=json.loads(Path("states.json").read_text())
clean={p:Path(p).read_text() for p in states['broken']}
obs={}
for k,edits in states.items():
    for p,s in {**clean,**edits}.items():Path(p).write_text(s)
    obs[k]=json.loads(subprocess.check_output([sys.executable,'-B','-c',probe],timeout=6))
print(json.dumps(obs))
"""
    )
    return execute(files, script, permit=seal(files, script))


def qualify():
    db = database()
    feedback = target(read(db, "profiles")["paired"])
    persist(db, "feedback", "generator", feedback)
    tasks = generate() + ([chain()] if feedback["functions"] == 3 else [])
    immutable(
        OUT / "edge_protocol.json",
        dict(
            candidates=snapshot_id(tasks),
            ids=[s["id"] for s in tasks],
            gate=(
                "both controls and all three incomplete repairs must fail shared hidden "
                "caller check; repeat twice; native reference and alternate"
            ),
        ),
    )
    for task in tasks:
        i = task["id"]
        if i in read(db, "edges"):
            continue
        gold = {k: v[2] for k, v in task["cases"].items()}
        a, b = observe(task), observe(task)
        try:
            miss = validate(gold, a, b)
        except ValueError as e:
            persist(db, "edge_rejected", i, dict(task=task, observations=[a, b], reason=str(e)))
            print(task["mechanism"], str(e), flush=True)
            continue
        persist(db, "edges", i, dict(task=task, observations=[a, b], miss=miss))
        print(task["mechanism"], "passed", flush=True)
    db.close()


def positives():
    db = database()
    from concurrent.futures import ThreadPoolExecutor

    grouped = {}
    done = read(db, "edge_native")
    for k, rec in read(db, "edges").items():
        task = rec["task"]
        for name in ("reference", "alternate"):
            tag = k + "/" + name
            if tag not in done:
                changes = task["states"][name]
                group = grouped.setdefault(
                    snapshot_id([task["repo"], changes]),
                    dict(tags=[], repo=task["repo"], changes=changes, cases={}),
                )
                group["tags"].append(tag)
                group["cases"].update(task["cases"])
    items = list(grouped.values())
    with ThreadPoolExecutor(max_workers=2) as pool:
        for i in range(0, len(items), 2):
            work = [
                (v, pool.submit(grade_pinned, v["repo"], v["changes"], v["cases"]))
                for v in items[i : i + 2]
            ]
            for v, future in work:
                g = future.result()
                if g["reward"] != 1:
                    raise ValueError((v["tags"], g["failed"], g["native_failed"]))
                for tag in v["tags"]:
                    persist(db, "edge_native", tag, g)
                    print(tag[:8], tag.split("/")[1], g["n_pass"], flush=True)
    db.close()


if __name__ == "__main__":
    qualify()
    positives()
