"""Native enrollment, exact site and per-use evidence."""

import copy

import pytest

from experiments.full_application_rl.v13.local_generation import sources as s


def sample():
    return s._read(s.OPEN[10])


def test_trace():
    from experiments.full_application_rl.v13.local_generation_v2 import tracing as t

    x = sample()
    plain = t.maps(x.files, False)
    hooked = t.maps(x.files, True)
    assert plain.keys() == hooked.keys() == {t.GEN, t.PROD, t.END}
    assert plain[t.PROD] == hooked[t.PROD]
    assert plain[t.END] != hooked[t.END]
    assert t.use_span(x.files, True)[2] > t.use_span(x.files, False)[2]
    bad = x.files.copy()
    bad[t.CONV] += b"\nnormalize_hex(hex_value)\n"
    with pytest.raises(ValueError):
        t.maps(bad, True)


def test_profiles():
    from experiments.full_application_rl.v13.local_generation_v2 import tracing as t

    for name, proof in (
        ("H", {"history"}),
        ("B", {"site"}),
        ("strict", {"site", "return", "comparison", "transfer"}),
        ("extended", {"site", "return", "transfer", "operation", "interaction"}),
    ):
        assert t.profile(name, name, proof)
        assert not t.profile(name, "flow", proof)
    flow = {"site", "return", "transfer", "operation", "interaction", "constructor", "integer_read"}
    assert t.profile("flow", "flow", flow)
    assert not t.profile("extended", "flow", flow)
    for key in flow:
        assert not t.profile("flow", "flow", flow - {key})


def test_isolation():
    from experiments.full_application_rl.v13.local_generation_v2 import tracing as t

    x = sample()
    req = t.request(x, x.files, "flow", "native", -1, 0, "c" * 64)
    assert req["selectors"] == ["tests/test_conversion.py::test_hex_to_rgb"]
    assert req["marker"] and all("::" not in f for f in req["files"])
    assert req["files"] == x.record["included"]
    for change in [dict(fresh=False), dict(uid=0), dict(proxy=True), dict(teardown=False)]:
        with pytest.raises((ValueError, KeyError)):
            t.envelope(req, dict(change, nonce=req["nonce"]))
    with pytest.raises(ValueError):
        t.request(x, dict(x.files, surprise=b""), "flow", "native", 0, 1, "c" * 64)
    with pytest.raises(ValueError):
        t.request(x, x.files, "flow", "nonsense", 0, 1, "c" * 64)


def test_native_join():
    from experiments.full_application_rl.v13.local_generation_v2 import tracing as t

    x = sample()
    files = t.variant(x, 0)
    assert files[t.CONV] != x.files[t.CONV] and files[t.NORM] != x.files[t.NORM]
    assert t.variant(x, 3) == x.files
    assert t.rgb(0, "#fff") == (0, 0, 255)
    assert t.rgb(0, "#000080") == (0, 0, 128)
    assert t.rgb(1, "#fff") == (0, 15, 255)
    assert t.rgb(2, "#fff") == (15, 255, 255)
    bad = copy.deepcopy(x)
    bad.files[t.CONV] = bad.files[t.CONV].replace(b"normalize_hex(hex_value)[1:]", b"hex_value[1:]")
    with pytest.raises(ValueError):
        t.variant(bad, 1)


def test_live_trace(tmp_path):
    from experiments.full_application_rl.v13.local_generation_v2 import tracing as t

    x = sample()
    files = t.variant(x, 0)
    for domain in ("native-traced", "relevant"):
        request = t.request(x, files, "flow", domain, 0, 0, "3" * 64)
        result = t.execute(x, files, request)
        (tmp_path / (domain + ".json")).write_bytes(s.encode(result))
        assert t.verify(x, files, request, result)
        trace = result["data"]["trace"]
        assert trace["cases"][0]["events"]
        for change in (
            "null",
            "span",
            "return",
            "exception",
            "clock",
            "inventory",
            "phase",
            "result",
        ):
            invalid = copy.deepcopy(result)
            data = invalid["data"]
            actual = data["trace"]
            case = actual["cases"][0]
            if change == "null":
                next(v for v in case["events"] if v[2] is None)[2] = ["int", 99]
            elif change == "span":
                actual["maps"][t.PROD][3][2][2][2] += 1
            elif change == "return":
                case["raw"] = ["str", "#ffff"]
            elif change == "exception":
                data["error"] = ["trace exception"]
            elif change == "clock":
                invalid["wall"] = 1
            elif domain != "native-traced":
                continue
            elif change == "inventory":
                data["nodes"].pop()
            elif change == "phase":
                data["rows"][1][2] = "skipped"
            else:
                entry = data["rows"][1][3]
                entry[3] = entry[3].replace("255 != 0", "255 != 901")
            with pytest.raises(ValueError):
                t.verify(x, files, request, invalid)

        for change in ("integer", "constructor", "sibling", "value", "offset", "absent"):
            invalid = copy.deepcopy(result)
            raw = invalid["data"]["trace"]["cases"][0]
            events = raw["events"]
            if change == "absent":
                raw["events"] = []
            elif change == "sibling":
                raw["frames"][1][1] = None
            elif change == "value":
                raw["result"] = ["int", 99]
            elif change == "offset":
                events[-1][1] += 2
            else:
                ops = trace["maps"][t.END][3]
                offset = (
                    next(v[0] for v in ops if v[1] == "LOAD_FAST" and v[3] == "int_value")
                    if change == "integer"
                    else max(v[0] for v in ops if v[1] == "CALL")
                )
                original = len(events)
                raw["events"] = [v for v in events if v[:2] != [1, offset]]
                assert len(raw["events"]) < original
            with pytest.raises(ValueError):
                t.verify(x, files, request, invalid)


def test_observed_sites():
    from experiments.full_application_rl.v13.local_generation_v2 import tracing as t

    x = sample()
    for mode in ("raw", "identity"):
        req = t.request(x, x.files, "flow", mode, 3, 0, "1" * 64)
        pos = t.maps(x.files, mode == "identity")
        trace = dict(maps=pos, cases=[t._expected(pos, x.files, req, None, c) for c in t.CASES])
        sites = t.anchors(x, trace, mode)
        assert [v[:3] for v in sites] == [e[:3] for e in t.edits(x)]
        assert [v[-1] for v in sites] == [1, 3]
        for path, _, _, ordinal, offset, _count in sites:
            if path == t.NORM:
                assert ordinal == 3
            bad = copy.deepcopy(trace)
            bad["cases"][0]["events"].remove([ordinal, offset, None])
            with pytest.raises(ValueError):
                t.anchors(x, bad, mode)
        with pytest.raises(ValueError):
            t.anchors(x, dict(trace, cases=trace["cases"][1:]), mode)
