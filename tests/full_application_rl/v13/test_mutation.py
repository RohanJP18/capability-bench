import pytest

from experiments.full_application_rl.v13 import mutation as m


def test_single_site_real_edit_and_determinism():
    trees = {"src/b.py": "def x(é):\n    return é <= 0\n", "tests/test_x.py": "assert x(-1) < 2"}
    p = m.proposals(trees)
    assert len(p) == 1 and p[0]["after"] == "<"
    change = p[0]
    assert change["before"] == "<=" and change["path"] == "src/b.py"
    assert m.apply(trees, change)["src/b.py"] == "def x(é):\n    return é < 0\n"
    assert m.proposals(dict(reversed(list(trees.items())))) == p
    with pytest.raises(ValueError):
        m.apply({"src/b.py": "def x(é):\n    return é >= 0\n"}, change)


def test_deny_external_and_ambiguous():
    trees = {
        "b.py": (
            "def f(n):\n    return n >= 2\n\n"
            "def g(n):\n    return open(n) if n > 0 else n\n\n"
            "def h(n):\n    return n.__class__ if n else None\n"
        )
    }
    p = m.projections(trees)
    assert {i["fn"] for i in p} == {"f"}
    assert p[0]["variants"]


def test_require_executed_delta_and_preserved_case():
    batch = [dict(id="a", variants=[{"id": "z"}])]
    one = dict(
        id="a",
        baseline=[[0, m._encode_value(1)], [0, m._encode_value(2)]],
        variants={"z": [[0, m._encode_value(0)], [0, m._encode_value(2)]]},
    )
    assert m.screen(batch, [one]) == [dict(site="z", unit="a", changed=[0], preserved=[1])]
    assert not m.screen(
        batch, [dict(one, variants={"z": [[1, "TypeError"], [0, m._encode_value(2)]]})]
    )
    assert not m.screen(
        batch, [dict(one, variants={"z": [[0, m._encode_value(5)], [0, m._encode_value(5)]]})]
    )
    with pytest.raises(ValueError):
        m.screen(batch, [dict(one, id="different")])


def test_guard_and_boundary_workload():
    src = {
        "p.py": "def f(x):\n    if x and isinstance(x, str):\n        return x\n    return None\n"
    }
    assert {v["op"] for v in m.proposals(src)} == {"guard"}
    reduced = m.projections(src)[0]["variants"][0]["code"]
    assert "if isinstance(x, str):" in reduced and "if True:" not in reduced
    cases = m.projections({"p.py": "def v(a,b):\n    return tuple(a)>=(3,2) and not b\n"})[0][
        "cases"
    ]
    assert [[3, 2], False] in cases


def test_no_unreviewed_execution():
    with pytest.raises(ValueError, match="reviewed"):
        m.run_projection({"p.py": "def f(x):\n return x < 0\n"})


def test_common_inventory_preserves_projection_ids():
    from experiments.full_application_rl.v13 import benchmark as b
    from experiments.full_application_rl.v13 import records

    if not b._path("psf/requests").is_dir():
        pytest.skip("inputs not acquired")
    for origin, role in records.roster():
        if role == "sealed":
            continue
        _, files = b._source(origin)
        edits, units = m.inventory(files)
        ids = {e["id"] for e in edits}
        assert len(ids) == len(edits) <= 100
        assert {v["id"] for u in units for v in u["variants"]} <= ids


def test_operator_lines_follow_bytes_after_utf8_and_multiline_calls():
    source = (
        "def f(x, y):\r\n    name = 'é'\r\n    return max(\r\n        x,\r\n        y,\r\n    )\r\n"
    )
    (edit,) = m.proposals({"pkg/a.py": source})
    assert edit["line"] == 4
    mutated = m.apply({"pkg/a.py": source}, edit)["pkg/a.py"]
    assert mutated == source.replace("x,\r\n        y,", "y,\r\n        x,")


def test_boundary_on_next_line_does_not_use_return_anchor():
    source = "def f(x):\n    return (x\n        <= 1)\n"
    (edit,) = m.proposals({"p.py": source})
    assert edit["line"] == 3


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "bogus",
        "1",
        "int:wrong",
        '["int",true]',
        '["record",[["a",["int",1]],["a",["int",2]]]]',
        '["list",[["int",false]]]',
    ],
)
def test_malformed_wire_never_furnishes_a_witness(bad):
    batch = [dict(id="a", variants=[{"id": "z"}])]
    row = dict(
        id="a",
        baseline=[[0, bad], [0, '["int",2]']],
        variants={"z": [[0, '["int",0]'], [0, '["int",2]']]},
    )
    with pytest.raises(ValueError):
        m.screen(batch, [row])


