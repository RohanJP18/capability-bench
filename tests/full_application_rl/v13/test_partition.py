from dataclasses import replace
from itertools import chain

import pytest

from experiments.full_application_rl.v13 import partition as p


def test_split_bridge():
    data = [
        p.Content("a", "A", "train", sources=("def f(item):\n    x=item*7\n    return x",)),
        p.Content("b", "B", "train", sources=("def f(item):\n    y=item*7\n    return y",)),
        p.Content("c", "C", "test", parents=("b",)),
        p.Content("d", "D", "train", revisions=("rev",)),
        p.Content("e", "E", "test", revisions=("rev",)),
        p.Content("f", "A", "train", issue="separate unrelated implementation"),
        p.Content("g", "G", "legacy", repairs=(("x<y", "x<=y"),)),
        p.Content("h", "H", "train", repairs=(("x<y", "x<=y"), ("a+b", "a-b"))),
    ]
    result = p.cluster(data)
    assert result.quarantined == tuple("abcdegh")
    assert result.components["a"] == result.components["c"] != result.components["f"]
    assert result.components["d"] != result.components["e"]
    assert result == p.cluster(reversed(data))


@pytest.mark.parametrize("same_file", [False, True])
@pytest.mark.parametrize("repair", [False, True])
def test_shingles_for_each_component_despite_padding(same_file, repair):
    def row(key, role, divisor, noise):
        source = f"def compute(x):\n a=x+1\n b=a*2\n c=b-3\n return c//{divisor}"
        if not repair:
            sources = (source + "\n" + noise,) if same_file else (source, noise)
            return p.Content(key, key, role, sources=sources)
        before = "def calc(x):\n a=x+2\n return a//6"
        after = before.replace("//6", f"//{divisor}")
        changed = noise.replace("save()", "save_now()").replace("other()", "replacement()")
        edits = (
            ((before + "\n" + noise, after + "\n" + changed),)
            if same_file
            else ((before, after), (noise, changed))
        )
        return p.Content(key, key, role, repairs=edits)

    a = row("a", "train", 12, "def write(x):\n save()\n return record(x, timestamp())")
    b = row("b", "sealed", 13, "def process_request():\n data=other()\n return decode(data)")
    if not repair and not same_file:
        x, y = [p._windows(p._tokens(item.sources[0]), 5) for item in (a, b)]
        assert (len(x), len(y), len(x & y)) == (21, 21, 20)
    c = p.Content("c", "C", "train", parents=("a",))
    report = p.cluster([a, b, c])
    assert ("a", "b", "shingle") in report.edges
    assert report.quarantined == ("a", "b", "c") and report == p.cluster([c, b, a])
    unrelated = p.Content(
        "clean", "C", "dev", sources=("def transform(s): return hex(int(s.strip()))",)
    )
    assert not p.cluster([a, unrelated]).quarantined


def test_equal_count_reordered_dispatch_calls_keep_argument_identity():
    simple = ("def f(): dispatch('a',strict=False)", "def f(): dispatch('a',strict=True)")
    composite = (
        "def g(): dispatch('a',strict=False); dispatch('b',stale=True)",
        "def g(): dispatch('b',stale=False); dispatch('a',strict=True)",
    )
    for direction in (1, -1):
        left, right = simple[::direction], composite[::direction]
        assert transferred(left, right).edges == (("a", "b", "exact"),)
        assert ("a", "b", "exact") not in transferred(left, right[::-1]).edges
        different = tuple(s.replace("'a'", "'different'") for s in right)
        assert ("a", "b", "exact") not in transferred(left, different).edges


def test_typed_literals_and_near_copies():
    a = p.Content("a", "A", "train", sources=("def f(): return 1",))
    b = p.Content("b", "B", "test", sources=("def f(): return True",))
    assert not p.cluster([a, b]).quarantined
    assert p.cluster(
        [replace(a, issue="word " * 50 + "a"), replace(b, issue="word " * 50 + "b")]
    ).quarantined
    failures = tuple((str(i), str(i + 2)) for i in range(4))
    assert p.cluster([replace(a, failures=failures), replace(b, failures=failures)]).quarantined
    assert not p.cluster(
        [replace(a, failures=failures), replace(b, failures=failures[:3])]
    ).quarantined


