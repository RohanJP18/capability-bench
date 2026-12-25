from dataclasses import asdict, replace

import pytest

from experiments.full_application_rl.v13 import verification as v
from experiments.full_application_rl.v13.records import digest

YES = {"kind": "bool", "value": True}
NO = {"kind": "bool", "value": False}
ERROR = {"kind": "exception", "value": "ValueError"}
ZERO = {"kind": "int", "value": 0}
CASES = ("p", "q", "q0", "c", "c0")
EXPECTED = (YES, YES, ZERO, ERROR, ZERO)
NATIVE = (("test01", "pass"), ("test02", "skip"))


def fixture(i=0, *, survive=False):
    task = f"task{i}"
    roles = (
        "reference",
        "alternative",
        "starter",
        "overfit",
        "boundary",
        "error",
        "shape",
        "mask1",
        "mask2",
        "unseen",
        "alternate",
    )
    variants = {r: task + r for r in roles}
    witnesses = {r: "c" for r in roles if r not in ("reference", "alternative", "alternate")}
    lock = v.ControlLock(
        task,
        "lock",
        2,
        True,
        ("p",),
        ("q", "q0"),
        ("c", "c0"),
        EXPECTED,
        EXPECTED,
        NATIVE,
        variants,
        witnesses,
        ("author", "oracle", "review", "other", "adjudicator"),
        v.Seal(
            task,
            "lock",
            "challenger",
            variants["unseen"],
            variants["alternate"],
            "c",
            v.Approval(
                task + "-invalid-proof",
                task,
                "lock",
                "challenger",
                "unseen",
                variants["unseen"],
                "c",
            ),
            v.Approval(
                task + "-valid-proof",
                task,
                "lock",
                "challenger",
                "alternate",
                variants["alternate"],
                None,
            ),
            False,
            2,
            3,
        ),
        "env",
        exceptions=(("p", "RuntimeError"), ("c", "ValueError")),
        exceptions_peer=(("p", "RuntimeError"), ("c", "ValueError")),
    )
    panels = []
    for role, variant in variants.items():
        actual = list(EXPECTED)
        if role in witnesses and not (role == "unseen" and survive):
            actual[3] = ZERO
            if role == "starter":
                actual[:2] = [NO, NO]
        for repeat in (1, 2):
            nonce = variant + str(repeat)
            frames = tuple(
                {"nonce": nonce + "/" + case, **value}
                for case, value in zip(CASES, actual, strict=True)
            )
            panels.append(
                v.Panel(
                    task,
                    variant,
                    "lock",
                    repeat,
                    CASES,
                    EXPECTED,
                    frames,
                    (NATIVE, NATIVE),
                    True,
                    nonce,
                    "env",
                    nonce + "startup",
                    () if len(panels) < 4 else tuple(p.startup for p in panels[:4]),
                    healthy=True,
                )
            )
    return lock, tuple(panels)


def test_challenge_denominator():
    entries = [fixture(i, survive=i < 7) for i in range(150)]
    result = v.challenge_gate(entries)
    assert result.passed and result.attempted == 150 and result.killed == 143
    assert set(result.retired) == {f"task{i}" for i in range(7)}
    entries[7] = fixture(7, survive=True)
    assert not v.challenge_gate(entries).passed
    assert not v.challenge_gate(entries[1:]).passed
    entries[7] = fixture(7)
    lock, panels = entries[-1]
    for bad in [(lock, panels[:-1]), entries[0], (lock, panels[:-1] + (panels[-2],))]:
        report = v.challenge_gate([*entries[:-1], bad])
        assert not report.passed and report.missing and report.attempted == 150


def test_independent_panels():
    lock, panels = fixture()
    assert v.qualify(lock, panels) == "killed"
    assert v.qualify(*fixture(survive=True)) == "survivor"

    def alter(index, **fields):
        changed = list(panels)
        changed[index] = replace(changed[index], **fields)
        return tuple(changed)

    bad = [
        panels[:14] + panels[16:],
        alter(0, scope=False),
        alter(1, repeat=True),
        alter(1, grade_lock="stale"),
        alter(1, expected=EXPECTED[:-1]),
        alter(-1, authority=panels[1].authority),
        alter(6, actual=panels[4].actual),
        alter(0, native=(NATIVE, NATIVE[:-1])),
        alter(-1, native=(NATIVE, (("test01", "skip"), ("test02", "skip")))),
    ]
    for index in (0, 6, 18, 20):
        frames = list(panels[index].actual)
        frames[0] = {**frames[0], "kind": "int", "value": 1}
        bad.append(alter(index, actual=tuple(frames)))
    for bad_panels in bad:
        assert v.qualify(lock, bad_panels) == "hold"
    for invalid in [
        replace(lock, principals=("a", "a", "c", "d", "e")),
        replace(lock, expected_peer=(NO, *EXPECTED[1:])),
        replace(lock, variants={**lock.variants, "unseen": lock.variants["shape"]}),
        replace(lock, witnesses={**lock.witnesses, "boundary": "q0"}),
    ]:
        assert v.qualify(invalid, panels) == "hold"


