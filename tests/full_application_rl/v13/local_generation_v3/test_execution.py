import pytest

from experiments.full_application_rl.v13.local_generation_v3 import Hold, Reject, encode, key
from experiments.full_application_rl.v13.local_generation_v3.execution import ReceiptBook


def test_receipt_bounds_and_nonce_single_use():
    book = ReceiptBook()
    nonce = "a" * 32
    q = {"nonce": nonce, "subject": key("subject", "one"), "domain": "native"}
    book.claim(q)
    with pytest.raises(Hold):
        book.claim(q)
    with pytest.raises(Reject):
        book.accept(q, {"wall": 155_000_000_001, "data": {"ok": True}})


def test_receipt_is_bounded_and_bound_to_exact_request():
    book = ReceiptBook()
    q = {"nonce": "b" * 32, "subject": key("subject", "two"), "domain": "native"}
    book.claim(q)
    with pytest.raises(Reject):
        book.accept({**q, "subject": key("subject", "other")}, {"wall": 2, "data": {"ok": True}})
    receipt = book.accept(q, {"wall": 2, "data": {"ok": True}})
    assert receipt["request"] == q


def test_family_limits():
    from types import SimpleNamespace

    from experiments.full_application_rl.v13.local_generation_v2.interventions import limits
    from experiments.full_application_rl.v13.local_generation_v3.execution import family_limits

    path = "pkg/file.py"
    family = "example/pkg"
    snapshots = [
        SimpleNamespace(
            id=key("snapshot", char),
            files={path: char.encode() * 65},
            record={"plan": {"origin": family}},
        )
        for char in "ab"
    ]
    rows = [
        (source.id, [path, n, n + 1, source.files[path][:1].hex(), after])
        for source in snapshots
        for n in range(65)
        for after in ("30", "31", "32", "33", "34")
    ]
    result = family_limits(family, snapshots, rows + rows[:1])
    assert {k: result[k] for k in ("files", "excess")} == limits(family, [e for _, e in rows])
    assert len(result["files"][path]) == 64 * 4
    assert result == family_limits(family, snapshots[::-1], rows[::-1])
    with pytest.raises(Reject):
        family_limits(family, snapshots, [(snapshots[1].id, rows[0][1])])


def test_one_family_visit_budget_across_snapshots():
    from types import SimpleNamespace

    from experiments.full_application_rl.v13.local_generation_v3.execution import family_expand

    family = "example/pkg"
    study = key("study", "s")
    takes = []
    sources, paths, reached, rows, registrations = [], [], {}, [], []
    for revision in ("a", "b"):
        sid = key("snapshot", revision)
        files = {name: revision.encode() * 20 for name in ("p.py", "q.py", "r.py")}
        sources.append(SimpleNamespace(id=sid, files=files, record={"plan": {"origin": family}}))
        registrations.append([sid, family, revision])
        steps = []
        sites = set()
        for name, size in zip(files, (20, 20, 15), strict=True):
            steps.append([[sid, name, "f", 0, size]])
            for offset in range(size):
                sites.add((name, offset, offset + 1))
                rows.append((sid, [name, offset, offset + 1, revision.encode().hex(), "30"]))
        path = [0, [sid, "p.py", "f"], steps]
        paths.append(path)
        reached[encode(path)] = sites
    for roster in (registrations, registrations[::-1]):
        stream = family_expand(study, family, roster, sources, paths, rows, reached)
        assert [r[-2:] for r in stream["log"]] == [[6000, 6000], [4000, 6000]]
        assert stream["suffixes"] == [[stream["log"][1][0], 4000, 6000]]
        assert len(stream["visits"]) == 10000
        for pos, _, edits in stream["visits"]:
            sid = stream["log"][pos][0][1][0]
            source = next(s for s in sources if s.id == sid)
            assert all(source.files[p][a:b].hex() == before for p, a, b, before, _ in edits)
        takes.append(stream["suffix_root"])
    assert takes[0] == takes[1]


