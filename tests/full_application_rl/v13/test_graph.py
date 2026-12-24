import pytest

from experiments.full_application_rl.v13.records import digest


def _bind_test(test, *, native=(), call_extra=None, trace_extra=None, suffix=""):
    from experiments.full_application_rl.v13.graph import Case, Execution, analyze, bind

    files = {
        "main.py": "from x import multiply\ndef product(x): return multiply(x)",
        "x.py": "def multiply(n):return n * 10",
        "tests/test_app.py": (
            "from main import product\ndef as_helper(): return 0\n"
            "def test_real(): assert product(1) == 10\n"
            "class TestSuite:\n    def test_param(self, n): assert product(n)==10*n\n" + suffix
        ),
    }
    g = analyze(files, native=native)
    edge = next(e for e in g["edges"] if e["caller"] == "main.product")
    cases = [Case(g["tree"], test, n) for n in (1, 2)]
    runs = [Execution(c.key, c.value * 10, ({**edge, **(call_extra or {})},)) for c in cases]
    traces = [
        dict(
            **edge,
            test=test,
            tree=g["tree"],
            input=c.input_id,
            observation=e.receipt,
            **(trace_extra or {}),
        )
        for c, e in zip(cases, runs, strict=True)
    ]
    return bind(g, traces, cases=cases, executions=runs)["confirmed"]


@pytest.mark.parametrize(
    "test",
    [
        "tests.test_app.as_helper",
        "tests.test_app.test_real",
        "tests/test_app.py::as_helper",
        "tests/test_app.py::test_real[forged]",
    ],
)
def test_binding_disallows_native_helper_and_unregistered_variants(test):
    with pytest.raises(ValueError):
        _bind_test(test, native=("tests/test_app.py::test_real",))


@pytest.mark.parametrize(
    "test",
    [
        "tests/test_app.py::test_real",
        "tests/test_app.py::TestSuite::test_param[case::1]",
    ],
)
def test_exact_native_id_required(test):
    assert len(_bind_test(test, native=iter([test]))) == 1
    for native in ((), ("tests/test_app.py",), (test, test), (test + "[extra]",)):
        with pytest.raises(ValueError):
            _bind_test(test, native=native)


@pytest.mark.parametrize("suffix", ["def test_real(): pass", "test_real = as_helper"])
def test_ambiguous_native_definition_rejected(suffix):
    test = "tests/test_app.py::test_real"
    with pytest.raises(ValueError):
        _bind_test(test, native=(test,), suffix=suffix)


@pytest.mark.parametrize(
    "extra",
    [
        {"consumed": "not-in-execution"},
        {"source": digest("other")},
        {"produced": None},
        {"same": True},
        {"operand": {}},
        {"unexpected": True},
    ],
)
def test_partial_invocations_are_never_bound(extra):
    test = "projection:" + digest("locked-script")
    assert len(_bind_test(test)) == 1
    for call, trace in [(None, extra), (extra, extra), (extra, None)]:
        with pytest.raises(ValueError):
            _bind_test(test, call_extra=call, trace_extra=trace)


def test_trace_binding():
    from experiments.full_application_rl.v13.graph import analyze, bind

    files = {
        "app/a.py": "from .b import scale as f\ndef cost(x):\n    return f(x)+f(1)\n",
        "app/b.py": "def scale(x):\n    return x*100\n",
    }
    g = analyze(files)
    edges = g["edges"]
    assert [e["column"] for e in edges] == [11, 16]
    assert {e["callee"] for e in edges} == {"app.b.scale"}
    from experiments.full_application_rl.v13.graph import Case, Execution

    test = "projection:" + digest("test-script")
    cases = [Case(g["tree"], test, i) for i in (1, 2)]
    runs = [Execution(case.key, case.value * 100, (edges[0],)) for case in cases]
    scope = dict(cases=cases, executions=runs)
    traces = [
        {
            **edges[0],
            "tree": g["tree"],
            "test": test,
            "input": digest(i),
            "observation": runs[i - 1].receipt,
        }
        for i in (1, 2)
    ]
    trace = traces[0]
    assert bind(g, [trace], **scope)["confirmed"] == []
    with pytest.raises(ValueError):
        bind(g, [trace, trace], **scope)
    assert len(bind(g, traces, **scope)["confirmed"]) == 1
    for bad in (
        dict(test="invented"),
        dict(input=digest(3)),
        dict(observation=digest(123)),
        dict(column=16),
    ):
        with pytest.raises(ValueError):
            bind(g, [{**trace, **bad}], **scope)
    with pytest.raises(ValueError):
        bind(g, traces, cases=cases, executions=runs[:1])
    for change in (dict(tree="stale"), dict(column=10), dict(callee="app.a.cost")):
        with pytest.raises(ValueError):
            bind(g, [dict(trace, **change)], **scope)
    assert not g["confirmed"]


