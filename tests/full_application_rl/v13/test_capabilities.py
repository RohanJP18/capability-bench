import pytest


@pytest.mark.parametrize("wrap", [lambda v: v, lambda v: [{"output": [v]}]])
def test_record_order_alone_is_an_observable_difference(wrap):
    from experiments.full_application_rl.v13.capabilities import credit
    from experiments.full_application_rl.v13.records import digest

    shared = dict(name="ordering", task=digest("t"), case=digest("c"), mechanism=digest("m"))
    trace = digest("trace")
    reviewers = ["alice", "bob"]
    rows = [dict(**shared, reviewers=reviewers, trace=trace)]
    before = wrap({"a": 1, "b": 2})
    after = wrap({"b": 2, "a": 1})
    witness = dict(**shared, before=before, after=after, approvals=reviewers, author="third")
    assert credit(rows, {trace: witness}, set(reviewers)) == ["ordering"]
    assert not credit(rows, {trace: {**witness, "after": before}}, set(reviewers))


def test_syntax_cannot_earn_capability():
    from experiments.full_application_rl.v13.capabilities import credit, hints

    assert "arithmetic" in hints("def f(x): return x*2")
    x = dict(
        name="arithmetic", task="t", case="case", mechanism="m", trace="event", reviewers=["r", "r"]
    )
    assert not credit([x], {"event": ("t", "case", "m")}, {"r", "s"})
    x["reviewers"] = ["r", "s"]
    assert not credit([x], {}, {"r", "s"})
    assert not credit([x], {"event": ("t", "case", "m")}, {"r", "s"})


def test_prevent_witness_relabeling():
    from experiments.full_application_rl.v13.capabilities import _RULES, credit
    from experiments.full_application_rl.v13.records import digest

    task, case, mechanism, trace = map(digest, ["task", "case", "mechanism", "trace"])
    rows = [
        dict(
            name=n,
            task=task,
            case=case,
            mechanism=mechanism,
            trace=trace,
            reviewers=["alice", "bob"],
        )
        for n in _RULES
    ]
    reviewers = {"alice", "bob", "chris"}
    assert not credit(rows, {trace: (task, case, mechanism)}, reviewers)
    witness = dict(
        task=task,
        case=case,
        mechanism=mechanism,
        name="arithmetic",
        approvals=["alice", "bob"],
        author="independent",
        before=1,
        after=2,
    )
    assert credit(rows, {trace: witness}, reviewers) == ["arithmetic"]
    for bad in (dict(approvals=["alice", "chris"]), dict(after=1), dict(author="bob")):
        assert not credit(rows, {trace: {**witness, **bad}}, reviewers)
    other = digest("other")
    conflict = {**witness, "name": "state"}
    assert not credit(
        rows + [dict(rows[0], name="state", trace=other)],
        {trace: witness, other: conflict},
        reviewers,
    )