def test_chunked_compatibility():
    lock, panels = fixture()
    # Case c encodes the documented negative-count exception, not a clamped zero.
    for index in (0, 1):
        frames = list(panels[index].actual)
        frames[3] = {**frames[3], **ZERO}
        panels = (
            *panels[:index],
            replace(panels[index], actual=tuple(frames)),
            *panels[index + 1 :],
        )
    assert v.qualify(lock, panels) == "hold"


@pytest.mark.parametrize(
    "raw",
    [
        '{"kind":"int","value":true,"nonce":"a"}',
        '{"kind":"int","value":1,"nonce":"a","extra":0}',
        '{"kind":"int","value":1,"nonce":"a","nonce":"a"}',
        '{"kind":"int","value":1,"nonce":"b"}',
        '{"kind":"int","value":NaN,"nonce":"a"}',
        '{"kind":"int","value":1,"nonce":"a"}{}',
        '{"kind":"list","value":[{"kind":"bool","value":1}],"nonce":"a"}',
        '{"kind":"str","value":"' + ("x" * 65536) + '","nonce":"a"}',
    ],
    ids=["bool", "extra", "duplicate", "stale", "nan", "two", "nested", "size"],
)
def test_bad_frame(raw):
    with pytest.raises(ValueError):
        v.decode_frame(raw.encode(), "a")


def submission(controls, offset=0):
    pair = []
    for p in controls[offset : offset + 2]:
        nonce = "invocation" + str(p.repeat)
        frames = tuple(
            {**frame, "nonce": nonce + "/" + case}
            for case, frame in zip(p.cases, p.actual, strict=True)
        )
        pair.append(
            replace(
                p,
                variant="final",
                startup="boot" + str(p.repeat),
                authority=nonce,
                actual=frames,
                parents=tuple(x.startup for x in controls[:4]),
            )
        )
    return tuple(pair)


def registry(lock, controls, pair, terminal="submitted"):
    # Synthetic stand-in for an authenticated receipt store. Never a live authorization.
    qualification = digest(
        v._receipt_value(["qualified", asdict(lock), [asdict(p) for p in controls]])
    )
    execution = digest(
        v._receipt_value(
            ["execution", qualification, "job1", "final", terminal, [asdict(p) for p in pair]]
        )
    )
    proof = v.GradeEvidence(qualification, controls, execution, ())
    return {"job1": proof}.get


def test_terminal_matrix():
    lock, controls = fixture()
    for offset, status, want in [
        (0, "submitted", (1, 1)),
        (0, "exhausted", (0, 1)),
        (0, "no_submit", (0, 1)),
        (0, "timeout", (None, None)),
        (4, "submitted", (0, 0)),
    ]:
        pair = submission(controls, offset)
        authority = registry(lock, controls, pair, status)
        assert (
            v.grade(lock, pair, status, tree="final", submission="job1", resolve=authority) == want
        )
        assert v.grade(
            lock, pair[:1], status, tree="final", submission="job1", resolve=authority
        ) == (None, None)
    assert v.grade(lock, (), "import_error", tree="tree") == (None, None)
    assert v.grade(lock, (), "transport", tree="tree") == (None, None)


def test_mutants_cannot_win_by_import_error():
    lock, panels = fixture()
    panels = list(panels)
    for i in (18, 19):
        frames = list(panels[i].actual)
        frames[3] = {**frames[3], "kind": "exception", "value": "ModuleNotFoundError"}
        panels[i] = replace(panels[i], actual=tuple(frames))
    assert v.qualify(lock, tuple(panels)) == "hold"


def with_outcome(lock, panels, role, item):
    def amend(p):
        if p.variant != lock.variants[role]:
            return p
        frames = list(p.actual)
        frames[3] = {"nonce": frames[3]["nonce"], **item}
        return replace(p, actual=tuple(frames))

    return tuple(map(amend, panels))