def _equal_results():
    from experiments.full_application_rl.v13.graph import Case, Execution, analyze

    graph = analyze(
        {"app.py": "from dep import f\ndef g(x):return f(x)", "dep.py": "def f(x): return 7"}
    )
    edge = graph["edges"][0]
    cases = [Case(graph["tree"], "projection:" + digest("constant"), i) for i in (1, 2)]
    runs = [Execution(case.key, 7, (edge.copy(),)) for case in cases]
    traces = [
        dict(**edge, tree=case.tree, test=case.test, input=case.input_id, observation=run.receipt)
        for case, run in zip(cases, runs, strict=True)
    ]
    return graph, cases, runs, traces


def test_distinct_registered_inputs_can_produce_the_same_output():
    from experiments.full_application_rl.v13.graph import bind

    graph, cases, runs, traces = _equal_results()
    assert runs[0].receipt != runs[1].receipt
    assert runs[0].attempt != runs[1].attempt
    assert [run.attempt for run in runs] == [case.attempt for case in cases]
    assert bind(graph, traces, cases=cases, executions=runs)["confirmed"] == graph["edges"]


def test_relabelled_case_cannot_duplicate_one_attempt():
    from dataclasses import replace

    from experiments.full_application_rl.v13.graph import bind

    graph, cases, runs, traces = _equal_results()
    copy = replace(runs[0], case=cases[1].key)
    traces[1]["observation"] = copy.receipt
    with pytest.raises(ValueError):
        bind(graph, traces, cases=cases, executions=[runs[0], copy])
    with pytest.raises(ValueError):
        bind(graph, traces[1:], cases=cases[1:], executions=[copy])


def test_old_receipt_cannot_claim_a_second_registered_input():
    from experiments.full_application_rl.v13.graph import bind

    graph, cases, runs, traces = _equal_results()
    traces[1]["observation"] = runs[0].receipt
    with pytest.raises(ValueError):
        bind(graph, traces, cases=cases, executions=runs)


def test_registered_attempt_and_capture_cannot_be_reissued_by_replace():
    from dataclasses import replace

    from experiments.full_application_rl.v13.graph import bind

    graph, cases, runs, traces = _equal_results()
    for altered in (
        replace(runs[1], attempt=runs[0].attempt),
        replace(runs[1], attempt=digest("unregistered")),
        replace(runs[0], case=cases[1].key, attempt=cases[1].attempt),
        replace(runs[1], observation=8),
    ):
        traces[1]["observation"] = altered.receipt
        with pytest.raises(ValueError):
            bind(graph, traces, cases=cases, executions=[runs[0], altered])
    with pytest.raises(ValueError):
        bind(graph, traces[:1], cases=cases, executions=[runs[0], runs[0]])


def test_serialized_execution_requires_capture_and_attempt():
    import json

    from experiments.full_application_rl.v13.graph import Execution

    _, _, runs, _ = _equal_results()
    record = json.loads(json.dumps(runs[0].record(), sort_keys=True))
    assert Execution.from_record(record).receipt == runs[0].receipt
    for changed in (
        {"case": runs[1].case},
        {"attempt": digest("another")},
        {"attempt": None},
        {"observation": 8},
        {"receipt": digest("another")},
    ):
        with pytest.raises(ValueError):
            Execution.from_record({**record, **changed})
    for key in ("attempt", "receipt"):
        with pytest.raises(ValueError):
            Execution.from_record({k: v for k, v in record.items() if k != key})


