import pytest

from capability_bench.design import Recipe, compile_batch, pattern, require_disjoint
from capability_bench.evaluation.validation import quality
from capability_bench.families.commitments import generate
from capability_bench.families.constraints import cycles
from capability_bench.families.transforms import rename
from capability_bench.oracles.cache import solve
from capability_bench.oracles.state_interpreter import execute
from capability_bench.probes import Cycles, Horizon, Operation, State


def batch(design, master=70231):
    return compile_batch(Recipe(master=master, design=design, stage="development"))


def test_interference_inventory(tmp_path, monkeypatch):
    from capability_bench import design as d
    from capability_bench.readiness import D4_MANIFEST

    recipe = Recipe(stage=d.INTERFERENCE, design=d.D4_DESIGN, master=0)
    b = compile_batch(recipe)
    assert b.fingerprint == D4_MANIFEST and len(b.tasks) == 4
    assert b.manifest["scoring"] == "strict-v2" and b.manifest["repeats"] == 1
    assert len({x.lineage_id for x in b.tasks}) == 4
    for t, (name, seed, sha, root) in zip(b.tasks, d.D4, strict=True):
        assert t.prompt_bytes() == (d.D4_PUBLIC / (name + ".txt")).read_bytes()
        assert d.hashlib.sha256(t.prompt_bytes()).hexdigest() == sha
        assert (t.config.id, t.seed, pattern(t.data)) == (name, seed, root)
    wrong = b.tasks[0].model_copy(update={"seed": 1})
    for frozen in [b.tasks[:3], b.tasks[::-1], b.tasks[:3] + b.tasks[:1], (wrong, *b.tasks[1:])]:
        with pytest.raises(ValueError):
            compile_batch(recipe, frozen)
    for update in [dict(master=1), dict(stage="development"), dict(design="screen")]:
        with pytest.raises(ValueError):
            compile_batch(recipe.model_copy(update=update))
    monkeypatch.setattr(d, "D4_PUBLIC", tmp_path)
    (tmp_path / "S1.txt").write_bytes(b.tasks[0].prompt_bytes() + b" ")
    with pytest.raises(ValueError, match="prompt drift"):
        compile_batch(recipe)
    assert compile_batch(recipe, b.tasks) == b


def test_normalization():
    def graph(anchors):
        return cycles(Cycles(id="a", cycles=(6,), anchors=anchors), 1)

    assert pattern(graph((0, 1))) != pattern(graph((0, 2)))
    assert pattern(graph((0, 1))) == pattern(graph((5, 0)))
    assert pattern(graph(())) != pattern(graph((0,)))

    def horizon(distance):
        return generate(Horizon(id="b", n=8, distance=distance), 123)

    assert pattern(horizon(1)) != pattern(horizon(7))
    for d in (graph((0, 1)), horizon(1), horizon(7), batch("screen").tasks[-1].data):
        for i in range(20):
            assert pattern(rename(d, i)[0]) == pattern(d)

    def state(a, s):
        return State(
            initial=(("a", a), ("b", 2), ("c", 3)),
            operations=(
                Operation(op="ADD_CONST", target="b", operand=a),
                Operation(op="ADD_REF", target="a", operand=s),
            ),
        )

    assert pattern(state(1, "b")) == pattern(state(8, "b"))
    assert pattern(state(1, "b")) != pattern(state(1, "c"))


def test_split():
    a = batch("screen")
    assert a.manifest["jobs"] == 36
    assert len({x["lineage"] for x in a.manifest["rows"]}) == 9
    with pytest.raises(ValueError, match="overlap"):
        require_disjoint(batch("screen", 70232), [a])
    with pytest.raises(ValueError, match="overlap"):
        require_disjoint(batch("explicit"), [a])
    require_disjoint(batch("held-state", 70232), [a])
    inv = batch("INV")
    assert len({r["prompt"] for r in inv.manifest["rows"]}) == 18
    assert len({r["structure"] for r in inv.manifest["rows"]}) == 9


def test_controls():
    a = batch("connectivity")
    assert [r["features"]["solutions"] for r in a.manifest["rows"]] == [8, 2, 1]
    assert {r["features"]["edges"] for r in a.manifest["rows"]} == {24}
    assert len({t.data.graph.fixed for t in a.tasks}) == 1
    h = batch("reversibility")
    assert len({r["prompt"] for r in h.manifest["rows"]}) == 6
    assert len({t.pair_id for t in h.tasks}) == 3
    assert {r["features"]["action_cap"] for r in h.manifest["rows"]} == {26}
    for i in range(0, 6, 2):
        assert h.tasks[i].data.graph == h.tasks[i + 1].data.graph
    paired = batch("explicit").tasks
    for i in range(0, 6, 2):
        x, y = [], []
        execute(paired[i].data, x)
        execute(paired[i + 1].data, y)
        assert x == y and paired[i].pair_id == paired[i + 1].pair_id
    for design in ("DIR", "MFT", "smoke", "horizon", "INV", "explicit", "connectivity"):
        for t in batch(design).tasks:
            assert quality(t, solve(t.data)).status == "accepted"