def planted_pairs():
    """Five fixed strata. Every positive has a distinct sibling control."""
    a, b = p.Content("a", "A", "train"), p.Content("b", "B", "sealed")
    for i in range(20):
        starter = f"def calc{i}(value):\n    old=value+{i}\n    return old"
        left = replace(a, sources=(starter,))
        yield (
            "exact",
            left,
            replace(b, sources=(starter,)),
            replace(b, sources=(f"def parse{i}(): return str({i})",)),
        )
        yield (
            "renamed",
            left,
            replace(b, sources=(starter.replace("old", "temp"),)),
            replace(b, sources=(f"def parse{i}(v): return abs(v-{i})",)),
        )

        def changes(primary, secondary, reverse=False):
            first, second = ("lower", "upper") if not reverse else ("lo", "hi")
            arg = "x" if not reverse else "number"
            lines = [f"{first}={arg}+{primary}", f"{second}={arg}*{secondary}"]
            if reverse:
                lines.reverse()
            src = f"def bounds({arg}): " + "; ".join(lines) + f"; return {first},{second}"
            return ((src, src.replace("+", "-").replace("*", "//")),)

        yield (
            "reordered",
            replace(a, repairs=changes(i + 1, i + 3)),
            replace(b, repairs=changes(i + 1, i + 3, True)),
            replace(b, repairs=changes(80 + i, 120 + i, True)),
        )
        n = 60 + i
        subject = ("parser", "uploader", "decoder", "cache", "renderer")[i // 4]
        before, after, negative = (
            (f"limit {n}", f"threshold {n} incorrect", f"threshold {n + 1} incorrect"),
            (
                f"The {subject} accepts files larger than {n} bytes",
                f"Files over {n} bytes are allowed by the {subject}",
                f"Files over {n} bytes are not allowed by the {subject}",
            ),
            (
                f"The {subject} rejects requests below {n} bytes",
                f"Requests under {n} bytes are rejected by the {subject}",
                f"Requests above {n} bytes are rejected by the {subject}",
            ),
            (
                f"The {subject} drops entries after {n} seconds",
                f"Entries are discarded by the {subject} after {n} seconds",
                f"Entries are discarded by the {subject} after {n} minutes",
            ),
        )[i % 4]
        yield (
            "paraphrased",
            replace(a, issue=before),
            replace(b, issue=after),
            replace(b, issue=negative),
        )

        def nested(name, amount):
            src = f"def {name}(v): return v+{amount}"
            return ((src, src.replace("+", "-")),)

        yield (
            "nested",
            replace(a, repairs=nested("calc", i)),
            replace(b, repairs=nested("wrapper():\n def compute", i)),
            replace(b, repairs=nested("wrapper():\n def subtract", i + 50)),
        )


def test_planted():
    from collections import Counter
    from dataclasses import asdict

    rows = tuple(planted_pairs())
    frozen = p.digest([(kind, asdict(a), asdict(b), asdict(c)) for kind, a, b, c in rows])
    print("Planted fixture digest", frozen)
    assert frozen == "3d22d58c123e76406f6190f4ec287c7a69cb06add2604fe610df8dcf78b9d5a2"
    hits, alerts = Counter(), Counter()
    for kind, a, b, c in rows:
        if kind == "reordered":
            assert not set(a.repairs).intersection(b.repairs)
            shared = p._features(a)[0] & p._features(b)[0]
            assert len(shared) == 2 and all(x[0] == "statements" for x in shared)
        if kind == "paraphrased":
            assert not (
                a.repairs or b.repairs or a.sources or b.sources or a.failures or b.failures
            )
        hits[kind] += bool(p.cluster((a, b)).quarantined)
        alerts[kind] += bool(p.cluster((a, c)).quarantined)
    print("Planted hits", dict(hits), "distinct alerts", dict(alerts))
    assert len(hits) == 5 and set(hits.values()) == {20}
    assert sum(alerts.values()) <= 10


def test_paraphrase_requires_numbers_polarity_and_subject_agreement():
    a = p.Content("a", "A", "train", issue="The encoder incorrectly accepts payloads over 37 bytes")
    b = p.Content("b", "B", "sealed", issue="Payloads above 37 bytes are allowed by the encoder")
    assert p.cluster([a, b]).quarantined == ("a", "b")
    for start, replacement in (
        ("above", "below"),
        ("allowed", "not allowed"),
        ("37", "-37"),
        ("37", "37.2"),
        ("encoder", "decoder"),
        ("bytes", "bits"),
    ):
        assert not p.cluster([a, replace(b, issue=b.issue.replace(start, replacement))]).quarantined


def test_global_assignment():
    rows = [
        p.Candidate(t, "A", o, c, "mechanism")
        for t, o, c in [("a", "H", "x"), ("b", "H", "y"), ("c", "B", "x")]
    ]
    cells = (("A", "H", 1), ("A", "B", 1))
    assert p.assign(rows, cells, p.Floors()).selected == ("b", "c")
    assert p.assign(rows, cells, p.Floors(), limit=1).status == "BLOCKED"
    assert p.assign(rows[:1], cells, p.Floors()).status == "HOLD"


def main_candidates():
    slots = p.cells(tuple(str(i) for i in range(10)))
    rows = []
    for i, (family, origin) in enumerate(chain.from_iterable([(f, o)] * n for f, o, n in slots)):
        rows.append(
            p.Candidate(
                f"{i:03}",
                family,
                origin,
                f"c{i}",
                f"m{i % 30}",
                stateful=i < 29,
                feature=origin == "H",
                new=family in ("0", "1"),
                capabilities=(
                    (
                        "boundaries",
                        "ordering",
                        "grouping",
                        "sentinel",
                        "argument",
                        "state",
                        "error",
                        "arithmetic",
                        "iteration",
                        "mapping",
                    )[i % 10],
                ),
            )
        )
    rows.append(replace(rows[0], task="zzz", stateful=True))
    rows[0] = replace(rows[0], stateful=False)
    rows[29] = replace(rows[29], stateful=True)
    return rows


def test_exact_cells():
    rows = main_candidates()
    families = tuple(map(str, range(10)))
    result = p.main_assignment(rows, families, families[:3])
    assert result.status == "ACCEPT" and len(result.selected) == 150
    assert "zzz" in result.selected and "000" not in result.selected
    assert p.main_assignment(rows[::-1], families, families[:3]) == result
    assert p.main_assignment(rows[:-1], families, families[:3]).status == "HOLD"
    assert p.main_assignment(rows, families, families[:2]).status == "HOLD"
    uneven = [replace(row, mechanism="common") if i > 40 else row for i, row in enumerate(rows)]
    assert p.main_assignment(uneven, families, families[:3]).status == "HOLD"
    only_third = [replace(row, new=(row.family == "2")) for row in rows]
    assert p.main_assignment(only_third, families, families[:3]).status == "HOLD"
    with pytest.raises(ValueError):
        p.cells(families[:-1])


def test_exact_boundaries_and_components():
    with pytest.raises(ValueError):
        p.cluster([p.Content("a", "A", "train", parents=("",))])
    a = p.Content("a", "A", "train", repairs=(("def x(): return foo+1", "def x(): return foo-1"),))
    b = p.Content("b", "B", "dev", repairs=(("def y(): return foo+1", "def y(): return foo-1"),))
    assert p.cluster((a, b)).quarantined == ("a", "b")
    a = replace(a, repairs=(), issue="one two three four five six seven eight nine")
    b = replace(b, repairs=(), issue="one two three four five six seven eight ten")
    assert not p.cluster((a, b)).quarantined
    assert p.cluster((a, replace(b, issue=a.issue + " and many more"))).quarantined
    same = replace(b, family="A", role="train", issue="")
    assert p.cluster((a, same)).components["a"] != p.cluster((a, same)).components["b"]


@pytest.mark.parametrize(
    "pattern",
    [
        "def f(x, /): return x+1",
        "def f(x): return x+1",
        "def f(*, x): return x+1",
        "def f(*x): return x[0]+1",
        "def f(**x): return x['a']+1",
        "def f(x):\n def inner(z=x): return z+x+1\n return inner()",
        "def f(x): return (lambda z: x+z+1)(x)",
        "def f(x): return [z+x+1 for z in x]",
    ],
)
def test_parameter_rename_cannot_cross_roles(pattern):
    renamed = pattern.replace("x", "y")
    a = p.Content("a", "A", "train", repairs=((pattern, pattern.replace("+1", "-1")),))
    b = p.Content("b", "B", "sealed", repairs=((renamed, renamed.replace("+1", "-1")),))
    assert p.cluster([a, b]).quarantined == ("a", "b")


def test_free_names_and_keyword_calls_preserve_behavior():
    a = p.Content("a", "A", "train", sources=("def f(x): return x + left",))
    b = p.Content("b", "B", "sealed", sources=("def f(y): return y + right",))
    assert not p.cluster([a, b]).quarantined
    a = replace(a, sources=("def f(x): return work(x=x)",))
    b = replace(b, sources=("def f(y): return work(y=y)",))
    assert not p.cluster([a, b]).quarantined


def test_generic_starter_collision_even_when_repair_is_different():
    def row(name, role, typevar, param, index):
        before = f"def f[{typevar}]({param}:list[{typevar}])->{typevar}: return {param}[0]"
        return p.Content(
            name,
            name,
            role,
            sources=(before,),
            repairs=((before, before.replace("[0]", f"[{index}]")),),
        )

    a, b = row("a", "train", "T", "x", 1), row("b", "sealed", "U", "y", -1)
    assert p.cluster([a, b]).edges == (("a", "b", "exact"),)
    assert p.cluster([a, b]).quarantined == ("a", "b")
    assert ("a", "b", "exact") not in p.cluster(
        [replace(a, sources=()), replace(b, sources=())]
    ).edges


@pytest.mark.parametrize(
    "left,right",
    [
        ("def f[T: (int,str)](x:T)->T: return x", "def f[U: (int,str)](y:U)->U: return y"),
        ("async def f[T, U:T](x:U)->T: return x", "async def f[A, B:A](y:B)->A: return y"),
        (
            "def f[*Ts, **P](x:tuple[*Ts],y:Callable[P,int]): return x",
            "def f[*Us, **Q](a:tuple[*Us],b:Callable[Q,int]): return a",
        ),
        (
            "class Box[T](Base[T]):\n def f[U:T](self,x:U)->T: return x",
            "class Box[A](Base[A]):\n def f[B:A](this,y:B)->A: return y",
        ),
        ("type Pair[T] = tuple[T,T]", "type Pair[U] = tuple[U,U]"),
        (
            "def f[T](x:T):\n def inner[T](y:T): return T\n return x,inner,T",
            "def f[U](z:U):\n def nested[V](w:V): return V\n return z,nested,U",
        ),
        ("def f[T](T:T=external)->T: return T", "def f[U](x:U=external)->U: return x"),
    ],
)
def test_generic_type_scope_renames(left, right):
    import ast

    def norm(text):
        return ast.dump(p._Normalize().visit(ast.parse(text)))

    assert norm(left) == norm(right)


@pytest.mark.parametrize(
    "left,right",
    [
        ("def f[T:int](x:T): return x", "def f[U:str](y:U): return y"),
        ("def f[T](x:T=T): return x", "def f[U](y:U=U): return y"),
        ("@register(T)\ndef f[T](x:T): return x", "@register(U)\ndef f[U](y:U): return y"),
        ("def f[T](T:T): return T", "def f[U](x:U): return U"),
        ("def f[T](x:T): return T", "def f[U](x:U): return T"),
    ],
)
def test_generic_scope_respects_bounds_defaults_and_shadowing(left, right):
    a, b = (
        p.Content(key, key, role, sources=(src,))
        for key, role, src in (("a", "train", left), ("b", "sealed", right))
    )
    assert ("a", "b", "exact") not in p.cluster([a, b]).edges


def test_main_assignment_needs_valid_capabilities_and_all_census_cells():
    rows = main_candidates()
    families = tuple(map(str, range(10)))
    selected = set(p.main_assignment(rows, families, families[:3]).selected)
    population = [r for r in rows if r.task in selected]
    assert [sum(r.origin == o for r in population) for o in "HBD"] == [45, 45, 60]
    assert [
        sum(r.family in group for r in population)
        for group in (families[:5], families[5:8], families[8:])
    ] == [90, 30, 30]
    assert sum(r.family in families[5:8] and r.origin == "D" for r in population) == 15
    assert (
        p.main_assignment([r for r in rows if r.task != "149"], families, families[:3]).status
        == "HOLD"
    )
    with pytest.raises(ValueError):
        p.main_assignment(
            [replace(r, capabilities=("invented",)) for r in rows], families, families[:3]
        )


@pytest.mark.parametrize(
    "body",
    [
        "try: run()\nexcept ValueError as VAR: return str(VAR)",
        "match x:\n case {'value': VAR}: return str(VAR)",
        "match x:\n case [*VAR]: return str(VAR)",
        "match x:\n case {**VAR}: return str(VAR)",
        "def VAR(n): return n+1\nreturn str(VAR(x))",
        "def outer(n): return str(VAR(n))\ndef VAR(n): return n+1\nreturn outer(x)",
        "from json import loads as VAR\nreturn str(VAR(x))",
        "import json as VAR\nreturn str(VAR.loads(x))",
        "import os.path as VAR\nreturn str(VAR.basename(x))",
    ],
)
def test_local_binding_renames(body):
    def row(name, role, repair):
        source = "def f(x):\n    " + body.replace("\n", "\n    ").replace("VAR", name)
        return p.Content(
            name,
            name,
            role,
            sources=() if repair else (source,),
            repairs=((source, source.replace("str(", "repr(")),) if repair else (),
        )

    for repair in (False, True):
        assert p.cluster(
            [row("exc", "train", repair), row("err", "sealed", repair)]
        ).quarantined == ("err", "exc")


@pytest.mark.parametrize(
    "original,renamed",
    [
        (
            "from json import loads\nreturn loads(x)",
            "from json import loads as decode\nreturn decode(x)",
        ),
        ("import os\nreturn os.fspath(x)", "import os as sys_os\nreturn sys_os.fspath(x)"),
        ("class A:\n value = x\nreturn A.value", "class B:\n value = x\nreturn B.value"),
        (
            "items = [v for z in x if (v := z)]\nreturn v",
            "items = [k for z in x if (k := z)]\nreturn k",
        ),
    ],
)
def test_extra_local_bindings(original, renamed):
    def row(name, role, body):
        source = "def f(x):\n    " + body.replace("\n", "\n    ")
        return p.Content(name, name, role, sources=(source,))

    report = p.cluster((row("a", "train", original), row("b", "dev", renamed)))
    assert report.quarantined == ("a", "b")


def test_free_identifiers_cannot_collide_with_normalizer():
    local = p.Content("a", "A", "train", sources=("def f(x): return x",))
    free = p.Content("b", "B", "sealed", sources=("def f(y): return __pr13_1_0",))
    assert not p.cluster([local, free]).quarantined


@pytest.mark.parametrize(
    "body",
    [
        "try: run()\nexcept VAR as err: return str(err)",
        "from VAR import load as decode\nreturn decode(x)",
        "match x:\n case {'VAR': value}: return value",
        "def helper(): return VAR\nreturn helper()",
    ],
)
def test_local_renames_do_not_conflate_distinct_sources(body):
    def row(name, role):
        source = "def f(x):\n    " + body.replace("\n", "\n    ").replace("VAR", name)
        return p.Content(name, name, role, sources=(source,))

    result = p.cluster((row("first", "train"), row("second", "dev")))
    assert not result.quarantined


@pytest.mark.parametrize(
    "pattern",
    [
        "def f(xs): [VAR := x for x in xs]; return VAR + 1",
        "def f(xs): items = [VAR for z in xs if (VAR := z)]; return VAR, VAR + 1, VAR*2",
        "def f(xs): {VAR := v for v in xs}; return VAR + 1",
        "def f(xs): {k:(VAR := k) for k in xs}; return VAR + 1",
        "def f(xs): list(VAR := v for v in xs); return VAR + 1",
        "def f(xs): [[VAR := v for v in ys] for ys in xs]; return VAR + 1",
        "def f(xs): return (lambda: ([VAR := z for z in xs], VAR + 1))()",
        "def f(xs):\n def inner(): return VAR + 1\n [VAR := z for z in xs]\n return inner()",
        "def f(xs):\n VAR = 0\n def inner():\n  nonlocal VAR\n"
        "  [VAR := z for z in xs]\n return VAR + 1",
    ],
)
def test_walrus_targets_belong_to_enclosing_function(pattern):
    def row(name, role, repair):
        source = pattern.replace("VAR", name)
        return p.Content(
            name,
            name,
            role,
            sources=() if repair else (source,),
            repairs=((source, source.replace("+ 1", "- 1")),) if repair else (),
        )

    for repair in (False, True):
        report = p.cluster([row("last", "train", repair), row("value", "sealed", repair)])
        assert report.quarantined == ("last", "value")
        assert report.edges == (("last", "value", "exact"),)


@pytest.mark.parametrize(
    "body",
    [
        "[v for v in xs]; return FREE + 1",
        "[lambda: (FREE := v) for v in xs]; return FREE + 1",
        "[last := v for v in xs]; return FREE + 1",
        "global FREE; [FREE := v for v in xs]; return FREE + 1",
    ],
)
def test_walrus_scope_keeps_free_names_distinct(body):
    def row(name, role):
        source = "def f(xs): " + body.replace("FREE", name)
        return p.Content(name, name, role, sources=(source,))

    report = p.cluster((row("external_a", "train"), row("external_b", "sealed")))
    assert not any(reason == "exact" for _, _, reason in report.edges)


def transferred(left, right):
    a = p.Content("a", "A", "train", repairs=(left,))
    b = p.Content("b", "B", "sealed", repairs=(right,))
    return p.cluster((a, b))


@pytest.mark.parametrize("first,second", [("log(V)", "save(V)"), ("one()", "two()")])
def test_moved_statements_retain_order(first, second):
    def edit(wrapper, name):
        def build(x, y):
            return wrapper.replace("BODY", x + "; " + y).replace("V", name)

        return build(first, second), build(second, first)

    left = edit("def foo(x): BODY", "x")
    for wrapper in (
        "def bar(y): BODY",
        "def bar(y): pre(); BODY; done()",
        "def parent():\n def inner(other,y):\n  if outer: BODY\n return inner",
    ):
        right = edit(wrapper, "y")
        assert transferred(left, right).edges == (("a", "b", "exact"),)
        assert ("a", "b", "exact") not in transferred(left, right[::-1]).edges


def test_changed_leaf_survives_guard_and_binding_shift():
    def edit(source):
        return source, source.replace("+1", "+2")

    a = edit("def f(z): return z+1")
    b = edit("def g(q, renamed):\n if q: return renamed+1\n return 0")
    assert transferred(a, b).edges == (("a", "b", "exact"),)
    distinct = edit("def g(q):\n if q: return external+1\n return 0")
    assert ("a", "b", "exact") not in transferred(a, distinct).edges


def test_renamed_nested_function_clones():
    hits = 0
    for i in range(1, 21):
        left = f"def calc(x): return x+{i}"
        right = f"def wrapper():\n def calc(y): return y+{i}\n return calc"
        a = p.Content("a", "A", "train", sources=(left,))
        b = p.Content("b", "B", "sealed", sources=(right,))
        assert p.cluster((a, b)).edges == (("a", "b", "exact"),)
        hits += transferred(
            (left, left.replace("+", "-")), (right, right.replace("+", "-"))
        ).edges == (("a", "b", "exact"),)
    assert hits == 20


def test_distinct_changed_components_ignore_unchanged_context():
    left = (
        "def f(x):\n check(x)\n mid_one()\n return x+1",
        "def f(x):\n validate(x)\n mid_one()\n return x-1",
    )
    right = (
        "def h(y):\n check(y)\n mid_two()\n return y+1",
        "def h(y):\n validate(y)\n mid_two()\n return y-1",
    )
    assert transferred(left, right).edges == (("a", "b", "exact"),)


def test_component_names_never_alias_free_variables():
    local = ("def f(x): return x+1", "def f(x): return x-1")
    free = ("def g(y): return binding_0+1", "def g(y): return binding_0-1")
    assert not transferred(local, free).quarantined


def test_shifted_nested_repair_does_not_merge_different_free_calls():
    a = ("def f(x): log(x); save(x)", "def f(x): save(x); log(x)")
    b = ("def g(y): log(y); send(y)", "def g(y): send(y); log(y)")
    assert not transferred(a, b).quarantined


@pytest.mark.parametrize(
    "base,edit,unrelated", [("+1", "-1", "validate"), ("+1", "+2", "validate_if_needed")]
)
def test_isolated_edit_in_combined_repair(base, edit, unrelated):
    left = (f"def calc(x): return x{base}", f"def calc(x): return x{edit}")
    for gap in ("mid_two()", "retry()"):
        before = f"def wrap():\n def calc(y):\n  check(y)\n  {gap}\n  return y{base}\n return calc"
        after = before.replace("check", unrelated).replace(base, edit)
        assert transferred(left, (before, after)).edges == (("a", "b", "exact"),)
        assert not transferred(left, (after, before)).quarantined
        extra = after.replace(gap, gap + "\n  monitor()")
        assert transferred(left, (before, extra)).edges == (("a", "b", "exact"),)


@pytest.mark.parametrize(
    "guard",
    [
        "if ARG is None: raise ValueError",
        "if ARG == 0: raise KeyError('specific')",
    ],
)
@pytest.mark.parametrize("inserting", [True, False])
def test_guard_transfer_inside_composite_patch(guard, inserting):
    def edit(outer, extra):
        name = "y" if outer else "x"
        intro = "def outer():\n def special(q,y):\n  " if outer else "def basic(x):\n "
        gap = "\n  " if outer else "\n "
        old = "return " + name
        new = "return checked(" + name + ")" if extra else old
        before = intro + "observe()" + gap + old
        after = intro + guard.replace("ARG", name) + gap + "observe()" + gap + new
        return (before, after) if inserting else (after, before)

    source = edit(False, False)
    other = edit(True, True)
    assert transferred(source, other).edges == (("a", "b", "exact"),)
    assert ("a", "b", "exact") not in transferred(source, other[::-1]).edges


def test_only_the_specific_nested_guard_is_copied():
    first = "def f(x):\n return x"
    original = "def f(x):\n if x==0: raise KeyError('specific')\n return x"
    second = "def g(y):\n return y"
    nested = (
        "def g(y):\n if active():\n  if y==0: raise KeyError('specific')\n"
        "  notify()\n return clean(y)"
    )
    assert transferred((first, original), (second, nested)).edges == (("a", "b", "exact"),)
    assert ("a", "b", "exact") not in transferred(
        (first, original), (second, nested.replace("specific", "other"))
    ).edges


@pytest.mark.parametrize(
    "statements",
    [
        "b=a-1; z=3",
        "z=3; b=a-1",
        "z=3; b=a-1; w=a-2",
        "w=a-2; b=a-1; z=3",
    ],
)
def test_repeated_assignment_transfer_in_unequal_hunks(statements):
    simple = ("def f(x): y=x+1; return y", "def f(x): y=x-1; return y")
    composite = ("def g(a): b=a+1; return b*2", f"def g(a): {statements}; return b*z")
    for left, right in ((simple, composite), (simple[::-1], composite[::-1])):
        assert transferred(left, right).edges == (("a", "b", "exact"),)
        assert ("a", "b", "exact") not in transferred(left, right[::-1]).edges
        different = tuple(s.replace("a-1", "external-1") for s in right)
        assert ("a", "b", "exact") not in transferred(left, different).edges


def test_repeated_assignments_keep_the_actual_target():
    simple = ("def f(x): y=x+1", "def f(x): y=x-1")
    composite = ("def g(a): b=a+1; return b*2", "def g(a): z=a-1; b=a-2; return b*z")
    assert ("a", "b", "exact") not in transferred(simple, composite).edges


def test_unequal_replacement_even_when_assignment_counts_balance():
    simple = ("def f(x): y=x+1", "def f(x): y=x-1")
    composite = (
        "def g(a): c=10; b=a+1; return b*c",
        "def g(a): b=a-1; z=3; notify(); return b*z",
    )
    assert transferred(simple, composite).edges == (("a", "b", "exact"),)


@pytest.mark.parametrize("extra", ["", "notify(); "])
@pytest.mark.parametrize("replacement", ["b=a-1; z=3", "z=3; b=a-1"])
def test_balanced_assignment_targets_across_hunk_sizes(extra, replacement):
    simple = ("def f(x): y=x+1; return y", "def f(x): y=x-1; return y")
    composite = (
        "def g(a): c=10; b=a+1; return b*c",
        f"def g(a): {replacement}; {extra}return b*z",
    )
    for direction in (1, -1):
        left, right = simple[::direction], composite[::direction]
        assert transferred(left, right).edges == (("a", "b", "exact"),)
        assert ("a", "b", "exact") not in transferred(left, right[::-1]).edges
        different = tuple(s.replace("b=a-1", "b=a-2").replace("z=3", "z=a-1") for s in right)
        assert ("a", "b", "exact") not in transferred(left, different).edges


@pytest.mark.parametrize("before", ["log(y)", "obsolete(y); log(y)"])
@pytest.mark.parametrize(
    "after",
    [
        "log(y, silent=True); validate(y)",
        "validate(y); log(y, silent=True)",
    ],
)
def test_unmatched_call_beside_changed_call(before, after):
    simple = ("def f(x): return x", "def f(x): validate(x); return x")
    composite = (f"def g(q,y): {before}; return y", f"def g(q,y): {after}; return y")
    for direction in (1, -1):
        left, right = simple[::direction], composite[::direction]
        assert transferred(left, right).edges == (("a", "b", "exact"),)
        assert ("a", "b", "exact") not in transferred(left, right[::-1]).edges
        different = tuple(s.replace("validate", "validate_other") for s in right)
        assert ("a", "b", "exact") not in transferred(left, different).edges


def test_call_move_beside_other_edits_is_not_a_new_call():
    simple = ("def f(x): return x", "def f(x): validate(x); return x")
    moved = (
        "def g(y): validate(y); observe(); log(y); return y",
        "def g(y): observe(); log(y, silent=True); validate(y); return y",
    )
    for direction in (1, -1):
        assert ("a", "b", "exact") not in transferred(simple, moved[::direction]).edges


def test_assignment_and_unmatched_call_transitively_quarantine_roles():
    rows = [
        p.Content(
            "left",
            "A",
            "train",
            repairs=(("def f(x): y=x+1; return y", "def f(x): y=x-1; return y"),),
        ),
        p.Content(
            "center",
            "B",
            "train",
            repairs=(
                (
                    "def g(a): c=10; b=a+1; obsolete(a); log(a); return b*c",
                    "def g(a): b=a-1; z=3; log(a,silent=True); validate(a); return b*z",
                ),
            ),
        ),
        p.Content(
            "right",
            "C",
            "sealed",
            repairs=(("def h(x): return x", "def h(x): validate(x); return x"),),
        ),
    ]
    report = p.cluster(rows)
    assert report.quarantined == ("center", "left", "right")
    assert len(set(report.components.values())) == 1
    assert report == p.cluster(reversed(rows))


def test_duplicate_after_an_actual_move_is_still_an_insertion():
    simple = ("def f(x): return x", "def f(x): validate(x); return x")
    duplicate = (
        "def g(y): validate(y); observe(); log(y); return y",
        "def g(y): observe(); log(y, silent=True); validate(y); validate(y); return y",
    )
    for direction in (1, -1):
        assert transferred(simple[::direction], duplicate[::direction]).edges == (
            ("a", "b", "exact"),
        )


@pytest.mark.parametrize(
    "simple,composite",
    [
        (
            ("def f(x): return x", "def f(x): added=3; return x"),
            ("def g(y): old=2; return y", "def g(y): new=3; old=4; return y"),
        ),
        (
            ("async def f(x): return x", "async def f(x): await validate(x); return x"),
            (
                "async def g(a,y): await log(y); return y",
                "async def g(a,y): await validate(y); await log(y,silent=True); return y",
            ),
        ),
        (
            ("def f(x): return x", "def f(x): emit('audit'); return x"),
            (
                "def g(y): emit(y); return y",
                "def g(y): emit('audit'); emit(y,silent=True); return y",
            ),
        ),
    ],
)
def test_insert_and_delete_with_same_statement_kind(simple, composite):
    for direction in (1, -1):
        assert transferred(simple[::direction], composite[::direction]).edges == (
            ("a", "b", "exact"),
        )
        assert ("a", "b", "exact") not in transferred(
            simple[::direction], composite[::-direction]
        ).edges
