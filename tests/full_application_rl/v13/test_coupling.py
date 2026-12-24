from dataclasses import replace

import pytest

from experiments.full_application_rl.v13.records import digest

_TEST = "projection:" + digest("fixture")


def multiplication(i, mask=7):
    """Fixture spans for the two multiplication expressions and call operand."""
    return dict(
        producer_ops=[
            ["BINARY_OP", 2 + i, 11, 2 + i, (17 if i == 0 else 24) - int(not mask & (1 << i))]
        ],
        consumer_ops=[
            ["CALL", 3, 11, 3, 19],
            ["BINARY_OP", 3, 11, 3, 24 - int(not mask & (1 << (i + 1)))],
        ],
    )


def scope(files, flows):
    """Simulated worker records, independently fixed before testing any flow claim."""
    from experiments.full_application_rl.v13.coupling import Site
    from experiments.full_application_rl.v13.graph import Case, Execution

    cases = [Case(digest(files), _TEST, x) for x in (1, 2)]
    runs = []
    path = [("p.py", "p.scale"), ("q.py", "q.price"), ("r.py", "r.bill")]
    keys = [
        Site(p, name, files[p].index("10"), "10", "1", "int").key for p, name in path if p in files
    ]
    for case in cases:
        x = case.value
        calls = []
        for i in range(len(keys) - 1):
            token = digest(["invocation", x]) if i == 0 else digest(["second", digest(x)])
            calls.append(
                dict(
                    caller=path[i + 1][1],
                    callee=path[i][1],
                    line=3,
                    column=11,
                    producer=keys[i],
                    consumer=keys[i + 1],
                    produced=x * 10 ** (i + 1),
                    consumed=x * 10 ** (i + 1),
                    token=token,
                    source=token,
                    same=True,
                    **multiplication(i),
                    producer_lines=[2 + i],
                    consumer_lines=[3],
                )
            )
        runs.append(Execution(case.key, ["trace", x], tuple(calls)))
    return dict(cases=cases, executions=runs)


def _receipt(files, x):
    e = scope(files, None)["executions"][x - 1]
    return e.receipt


def sample(c):
    files = {
        "p.py": "def scale(n):\n    return n * 10\n",
        "q.py": "from p import scale\ndef price(x):\n    return scale(x) * 10\n",
    }
    sites = tuple(
        c.Site(path, name, files[path].index("10"), "10", "1", "int")
        for path, name in (("p.py", "p.scale"), ("q.py", "q.price"))
    )
    flows = tuple(
        c.Flow(
            digest(files),
            _TEST,
            digest(x),
            "q.price",
            "p.scale",
            3,
            11,
            sites[0].key,
            sites[1].key,
            digest(["invocation", x]),
            digest(["invocation", x]),
            x * 10,
            x * 10,
            _receipt(files, x),
        )
        for x in [1, 2]
    )
    return files, sites, flows


def simulated_run(c, v, units, answer):
    raw = []
    for i, x in enumerate((3, 0)):
        calls = []
        value = x
        for j, (a, b) in enumerate(zip(units[:-1], units[1:], strict=True)):
            value *= 10 if v.mask & (1 << j) else 1
            token = digest([v.tree, i, digest(x), j, a.key, b.key, value])
            calls.append(
                dict(
                    tree=v.tree,
                    case=i,
                    input=digest(x),
                    caller=b.symbol,
                    callee=a.symbol,
                    line=3,
                    column=11,
                    **multiplication(j, v.mask),
                    producer_lines=[2 + j],
                    consumer_lines=[3],
                    producer=a.key,
                    consumer=b.key,
                    token=token,
                    source=token,
                    produced=value,
                    consumed=value,
                    same=True,
                )
            )
        raw.append([answer if i == 0 else 0, calls])
    return c.MaskRun(
        v.mask,
        v.tree,
        (3, 0),
        raw,
        tuple(
            digest([v.tree, i, digest(x), [c.ordered(raw[i][0]), raw[i][1]]])
            for i, x in enumerate((3, 0))
        ),
    )