def test_static_ambiguity():
    from experiments.full_application_rl.v13.graph import analyze

    g = analyze({"a.py": "def f():\n return g()\ndef g():return 1\ndef g():return 2"})
    assert not g["edges"] and g["unresolved"] == 1
    assert analyze({"bad.py": "def ("})["parse_errors"] == ["bad.py"]


def test_registration_required():
    from experiments.full_application_rl.v13.graph import analyze, bind

    g = analyze({"a.py": "def f(x): return g(x)\ndef g(x): return x\n"})
    traces = [
        dict(
            **g["edges"][0],
            tree=g["tree"],
            test="nonexistent",
            input=digest(i),
            observation=digest(i),
        )
        for i in (1, 2)
    ]
    with pytest.raises(ValueError):
        bind(g, traces)


@pytest.mark.parametrize(
    "binding",
    [
        "from c import calc",
        "from c import other as calc",
        "import c as calc",
        "try:\n        pass\n    except Exception as calc:\n        pass",
        "match x:\n        case {'method': calc}:\n            pass",
    ],
)
def test_local_shadowing_does_not_bind_global_import(binding):
    from experiments.full_application_rl.v13.graph import analyze

    files = {
        "a.py": "def calc(x): return x*10",
        "b.py": (
            "from a import calc\ndef clean(x): return calc(x)\n"
            f"def process(x):\n    {binding}\n    return calc(x)\n"
        ),
        "c.py": "def calc(x): return x*20",
    }
    result = analyze(files)
    assert not result["parse_errors"]
    assert [(e["caller"], e["callee"]) for e in result["edges"]] == [("b.clean", "a.calc")]
    assert result["unresolved"] == 1


def test_module_rebinding_invalidates_static_reference():
    from experiments.full_application_rl.v13.graph import analyze

    result = analyze(
        {
            "a.py": "def calc(x): return x",
            "b.py": "from a import calc\ncalc = dynamic\ndef f(x): return calc(x)",
        }
    )
    assert not result["edges"]


@pytest.mark.parametrize(
    "body",
    [
        "global f\n    f = lambda x: x",
        "global f\n    from c import f",
        "global f\n    del f",
        "def inner():\n        global f\n        f = None\n    inner()",
    ],
)
def test_global_writes_in_other_scopes_invalidate_alias(body):
    from experiments.full_application_rl.v13.graph import analyze

    common = "from a import f\ndef g(): return f(1)\n"
    files = {
        "a.py": "def f(x): return x*10",
        "b.py": common + f"def change():\n    {body}\nchange()\n",
    }
    graph = analyze(files)
    assert not graph["parse_errors"]
    assert not any(edge["caller"] == "b.g" for edge in graph["edges"])
    assert graph["unresolved"] >= 1
    for clean in ("global f\n    return f", "f = None"):
        files["b.py"] = common + f"def change():\n    {clean}\nchange()\n"
        assert [(e["caller"], e["callee"]) for e in analyze(files)["edges"]] == [("b.g", "a.f")]


def test_nested_order_is_behavior_not_protocol_metadata():
    from experiments.full_application_rl.v13.graph import Case, Execution

    first = [{"k": {"a": 1, "b": 2}}]
    second = [{"k": {"b": 2, "a": 1}}]
    a = Case(digest("tree"), "test", first)
    b = Case(a.tree, a.test, second)
    assert a.key != b.key
    call = dict(caller="b.g", consumed=first, produced=first, metadata=dict(a=1, b=2))
    original = Execution(a.key, first, (call,))
    for key in ("produced", "consumed"):
        assert Execution(a.key, first, ({**call, key: second},)).receipt != original.receipt
    assert Execution(a.key, second, (call,)).receipt != original.receipt
    other = dict(reversed(list(call.items())))
    other["metadata"] = dict(b=2, a=1)
    assert Execution(a.key, first, (other,)).receipt == original.receipt