def _placement_inputs(monkeypatch, groups, health=None):
    from types import SimpleNamespace

    from experiments.full_application_rl.v13.local_generation_v2 import intake

    health = health or {}
    registrations, packages, families, slots = [], {}, [], []
    sources = {}
    for origin, members in groups:
        ids = []
        for suffix, role, graph in members:
            sid = key("snapshot", [origin, suffix])
            registration = {"row": {"origin": origin, "approval": sid}, "prior": {"role": role}}
            rid = intake.key("registration", registration)
            ids.append(rid)
            registrations.append(registration)
            registration_slots = [key("slot", [sid, "bootstrap", n]) for n in range(2)]
            baseline_slots = [key("slot", [sid, "baseline", n]) for n in range(2)]
            slots.append([rid, registration_slots, baseline_slots])
            package = {
                "registration": registration,
                "bootstrap": [],
                "baseline": [],
                "slots": [registration_slots, baseline_slots],
            }
            packages[rid] = package
            revision = next(
                oid for oid in graph if all(oid not in parents for parents in graph.values())
            )
            source = SimpleNamespace(
                id=sid,
                ancestry=graph,
                record={
                    "plan": {"origin": origin},
                    "oid": revision,
                    "graph": intake.lg1.key("ancestry", graph),
                    "parents": graph[revision],
                },
                files={},
            )
            sources[sid] = source
        families.append({"origin": origin, "anchor": ids[0], "snapshots": ids})
    enrollment = {
        "study": key("study", "placement"),
        "producer": key("producer", "placement"),
        "families": families,
        "registrations": registrations,
        "slots": slots,
    }

    def fake_eligibility(record, verify, actors, seen):
        source = sources[record["registration"]["row"]["approval"]]
        return source, health.get(source.id, True)

    monkeypatch.setattr(intake, "_eligibility", fake_eligibility)
    return enrollment, packages, sources


def _disjoint_graph(tag):
    oid = key("oid", tag)[:40]
    return {oid: []}


def test_place_family_sends_only_anchors_and_retains_failed_addition(monkeypatch):
    from experiments.full_application_rl.v13.local_generation_v2 import intake
    from experiments.full_application_rl.v13.local_generation_v3.execution import place_family

    groups = [
        (
            "org/alpha",
            [
                ("anchor", "train", _disjoint_graph("a1")),
                ("extra", "train", _disjoint_graph("a2")),
                ("failed", "train", _disjoint_graph("a3")),
            ],
        ),
        (
            "org/beta",
            [("anchor", "train", _disjoint_graph("b1")), ("extra", "train", _disjoint_graph("b2"))],
        ),
    ]
    enrollment, packages, sources = _placement_inputs(monkeypatch, groups)
    failed_id = sources[key("snapshot", ["org/alpha", "failed"])].id
    # Keep its complete slot record, but model a bootstrap failure in the authenticated outcome.
    monkeypatch.setattr(
        intake,
        "_eligibility",
        lambda record, verify, actors, seen: (
            sources[record["registration"]["row"]["approval"]],
            record["registration"]["row"]["approval"] != failed_id,
        ),
    )
    observed = {}

    def fake_place(anchor_records, verify, actors):
        observed["records"] = anchor_records
        ids = [record["registration"]["row"]["approval"] for record in anchor_records]
        roles = {"slots": [[sid, pos, pos, "train", None] for pos, sid in enumerate(ids, 1)]}
        return roles, [roles, [], [[sid, "placed"] for sid in ids]]

    monkeypatch.setattr(intake, "_place", fake_place)
    result = place_family(enrollment, packages, lambda *_: "coordinator", {})
    expected = [packages[rid] for family in enrollment["families"] for rid in [family["anchor"]]]
    assert observed["records"] == [
        {key_name: package[key_name] for key_name in ("registration", "bootstrap", "baseline")}
        for package in expected
    ]
    assert [row[2] for row in result["outcomes"] if row[1] == failed_id] == ["failed"]
    assert len(result["families"]) == 2


def test_place_family_holds_on_missing_outcome_or_failed_anchor(monkeypatch):
    from experiments.full_application_rl.v13.local_generation_v2 import intake
    from experiments.full_application_rl.v13.local_generation_v3.execution import place_family

    groups = [
        (
            "org/alpha",
            [
                ("anchor", "train", _disjoint_graph("a1")),
                ("extra", "train", _disjoint_graph("a2")),
                ("extra2", "train", _disjoint_graph("a3")),
            ],
        )
    ]
    enrollment, packages, sources = _placement_inputs(monkeypatch, groups)
    with pytest.raises(Hold):
        place_family(
            enrollment,
            {next(iter(packages)): next(iter(packages.values()))},
            lambda *_: "coordinator",
            {},
        )

    anchor = enrollment["families"][0]["anchor"]
    anchor_source = sources[packages[anchor]["registration"]["row"]["approval"]]
    monkeypatch.setattr(
        intake,
        "_eligibility",
        lambda record, verify, actors, seen: (
            sources[record["registration"]["row"]["approval"]],
            record["registration"]["row"]["approval"] != anchor_source.id,
        ),
    )
    seen = []

    def failed_anchor_place(anchor_records, verify, actors):
        seen.extend(anchor_records)
        anchor_id = anchor_records[0]["registration"]["row"]["approval"]
        return {"slots": []}, [{}, [], [[anchor_id, "failed"]]]

    monkeypatch.setattr(intake, "_place", failed_anchor_place)
    result = place_family(enrollment, packages, lambda *_: "coordinator", {})
    assert len(seen) == 1
    assert result["families"][0][3] == "failed"
    assert result["families"][0][2] is None