def challenge_masks(c, variants, sites, rows, runs, registration):
    from copy import deepcopy

    for k in range(len(sites) - 1):
        for edit in [
            dict(produced=111, consumed=222),
            dict(consumed="unrelated"),
            dict(source=digest("other")),
            dict(produced=True, consumed=True),
            dict(produced=999, consumed=999),
            dict(input=digest(0)),
            dict(same=False),
            dict(producer=sites[-1].key),
            dict(token=digest("swap"), source=digest("swap")),
            dict(consumer_lines=[]),
            dict(producer_ops=[]),
            dict(consumer_ops=[]),
            dict(consumer_ops=[["CALL", 3, 11, 3, 19], ["BINARY_OP", 3, 21, 3, 26]]),
            dict(source=None),
        ]:
            forged = deepcopy(runs)
            for r in forged:
                r.raw[0][1][k].update(edit)
            claims = [replace(row, flow=digest(r.raw)) for row, r in zip(rows, forged, strict=True)]
            assert not c.validate(
                variants, claims, registration.endpoint, registration=registration, runs=forged
            ), edit
            refreshed = [
                replace(
                    r,
                    receipts=tuple(
                        digest([r.tree, i, digest(x), r.raw[i]]) for i, x in enumerate(r.inputs)
                    ),
                )
                for r in forged
            ]
            assert not c.validate(
                variants, claims, registration.endpoint, registration=registration, runs=refreshed
            ), edit
    for idx in (0, 1):
        forged = deepcopy(runs)
        forged[0].raw[0][1][idx % len(forged[0].raw[0][1])].pop("produced")
        changed = replace(rows[0], flow=digest(forged[0].raw))
        assert not c.validate(
            variants,
            [changed, *rows[1:]],
            registration.endpoint,
            registration=registration,
            runs=forged,
        )


def test_interventions_and_same_witness():
    from experiments.full_application_rl.v13 import coupling as c

    files, sites, flows = sample(c)
    with pytest.raises(ValueError):
        c.sites(files, native="q.py")
    with pytest.raises(ValueError):
        c.interventions(files, sites, flows, **scope(files, flows), native=("q.py::price",))
    variants = c.interventions(files, sites, flows, **scope(files, flows))
    assert [x.mask for x in variants] == [0, 1, 2, 3]
    assert variants[3].files == files and variants[1].files["q.py"].endswith("* 1\n")
    assert variants[2].files["p.py"].endswith("* 1\n")
    task = c.Endpoint(digest(3), 300, digest(0), 0)
    registration = c.PathRegistration(files, sites, flows, task, **scope(files, flows))

    def worker(v, answer):
        return simulated_run(c, v, sites, answer)

    runs = [worker(v, x) for v, x in zip(variants, [3, 30, 30, 300], strict=True)]

    def check(v, o, reg=registration, raw=runs):
        return c.validate(v, o, task, registration=reg, runs=raw)

    rows = [
        c.Observation(
            v.mask,
            v.tree,
            task.witness,
            value,
            task.preserve,
            0,
            tuple(s.key for s in sites),
            digest(runs[v.mask].raw),
        )
        for v, value in zip(variants, [3, 30, 30, 300], strict=True)
    ]
    assert check(variants, rows)
    assert not c.validate(variants, rows, task)
    challenge_masks(c, variants, sites, rows, runs, registration)
    assert not check(variants, rows, reg=replace(registration, units=(sites[0], sites[0])))
    assert not check(variants, rows, raw=[runs[0], runs[0], *runs[2:]])
    assert not check(variants, rows, raw=[runs[0], replace(runs[1], tree=runs[0].tree), *runs[2:]])
    assert not check(variants, rows, raw=[worker(variants[0], 4), *runs[1:]])
    altered = {"p.py": "def fake(x): return x*3"}
    drift = replace(variants[0], files=altered, tree=digest(altered))
    fake_run = worker(drift, 3)
    changed = replace(rows[0], tree=drift.tree, flow=digest(fake_run.raw))
    assert not check([drift, *variants[1:]], [changed, *rows[1:]], raw=[fake_run, *runs[1:]])
    assert not check(variants, rows, reg=replace(registration, files=altered))
    wrong_site = worker(variants[0], 3)
    wrong_site.raw[0][1][0]["column"] = 999
    changed = replace(rows[0], flow=digest(wrong_site.raw))
    assert not check(variants, [changed, *rows[1:]], raw=[wrong_site, *runs[1:]])
    for wrong in [
        dict(actual=300),
        dict(kept=False),
        dict(witness=digest(4)),
        dict(tree=variants[3].tree),
        dict(visited=()),
        dict(flow=""),
        dict(flow=rows[0].flow),
        dict(visited=(sites[0].key, sites[0].key)),
        dict(actual=123),
    ]:
        assert not check(variants, [rows[0], replace(rows[1], **wrong), *rows[2:]])
    assert not check(variants, rows[:-1])
    assert not check(variants, [rows[0], rows[0], *rows[2:]])