def test_timeout_is_charged_to_all_attempts_without_kill_credit():
    entries = []
    for i in range(150):
        lock, controls = fixture(i)
        damaged = with_outcome(
            lock, controls, "unseen", {"kind": "exception", "value": "TimeoutError"}
        )
        entries.append((lock, damaged))
    report = v.challenge_gate(entries)
    assert (
        not report.passed and report.attempted == len(report.missing) == 150 and report.killed == 0
    )


@pytest.mark.parametrize(
    "name",
    [
        "TimeoutError",
        "builtins.TimeoutError",
        "SystemExit",
        "RunnerCrashed",
        "RuntimeError",
        "KeyError",
        "pkg.ValueError",
    ],
)
def test_undeclared_or_other_case_exception_cannot_count(name):
    lock, controls = fixture()
    exception = {"kind": "exception", "value": name}
    for value in (
        exception,
        {"kind": "record", "value": {"result": {"kind": "list", "value": [exception]}}},
    ):
        for role in ("starter", "mask2", "unseen"):
            damaged = with_outcome(lock, controls, role, value)
            assert v.qualify(lock, damaged) == "hold"
        pair = submission(with_outcome(lock, controls, "reference", value))
        assert v.grade(
            lock,
            pair,
            "submitted",
            tree="final",
            submission="job1",
            resolve=registry(lock, controls, pair),
        ) == (None, None)


def test_healthy_declared_case_exception_can_express_a_behavioral_difference():
    lock, controls = fixture()
    assert v.qualify(lock, controls) == "killed"
    observed = with_outcome(lock, controls, "unseen", {"kind": "exception", "value": "KeyError"})
    declarations = (*lock.exceptions, ("c", "KeyError"))
    draft = replace(lock, exceptions=declarations)
    assert v.qualify(draft, observed) == "hold"
    accepted = replace(draft, exceptions_peer=declarations)
    assert v.qualify(accepted, observed) == "killed"
    assert v.qualify(accepted, with_outcome(accepted, controls, "unseen", ERROR)) == "survivor"
    assert v.qualification_key(accepted, controls) != v.qualification_key(lock, controls)
    for case, name in (
        ("unknown", "KeyError"),
        ("c", "SystemExit"),
        ("c", "TimeoutError"),
        ("c", "RunnerCrashed"),
        ("c", "ValueError"),
    ):
        invalid = (*declarations, (case, name))
        assert (
            v.qualify(replace(lock, exceptions=invalid, exceptions_peer=invalid), controls)
            == "hold"
        )
    assert v.qualify(replace(lock, exceptions=(), exceptions_peer=()), controls) == "hold"


@pytest.mark.parametrize("health", [False, None, 1, "true"])
def test_health_required_on_controls_and_submission(health):
    lock, controls = fixture()
    for pos in (0, 4, 9, 18, 19, 21):
        bad = list(controls)
        bad[pos] = replace(bad[pos], healthy=health)
        assert v.qualify(lock, tuple(bad)) == "hold"
    pair = tuple(replace(p, healthy=health) for p in submission(controls))
    assert v.grade(
        lock,
        pair,
        "submitted",
        tree="final",
        submission="job1",
        resolve=registry(lock, controls, pair),
    ) == (None, None)


def test_seal_and_blind_review():
    lock, panels = fixture()
    assert v.qualify(replace(lock, seal=None), panels) == "hold"
    for field, value in (
        ("reviewer", "author"),
        ("seen_by_generator", True),
        ("invalid", "bogus"),
        ("valid", "bogus"),
        ("witness", "p"),
        ("sealed_at", 4),
        ("first_run", 2),
        ("invalid_approval", ""),
    ):
        assert v.qualify(replace(lock, seal=replace(lock.seal, **{field: value})), panels) == "hold"


def test_registered_partition():
    finite = v.partition_cases(
        ("public", "x", "y", "z", "w"), ("public",), (), seed="a", challenge_seed="b"
    )
    assert len(finite[0]) == len(finite[1]) == 2 and set(finite[0]) | set(finite[1]) == set("xyzw")
    cases = tuple(map(str, range(400)))
    q, c = v.partition_cases(cases, ("0",), ("1",), seed="a", challenge_seed="b")
    assert (
        "1" in q and "0" not in q + c and len(q) == 65 and len(c) == 64 and len(set(q + c)) == 129
    )
    assert (q, c) == v.partition_cases(cases[::-1], ("0",), ("1",), seed="a", challenge_seed="b")
    with pytest.raises(ValueError):
        v.partition_cases(cases, ("0",), (), seed="a", challenge_seed="a")