def test_slice_overwrites_identity_and_branch():
    from capability_bench.design import backward_slice, consequential_writes, relevance

    state = State(
        initial=(("A", 2), ("B", 3)),
        operations=tuple(
            Operation(op=op, target=target, operand=operand)
            for op, target, operand in [
                ("SET_CONST", "A", 4),
                ("SET_CONST", "A", 5),
                ("ADD_REF", "B", "A"),
                ("ADD_CONST", "B", 0),
            ]
        ),
    )
    assert backward_slice(state) == ((2, 3, 4), (3,), 3)
    assert consequential_writes(state) == (2, 3)
    assert relevance(state)["overwrite_fraction"] == 0.5
    assert relevance(state)["dead_fraction"] == 0.25

    # After deleting step 2, the counterfactual temporarily exceeds 99.
    branch = State(
        initial=(("A", 98), ("B", 1), ("C", 0)),
        operations=(
            Operation(op="ADD_CONST", target="A", operand=1),
            Operation(op="SET_CONST", target="A", operand=2),
            Operation(op="ADD_REF", target="B", operand="A"),
            Operation(op="SET_REF", target="C", operand="A"),
            Operation(op="ADD_REF", target="C", operand="B"),
        ),
    )
    assert backward_slice(branch) == ((2, 3, 4, 5), (3, 4, 5), 3)
    assert consequential_writes(branch) == (2, 3, 4, 5)


def test_h3_forward_graph_and_first_qualifiers():
    from capability_bench.design import backward_slice, check_control, consequential_writes
    from capability_bench.families.state_tracking import generate as state_generator
    from capability_bench.probes import Tracking
    from capability_bench.randomness import derive_seed

    b = compile_batch(Recipe(stage="followup", design="h3", master=70401))
    assert b.manifest["selection"] == dict(accepted=[0, 2, 4, 5], attempts=6, rejected={"depth": 2})
    assert len({t.lineage_id for t in b.tasks}) == len({t.pair_id for t in b.tasks}) == 4
    assert len({pattern(t.data) for t in b.tasks}) == 8
    require_disjoint(b, [batch("screen"), batch("explicit")])
    with pytest.raises(ValueError, match="overlap"):
        require_disjoint(b, [b])
    cfg = Tracking(id="check", entities=16, steps=72, fraction=0.8)
    qualified = []
    for i in range(6):
        d = state_generator(cfg, derive_seed(70401, "m7d-state", i))
        # Independent forward provenance sets and longest path dynamic program.
        histories = {k: set() for k, _ in d.initial}
        lengths = dict.fromkeys(histories, 0)
        ref = set()
        for j, o in enumerate(d.operations, 1):
            reads = [o.target] if o.op.startswith("ADD") else []
            if isinstance(o.operand, str):
                reads.append(o.operand)
                ref.add(j)
            histories[o.target] = {j}.union(*(histories[k] for k in reads))
            lengths[o.target] = 1 + max((lengths[k] for k in reads), default=0)
        live = set.union(*histories.values())
        depth = max(lengths.values())
        assert backward_slice(d) == (tuple(sorted(live)), tuple(sorted(live & ref)), depth)
        if (
            len(live) >= 40
            and len(live & ref) >= 30
            and depth >= 10
            and len(consequential_writes(d)) >= 35
        ):
            qualified.append(d)
    assert qualified == [t.data for t in b.tasks[1::2]]
    for c, t in zip(b.tasks[::2], b.tasks[1::2], strict=True):
        assert c.pair_id == t.pair_id and c.lineage_id == t.lineage_id == pattern(t.data)
        assert c.task_hash != t.task_hash and c.seed == t.seed
        a, b_trace = [], []
        execute(c.data, a)
        execute(t.data, b_trace)
        assert a == b_trace and len(a) == 73
        assert all(o.op.endswith("CONST") for o in c.data.operations)
        assert sum(o.op.endswith("REF") for o in t.data.operations) == 58
        with pytest.raises(ValueError, match="operation mismatch"):
            check_control(t.data, t.data)
        with pytest.raises(ValueError, match="Initial"):
            check_control(t.data, c.data.model_copy(update={"initial": c.data.initial[::-1]}))


def test_h3_rejects_wrong_scope_and_exhaustion(monkeypatch):
    from capability_bench import design

    for stage, kind, master in [
        ("screening", "h3", 70401),
        ("followup", "screen", 70401),
        ("development", "h3", 70401),
        ("followup", "h3", 70402),
    ]:
        with pytest.raises(ValueError):
            compile_batch(Recipe(stage=stage, design=kind, master=master))

    def invalid(*args):
        raise OverflowError("range")

    monkeypatch.setattr(design, "generate", invalid)
    parents, stats = design.h3_parents(70401)
    assert parents == [] and stats == dict(attempts=2000, accepted=[], rejected={"range": 2000})
    with pytest.raises(ValueError, match="Insufficient"):
        compile_batch(Recipe(stage="followup", design="h3", master=70401))


def test_fixed_d3_design():
    from capability_bench.design import CALIBRATION, D3_DESIGN

    r = Recipe(design=D3_DESIGN, stage=CALIBRATION, master=0)
    b = compile_batch(r)
    rows = b.manifest["rows"]
    assert [v["cell"] for v in rows] == "Q1a Q2b Q3a Q1b Q2a Q3b".split()
    assert [v["features"]["optimal_length"] for v in rows] == [12, 14, 17, 12, 14, 20]
    assert b.manifest["jobs"] == 12 and all(v["pair"] is None for v in rows)
    assert len({v["lineage"] for v in rows}) == 6
    with pytest.raises(ValueError):
        compile_batch(r, tuple(reversed(b.tasks)))
    for change in (dict(master=1), dict(stage="planning_pilot"), dict(design="planning_v1")):
        with pytest.raises(ValueError):
            compile_batch(r.model_copy(update=change))