@pytest.mark.parametrize(
    "override",
    [
        {"consumed": True},
        {"source": "unrelated"},
        {"column": 12},
        {"tree": "stale"},
        {"input": digest(1)},
        {"consumer": "other"},
    ],
)
def test_reject_unrelated_flow(override):
    from experiments.full_application_rl.v13 import coupling as c

    files, sites, flows = sample(c)
    with pytest.raises(ValueError):
        c.interventions(
            files, sites, (flows[0], replace(flows[1], **override)), **scope(files, flows)
        )


def test_three_files_need_the_same_executions():
    from experiments.full_application_rl.v13 import coupling as c

    files, sites, flows = sample(c)
    files["r.py"] = "from q import price\ndef bill(x):\n    return price(x) * 10\n"
    third = c.Site("r.py", "r.bill", files["r.py"].index("10"), "10", "1", "int")
    sites = (*sites, third)
    left = tuple(replace(f, tree=digest(files)) for f in flows)
    right = tuple(
        replace(
            f,
            caller="r.bill",
            callee="q.price",
            producer=sites[1].key,
            consumer=third.key,
            produced=f.produced * 10,
            consumed=f.consumed * 10,
            token=digest(["second", f.input]),
            source=digest(["second", f.input]),
        )
        for f in left
    )
    left = tuple(replace(f, observation=_receipt(files, i)) for i, f in enumerate(left, 1))
    right = tuple(replace(f, observation=_receipt(files, i)) for i, f in enumerate(right, 1))
    evidence = scope(files, left + right)
    variants = c.interventions(files, sites, left + right, **evidence)
    assert len(variants) == 8
    task = c.Endpoint(digest(3), 3000, digest(0), 0)
    registration = c.PathRegistration(files, sites, left + right, task, **evidence)
    runs = [simulated_run(c, v, sites, 3 * 10 ** v.mask.bit_count()) for v in variants]
    rows = [
        c.Observation(
            v.mask, v.tree, task.witness, r.raw[0][0], task.preserve, 0, v.path, digest(r.raw)
        )
        for v, r in zip(variants, runs, strict=True)
    ]
    assert c.validate(variants, rows, task, registration=registration, runs=runs)
    challenge_masks(c, variants, sites, rows, runs, registration)
    with pytest.raises(ValueError):
        c.interventions(
            files,
            sites,
            (*left, right[0], replace(right[1], observation=digest("stale"))),
            **evidence,
        )
    with pytest.raises(ValueError):
        c.interventions(
            files,
            sites,
            (*left, right[0], replace(right[1], source=left[1].source, token=left[1].token)),
            **evidence,
        )


def test_no_nested_or_test_sites():
    from experiments.full_application_rl.v13 import coupling as c

    files = {
        "x.py": "def f(x):\n    def hidden(): return x*10\n    return x\n",
        "test_api.py": "def test(): return 3 * 10\n",
    }
    assert not c.sites(files)
    extra = {"pkg/validator.py": "def cost(x): return x*10"}
    assert c.sites(extra)
    assert not c.sites(extra, native=("pkg/validator.py::cost[case1]",))