def test_place_family_rejects_cross_split_bridge_and_snapshot_role_mismatch(monkeypatch):
    from experiments.full_application_rl.v13.local_generation_v2 import intake
    from experiments.full_application_rl.v13.local_generation_v3.execution import place_family

    shared = key("oid", "shared")[:40]
    left = key("oid", "left")[:40]
    right = key("oid", "right")[:40]
    groups = [
        (
            "org/alpha",
            [
                ("anchor", "train", {shared: [], left: [shared]}),
                ("extra", "train", {shared: [], left: [shared]}),
            ],
        ),
        (
            "org/beta",
            [
                ("anchor", "dev", {shared: [], right: [shared]}),
                ("extra", "dev", {shared: [], right: [shared]}),
            ],
        ),
    ]
    enrollment, packages, _ = _placement_inputs(monkeypatch, groups)
    called = []
    monkeypatch.setattr(intake, "_place", lambda *args: called.append(args))
    with pytest.raises(Reject, match="ancestry crosses prior roles"):
        place_family(enrollment, packages, lambda *_: "coordinator", {})
    assert called == []

    groups = [
        (
            "org/gamma",
            [("anchor", "train", _disjoint_graph("g1")), ("extra", "dev", _disjoint_graph("g2"))],
        )
    ]
    enrollment, packages, _ = _placement_inputs(monkeypatch, groups)
    with pytest.raises(Reject, match="snapshot prior role differs"):
        place_family(enrollment, packages, lambda *_: "coordinator", {})


def test_place_family_quarantines_same_role_cross_family_ancestry(monkeypatch):
    from experiments.full_application_rl.v13.local_generation_v2 import intake
    from experiments.full_application_rl.v13.local_generation_v3.execution import place_family

    shared = key("oid", "shared-same-role")[:40]
    groups = [
        (
            "org/alpha",
            [
                ("anchor", "train", {shared: [], key("oid", "a1")[:40]: [shared]}),
                ("extra", "train", {shared: [], key("oid", "a2")[:40]: [shared]}),
            ],
        ),
        (
            "org/beta",
            [
                ("anchor", "train", {shared: [], key("oid", "b1")[:40]: [shared]}),
                ("extra", "train", {shared: [], key("oid", "b2")[:40]: [shared]}),
            ],
        ),
    ]
    enrollment, packages, _ = _placement_inputs(monkeypatch, groups)
    monkeypatch.setattr(intake, "_bare", lambda _root, _origin, revision: (revision, "fixture"))
    monkeypatch.setattr(
        "experiments.full_application_rl.v13.history._git", lambda _path, *_args: b"same commit"
    )
    called = []
    monkeypatch.setattr(intake, "_place", lambda *args: called.append(args))
    with pytest.raises(Hold, match="cross-family ancestry quarantine"):
        place_family(enrollment, packages, lambda *_: "coordinator", {})
    assert called == []


def test_place_family_rejects_shared_oid_byte_conflict(monkeypatch):
    from experiments.full_application_rl.v13.local_generation_v2 import intake
    from experiments.full_application_rl.v13.local_generation_v3.execution import place_family

    shared = key("oid", "shared-bytes")[:40]
    left = key("oid", "left-tip")[:40]
    right = key("oid", "right-tip")[:40]
    beta_extra = key("oid", "beta-extra")[:40]
    groups = [
        (
            "org/alpha",
            [
                ("anchor", "train", {shared: [], left: [shared]}),
                ("extra", "train", {shared: [], right: [shared]}),
            ],
        ),
        (
            "org/beta",
            [
                ("anchor", "train", {shared: [], beta_extra: [shared]}),
                ("extra", "train", {shared: [], left: [shared]}),
            ],
        ),
    ]
    enrollment, packages, sources = _placement_inputs(monkeypatch, groups)
    monkeypatch.setattr(
        intake,
        "_bare",
        lambda _root, _origin, revision: (revision, "fixture"),
    )
    monkeypatch.setattr(
        "experiments.full_application_rl.v13.history._git",
        lambda path, *_args: path.encode(),
    )
    called = []
    monkeypatch.setattr(intake, "_place", lambda *args: called.append(args))
    with pytest.raises(Reject, match="shared revision bytes conflict"):
        place_family(enrollment, packages, lambda *_: "coordinator", {})
    assert called == []