@pytest.mark.parametrize("where", ["input", "observation", "produced", "consumed", "trace"])
def test_stale_ordered_record_receipts_cannot_bind(where):
    from dataclasses import replace

    from experiments.full_application_rl.v13 import graph

    first = [{"k": {"a": 1, "b": 2}}]
    second = [{"k": {"b": 2, "a": 1}}]
    g = graph.analyze({"a.py": "def g(x): return f(x)\ndef f(x): return x"})
    case = graph.Case(g["tree"], "projection:" + digest("probe"), first)
    call = dict(
        **g["edges"][0],
        producer=digest("p"),
        consumer=digest("c"),
        source=digest("i"),
        token=digest("i"),
        produced=first,
        consumed=first,
    )
    run = graph.Execution(case.key, first, (call,))
    trace = dict(
        **call, tree=g["tree"], test=case.test, input=case.input_id, observation=run.receipt
    )
    graph.bind(g, [trace], cases=[case], executions=[run])
    if where == "input":
        case = replace(case, value=second)
    elif where == "observation":
        run = replace(run, observation=second)
    elif where == "trace":
        trace.update(produced=second, consumed=second)
    else:
        run = replace(run, calls=({**call, where: second},))
    with pytest.raises(ValueError):
        graph.bind(g, [trace], cases=[case], executions=[run])


def test_external_reference_to_globally_rebound_symbol_is_ambiguous():
    from experiments.full_application_rl.v13.graph import analyze

    result = analyze(
        {
            "a.py": "def f(x): return x\ndef change():\n    global f\n    f = None",
            "b.py": "from a import f\ndef g(): return f(1)",
        }
    )
    assert result["edges"] == []


@pytest.mark.parametrize(
    "mutation",
    [
        "f = None",
        "del f",
        "if enabled:\n    f = dynamic",
        "from c import other as f",
        "from c import *",
        "class f: pass",
        "def setup(x=(f := None)): pass",
        "async def setup(*, x=(f := None)): pass",
        "setup = lambda x=(f := None): x",
        "@(f := decorator)\ndef setup(): pass",
        "@(f := decorator)\nclass Setup: pass",
        "class Setup((f := object)): pass",
        "class Setup(metaclass=(f := type)): pass",
        "def setup(x: (f := int)): pass",
        "def setup() -> (f := int): pass",
    ],
)
def test_export_rebindings_invalidate_imported_target(mutation):
    from experiments.full_application_rl.v13.graph import analyze

    graph = analyze(
        {
            "z.py": "def f(x): return x\n" + mutation,
            "a.py": "from z import f as alias\nimport z as pkg\ndef g(): return alias(1), pkg.f(1)",
        }
    )
    assert not graph["parse_errors"]
    assert not graph["edges"]
    assert graph["unresolved"] == 2


@pytest.mark.parametrize(
    "source",
    [
        "def setup(x=(alias := None)): pass\ndef g(): return alias(1)",
        "def g():\n    def setup(x=(alias := None)): pass\n    return alias(1)",
        "def change():\n    global alias\n    def setup(x=(alias := None)): pass\n"
        "def g(): return alias(1)",
        "class Setup:\n    global alias\n    def method(self,x=(alias := None)): pass\n"
        "def g(): return alias(1)",
    ],
)
def test_definition_time_write_shadows_alias_in_enclosing_scope(source):
    from experiments.full_application_rl.v13.graph import analyze

    graph = analyze({"a.py": "def f(x): return x", "b.py": "from a import f as alias\n" + source})
    assert not graph["parse_errors"] and not graph["edges"]
    assert graph["unresolved"] == 1


def test_clean_aliases_keep_edges_with_unrelated_definition_time_names():
    from experiments.full_application_rl.v13.graph import analyze

    graph = analyze(
        {
            "a.py": (
                "def f(x): return x\n"
                "@dec\ndef helper(f=None): return f\n"
                "class Other:\n    f = None\n    def method(self, x=(f := None)): pass\n"
                "step = lambda: (f := None)\n"
                "items = [f for f in values]"
            ),
            "b.py": (
                "from a import f as alias\nimport a as pkg\n"
                "class Other: alias=None\n"
                "def setup(alias=(other := None)): pass\n"
                "def g(): return alias(1), pkg.f(1)"
            ),
        }
    )
    assert not graph["parse_errors"]
    assert [(e["caller"], e["callee"]) for e in graph["edges"]] == [("b.g", "a.f")] * 2


def test_rebound_class_drops_external_method_edges():
    from experiments.full_application_rl.v13.graph import analyze

    files = {
        "a.py": "class A:\n    def f(self): return 1",
        "b.py": "from a import A\ndef g(): return A.f(None)",
    }
    assert [e["callee"] for e in analyze(files)["edges"]] == ["a.A.f"]
    files["a.py"] += "\nA = None"
    assert not analyze(files)["edges"]