def test_wire_preserves_order_and_nested_types():
    vals = [
        {"a": (1,), "b": True},
        {"b": True, "a": (1,)},
        {"a": (True,), "b": True},
        {"a": [1], "b": True},
    ]
    encoded = [m._encode_value(x) for x in vals]
    assert len(set(encoded)) == 4
    for val in encoded[1:]:
        row = dict(
            id="a", baseline=[[0, encoded[0]], [0, val]], variants={"z": [[0, val], [0, val]]}
        )
        assert m.screen([dict(id="a", variants=[{"id": "z"}])], [row])[0]["changed"] == [0]


def test_nonadjacent_accepted_argument_pairs_keep_intervening_bytes():
    src = {"p.py": "def f(x: int, y: int, z: int):\n    return g(x,  y,\n             z)\n"}
    edits = m.proposals(src)
    assert len(edits) == 3
    actual = {m.apply(src, e)["p.py"].split("return ")[-1].strip() for e in edits}
    assert actual == {
        "g(z,  y,\n             x)",
        "g(y,  x,\n             z)",
        "g(x,  z,\n             y)",
    }
    args = (2, 3, 5)
    import ast

    bound = dict(zip("xyz", args, strict=True))
    assert {
        tuple(bound[n.id] for n in ast.parse(expr, mode="eval").body.args) for expr in actual
    } == {(5, 3, 2), (3, 2, 5), (2, 5, 3)}
    rows = m.proposals({"p.py": "def f(a,b,c,d,e): return g(a,b,c,d,e)\n"})
    assert len(rows) == 4
    assert {r["before"] for r in rows} == {"a,b", "a,b,c", "a,b,c,d", "a,b,c,d,e"}


def test_bare_guard_location_is_source_only():
    assert m.constant_guard_lines("if True:\n pass\nelif (False):\n pass\n") == (1, 3)
    assert m.constant_guard_lines('# if True:\n"if False:"\nif flag:\n pass\n') == ()
    with pytest.raises(SyntaxError):
        m.constant_guard_lines("if True:")


def test_guard_attack_marks_token_even_for_multiline_condition():
    assert m.constant_guard_lines("if (\n    True\n):\n    pass\n") == (2,)


def test_remove_guard_operand_without_constant_or_line_marker():
    src = {
        "p.py": (
            "def can_send(enabled, ready):\n    if enabled and ready:\n"
            "        return 7\n    return 0\n"
        )
    }
    actions = m.proposals(src)
    assert len(actions) == 1
    assert m.apply(src, actions[0])["p.py"] == src["p.py"].replace("enabled and ready", "ready")
    assert m.constant_guard_lines(m.apply(src, actions[0])["p.py"]) == ()
    assert len(m.projections(src)[0]["variants"]) == 1
    bad = {"p.py": "def f(a):\n    if a or True:\n        return a\n    return None\n"}
    assert not m.proposals(bad)
    simple = {"p.py": "def f(a):\n    if a:\n        return a\n    return None\n"}
    assert not m.proposals(simple)
    nested = {"p.py": "def f(a,b,c):\n    if a and (b or c):\n        return 7\n    return 0\n"}
    (change,) = m.proposals(nested)
    assert m.apply(nested, change)["p.py"] == nested["p.py"].replace("a and (b or c)", "b or c")


@pytest.mark.parametrize("valid", ["a[(n+1):]", "a[ : (n-1) ]", "a[ (δ+1) :4]", "a[::(9-1)]"])
def test_public_inverse_slice(valid):
    (match,) = m.slice_markers(valid)
    a, b, token = match
    assert valid[a:b] in {f"({token}+1)", f"({token}-1)"}
    assert "(" not in valid[:a] + token + valid[b:]


def test_no_offsets_or_ambiguous_inverse_edits():
    assert not m.slice_markers("a[(n+1)] + f(n-1) + a[:(n + 1)]")
    assert len(m.slice_markers("a[:(n+1)] + a[(n+1):]")) == 2
    assert not m.proposals({"a.py": "def f(a,b): return a[:b]"})
    rows = m.proposals({"a.py": "def f(a): return a[:4]"})
    assert {p["after"] for p in rows} == {"3", "5"}
    assert m.shift_slice(b"0", "-1") == b"-1"
    for x, delta in [(b"True", "+1"), (b"n", "+1"), (b"0", "+2"), (b"10.0", "-1"), (b"01", "+1")]:
        with pytest.raises(ValueError):
            m.shift_slice(x, delta)


def test_multiline_compound_guard_keeps_required_grouping():
    src = {
        "p.py": "def f(a,b,c):\n    if a and (\n        b\n        or c\n    ):\n        return a\n"
    }
    (change,) = m.proposals(src)
    assert (
        m.apply(src, change)["p.py"]
        == "def f(a,b,c):\n    if (b\n        or c):\n        return a\n"
    )