def test_place_family_rejects_parent_change_in_non_anchor_snapshot(monkeypatch):
    from experiments.full_application_rl.v13.local_generation_v2 import intake
    from experiments.full_application_rl.v13.local_generation_v3.execution import place_family

    left_parent = key("oid", "parent-left")[:40]
    right_parent = key("oid", "parent-right")[:40]
    shared = key("oid", "shared-child")[:40]
    anchor_tip = key("oid", "anchor-tip")[:40]
    extra_tip = key("oid", "extra-tip")[:40]
    groups = [
        (
            "org/alpha",
            [
                ("anchor", "train", {left_parent: [], shared: [left_parent], anchor_tip: [shared]}),
                ("extra", "train", {right_parent: [], shared: [right_parent], extra_tip: [shared]}),
            ],
        )
    ]
    enrollment, packages, _ = _placement_inputs(monkeypatch, groups)
    called = []
    monkeypatch.setattr(intake, "_place", lambda *args: called.append(args))
    with pytest.raises(Reject, match="shared revision parent conflict"):
        place_family(enrollment, packages, lambda *_: "coordinator", {})
    assert called == []


def test_family_nominations_uses_one_encoded_path_prefix_across_sources(monkeypatch):
    from types import SimpleNamespace

    from experiments.full_application_rl.v13.local_generation_v2 import intake, interventions
    from experiments.full_application_rl.v13.local_generation_v3 import execution

    family = "org/nomination"
    sources, registrations, records, routes_by_snapshot, paths, reached = [], [], [], {}, {}, {}
    standards_by_snapshot = {}
    for marker in (b"a", b"b"):
        sid = key("snapshot", marker.decode())
        files = {
            name: marker * size
            for name, size in zip(("p.py", "q.py", "r.py"), (20, 20, 15), strict=True)
        }
        source = SimpleNamespace(
            id=sid,
            files=files,
            ancestry={"1" * 40: []},
            record={"plan": {"origin": family}, "oid": "1" * 40},
        )
        sources.append(source)
        registrations.append(
            {"row": {"origin": family, "approval": sid}, "prior": {"role": "train"}}
        )
        records.append({"registration": registrations[-1]})
        routes = [[key("behavior", sid), sid, "D", key("arg", sid), key("node", sid), None]]
        routes_by_snapshot[sid] = routes
        steps, sites, standard = [], set(), {}
        for name, raw in files.items():
            steps.append([[sid, name, "f", 0, len(raw)]])
            for offset, byte in enumerate(raw):
                site = (name, offset, offset + 1)
                sites.add(site)
                edit = [name, offset, offset + 1, bytes([byte]).hex(), "30"]
                standard.setdefault(site, []).append(edit)
        standards_by_snapshot[sid] = standard
        path = [0, [sid, "p.py", "f"], steps]
        paths[sid] = path
        reached[sid] = sites
    enrollment = {"study": key("study", "nomination"), "registrations": registrations}
    id_rows = [key("registration", row) for row in registrations]
    family_map = {family: id_rows}
    packages = {rid: {"package": rid} for rid in id_rows}
    monkeypatch.setattr(
        execution,
        "_prospective",
        lambda *_args: (
            id_rows,
            records,
            sources,
            [[id_rows[i], sources[i].id, "healthy", key("outcome", i)] for i in range(2)],
            [],
            family_map,
            {},
            set(),
        ),
    )
    monkeypatch.setattr(
        interventions,
        "paths",
        lambda source: {"overflow": False, "paths": [paths[source.id]]},
    )
    monkeypatch.setattr(
        interventions, "_inventory", lambda source: (standards_by_snapshot[source.id], {})
    )
    monkeypatch.setattr(
        interventions,
        "_activation",
        lambda _source, _route, activation, *_args: frozenset(
            tuple(site) for site in activation["sites"]
        ),
    )

    def apply_edits(source, _origin, edits, _mask, **_kwargs):
        files = source.files.copy()
        for path, start, end, _before, after in edits:
            files[path] = files[path][:start] + bytes.fromhex(after) + files[path][end:]
        return files

    monkeypatch.setattr(interventions, "variant", apply_edits)
    monkeypatch.setattr(
        intake,
        "starter",
        lambda source, files: key(
            "starter-fixture",
            [source.id, [[path, raw.hex()] for path, raw in sorted(files.items())]],
        ),
    )

    def read(route):
        source = next(source for source in sources if source.id == route[1])
        return [
            {
                "path": paths[source.id],
                "sites": [list(site) for site in reached[source.id]],
                "profile": "strict",
            }
        ]

    result = execution.family_nominations(
        enrollment,
        packages,
        routes_by_snapshot,
        read,
        [key("lineage", "l")],
        lambda *_args: "coordinator",
        {},
    )
    family_result = result["families"][family]
    assert [row[-2:] for row in family_result["stream"]["log"]] == [[6000, 6000], [4000, 6000]]
    assert family_result["stream"]["suffixes"] == [
        [family_result["stream"]["log"][1][0], 4000, 6000]
    ]
    assert len(family_result["stream"]["visits"]) == 10000
    assert len(family_result["associations"]) == 10000

    first_catalogue = result["catalogue_id"]
    first_suffix = family_result["stream"]["suffix_root"]
    reverse_ids = list(reversed(id_rows))
    reverse_records = list(reversed(records))
    reverse_sources = list(reversed(sources))
    reverse_enrollment = {**enrollment, "registrations": list(reversed(registrations))}
    monkeypatch.setattr(
        execution,
        "_prospective",
        lambda *_args: (
            reverse_ids,
            reverse_records,
            reverse_sources,
            [
                [reverse_ids[i], reverse_sources[i].id, "healthy", key("outcome", i)]
                for i in range(2)
            ],
            [],
            {family: reverse_ids},
            {},
            set(),
        ),
    )
    reversed_result = execution.family_nominations(
        reverse_enrollment,
        packages,
        routes_by_snapshot,
        read,
        [key("lineage", "l")],
        lambda *_args: "coordinator",
        {},
    )
    assert reversed_result["catalogue_id"] != first_catalogue
    assert reversed_result["families"][family]["stream"]["suffix_root"] == first_suffix

    for snapshot_id in routes_by_snapshot:
        routes_by_snapshot[snapshot_id] *= 50_000
    with pytest.raises(Hold, match="route roster exceeds 8 MiB"):
        execution.family_nominations(
            enrollment,
            packages,
            routes_by_snapshot,
            read,
            [key("lineage", "l")],
            lambda *_args: "coordinator",
            {},
        )