def test_startup_and_final_tree_binding():
    lock, panels = fixture()
    # Even a valid pair of control runs cannot grade a different submitted tree.
    assert v.grade(lock, panels[:2], "submitted", tree="other") == (None, None)
    assert v.grade(lock, panels[:2], "submitted", tree=panels[0].variant) == (None, None)
    for index in (0, 3, 4, 18):
        for kwargs in ({"startup": None}, {"environment": "other"}, {"parents": ("forged",)}):
            damaged = list(panels)
            damaged[index] = replace(damaged[index], **kwargs)
            assert v.qualify(lock, tuple(damaged)) == "hold"
    repeated = list(panels)
    repeated[3] = replace(repeated[3], startup=repeated[0].startup)
    assert v.qualify(lock, tuple(repeated)) == "hold"


def test_consistent_exception_cannot_be_a_positive():
    lock, panels = fixture()
    for i in range(2):
        frames = list(panels[i].actual)
        frames[0] = {**frames[0], "kind": "exception", "value": "RuntimeError"}
        panels = (*panels[:i], replace(panels[i], actual=tuple(frames)), *panels[i + 1 :])
    assert v.qualify(lock, panels) == "hold"
    assert v.grade(lock, panels[:2], "submitted", tree=panels[0].variant) == (None, None)
    clean = fixture()[1]
    pair = submission(panels)
    assert v.grade(
        lock,
        pair,
        "submitted",
        tree="final",
        submission="job1",
        resolve=registry(lock, clean, pair),
    ) == (0, 0)


def test_reused_external_startup_disqualifies_entry():
    one = fixture()
    lock, panels = fixture(1)
    changed = (*panels[:-1], replace(panels[-1], startup=one[1][-1].startup))
    result = v.challenge_gate([one, (lock, changed)])
    assert result.missing == (lock.task,) and result.killed == 1


def test_negative_controls_cannot_replace_preserved_outcomes():
    lock, panels = fixture()
    damaged = list(panels)
    for index in (14, 15):
        frames = list(panels[index].actual)
        frames[2] = {**frames[2], **YES}
        damaged[index] = replace(panels[index], actual=tuple(frames))
    assert v.qualify(lock, tuple(damaged)) == "hold"


@pytest.mark.parametrize("role", ["boundary", "error", "shape", "overfit", "unseen"])
def test_any_negative_must_preserve_private_outcomes(role):
    lock, panels = fixture()
    damaged = []
    for panel in panels:
        if panel.variant == lock.variants[role]:
            frames = list(panel.actual)
            frames[2] = {**frames[2], **YES}
            panel = replace(panel, actual=tuple(frames))
        damaged.append(panel)
    assert v.qualify(lock, tuple(damaged)) == "hold"


def test_reference_replay_is_never_a_submission():
    lock, controls = fixture()
    for record in (lock, replace(lock, seal=None, variants={}, witnesses={})):
        assert v.grade(record, controls[:2], "submitted", tree=controls[0].variant) == (None, None)


def test_signed_projection_requires_fresh_receipts():
    lock, controls = fixture()
    pair = submission(controls)
    null = (None, None)
    authority = registry(lock, controls, pair)

    def score(observed, resolve, record=lock, job="job1", status="submitted"):
        return v.grade(record, observed, status, tree="final", submission=job, resolve=resolve)

    assert score(pair, None) == null
    assert score(pair, lambda key: True) == null
    assert score(pair, authority, job="other") == null
    assert score(pair, authority, status="no_submit") == null
    assert score(submission(controls, 4), authority) == null
    for obj in (replace(lock, variants={}), replace(lock, seal=None), replace(lock, witnesses={})):
        assert score(pair, registry(obj, controls, pair), record=obj) == null
    for damaged in (controls[:-1], fixture(survive=True)[1]):
        assert score(pair, registry(lock, damaged, pair)) == null
    for correction in (
        {"parents": ()},
        {"parents": pair[0].parents[::-1]},
        {"startup": controls[12].startup},
        {"startup": controls[0].authority},
        {"authority": controls[4].authority, "actual": controls[4].actual},
    ):
        forged = (replace(pair[0], **correction), pair[1])
        assert score(forged, registry(lock, controls, forged)) == null
    proof = authority("job1")
    for bad in (
        replace(proof, qualification="stale"),
        replace(proof, consumed=(pair[0].authority,)),
        replace(proof, consumed=(pair[1].startup,)),
    ):
        assert score(pair, {"job1": bad}.get) == null