def test_registered_slice_and_guard_and_drift():
    from experiments.full_application_rl.v13 import coupling as c

    sources = {
        "one.py": "def split(s: str) -> tuple[str, str]:\n return s[:2], s[2:]\n",
        "two.py": "def use(x):\n if x == '/':\n  return True\n",
    }
    registered = {(s.symbol, s.before, s.after, s.kind) for s in c.sites(sources)}
    assert ("one.split", "2", "(2-1)", "str") in registered
    assert ("two.use", "x == '/'", "True", "bool") in registered
    with pytest.raises(ValueError):
        c._click_units(sources)


def test_discovery_flow_rejects_reordered_or_mislabeled_calls():
    from experiments.full_application_rl.v13 import coupling as c

    event = {
        "caller": "click.formatting.join_options",
        "callee": "click._base_utils._split_opt",
        "line": 321,
        "column": 17,
        "opt": "--option",
        "prefix": "--",
        "consumed": "--",
        "same": True,
    }
    assert c._click_trace(["--option"], [event])
    for change in [{"consumed": "-"}, {"same": False}, {"opt": "-o"}, {"same": 1}]:
        with pytest.raises(ValueError):
            c._click_trace(["--option"], [{**event, **change}])
    with pytest.raises(ValueError):
        c._click_trace(["--option"], [event, event])


def test_require_actual_visits():
    from experiments.full_application_rl.v13 import coupling as c

    files, units, flows = sample(c)
    with pytest.raises(ValueError):
        c.interventions(files, units, flows)
    event = dict(
        callee=units[0].symbol,
        caller=units[1].symbol,
        producer_lines=[2],
        consumer_lines=[3],
        line=3,
        column=11,
        same=True,
        **multiplication(0),
    )
    assert c._visited(files, units, [event]) == tuple(s.key for s in units)
    for key in ("producer_lines", "consumer_lines"):
        with pytest.raises(ValueError):
            c._visited(files, units, [{**event, key: []}])
    assert not c.recheck({"qualified": True, "attempts": []})


@pytest.mark.parametrize("change", ["both", "swap", "same_line_different_site", "typed"])
def test_flow_must_match_recorded_invocation(change):
    from experiments.full_application_rl.v13 import coupling as c

    files, sites, flows = sample(c)
    evidence = scope(files, flows)
    if change == "both":
        flows = tuple(replace(f, produced=999, consumed=999) for f in flows)
    elif change == "swap":
        flows = tuple(
            replace(f, token=g.token, source=g.source)
            for f, g in zip(flows, reversed(flows), strict=True)
        )
    elif change == "typed":
        flows = tuple(replace(f, produced=True, consumed=True) for f in flows)
    else:
        sites = (replace(sites[0], after="1000"), sites[1])
        flows = tuple(replace(f, producer=sites[0].key) for f in flows)
    with pytest.raises(ValueError):
        c.interventions(files, sites, flows, **evidence)


def test_click_two_linking_inputs_both_exercise_double_prefix():
    from experiments.full_application_rl.v13 import coupling as c

    assert len({args[0] for args in c._INPUTS if len(args) == 1 and args[0].startswith("--")}) >= 2
    assert ["-q"] in c._INPUTS


@pytest.mark.parametrize("missing", ["producer_lines", "consumer_lines"])
def test_link_rejects_missing_visits_even_on_registered_edge(missing):
    from experiments.full_application_rl.v13 import coupling as c

    files, sites, flows = sample(c)
    evidence = scope(files, flows)
    second = evidence["executions"][1]
    second.calls[0][missing] = []
    second = evidence["executions"][1] = c.Execution(second.case, second.observation, second.calls)
    flows = (flows[0], replace(flows[1], observation=second.receipt))
    with pytest.raises(ValueError):
        c.interventions(files, sites, flows, **evidence)