@pytest.mark.parametrize("change", ["f = None", "def helper(x=(f := None)): pass"])
def test_rebound_class_member_drops_external_method_edges(change):
    from experiments.full_application_rl.v13.graph import analyze

    files = {
        "a.py": "class A:\n    def f(self): return 1\n    " + change,
        "b.py": "import a as m\ndef g(): return m.A.f(None)",
    }
    assert not analyze(files)["edges"]


@pytest.mark.parametrize(
    ("write", "retained"),
    [
        ("import a as pkg\npkg.f = None", "a.A.f"),
        ("from a import A as X\ndel X.f", "a.f"),
        ("import a as pkg\npkg.A = object", "a.f"),
        ("import a as pkg\npkg.A.f = None", "a.f"),
    ],
)
def test_module_assignment_through_alias_reaches_other_importers(write, retained):
    from experiments.full_application_rl.v13.graph import analyze

    graph = analyze(
        {
            "a.py": "def f(x): return x\nclass A:\n    def f(x): return x",
            "b.py": "from a import f, A\ndef g(): return f(1), A.f(1)",
            "z.py": write,
        }
    )
    assert [e["callee"] for e in graph["edges"]] == [retained]
    assert graph["unresolved"] == 1


def test_in_function_export_overwrite_removes_direct_call_edge():
    from experiments.full_application_rl.v13.graph import analyze

    files = {
        "lib.py": "def f(x): return x+3",
        "client.py": "import lib\ndef g(x):\n    lib.f = abs\n    return lib.f(x)",
    }
    assert not analyze(files)["edges"]
    files["client.py"] = files["client.py"].replace("lib.f =", "lib.other =")
    assert [(e["caller"], e["callee"]) for e in analyze(files)["edges"]] == [("client.g", "lib.f")]


def _export_calls(patch):
    from experiments.full_application_rl.v13.graph import analyze

    graph = analyze(
        {
            "dep.py": "def f(): return 1\ndef safe(): return 2",
            "other.py": "def f(): return 3",
            "caller.py": "import dep,other\ndef use(): return dep.f(),dep.safe(),other.f()",
            "z.py": "import dep,other\n" + patch,
        }
    )
    assert not graph["parse_errors"]
    return [e["callee"] for e in graph["edges"] if e["caller"] == "caller.use"]


@pytest.mark.parametrize(
    "write",
    [
        "box=[dep]\nbox[0].f=g",
        "box=(other,dep)\ndel box[-1].f",
        "box={'dep':dep,'other':other}\nbox['dep'].f=g",
        "box={'dep':[other,{'a':dep}]}\nref=box['dep'][1]['a']\ndel ref.f",
        "holder=[dep]\nbox=[holder]\nbox[0][0].f=g",
        "box=[other,dep]\ndef patch():\n    slot=box[1]\n    slot.f=g",
        "box={}\nbox['name']=dep\nbox['name'].f=g",
        "box=[None]\nalias=box\nalias[0]=dep\ndel box[0].f",
        "box=[dep,None]\nbox[1]=other\nbox[0].f=g",
        "box={'x':dep}\nbox['y']=other\nbox['x'].f=g",
        "([dep],)[0][0].f=g",
        "box=[dep]\ndef patch(box=box): del box[0].f",
        "def patch(box=[dep]): box[0].f=g",
        "box=[dep]\ndef patch():\n    global box\n    del box[0].f",
        "write=setattr\ndef patch(setter=write): setter(dep,'f',g)",
        "namespace=vars(dep)\nnamespace.update(f=g)",
        "vars(dep).pop('f')",
        "dep.__dict__.update({'f':g})",
        "dep.__dict__.__setitem__('f',g)",
        "setattr(dep,'f',g)",
        "ref=dep\ndelattr(ref,'f')",
        "def patch():\n    import dep as ref\n    setattr(ref,'f',g)",
        "import builtins as b\nb.delattr(dep,'f')",
        "from builtins import setattr as write\nwrite(dep,'f',g)",
        "write=setattr\nref=dep\nwrite(ref,'f',g)",
        "box=[dep]\nsetattr(box[0],'f',g)",
        "dep.__dict__['f']=g",
        "del vars(dep)['f']",
        "namespace=vars(dep)\nnamespace['f']=g",
    ],
)
def test_indirect_writes_withhold_only_the_changed_export(write):
    assert _export_calls(write) == ["dep.safe", "other.f"]


