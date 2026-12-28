"""H7 development feature for pytest-mock assertion diagnostics."""

import ast

from . import decode, digest, h7_feature, h7_series, key, need, require, source_tasks

ORIGIN = "pytest-dev/pytest-mock"
IDS = (141, 90, 39)
MODULE = "src/pytest_mock/plugin.py"
SUITE = "tests/test_pytest_mock.py"
PROJECTION = "288620136eb7053798ae8caeadd645c1f4fa0fea46b44cd6a1e4fc98b2ee8d19"
NATIVE = (
    (
        "TestAssertWrappers::test_called_with",
        "TestAssertWrappers::test_not_called",
        "TestAssertWrappers::test_called_once_with",
        "TestAssertWrappers::test_any_call",
        "TestAssertWrappers::test_called_with_unicode_arguments",
        "TestAssertWrappers::test_no_chained_tracebacks",
    ),
    (
        "TestAssertWrappers::test_no_introspection_without_assert_rewrite",
        "TestIntrospection::test_no_single_expected_call",
        "TestIntrospection::test_no_single_expected_await",
        "TestIntrospection::test_autospec_binds_arguments",
        "TestIntrospection::test_called_args",
        "TestIntrospection::test_called_kwargs",
        "TestAsyncAssertions::test_uses_await_arguments",
        "TestAsyncAssertions::test_without_await",
    ),
    (
        "TestAssertHasCalls::test_basic",
        "TestAssertHasCalls::test_multiple_calls",
        "TestAssertHasCalls::test_multiple_calls_subset",
        "TestAssertHasCalls::test_multiple_calls_any_order",
        "TestAssertHasCalls::test_multiple_calls_any_order_subset",
        "TestAssertHasCalls::test_no_introspection",
        "TestAssertHasCalls::test_arguments_by_keyword",
        "TestAsyncAssertions::test_has_awaits",
    ),
)


def nominate(raw):
    require(digest(raw) == PROJECTION, "projection scan drift")
    matching = [r for r in decode(raw) if tuple(r["indices"]) == IDS]
    require(
        len(matching) == 1
        and matching[0]["origin"] == ORIGIN
        and matching[0]["path"] == MODULE
        and matching[0]["suite"] == SUITE
        and matching[0]["status"] == "linked",
        "unregistered projection lead",
    )
    return dict(
        indices=IDS, links=[dict(method="direct-parent", scan=PROJECTION, lead=matching[0])]
    )


def retain(previous, raw, names):
    """Allow upstream edits elsewhere while pinning every selected definition and decorator."""
    inventory = source_tasks._test_inventory(raw, SUITE)
    result = {}
    for name in names:
        node = inventory.get(tuple(name.split("::")))
        require(node is not None, "missing selected test")
        result[name] = digest(ast.dump(node).encode())
    require(previous.items() <= result.items(), "earlier test changed")
    return result


def argv(n):
    require(1 <= n <= len(IDS))
    return [
        "-p",
        "pytest_asyncio.plugin",
        "-p",
        "pytest_mock",
        *(SUITE + "::" + name for group in NATIVE[:n] for name in group),
    ]


def historical(rows, census):
    require(
        key("h7-scan", census) == h7_series.SCAN
        and key("h7-input", rows) == census["source_digest"],
        "profile or census drift",
    )
    chosen = [rows[i - 1] for i in IDS]
    chain = h7_feature.materialize(ORIGIN, [r["fix"] for r in chosen], native=[SUITE])
    retained = {}
    previous = chain["starter_commit"]
    for n, (candidate, step) in enumerate(zip(chosen, chain["stages"], strict=True), 1):
        require(
            candidate["origin"] == ORIGIN
            and candidate["candidate_index"] == IDS[n - 1]
            and candidate["source_id"] == chain["source_id"]
            and candidate["revision"] == chain["revision"]
            and candidate["parent"] == step["parent"] == previous
            and not step["bridge"]
            and candidate["production_paths"] == step["production_paths"] == [MODULE]
            and candidate["test_paths"] == step["native_changes"] == [SUITE]
            and step["license"] == chain["stages"][0]["license"],
            "history drift",
        )
        retained = retain(retained, step["native_files"][SUITE], [v for g in NATIVE[:n] for v in g])
        previous = step["commit"]
    support, _ = h7_series._environment(h7_series._MOCK, [SUITE], chosen)
    # Pytester starts nested sessions, including one subprocess with --assert=plain.
    # V12 disables entry point discovery, so register the submitted plugin explicitly.
    support["conftest.py"] = b'import os\nos.environ["PYTEST_PLUGINS"]="pytest_mock"\n'
    return chain, support