def test_confirmed_graph_rejects_substituted_flow_before_mask_generation():
    from dataclasses import asdict

    from experiments.full_application_rl.v13 import coupling as c

    files, sites, flows = sample(c)
    graph = c.analyze(files)
    evidence = scope(files, flows)
    assert len(c.bind(graph, [asdict(x) for x in flows], **evidence)["confirmed"]) == 1
    claims = [dict(asdict(x), produced=999, consumed=999) for x in flows]
    with pytest.raises(ValueError):
        c.bind(graph, claims, **evidence)


def test_interventions_preserve_exact_collected_node_ids():
    from experiments.full_application_rl.v13 import coupling as c

    files, sites, flows = sample(c)
    files["tests/test_price.py"] = "from q import price\ndef test_price(): assert price(1)==100"
    test = "tests/test_price.py::test_price"
    evidence = scope(files, flows)
    cases = [replace(x, test=test) for x in evidence["cases"]]
    runs = [
        c.Execution(x.key, e.observation, e.calls)
        for x, e in zip(cases, evidence["executions"], strict=True)
    ]
    linked = tuple(
        replace(f, test=test, tree=digest(files), observation=e.receipt)
        for f, e in zip(flows, runs, strict=True)
    )
    kwargs = dict(cases=cases, executions=runs)
    assert len(c.interventions(files, sites, linked, native=iter([test]), **kwargs)) == 4
    with pytest.raises(ValueError):
        c.interventions(files, sites, linked, native=(test + "[other]",), **kwargs)


def test_click_raw_registration_binds_sites_and_keeps_the_worker_receipt():
    from experiments.full_application_rl.v13 import coupling as c

    files, _, _ = sample(c)
    graph = c.analyze(files)
    edge = graph["edges"][0]
    run = []
    for i, args in enumerate(c._INPUTS):
        events = []
        for opt in args:
            long = opt.startswith("--")
            events.append(
                dict(
                    **edge,
                    tree=graph["tree"],
                    case=i,
                    opt=opt,
                    prefix=opt[: 2 if long else 1],
                    consumed=opt[: 2 if long else 1],
                    same=True,
                    producer_lines=[9, 10, 12, 13 if long else 14],
                    consumer_lines=[323, 326],
                    producer_ops=[],
                    consumer_ops=[],
                    operand=None,
                )
            )
        value = [", ".join(sorted(args, key=lambda x: x.startswith("--"))), False]
        run.append([value, events])
    executions = c._registration(run, graph)["executions"]
    assert [e.record() for e in executions] == [
        e.record() for e in c._registration(run, graph)["executions"]
    ]
    assert len({e.attempt for e in executions}) == len(executions)
    assert all(site == edge for e in executions for site in e.calls)
    run[0][1][0]["producer_ops"].append(["BINARY_SLICE", 13, 15, 13, 22])
    assert c._registration(run, graph)["executions"][0].receipt != executions[0].receipt
    run[0][1][0]["token"] = digest("undeclared")
    with pytest.raises(ValueError):
        c._registration(run, graph)


def test_link_cannot_discard_the_original_registration():
    from experiments.full_application_rl.v13 import coupling as c

    files, units, _ = sample(c)
    edge = c.analyze(files)["edges"][0]
    cases = [c.Case(digest(files), c._TEST, x) for x in c._INPUTS]
    raw = []
    runs = []
    for i, case in enumerate(cases):
        event = dict(
            **edge,
            prefix="--",
            consumed="--",
            same=True,
            tree=case.tree,
            case=i,
            producer_lines=[2],
            consumer_lines=[3],
            **multiplication(0),
        )
        raw.append([i, [event]])
        runs.append(c.Execution(case.key, c.panel_id([raw[-1]]), (edge,)))
    registration = dict(cases=cases, executions=runs)
    links, _ = c._links(files, units, raw, registration)
    assert len(links) == len(c._LINK_INPUTS)
    i, j = c._LINK_INPUTS
    runs[i], runs[j] = runs[j], runs[i]
    with pytest.raises(ValueError):
        c._links(files, units, raw, registration)
    runs[i], runs[j] = runs[j], runs[i]
    raw[i][0] += 1
    with pytest.raises(ValueError):
        c._links(files, units, raw, registration)