@pytest.mark.parametrize(
    "write",
    [
        "setattr(dep,name,g)",
        "def patch(key): delattr(dep,key)",
        "ref=dep\nsetattr(ref,get_key(),g)",
        "vars(dep)[key]=g",
        "dep.__dict__[key]=g",
        "vars(dep).clear()",
        "dep.__dict__.update(mapping)",
    ],
)
def test_unknown_attribute_name_withholds_all_exports_of_target(write):
    assert _export_calls(write) == ["other.f"]


@pytest.mark.parametrize(
    "write",
    [
        "box=[dep,other]\nbox[key].f=g",
        "box={'x':dep,'y':other}\nsetattr(box[key],'f',g)",
    ],
)
def test_dynamic_index_withholds_each_possible_owner(write):
    assert _export_calls(write) == ["dep.safe"]


@pytest.mark.parametrize(
    "code",
    [
        "box=[dep]\nvalue=box[0].f",
        "box=[dep]\nbox[0]=other",
        "box=[dep]\nbox[0].different=g",
        "def patch(dep): setattr(dep,'f',g)",
        "getattr(dep,'f')",
        "setattr(dep,'other_name',g)",
        "def patch(setattr): setattr(dep,'f',g)",
        "ref=dep\nvalue=vars(ref)['f']",
    ],
)
def test_indirect_reads_and_unrelated_writes_preserve_edges(code):
    assert _export_calls(code) == ["dep.f", "dep.safe", "other.f"]


@pytest.mark.parametrize(
    "loop",
    [
        "for q in (p,): q.foo=42",
        "for q in [other,p]: del q.foo",
        "for q in {p}: q.foo=42",
        "for q in {p:True}: q.foo=42",
        "for tag,q in [('item',p)]: q.foo=42",
        "for q in ((p,) if flag else (other,)): q.foo=42",
        "items=(p,)\nfor q in items: del q.foo",
        "items=(p,)\ndef patch():\n    for q in items: del q.foo",
        "def patch():\n    import p as original\n    for q in (original,): q.foo=42",
        "def patch():\n    for q in (p,):\n        for alias in (q,): del alias.foo",
        "def patch():\n    for i,q in enumerate((p,)): q.foo=42",
    ],
)
def test_loop_alias_write_invalidates_only_the_mutated_export(loop):
    from experiments.full_application_rl.v13.graph import analyze

    graph = analyze(
        {
            "p.py": "def foo():return 1\ndef safe():return 2",
            "q.py": "import p\n" + loop + "\ndef f(): return p.foo(),p.safe()",
        }
    )
    assert not graph["parse_errors"]
    assert [e["callee"] for e in graph["edges"] if e["caller"] == "q.f"] == ["p.safe"]


@pytest.mark.parametrize(
    "loop",
    [
        "for q in (p,): value=q.foo",
        "for q in (other,): q.foo=42",
        "for q in (): q.foo=42",
        "def patch(p):\n    for q in (p,): del q.foo",
    ],
)
def test_non_mutating_loop_does_not_invalidate_export(loop):
    from experiments.full_application_rl.v13.graph import analyze

    graph = analyze(
        {"p.py": "def foo():return 1", "q.py": "import p\n" + loop + "\ndef f(): return p.foo()"}
    )
    assert not graph["parse_errors"]
    assert [e["callee"] for e in graph["edges"] if e["caller"] == "q.f"] == ["p.foo"]