REQUESTS = (
    "In pytest-mock, show a single failure when a mock assertion fails. Hide the "
    "original mock traceback and any chained assertion even for nested helpers, "
    "async awaits and call sequences. Keep the mock failure message and preserve "
    "successful assertions and their return behavior.",
    "For individual calls and awaits, add pytest introspection only for argument "
    "mismatches against the last call or await. For once-with assertions the "
    "count must be exactly one. Never compare arguments for counts, absence or "
    "any-call or any-await membership. Bind both sides to the mock spec when "
    "possible, falling back to the raw arguments if either binding fails. "
    "Keep one diff with Args and Kwargs sections only for nonempty pytest "
    "explanations. Without assertion rewriting do not add empty headings.",
    "For assert_has_calls and assert_has_awaits, remove positional argument "
    "introspection entirely. The expected sequence may match anywhere. "
    "Preserve native matching and messages for ordered and any-order checks, "
    "including keyword invocations, tuple sequences and named child calls. "
    "Keep the diagnostics for individual calls and awaits.",
)

COMMON = """import asyncio
import traceback
import pytest

MARK = "pytest introspection follows:"

def failure(assertion,*args,**kwargs):
    with pytest.raises(AssertionError) as info:
        assertion(*args,**kwargs)
    return info.value

def single(error):
    assert traceback.format_exception(error)==traceback.format_exception(error,chain=False)
    assert str(error).strip()

def history(mocker):
    stub=mocker.Mock()
    stub("first")
    stub("second")
    return stub
"""

CHECKS = (
    """def test_feature(mocker):
    stub=history(mocker)
    single(failure(stub.assert_called_with,"absent"))

def test_edge(mocker):
    stub=mocker.AsyncMock()
    asyncio.run(stub(17))
    single(failure(stub.assert_awaited_with,18))

def test_joint(mocker):
    stub=mocker.Mock()
    stub(42)
    assert stub.assert_called_once_with(42) is None
    single(failure(stub.assert_called_once_with,43))
    single(failure(stub.assert_has_calls,[mocker.call(43)]))
""",
    """def test_feature(mocker):
    stub=history(mocker)
    for method in (stub.assert_called_once_with,stub.assert_any_call):
        assert MARK not in str(failure(method,"missing"))

def test_edge(mocker):
    def task(index, /, mode, *, detail):
        pass
    stub=mocker.Mock(spec=task)
    stub(1,mode=2,detail='before')
    stub.assert_called_with(1,2,detail='before')
    diff=str(failure(stub.assert_called_with,1,2,detail='after')).split(MARK)
    assert len(diff)==2 and "Kwargs:" in diff[1] and "Args:" not in diff[1]
    assert "before" in diff[1] and "after" in diff[1]

def test_joint(mocker):
    stub=mocker.AsyncMock()
    asyncio.run(stub(10))
    stub(20).close()
    error=failure(stub.assert_awaited_once_with,99)
    single(error)
    assert str(error).count(MARK)==1 and "10" in str(error).split(MARK)[1]
    assert MARK not in str(failure(stub.assert_called_once_with,99))
""",
    """def test_feature(mocker):
    stub=history(mocker)
    stub.assert_has_calls([mocker.call("second")])
    assert MARK not in str(failure(stub.assert_has_calls,[mocker.call("third")]))

def test_edge(mocker):
    stub=mocker.Mock()
    stub.child(2)
    stub.assert_has_calls(calls=(mocker.call.child(2),),any_order=True)
    error=failure(stub.assert_has_calls,calls=(mocker.call.child(3),))
    assert MARK not in str(error) and "child" in str(error)

def test_joint(mocker):
    stub=mocker.AsyncMock()
    for arg in (1,4):
        asyncio.run(stub(arg))
    stub.assert_has_awaits([mocker.call(4)])
    for error in (failure(stub.assert_has_awaits,(mocker.call(7),)),
                  failure(stub.assert_any_await,7)):
        single(error)
        assert MARK not in str(error)
    error=failure(stub.assert_awaited_with,7)
    single(error)
    assert str(error).count(MARK)==1
""",
)