def test_no_singleton_short_prefix_can_replace_a_long_link():
    from experiments.full_application_rl.v13 import coupling as c

    files, sites, _ = sample(c)
    event = dict(
        callee=sites[0].symbol,
        caller=sites[1].symbol,
        producer_lines=[2],
        consumer_lines=[3],
        prefix="--",
        consumed="--",
        same=True,
        line=3,
        column=11,
        tree=digest(files),
    )
    cases = [c.Case(event["tree"], _TEST, options) for options in c._INPUTS]
    raw = [[None, [event]] for _ in cases]
    raw[4] = [None, [dict(event, producer_lines=[1])]]
    with pytest.raises(ValueError):
        c._links(files, sites, raw, dict(cases=cases))


def test_fabricated_one_file_matrix_fails_closed():
    from experiments.full_application_rl.v13 import coupling as c

    variants = []
    rows = []
    task = c.Endpoint(digest(1), 3, digest(0), 0)
    path = (digest("same"),) * 2
    for i in range(4):
        files = {"one.py": f"def f(x): return {i}*x\n"}
        variants.append(c.Variant(i, digest(files), files, path))
        rows.append(
            c.Observation(
                i, digest(files), task.witness, i, task.preserve, 0, path, digest("reused")
            )
        )
    assert not c.validate(variants, rows, task)


def test_ordered_records_change_mask_digest_and_matching():
    from experiments.full_application_rl.v13 import coupling as c

    files, sites, flows = sample(c)
    variants = c.interventions(files, sites, flows, **scope(files, flows))
    unordered = [{"a": 1, "b": {"x": 2, "y": 3}}]
    ordered = [{"a": 1, "b": {"y": 3, "x": 2}}]
    endpoint = c.Endpoint(digest(3), ordered, digest(0), 0)
    registration = c.PathRegistration(files, sites, flows, endpoint, **scope(files, flows))
    runs = [simulated_run(c, v, sites, ordered if v.mask == 3 else unordered) for v in variants]
    rows = [
        c.Observation(
            v.mask,
            v.tree,
            endpoint.witness,
            r.raw[0][0],
            endpoint.preserve,
            0,
            v.path,
            c.panel_id(r.raw),
        )
        for v, r in zip(variants, runs, strict=True)
    ]
    assert c.validate(variants, rows, endpoint, registration=registration, runs=runs)
    import json

    canonical = json.loads(json.dumps(runs[3].record(), sort_keys=True))
    restored = c.MaskRun.from_record(canonical)
    assert list(restored.raw[0][0][0]["b"]) == ["y", "x"]
    assert c.panel_id(restored.raw) == rows[3].flow
    assert c.panel_id(restored.raw) != c.panel_id(
        [[unordered, restored.raw[0][1]], restored.raw[1]]
    )
    # Alter a still-incorrect response without changing either old digest.
    runs[0].raw[0][0] = [{"b": {"x": 2, "y": 3}, "a": 1}]
    rows[0] = replace(rows[0], actual=runs[0].raw[0][0])
    assert not c.validate(variants, rows, endpoint, registration=registration, runs=runs)


@pytest.mark.parametrize("key", ["producer_ops", "consumer_ops", "same"])
def test_absent_operation_or_false_identity_rejects_path(key):
    from experiments.full_application_rl.v13 import coupling as c

    files, sites, flows = sample(c)
    evidence = scope(files, flows)
    target = evidence["executions"][1]
    target.calls[0][key] = False if key == "same" else []
    target = evidence["executions"][1] = c.Execution(target.case, target.observation, target.calls)
    flows = (flows[0], replace(flows[1], observation=target.receipt))
    with pytest.raises(ValueError):
        c.interventions(files, sites, flows, **evidence)