def test_malformed_freshness_ledger():
    lock, controls = fixture()
    pair = submission(controls)
    proof = registry(lock, controls, pair)("job1")
    for consumed in ("", ("a", "a"), (None,), ("a", "")):
        resolve = {"job1": replace(proof, consumed=consumed)}.get
        assert v.grade(
            lock, pair, "submitted", tree="final", submission="job1", resolve=resolve
        ) == (None, None)


def test_ordered_record_change_cannot_reuse_grade_receipt():
    lock, controls = fixture()
    record = {"kind": "record", "value": {"a": YES, "b": ZERO}}
    expected = (*EXPECTED[:2], record, *EXPECTED[3:])
    lock = replace(lock, expected=expected, expected_peer=expected)

    def amend(panel, fields):
        frames = list(panel.actual)
        frames[2] = {**frames[2], "kind": "record", "value": fields}
        return replace(panel, expected=expected, actual=tuple(frames))

    controls = tuple(amend(panel, record["value"]) for panel in controls)
    pair = submission(controls)
    signed = tuple(amend(panel, {"b": ZERO, "a": YES}) for panel in pair)
    resolver = registry(lock, controls, signed)
    assert v.grade(
        lock, signed, "submitted", tree="final", submission="job1", resolve=resolver
    ) == (0, 0)
    assert v.grade(lock, pair, "submitted", tree="final", submission="job1", resolve=resolver) == (
        None,
        None,
    )


def test_nested_record_order_and_data_types():
    valid = b'{"nonce":"a","kind":"record","value":{"item":{"kind":"int","value":0}}}'
    assert v.decode_frame(valid, "a")["value"] == {"item": ZERO}
    with pytest.raises(ValueError):
        v.decode_frame(b'{"nonce":"a","kind":"str","value":"e\\u0301"}', "a")


def test_invocation_and_startup_share_one_namespace():
    entries = [fixture(i) for i in range(150)]
    lock, panels = entries[-1]
    alias = entries[0][1][0].authority
    forged = (*panels[:-1], replace(panels[-1], startup=alias))
    assert v.qualify(lock, forged) == "killed"
    entries[-1] = lock, forged
    for order in (entries, reversed(entries)):
        result = v.challenge_gate(order)
        assert not result.passed and result.attempted == 150 and result.killed == 149
        assert result.missing
    collision = replace(panels[-1], startup=panels[0].authority)
    assert v.qualify(lock, (*panels[:-1], collision)) == "hold"


@pytest.mark.parametrize("role", ["mask1", "unseen", "boundary", "overfit", "error", "shape"])
def test_new_native_regression_is_not_a_mutant_kill(role):
    lock, controls = fixture()
    broken = (("test01", "fail"), NATIVE[1])

    def regress(*roles):
        variants = {lock.variants[key] for key in roles}
        return tuple(
            replace(p, native=(broken, broken)) if p.variant in variants else p for p in controls
        )

    assert v.qualify(lock, regress(role)) == "hold"
    assert v.qualify(lock, regress("starter", role)) == "killed"


def test_qualification_key_preserves_nested_record_order():
    lock, controls = fixture()

    def evidence(order):
        record = {"kind": "list", "value": [{"kind": "record", "value": dict(order)}]}
        want = (*EXPECTED[:2], record, *EXPECTED[3:])
        registered = replace(lock, expected=want, expected_peer=want)
        changed = []
        for p in controls:
            frames = list(p.actual)
            frames[2] = {**frames[2], **record}
            changed.append(replace(p, expected=want, actual=tuple(frames)))
        return registered, tuple(changed)

    left = evidence([("a", YES), ("b", ZERO)])
    right = evidence([("b", ZERO), ("a", YES)])
    assert v.qualify(*left) == v.qualify(*right) == "killed"
    assert v.qualification_key(*left) != v.qualification_key(*right)
    assert v.qualification_key(lock, controls) == digest(
        ["qualified", asdict(lock), [asdict(p) for p in controls]]
    )


