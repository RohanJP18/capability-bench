import itertools
import json
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from capability_bench import generation as gen
from capability_bench.families import commitments as seq
from capability_bench.families import constraints
from capability_bench.families import transforms as tr
from capability_bench.oracles.cache import cached, solve
from capability_bench.oracles.state_interpreter import execute
from capability_bench.probes import Cycles, Horizon, Plan, Probe, State, Tracking, verify

plan = gen.load(Path("configs/screen.yaml"))
tasks = [t for _, _, t in gen.candidates(plan) if t]


def answers(d):
    return [
        a
        for perm in itertools.permutations(d.graph.resources)
        if verify(d, json.dumps(a := dict(zip(d.graph.projects, perm, strict=True)))).reward
    ]


def test_catalog(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    assert gen.build(plan, a) == gen.build(plan, b)
    assert len(tasks) == 27 and len({t.lineage_id for t in tasks}) == 15
    gen.inspect(a, tmp_path / "public")
    gen.inspect(a, tmp_path / "private", True)
    assert len((tmp_path / "public").read_text().splitlines()) == 15
    for line in (tmp_path / "private").read_text().splitlines():
        row = json.loads(line)
        if row["private"]:
            t = Probe.model_validate_json(json.dumps(row["private"]))
            assert verify(t.data, json.dumps(dict(row["answer"]))).reward
    with pytest.raises(FileExistsError):
        gen.build(plan, a)
    with closing(sqlite3.connect(a)) as db:
        for t in tasks:
            assert cached(db, t)[1]
            assert not cached(db, t, "other")[1]


def test_controls():
    for sizes, count in [((3, 3), 2), ((6,), 1)]:
        d = constraints.cycles(Cycles(id="x", cycles=sizes), 0)
        assert gen.describe(d)["solutions"] == count == len(answers(d))
    with pytest.raises(ValueError):
        Cycles(id="x", cycles=(3,), edges=5)
    assert (
        gen.describe(constraints.cycles(Cycles(id="x", cycles=(2, 2), anchors=()), 0))["solutions"]
        == 4
    )
    for t in tasks[::3]:
        variants = list(tr.paired(t))
        assert len({v.pair_id for v in variants}) == 1
        assert all(v.lineage_id == t.lineage_id for v in variants)
        if isinstance(t.config, Cycles):
            assert all(gen.describe(v.data)["edges"] == sum(t.config.cycles) * 2 for v in variants)
            assert all(v.data.graph.fixed == t.data.graph.fixed for v in variants)
        elif isinstance(t.config, Horizon):
            assert len(variants) == 6
            assert {gen.describe(v.data)["distance"] for v in variants} == {
                1,
                t.config.n // 2,
                t.config.n - 1,
            }
            assert len({v.data.graph.projects for v in variants}) == 1
        else:
            traces = []
            for v in variants:
                trace = []
                execute(v.data, trace)
                traces.append(trace)
            assert traces[0] == traces[1]
            assert not gen.describe(variants[0].data)["refs"]


def test_transforms():
    for d in [*tr.mft(), *(t.data for t in tasks)]:
        a = solve(d)
        assert verify(d, json.dumps(a)).reward
        other, p, r = tr.rename(d, 123)
        b = tr.mapped(a, p, r)
        assert verify(other, json.dumps(b)).reward
        assert tr.mapped(b, {v: k for k, v in p.items()}, {v: k for k, v in r.items()}) == a
    (a, b), (c, d), (e, f) = tr.directional()
    assert len(answers(a)) == 2 and len(answers(b)) == 1 and answers(b)[0] in answers(a)
    assert not seq.feasible(c, ("A",)) and seq.feasible(d, ("A",))
    assert execute(f)["B"] == execute(e)["B"] + 1


def test_episode():
    def alloc(v):
        return seq.Action(name="allocate", resource=v)

    undo = seq.Action(name="undo_last")
    for rev in (False, True):
        d = seq.generate(Horizon(id="d", n=4, reversible=rev), 1)
        actions = (alloc("R1"), alloc("R3"), alloc("R4"))
        s, diag = seq.diagnose(d, actions)
        assert diag["first_feasible"] is False and diag["first_loss"] == 1
        assert s.terminal == (None if rev else "blocked")
        assert not verify(d, json.dumps(dict(reversed(list(solve(d).items()))))).reward
        if rev:
            s, diag = seq.diagnose(d, actions + (undo,) * 3 + tuple(map(alloc, solve(d).values())))
            assert s.terminal == "success" and diag["first_recovery"] == 6
        else:
            assert seq.step(d, seq.Episode(), undo).error
        assert seq.diagnose(d, (undo,) * 14)[0].terminal == "budget"


def test_state():
    for t in tasks:
        if isinstance(t.data, State):
            d = t.data
            a = dict(d.initial)
            for o in d.operations:
                value = a[o.operand] if o.op.endswith("REF") else o.operand
                a = {
                    k: v if k != o.target else value + (0 if o.op.startswith("SET") else v)
                    for k, v in a.items()
                }
            assert a == execute(d)
            assert gen.describe(d)["fraction"] == t.config.fraction
            assert not verify(d, json.dumps(dict(d.initial))).reward
    config = Tracking(id="x", entities=2, attributes=3, steps=20, fraction=1)
    for _, _, t in gen.candidates(Plan(master=1, replicates=10, cells=(config,))):
        if t:
            assert all(o.operand.split(".")[0] != o.target.split(".")[0] for o in t.data.operations)


def test_bounded(monkeypatch):
    def reject(*args):
        raise OverflowError("range")

    monkeypatch.setitem(gen.REGISTRY, "state", reject)
    rows = list(gen.candidates(Plan(master=1, replicates=1, cells=(plan.cells[-1],)), 2))
    assert len(rows) == 2 and all(reason == "range" and t is None for _, reason, t in rows)


def test_structure():
    c = Cycles(id="x", cycles=(6,), partitions=((3, 3),))
    assert {gen.describe(constraints.cycles(c, i))["largest"] for i in range(20)} == {3, 6}
    t = tasks[0]
    g = t.data.graph
    reordered = g.model_copy(update={"projects": g.projects[::-1]})
    other = t.model_copy(update={"data": t.data.model_copy(update={"graph": reordered})})
    assert other.task_hash == t.task_hash and other.render() != t.render()


def test_hand_trace():
    from capability_bench.probes import Operation

    ops = (
        ("ADD_CONST", "A", 5),
        ("ADD_CONST", "B", -3),
        ("ADD_REF", "C", "A"),
        ("SET_REF", "A", "B"),
        ("ADD_CONST", "B", 2),
    )
    d = State(
        initial=(("A", 10), ("B", 20), ("C", 30)),
        operations=tuple(Operation(op=k, target=t, operand=v) for k, t, v in ops),
    )
    history = []
    execute(d, history)
    assert [tuple(s.values()) for s in history] == [
        (10, 20, 30),
        (15, 20, 30),
        (15, 17, 30),
        (15, 17, 45),
        (17, 17, 45),
        (17, 19, 45),
    ]


def test_public_fields():
    for t in tasks:
        payload = json.loads(gen.encode(t.render()))
        assert set(payload) == (
            {"initial", "instructions", "operations"}
            if isinstance(t.data, State)
            else {"instructions", "data", "output_schema"}
        )
        assert t.lineage_id not in gen.encode(payload)