def test_skipped_branch_and_same_line_sibling():
    from experiments.full_application_rl.v13 import coupling as c

    files, sites, flows = sample(c)
    files["p.py"] = "def scale(n):\n    return n * 10 if n > 0 else n * 10\n"
    evidence = scope(files, flows)
    for i, run in enumerate(evidence["executions"]):
        run.calls[0]["producer_ops"] = [["BINARY_OP", 2, 32, 2, 38]]
        evidence["executions"][i] = c.Execution(run.case, run.observation, run.calls)
    adjusted = tuple(
        replace(f, tree=digest(files), observation=e.receipt)
        for f, e in zip(flows, evidence["executions"], strict=True)
    )
    with pytest.raises(ValueError):
        c.interventions(files, sites, adjusted, **evidence)


def test_constant_guard_cannot_claim_operand_use():
    from experiments.full_application_rl.v13 import coupling as c

    files = {
        "i.py": "def split(opt: str):\n    return opt[:2], opt[2:]\n",
        "o.py": "def merge(opt):\n    prefix=split(opt)[0]\n    if prefix == '/': return 1\n",
    }
    a = c.Site("i.py", "i.split", files["i.py"].index("2"), "2", "(2+1)", "str")
    b = c.Site("o.py", "o.merge", files["o.py"].index("prefix =="), "prefix == '/'", "True", "bool")
    load = ["LOAD_FAST", 3, 7, 3, 13]
    event = dict(
        callee=a.symbol,
        caller=b.symbol,
        line=2,
        column=11,
        consumer_lines=[3],
        producer_lines=[2],
        producer_ops=[["BINARY_SLICE", 2, 11, 2, 18]],
        consumer_ops=[load, ["COMPARE_OP", 3, 7, 3, 20]],
        same=True,
        consumed="--",
        operand=dict(op=load, value="--", same=True),
    )
    assert c._visited(files, (a, b), [event]) == (a.key, b.key)
    for edit in [
        dict(operand=None),
        dict(operand=dict(op=load, value="/", same=True)),
        dict(consumer_ops=[load]),
        dict(consumer_ops=[["LOAD_FAST", 3, 21, 3, 27]]),
    ]:
        with pytest.raises(ValueError):
            c._visited(files, (a, b), [{**event, **edit}])
    changed = {**files, "o.py": files["o.py"].replace("prefix == '/'", "True")}
    with pytest.raises(ValueError):
        c._visited(changed, (a, b), [event])


def test_skipped_conditional_mult_never_credits_a_reached_line():
    from experiments.full_application_rl.v13 import coupling as c

    files, sites, flows = sample(c)
    files["p.py"] = "def scale(n):\n    return n * 10 if n > 0 else n\n"
    evidence = scope(files, flows)
    candidates = []
    for j, (f, e) in enumerate(zip(flows, evidence["executions"], strict=True)):
        n = -(j + 1)
        call = e.calls[0]
        call.update(producer_ops=[["COMPARE_OP", 2, 21, 2, 26]], produced=n, consumed=n)
        case = c.Case(digest(files), _TEST, n)
        execution = c.Execution(case.key, ["trace", n], (call,))
        evidence["cases"][j] = case
        evidence["executions"][j] = execution
        candidates.append(
            replace(
                f,
                tree=digest(files),
                input=digest(n),
                produced=n,
                consumed=n,
                observation=execution.receipt,
            )
        )
    with pytest.raises(ValueError):
        c.interventions(files, sites, tuple(candidates), **evidence)


def test_mask_call_value_order_changes_panel_identity_but_metadata_order_does_not():
    from experiments.full_application_rl.v13 import coupling as c

    a = {"a": 1, "b": [{"k": 2, "x": 3}]}
    b = {"a": 1, "b": [{"x": 3, "k": 2}]}
    event = dict(produced=a, consumed=a, operand={"op": "read", "value": a})
    identity = c.panel_id([[3, [event]]])
    assert c.panel_id([[3, [dict(reversed(list(event.items())))]]]) == identity
    for replacement in [
        dict(produced=b),
        dict(consumed=b),
        dict(operand={"op": "read", "value": b}),
    ]:
        assert c.panel_id([[3, [{**event, **replacement}]]]) != identity