def test_invalid_authority_type_does_not_drop_the_challenge():
    lock, panels = fixture()
    for key in ("authority", "startup"):
        bad = (*panels[:-1], replace(panels[-1], **{key: []}))
        result = v.challenge_gate([(lock, bad)])
        assert result.missing == (lock.task,) and result.attempted == 1


def test_missing_controls_still_count_as_attempts():
    lock, panels = fixture()
    for damaged in (
        (lock, None),
        (lock, (*panels[:-1], None)),
        (replace(lock, variants=None), panels),
        (replace(lock, task=[]), panels),
    ):
        result = v.challenge_gate([damaged])
        assert result.attempted == 1 and result.missing and not result.passed


@pytest.mark.parametrize(
    "inventory",
    [
        (("t1", "skip"), ("t2", "skip")),
        (("t1", "xfail"), ("t2", "xfail")),
        (("t1", "skip"), ("t2", "xfail")),
        (("t1", "pass"), ("t2", "unknown")),
        ((True, "pass"), ("t2", "skip")),
        (("  ", "pass"), ("t2", "skip")),
    ],
)
def test_native_control_requires_exercised_inventory(inventory):
    lock, panels = fixture()
    lock = replace(lock, inventory=inventory)
    panels = tuple(replace(p, native=(inventory, inventory)) for p in panels)
    assert v.qualify(lock, panels) == "hold"
    pair = submission(panels)
    assert v.grade(
        lock,
        pair,
        "submitted",
        tree="final",
        submission="job1",
        resolve=registry(lock, panels, pair),
    ) == (None, None)


@pytest.mark.parametrize("size", [65535, 65536, 65537])
def test_raw_and_projected_frame_boundaries_agree(size):
    import json

    lock, controls = fixture()
    pair = []
    for panel in submission(controls):
        nonce = panel.actual[0]["nonce"]
        start = (
            f'{{"nonce":"{nonce}","kind":"record","value":{{"z":{{"kind":"str","value":"'
        ).encode()
        end = b'"},"a":{"kind":"int","value":0}}}'
        body = b"\xc3\xa9" + b"x" * (size - len(start) - len(end) - 2)
        data = start + body + end
        assert len(data) == size
        if size <= 65536:
            frame = v.decode_frame(data, nonce)
            assert list(frame["value"]) == ["z", "a"]
        else:
            with pytest.raises(ValueError):
                v.decode_frame(data, nonce)
            frame = json.loads(data)
        pair.append(replace(panel, actual=(frame, *panel.actual[1:])))
    pair = tuple(pair)
    verdict = v.grade(
        lock,
        pair,
        "submitted",
        tree="final",
        submission="job1",
        resolve=registry(lock, controls, pair),
    )
    assert verdict == ((0, 0) if size <= 65536 else (None, None))


def test_wire_size_counts_whitespace_and_escapes():
    data = b'{"nonce":"x","kind":"str","value":"\\u00e9"}'
    assert v.decode_frame(data.ljust(65536), "x")["value"] == "\u00e9"
    with pytest.raises(ValueError):
        v.decode_frame(data.ljust(65537), "x")


def test_reject_unpaired_surrogate_record_key():
    raw = b'{"nonce":"a","kind":"record","value":{"\\ud800":{"kind":"int","value":1}}}'
    with pytest.raises(ValueError):
        v.decode_frame(raw, "a")


@pytest.mark.parametrize("bad_id", ["bad\ud800", "e\u0301"])
def test_native_keys_must_be_canonical_utf8(bad_id):
    lock, controls = fixture()
    inventory = ((bad_id, "pass"), NATIVE[1])
    lock = replace(lock, inventory=inventory)
    controls = tuple(replace(p, native=(inventory, inventory)) for p in controls)
    assert v.qualify(lock, controls) == "hold"


def test_agreeing_invalid_native_status_fails_both_repeats():
    lock, controls = fixture()
    for outcome in ("skip", "xfail", "missing", "error"):
        bad = (("test01", outcome), NATIVE[1])
        swapped = tuple(
            replace(p, native=(bad, bad)) if p.variant == lock.variants["mask1"] else p
            for p in controls
        )
        assert v.qualify(lock, swapped) == "hold"
        mismatched = tuple(replace(p, native=(NATIVE, bad)) for p in controls)
        assert v.qualify(lock, mismatched) == "hold"