# A separate implementation dispatches using the wrapped method's name and
# binds the two argument sets together before asking pytest for comparisons.
_SINGLE = r"""        msg = str(e)
        receiver = args[0]
        method = __wrapped_mock_method__.__name__
        exact = method in ("assert_called_with", "assert_awaited_with")
        once = {"assert_called_once_with":"call_count",
                "assert_awaited_once_with":"await_count"}
        if method in once:
            exact = getattr(receiver,once[method]) == 1
        if exact and not getattr(e, "_mock_introspection_applied", False):
            actual = getattr(receiver,__call_args_attr__)
            if actual is not None:
                left, right = actual, (args[1:], kwargs)
                signature = getattr(receiver,"_spec_signature",None)
                if signature is not None:
                    try:
                        pair = [signature.bind(*pos, **kw) for pos,kw in (left,right)]
                    except TypeError:
                        pass
                    else:
                        left,right = [(v.args,v.kwargs) for v in pair]
                sections = []
                for title, observed, wanted in zip(("Args","Kwargs"),left,right):
                    try:
                        assert observed == wanted
                    except AssertionError as difference:
                        if str(difference):
                            sections.append("\n"+title+":\n"+str(difference))
                if sections:
                    msg += "\n\npytest introspection follows:\n"+"".join(sections)
"""


def alternative(raw, stage, omit, shortcut):
    edit = h7_series._edit
    if stage >= 2 and omit != 2:
        start = raw.index("        if getattr(e,", raw.index("def assert_wrapper("))
        end = raw.index("        e = AssertionError(msg)", start)
        replacement = _SINGLE
        if stage == 2 and shortcut:
            replacement = edit(
                replacement,
                "if signature is not None:",
                "if signature is not None and not any(p.kind == p.KEYWORD_ONLY "
                "for p in signature.parameters.values()):",
            )
        raw = raw[:start] + replacement + raw[end:]
    if stage == 3:
        if shortcut:
            raw = edit(
                raw,
                "            and not any_order",
                "            and not any_order\n            and not isinstance(expect_calls, list)",
            )
        else:
            # Invoke the original matching method directly, preserving its text.
            start = raw.index(
                "        # Bind the arguments", raw.index("def assert_has_calls_wrapper(")
            )
            end = raw.index("        e = AssertionError(msg)", start)
            raw = raw[:start] + "        msg = str(e)\n" + raw[end:]
    if omit != 1:
        site = "        raise e  # noqa:TRY201"
        require(raw.count(site) == 2)
        value = "True"
        if stage == 1 and shortcut:
            value = "not isinstance(args[0], unittest.mock.AsyncMock)"
        raw = raw.replace(site, f"        e.__suppress_context__ = {value}\n        raise e")
    return raw


def prepare(rows, census, scan):
    item = nominate(scan)
    chain, support = historical(rows, census)
    return h7_series.assemble(
        item,
        chain,
        [SUITE],
        support,
        argv,
        ORIGIN,
        "Mock assertion tracebacks and argument diagnostics",
        IDS,
        (REQUESTS, COMMON, CHECKS, alternative),
    )


def direct(stage, failures):
    """Each negative transition must fail the newly introduced historical behavior."""
    expected = (
        ("TestAssertWrappers::test_no_chained_tracebacks",),
        (
            "TestIntrospection::test_no_single_expected_call",
            "TestIntrospection::test_no_single_expected_await",
            "TestIntrospection::test_autospec_binds_arguments",
            "TestAssertWrappers::test_no_introspection_without_assert_rewrite",
        ),
        ("TestAssertHasCalls::test_no_introspection", "TestAsyncAssertions::test_has_awaits"),
    )[stage - 1]
    native = {n.partition("[")[0] for n in failures if n.startswith(SUITE + "::")}
    need(native and native <= {SUITE + "::" + n for n in expected}, "unrelated native failure")


def validate(plan, proofs):
    h7_series.verify(plan, proofs)
    for batch in proofs:
        for n, roles in enumerate(batch, 1):
            collected = roles["reference"]["collected"]
            require(
                {v.partition("[")[0] for v in collected if v.startswith(SUITE + "::")}
                == {v for v in argv(n) if v.startswith(SUITE + "::")},
                "missing selected tests",
            )
            direct(n, roles["starter" if n == 1 else "previous"]["failed"])
            for role, run in roles.items():
                if role.startswith("omit_"):
                    direct(int(role[-1]), run["failed"])