@pytest.mark.parametrize(
    "mutation",
    [
        "import lib as m\ndef patch(): del m.f",
        "def patch():\n    import lib as m\n    m.f = abs",
        "def outer():\n    import lib as m\n    def inner(): del m.f",
        "def outer():\n    def inner():\n        import lib as m\n        del m.f",
        "import lib as m\nclass P:\n    async def method(self): m.f = abs",
        "import lib as m\ndef patch():\n    a=m\n    b=a\n    b.f = abs",
        "import lib as m\nalias=m\ndef outer():\n    b=alias\n    def inner(): del b.f",
        "def patch():\n    if flag:\n        import lib as m\n        m.f=abs",
        "import lib as m\ndef patch():\n    alias: object=m\n    alias.f=abs",
        "import lib as m\ndef patch():\n    if (alias:=m): del alias.f",
        "import lib as m\ndef patch():\n    a, b = m, other\n    del a.f",
        "import lib as m\ndef patch():\n    a=m\n    b=a\n    a=b\n    del a.f",
        "import lib as m\ndef patch():\n    for m.f in items: pass",
        "import lib as m\ndef patch():\n    values = [x for m.f in items]",
        "import lib as m\ndef patch():\n    (alias := m).f = abs",
        "import lib as m\ndef patch():\n    alias = m if flag else other\n    del alias.f",
        "import lib as m\ndef patch():\n    alias = other or m\n    alias.f=abs",
        "import lib as m\ndef patch(m=m): m.f=abs",
        "import lib as m\ndef patch(*,alias=m): del alias.f",
    ],
)
def test_nested_export_mutations_withhold_only_the_affected_target(mutation):
    from experiments.full_application_rl.v13.graph import analyze

    g = analyze(
        {
            "lib.py": "def f(n):return n+1\ndef safe(n):return n+2",
            "client.py": "from lib import f,safe\ndef g(x):return f(x),safe(x)",
            "z.py": mutation,
        }
    )
    assert not g["parse_errors"]
    assert [(e["caller"], e["callee"]) for e in g["edges"] if e["caller"] == "client.g"] == [
        ("client.g", "lib.safe")
    ]


@pytest.mark.parametrize(
    "mutation",
    [
        "def patch():\n    from .lib import A as Alias\n    del Alias.f",
        "from . import lib as m\ndef patch():\n    cls=m.A\n    cls.f=abs",
        "def patch():\n    import pkg.lib\n    pkg.lib.A.f=abs",
        "def patch():\n    from . import lib as m\n    m.A=object",
    ],
)
def test_nested_relative_import_and_class_rebinding(mutation):
    from experiments.full_application_rl.v13.graph import analyze

    g = analyze(
        {
            "pkg/lib.py": "class A:\n    def f(self): return 1",
            "client.py": "from pkg.lib import A\ndef g(x):return A.f(x)",
            "pkg/patch.py": mutation,
        }
    )
    assert not g["parse_errors"]
    assert not any(e["caller"] == "client.g" for e in g["edges"])


@pytest.mark.parametrize(
    "body",
    [
        "def patch(m): m.f = abs",
        "def patch():\n    import other as m\n    m.f = abs",
        "def patch():\n    m = obj\n    del m.f",
        "def patch():\n    import lib as unrelated\n    return unrelated.f",
        "def one():\n    import lib as alias\ndef two():\n    alias.f = abs",
        "def patch():\n    a=m\n    a=a.child\n    a.other=abs",
    ],
)
def test_shadowed_or_read_only_alias_does_not_poison_outer_import(body):
    from experiments.full_application_rl.v13.graph import analyze

    g = analyze(
        {
            "lib.py": "def f(x): return x+3",
            "client.py": "import lib as m\ndef g(x):return m.f(x)\n" + body,
        }
    )
    assert not g["parse_errors"]
    assert [e["callee"] for e in g["edges"] if e["caller"] == "client.g"] == ["lib.f"]


def test_case_and_execution_order_roundtrip():
    import json

    from experiments.full_application_rl.v13.graph import Case, Execution

    nested = {"outer": [{"z": 1, "a": 2}]}
    case = Case(digest("tree"), "test", nested)
    run = Execution(
        case.key,
        nested,
        (dict(consumed=nested, produced=nested, operand={"value": nested, "same": True}),),
    )
    for item in (case, run):
        record = json.loads(json.dumps(item.record(), sort_keys=True))
        decoded = type(item).from_record(record)
        assert decoded.record() == item.record()
        if isinstance(item, Case):
            assert list(decoded.value["outer"][0]) == ["z", "a"] and decoded.key == case.key
        else:
            assert decoded.receipt == run.receipt
            assert list(decoded.calls[0]["operand"]["value"]["outer"][0]) == ["z", "a"]