def test_frame_boundary_can_pass_a_matching_pair():
    lock, controls = fixture()
    pair = []
    for p in controls[:2]:
        nonce = p.actual[0]["nonce"]
        start = b'{"nonce":"' + nonce.encode() + b'","kind":"str","value":"'
        raw = start + b"x" * (65536 - len(start) - 2) + b'"}'
        frame = v.decode_frame(raw, nonce)
        expected = ({"kind": "str", "value": frame["value"]}, *EXPECTED[1:])
        pair.append(replace(p, expected=expected, actual=(frame, *p.actual[1:])))
    lock = replace(lock, expected=expected, expected_peer=expected)
    assert v._pair(lock, pair, pair[0].variant) == (set(), True)


@pytest.mark.parametrize("role", ["boundary", "error", "shape", "overfit", "mask1", "unseen"])
def test_preserve_all_public_successes(role):
    lock, panels = fixture()
    cases = ("new", *CASES)
    expected = (YES, *EXPECTED)
    lock = replace(lock, public=("new", "p"), expected=expected, expected_peer=expected)

    def amend(p, damage):
        value = NO if damage and p.variant == lock.variants[role] else YES
        extra = {"nonce": p.authority + "/new", **value}
        return replace(p, actual=(extra, *p.actual), expected=expected, cases=cases)

    assert v.qualify(lock, tuple(amend(p, False) for p in panels)) == "killed"
    bad = tuple(amend(p, True) for p in panels)
    assert v.qualify(lock, bad) == "hold"
    report = v.challenge_gate([(lock, bad)])
    assert report.missing == (lock.task,) and report.attempted == 1 and report.killed == 0


@pytest.mark.parametrize(
    "pair,other",
    [
        ("unseen", "boundary"),
        ("alternate", "reference"),
        ("unseen", "alternate"),
        ("alternate", "unseen"),
        ("alternate", "alternate"),
    ],
)
def test_challenge_cannot_reuse_any_exposed_variant(pair, other):
    known = fixture()
    lock, controls = fixture(1)
    original = lock.variants[pair]
    collision = known[0].variants[other]
    field = "invalid" if pair == "unseen" else "valid"
    approval = field + "_approval"
    updated = replace(getattr(lock.seal, approval), variant=collision)
    modified = replace(
        lock,
        variants={**lock.variants, pair: collision},
        seal=replace(lock.seal, **{field: collision, approval: updated}),
    )
    changed = tuple(replace(p, variant=collision) if p.variant == original else p for p in controls)
    assert v.qualify(modified, changed) == "killed"
    entries = [known, (modified, changed), *(fixture(i) for i in range(2, 150))]
    for order in (entries, reversed(entries)):
        report = v.challenge_gate(order)
        assert not report.passed and report.attempted == 150 and "task1" in report.missing
        assert report.killed == (148 if other in {"unseen", "alternate"} else 149)


def test_prior_exposure_quarantines_even_without_other_active_tasks():
    lock, controls = fixture()
    for key in ("unseen", "alternate"):
        report = v.challenge_gate([(lock, controls)], exposed=(lock.variants[key],))
        assert report.missing == (lock.task,) and report.killed == 0


@pytest.mark.parametrize(
    "role", ["starter", "unseen", "boundary", "reference", "alternative", "alternate"]
)
def test_known_tree_cannot_contradict_registered_behavior(role):
    lock, controls = fixture()
    tree = lock.variants[role]

    def verdict(pair):
        pair = tuple(replace(p, variant=tree) for p in pair)
        proof = registry(lock, controls, pair)("job1")
        execution = digest(
            v._receipt_value(
                [
                    "execution",
                    proof.qualification,
                    "job1",
                    tree,
                    "submitted",
                    [asdict(p) for p in pair],
                ]
            )
        )
        return v.grade(
            lock,
            pair,
            "submitted",
            tree=tree,
            submission="job1",
            resolve={"job1": replace(proof, execution=execution)}.get,
        )

    offset = next(i for i, panel in enumerate(controls) if panel.variant == tree)
    matching = submission(controls, offset)
    positive = role not in lock.witnesses
    assert verdict(matching) == (int(positive), int(positive))
    assert verdict(submission(controls, 4 if positive else 0)) == (None, None)
    native = (("test01", "fail"), NATIVE[1])
    assert verdict(tuple(replace(p, native=(native, native)) for p in matching)) == (None, None)
    if not positive:
        # Same failure positions, different typed observation.
        def change(panel):
            frames = list(panel.actual)
            frames[3] = {**frames[3], "value": 42}
            return replace(panel, actual=tuple(frames))

        assert verdict(tuple(map(change, matching))) == (None, None)