def test_family_nominations_does_not_replace_failed_anchor(monkeypatch):
    from types import SimpleNamespace

    from experiments.full_application_rl.v13.local_generation_v3 import execution

    family = "org/failed-anchor"
    source_ids = [key("snapshot", value) for value in ("anchor", "extra-a", "extra-b")]
    registrations = [
        {"row": {"origin": family, "approval": sid}, "prior": {"role": "train"}}
        for sid in source_ids
    ]
    registration_ids = [key("registration", registration) for registration in registrations]
    sources = [SimpleNamespace(id=sid) for sid in source_ids]
    records = [{"registration": registration} for registration in registrations]
    outcomes = [
        [registration_ids[0], source_ids[0], "failed", key("outcome", "failed")],
        [registration_ids[1], source_ids[1], "healthy", key("outcome", "healthy-a")],
        [registration_ids[2], source_ids[2], "healthy", key("outcome", "healthy-b")],
    ]
    monkeypatch.setattr(
        execution,
        "_prospective",
        lambda *_args: (
            registration_ids,
            records,
            sources,
            outcomes,
            [],
            {family: registration_ids},
            {},
            set(),
        ),
    )
    with pytest.raises(Hold, match="failed anchor"):
        execution.family_nominations(
            {"study": key("study", "failed-anchor"), "registrations": registrations},
            {},
            {sid: [] for sid in source_ids},
            lambda _route: pytest.fail("failed anchor must stop before activation reads"),
            [key("lineage", "failed-anchor")],
            lambda *_args: "coordinator",
            {},
        )