def test_malformed_prior_exposure_index_cannot_certify_challenge():
    row = fixture()
    for exposed in (row[0].variants["unseen"], ("",), (None,)):
        with pytest.raises(ValueError):
            v.challenge_gate([row], exposed=exposed)


def test_shared_approval_labels_never_pass_the_challenge():
    rows = [fixture(i) for i in range(150)]
    rows = [
        (
            replace(
                lock,
                seal=replace(
                    lock.seal, invalid_approval="invalid-proof", valid_approval="valid-proof"
                ),
            ),
            panels,
        )
        for lock, panels in rows
    ]
    report = v.challenge_gate(rows)
    assert not report.passed and len(report.missing) == report.attempted == 150


@pytest.mark.parametrize("which", ["invalid_approval", "valid_approval"])
def test_approval_is_bound_and_unique_across_sites(which):
    a, b = fixture(0), fixture(1)
    lock, panels = b

    def alter(**changes):
        proof = replace(getattr(lock.seal, which), **changes)
        return replace(lock, seal=replace(lock.seal, **{which: proof})), panels

    for field in ("task", "grade_lock", "variant", "role", "reviewer", "witness"):
        assert v.qualify(*alter(**{field: "other"})) == "hold"
    assert v.qualify(*alter(receipt=panels[1].authority)) == "hold"
    other = "valid_approval" if which == "invalid_approval" else "invalid_approval"
    assert v.qualify(*alter(receipt=getattr(lock.seal, other).receipt)) == "hold"
    for reused in (
        a[0].seal.invalid_approval.receipt,
        a[0].seal.valid_approval.receipt,
        a[1][0].startup,
    ):
        forged = alter(receipt=reused)
        assert v.qualify(*forged) == "killed"
        for order in ((a, forged), (forged, a)):
            assert not v.controls_disjoint(order)
            assert v.challenge_gate(order).missing


def test_disjoint_controls_is_separate_from_campaign_quorum():
    a, b = fixture(), fixture(1)
    assert not v.controls_disjoint([])
    assert v.controls_disjoint([a, b])
    assert not v.challenge_gate([a, b]).passed
    assert not v.controls_disjoint([a, b], exposed=[a[0].variants["unseen"]])
    assert not v.controls_disjoint([a, a])
    assert not v.controls_disjoint([a, fixture(1, survive=True)])
    assert not v.controls_disjoint([a, (b[0], None)])


def test_repeated_approval_receipts_hold_every_claim_even_with_matching_fields():
    entries = []
    for i in range(150):
        lock, panels = fixture(i)
        seal = replace(
            lock.seal,
            invalid_approval=replace(lock.seal.invalid_approval, receipt="invalid-proof"),
            valid_approval=replace(lock.seal.valid_approval, receipt="valid-proof"),
        )
        entries.append((replace(lock, seal=seal), panels))
    report = v.challenge_gate(entries)
    assert (
        not report.passed and report.attempted == len(report.missing) == 150 and report.killed == 0
    )


def test_submission_cannot_consume_approval_receipt():
    lock, controls = fixture()
    a, b = submission(controls)
    pair = (replace(a, startup=lock.seal.valid_approval.receipt), b)
    assert v.grade(
        lock,
        pair,
        "submitted",
        tree="final",
        submission="job1",
        resolve=registry(lock, controls, pair),
    ) == (None, None)


@pytest.mark.parametrize(
    "bad",
    [
        " ",
        " author",
        "author\t",
        "challenger ",
        "Challenger",
        "cha\u200bllenger",
        "Ｃhallenger",
        "challenger\n",
        "a b",
    ],
)
def test_canonical_and_separate_principals(bad):
    lock, panels = fixture()
    assert v.qualify(lock, panels) == "killed"
    assert v.qualify(replace(lock, principals=(bad, *lock.principals[1:])), panels) == "hold"
    seal = lock.seal
    change = replace(
        seal,
        reviewer=bad,
        invalid_approval=replace(seal.invalid_approval, reviewer=bad),
        valid_approval=replace(seal.valid_approval, reviewer=bad),
    )
    assert v.qualify(replace(lock, seal=change), panels) == "hold"


def test_role_alias_with_case_does_not_establish_independence():
    lock, panels = fixture()
    assert v.qualify(replace(lock, principals=("REVIEW", *lock.principals[1:])), panels) == "hold"
    assert v.qualify(replace(lock, principals="abcde"), panels) == "hold"
