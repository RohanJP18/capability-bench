"""Independent wires for staged custody. These actors have no OpenSSH credentials."""

import importlib
import importlib.util
import sqlite3

import pytest

from experiments.full_application_rl.v13.local_generation.sources import decode, encode, sha

MODULE = "experiments.full_application_rl.v13.local_generation_v2.custody"
PHASES = [0, 1, 2, 3, 4, 5, 6, "7a", "7b", 8]


@pytest.fixture
def c():
    if importlib.util.find_spec(MODULE) is None:
        return None
    return importlib.import_module(MODULE)


def key(domain, value):
    return sha(encode(["lg2", domain, value]))


def hid(name):
    return key("example", name)


def signature(actor, message):
    return "fixture-" + sha(encode(actor) + message)


class Fixture:
    def verify(self, actor, message, signed):
        return signed == signature(actor, message)

    def transport(self, actor, message):
        return signature(actor, message)


def test_authority(c, tmp_path, monkeypatch):
    assert c is not None, "custody implementation missing"
    # No caller-selected registry or private plan can establish system trust.
    config = tmp_path / "protected.json"
    monkeypatch.setattr(c, "SYSTEM_REGISTRY", config)
    args = dict(
        custody=tmp_path,
        custody_lock=hid("stage8"),
        grants_lock=hid("g"),
        roles_lock=hid("r"),
        plan={},
        operation="check",
    )
    (tmp_path / "registry.json").write_bytes(encode({"fixture": True}))
    with pytest.raises(c.Hold):
        c.assemble(**args)
    config.write_bytes(encode({"fixture": True}))
    with pytest.raises(c.Reject):
        c.assemble(**(args | {"operation": "verify"}))
    with pytest.raises(c.Reject):
        c.assemble(**(args | {"operation": "execute"}))


def test_authority_rejects_bad_public_map(c, tmp_path):
    assert c is not None, "custody implementation missing"
    peer = hid("peer")
    with pytest.raises(c.Reject):
        c.OpenSSH(tmp_path, {peer: hid("peer")}).verify(peer, b"{}", "fixture")
    (tmp_path / "allowed_signers").write_bytes(b"* ssh-ed25519 not-a-key\n")
    with pytest.raises(c.Reject):
        c.OpenSSH(tmp_path, {peer: hid("peer")}).verify(
            peer, b"{}", "-----BEGIN SSH SIGNATURE-----\nZg==\n-----END SSH SIGNATURE-----\n"
        )


# Independent ordering of entry approvals per subject.
ORDER = {
    0: [("curator", "inventory")],
    1: [("intake", "placement")],
    2: [("curator", "behavior"), ("oracle", "expectations"), ("peer", "expectations")],
    3: [("generator", "candidate")],
    4: [
        ("custodian", "ticket"),
        ("alternative", "repair"),
        ("test", "panel"),
        ("challenger", "seal"),
    ],
    5: [("grader", "ordinary"), ("grader", "assignment")],
    6: [("grader", "adjudication"), ("rater1", "codebook"), ("rater2", "codebook")],
    "7a": [("evaluation", "graph"), ("evaluation", "original")],
    "7b": [("evaluation", "selected")],
    8: [("evaluation", "aggregate")],
}


def actors(phase):
    return (
        ["intake"]
        if phase in [0, 1]
        else (["open", "evaluation"] if phase in [2, 3, 4, 5, 6] else ["evaluation"])
    )


def tally():
    return dict(
        starters=500,
        H=45,
        B=45,
        D=60,
        stateful=30,
        feature=15,
        mechanisms=30,
        effective_numerator=22500,
        effective_denominator=750,
        novel=5,
        capabilities=10,
        assigned=150,
        rejected=150,
        resolved=150,
        survivors=0,
        references=150,
        alternates=150,
        valid_rejections=0,
        nop_passes=0,
        primary_original_solves=0,
        primary_original_queries=150,
        comparison_original_solves=0,
        comparison_original_queries=90,
        primary_selected_solves=0,
        primary_selected_queries=150,
        comparison_selected_solves=0,
        comparison_selected_queries=90,
    )


def projected(subject):
    return [
        subject,
        "open/repo",
        hid(["local", subject]),
        hid(["cluster", subject]),
        {"a.py": "f = 42"},
        "74657374",
        hid(["ticket", subject]),
        [["a.py", "42", "41"]],
        "train",
        "eligible",
        hid(["bundle", subject]),
        hid(["row", subject]),
    ]


def bundle(study, producer, subject, role):
    return dict(
        study=study,
        producer=producer,
        task=subject,
        role=role,
        expires=4000000000,
        purposes=["original", "selected"],
        modes=["primary", "comparison"],
        approval=hid(["approval", subject]),
        projection=key("projection", projected(subject)) if role == "train" else hid(subject),
        **{
            name: encode([name, subject]).hex()
            for name in (
                "source license suite starter tests probes grader oracle expected panel controls "
                "recipe runtime ancestry"
            ).split()
        },
    )


def outcome(request, raw):
    # A tiny independent reducer. No real discovery or enrollment is exercised.
    assert raw["times"] == [11, 13]
    assert raw["receipt"] == hid(request)
    result = {"records": [[s, "accepted", None, [s]] for s in request["subjects"]]}
    if request["phase"] == 6 and request["lane"] == "open":
        result["transfer"] = {
            "subjects": request["subjects"],
            "bundles": [
                bundle(request["study"], request["producer"], s, "train" if n < 5 else "dev")
                for n, s in enumerate(request["subjects"])
            ],
            "purposes": ["original", "selected"],
            "modes": ["primary", "comparison"],
        }
    if request["phase"] == 8:
        result["counts"] = tally()
        result["checks"] = [[True] * 10 for _ in range(11)]
    return result


class Lab:
    """Only these tests emulate local execution, auditors and transport signatures."""

    def __init__(self, c, path):
        self.c = c
        self.base = path
        self.calls = []
        self.auth = Fixture()
        self.study, self.producer = hid("study"), hid("producer")
        self.intakes = [hid(f"source-{n}") for n in range(10)]
        self.catalogues = {}
        for intake in self.intakes:
            behavior = [intake, hid("spec"), [], [], [], hid("domain"), hid("invariant"), []]
            subject = key("behavior", behavior)
            self.catalogues[intake] = [
                hid(intake),
                [
                    dict(
                        subject=subject,
                        behavior=behavior,
                        disposition="PROPOSED",
                        reason=None,
                        routing=[[subject, intake, "B", hid("input"), hid("node"), None]],
                    )
                ],
            ]
        self.roster = [[i, key("catalogue", self.catalogues[i])] for i in self.intakes]
        self.plan = dict(
            study=self.study,
            producer=self.producer,
            profile="scored",
            catalogue=key("roster", self.roster),
        )
        self.roles = dict(
            study=self.study,
            baseline=hid("baseline"),
            pair=self.intakes[8:],
            slots=[
                [
                    i,
                    n,
                    n,
                    ("train" if n <= 5 else "dev" if n <= 8 else "sealed"),
                    {8: 3, 9: 1, 10: 2}.get(n),
                ]
                for n, i in enumerate(self.intakes, 1)
            ],
        )
        duties = {
            "coordinator",
            "intake",
            "evaluation",
            "open",
            "training",
            "auditor1",
            "auditor2",
            "reviewer",
            "runner",
        } | {r for items in ORDER.values() for r, _ in items}
        self.grants = dict(
            study=self.study, producer=self.producer, roster=self.plan["catalogue"], grants=[]
        )
        for role in sorted(duties):
            view = {
                "coordinator": ["control"],
                "intake": ["intake"],
                "open": ["open"],
                "training": ["open"],
                "evaluation": ["evaluation"],
            }.get(role)
            for lane in view or ["intake", "open", "evaluation"]:
                self.grants["grants"].append(
                    dict(
                        actor=hid([role, lane]),
                        key=hid(["fp", role, lane]),
                        role=role,
                        view=lane,
                        expires=4000000000,
                        scope=self.plan["catalogue"],
                        parents=[self.producer, self.plan["catalogue"]],
                    )
                )
        self.grants["grants"].sort(key=lambda g: g["actor"])
        self.pin = key("grants", self.grants)
        self.previous = None
        self.setup()

    def setup(self):
        self.trust = self.c.Registry(self.plan, self.roster, self.grants, self.roles, self.auth)
        self.coordinator = self.c.Coordinator(self.trust, self.base / "coordinator")
        self.lanes = {
            lane: self.c.Operator(self.trust, lane, self.base / lane, self.audit, self.run)
            for lane in ["intake", "open", "evaluation"]
        }
        for operator in self.lanes.values():
            operator.preflight = self.preflight
            if operator.lane != "intake":
                operator.proof = signature

    def preflight(self, entry, verify):
        return [
            [s, role, purpose, self.value(entry["phase"], entry["lane"], s, role, purpose)]
            for s, role, purpose, _, _ in entry["approved"]
        ]

    def value(self, phase, lane, subject, role, purpose):
        if purpose == "codebook":
            row = rating(subject, lane)
            return [subject, row["family"], row["first" if role == "rater1" else "second"]]
        if purpose == "projection":
            return projected(subject)
        if phase == 6 and lane == "open" and purpose == "input":
            train = {self.catalogues[i][1][0]["subject"] for i in self.intakes[:5]}
            return bundle(
                self.study, self.producer, subject, "train" if subject in train else "dev"
            )
        return [subject, hid([role, purpose, subject])]

    def run(self, request):
        self.calls.append((request["phase"], request["lane"]))
        # A generic dispatch receives only that lane's inputs and child nonce.
        return {"times": [11, 13], "receipt": hid(request)}

    def audit(self, request, raw, verify):
        return outcome(request, raw)

    def root(self, phase, lane):
        return self.base / lane / str(phase) / lane

    def actor(self, role, lane):
        return next(
            g["actor"] for g in self.grants["grants"] if g["role"] == role and g["view"] == lane
        )

    def prepare(self, phase):
        for lane in actors(phase):
            root = self.root(phase, lane)
            root.mkdir(parents=True)
            roles = (
                self.roles
                if phase != 0
                else dict(study=self.study, baseline=None, pair=[], slots=[])
            )
            private = dict(
                study=self.study,
                phase=phase,
                previous=self.previous,
                grants=self.pin,
                roles=key("roles", roles),
                envelopes=[],
                artifacts={},
            )
            parent = self.coordinator.parent(phase, lane)
            intakes = (
                self.intakes
                if lane == "intake"
                else (self.intakes[:8] if lane == "open" else self.intakes[8:])
            )
            subjects = intakes
            if phase not in [0, 1]:
                subjects = [self.catalogues[i][1][0]["subject"] for i in intakes]
            if phase == 2:
                for intake in intakes:
                    value = self.catalogues[intake]
                    private["artifacts"][key("catalogue", value)] = value
            if phase in ["7a", "7b", 8]:
                subjects = [key("universe", [self.previous, parent])]
            for subject in subjects:
                parents = [i for i in [self.previous, parent] if i is not None]
                order = list(ORDER[phase])
                if phase == 6:
                    if lane == "open" and subject in subjects[:5]:
                        order.append(("training", "projection"))
                    order.append((lane, "input"))
                for role, purpose in order:
                    actor = self.actor(role, lane)
                    seq = len(private["envelopes"]) + 1
                    value = self.value(phase, lane, subject, role, purpose)
                    digest = key(purpose, value)
                    private["artifacts"][digest] = value
                    signed = [
                        self.study,
                        phase,
                        lane,
                        self.previous,
                        parent,
                        subject,
                        role,
                        purpose,
                        digest,
                        parents,
                        seq,
                    ]
                    env = dict(
                        actor=actor,
                        subject=subject,
                        purpose=purpose,
                        evidence=digest,
                        parents=parents,
                        seq=seq,
                        signature=signature(actor, encode(signed)),
                    )
                    private["envelopes"].append(env)
                    parents = [*parents, key("envelope", env)]
            for name, record in [("grants", self.grants), ("roles", roles), ("private", private)]:
                (root / f"{name}.json").write_bytes(encode(record))

    def stage(self, phase):
        self.previous = self.c.stage(
            self.plan,
            phase,
            self.previous,
            {k: self.lanes[k] for k in actors(phase)},
            self.coordinator,
            self.pin,
        )

    def until(self, end):
        for phase in PHASES:
            if phase == end:
                break
            self.prepare(phase)
            self.stage(phase)

    def replay(self):
        return self.c.replay(self.coordinator, self.lanes, self.previous)


def test_stages(c, tmp_path):
    assert c is not None, "custody implementation missing"
    lab = Lab(c, tmp_path)
    lab.until(None)
    history = [(p, lane) for p in PHASES for lane in actors(p)]
    assert lab.calls == history
    for p, lane in history:
        root = lab.root(p, lane)
        assert {x.name for x in root.iterdir()} == {
            "private.json",
            "grants.json",
            "roles.json",
            "ready.json",
            "permit.json",
            "completion.json",
            "evidence.sqlite3",
        }
        ready, done = [
            decode((root / f"{name}.json").read_bytes())["body"] for name in ["ready", "completion"]
        ]
        assert done["coverage"] == ready["input"] == done["input"]
    evidence = lab.replay()
    assert evidence["stage8"] == lab.previous
    assert evidence["counts"] == tally()
    # A ten-subject mock cannot supply the asserted 150 physical examples.
    assert evidence["qualification"] == "hold"
    assert evidence["production"] is False
    assert lab.calls == history
    shared = b"".join(f.read_bytes() for f in (lab.base / "coordinator").rglob("*") if f.is_file())
    for forbidden in [b"subjects", b"seq", b"counts", b"bundles", lab.intakes[8].encode()]:
        assert forbidden not in shared


@pytest.mark.parametrize(
    "error",
    [
        "missing-trio",
        "subject",
        "extra",
        "empty",
        "signature",
        "parent",
        "scope",
        "secret",
        "sequence",
        "approval",
        "catalogue",
    ],
)
def test_stages_preclaim(c, tmp_path, error):
    assert c is not None, "custody implementation missing"
    lab = Lab(c, tmp_path)
    lab.until(2)
    lab.prepare(2)
    p = lab.root(2, "evaluation") / "private.json"
    obj = decode(p.read_bytes())
    first = obj["envelopes"][0]
    if error == "missing-trio":
        obj["envelopes"].pop(2)
    elif error == "extra":
        obj["envelopes"].append(first)
    elif error == "empty":
        obj["envelopes"] = []
    elif error == "secret":
        first["token"] = "other"
    elif error == "sequence":
        first["seq"] = True
    elif error == "catalogue":
        obj["artifacts"][lab.roster[-1][1]][1][0]["reason"] = "changed"
    elif error == "approval":
        obj["artifacts"][first["evidence"]][0] = hid("altered")
    elif error == "scope":
        obj["grants"] = hid("other")
    elif error == "parent":
        obj["previous"] = hid("other")
    else:
        first[error] = hid("other")
    p.write_bytes(encode(obj))
    with pytest.raises(c.Reject):
        lab.stage(2)
    assert lab.calls == [(0, "intake"), (1, "intake")]
    assert not (lab.root(2, "open") / "permit.json").exists()


def test_recovery(c, tmp_path):
    assert c is not None, "custody implementation missing"
    lab = Lab(c, tmp_path)
    lab.until(2)
    lab.prepare(2)

    def interrupt(request):
        raise InterruptedError("uncertain dispatch")

    lab.lanes["open"].execute = interrupt
    with pytest.raises((InterruptedError, c.Hold)):
        lab.stage(2)
    permit = lab.root(2, "open") / "permit.json"
    assert permit.exists() and not (lab.root(2, "evaluation") / "permit.json").exists()
    first = permit.read_bytes()
    lab.setup()
    with pytest.raises((c.Reject, c.Hold)):
        lab.stage(2)
    assert permit.read_bytes() == first
    assert lab.calls == [(0, "intake"), (1, "intake")]


@pytest.mark.parametrize("error", ["expired", "key", "actor", "view", "false", "missing"])
def test_authority_grants(c, tmp_path, error):
    assert c is not None, "custody implementation missing"
    lab = Lab(c, tmp_path)
    grants = lab.grants["grants"]
    if error == "expired":
        grants[0]["expires"] = 1
    elif error in ("key", "actor"):
        grants[0][error] = grants[1][error]
    elif error == "view":
        grants[0]["view"] = "*"
    elif error == "false":
        lab.auth.verify = lambda *args: False
    else:
        lab.auth.verify = None
    lab.pin = key("grants", lab.grants)
    with pytest.raises(c.Hold if error == "missing" else c.Reject):
        lab.setup()
        lab.prepare(0)
        lab.stage(0)
    assert lab.calls == []


@pytest.mark.parametrize("failure", ["missing", "raw", "ready", "chain", "aggregate", "attrition"])
def test_transport(c, tmp_path, failure):
    assert c is not None, "custody implementation missing"
    lab = Lab(c, tmp_path)
    lab.until(None)
    root = lab.root(6, "open")
    if failure == "missing":
        (root / "evidence.sqlite3").rename(root / "backup")
        (root / "backup").rename(tmp_path / "backup")
        with pytest.raises(c.Hold):
            lab.replay()
        return
    if failure in ("raw", "chain"):
        with sqlite3.connect(root / "evidence.sqlite3") as db:
            if failure == "raw":
                db.execute("UPDATE events SET body='{}' WHERE kind='result'")
            else:
                db.execute("UPDATE events SET hash=? WHERE seq=1", (hid("other"),))
        db.close()
    elif failure == "ready":
        p = root / "ready.json"
        payload = decode(p.read_bytes())
        payload["body"]["input"] = hid("forged")
        p.write_bytes(encode(payload))
    else:

        def drift(request, raw, verify):
            actual = outcome(request, raw)
            if failure == "aggregate" and request["phase"] == 8:
                actual["counts"]["starters"] += 1
            if failure == "attrition" and request["phase"] == 3:
                actual["records"].pop()
            return actual

        for lane in lab.lanes.values():
            lane.audit = drift
    with pytest.raises(c.Reject):
        lab.replay()


@pytest.mark.parametrize(
    "name,value",
    [
        ("effective_denominator", 1126),
        ("valid_rejections", 1),
        ("survivors", 1),
        ("primary_original_solves", 8),
        ("comparison_selected_solves", 1),
        ("primary_selected_queries", True),
        ("nop_passes", 1),
        ("rejected", 142),
    ],
)
def test_transport_aggregate(c, name, value):
    assert c is not None, "custody implementation missing"
    checks = [[True] * 10 for _ in range(11)]
    assert c.eligible(tally(), checks)
    assert not c.eligible(tally() | {name: value}, checks)
    checks[4][2] = False
    assert not c.eligible(tally(), checks)


def test_stages_cold_start_without_future_roles(c, tmp_path):
    lab = Lab(c, tmp_path)
    roles = lab.roles
    lab.roles = None
    lab.setup()
    lab.prepare(0)
    lab.stage(0)
    lab.roles = roles
    lab.setup()
    lab.prepare(1)
    lab.stage(1)
    assert lab.calls == [(0, "intake"), (1, "intake")]


def test_authority_missing_preflight(c, tmp_path):
    lab = Lab(c, tmp_path)
    lab.prepare(0)
    lab.lanes["intake"].preflight = None
    with pytest.raises(c.Hold):
        lab.stage(0)
    assert lab.calls == []


def test_authority_signed_unbound(c, tmp_path):
    lab = Lab(c, tmp_path)
    lab.until(2)
    derive = lab.value
    lab.value = lambda *args: [hid("wrong"), hid("wrong")]
    lab.prepare(2)
    lab.value = derive
    with pytest.raises(c.Reject):
        lab.stage(2)
    assert lab.calls == [(0, "intake"), (1, "intake")]


@pytest.mark.parametrize("corrupt", ["training", "missing", "outside", "expired"])
def test_transport_substitution(c, tmp_path, corrupt):
    lab = Lab(c, tmp_path)
    lab.until(6)

    def bad(request, raw, verify):
        output = outcome(request, raw)
        if request["phase"] == 6:
            bundles = output["transfer"]["bundles"]
            if corrupt == "training":
                bundles[0]["projection"] = hid("different")
            elif corrupt == "missing":
                bundles.pop()
            elif corrupt == "expired":
                bundles[0]["expires"] = 1
            else:
                bundles[0]["hidden_author"] = "private"
        return output

    lab.lanes["open"].audit = bad
    lab.prepare(6)
    with pytest.raises(c.Reject):
        lab.stage(6)
    assert (6, "evaluation") not in lab.calls


def test_transport_bridge(c, tmp_path):
    # Local A and B have no common ancestry. Evaluation-only E connects both.
    from experiments.full_application_rl.v13.local_generation_v2 import verification as grade

    def row(i, role, left, right):
        return dict(
            task=hid(i),
            family="owner/" + i,
            role=role,
            origin="H",
            prior=False,
            disposition="eligible",
            starter={"x.py": left},
            repair={"x.py": right},
            ticket="fault in " + i,
            ticket_id=hid(["ticket", i]),
            behavior=hid(["behavior", i]),
            issue=hid(["historical", i]),
            healthy_tree=hid(["tree", i])[:40],
            parents=[],
            fingerprints=[],
            failures=[[["str", i], ["bool", False]]],
            bundle=hid(["bundle", i]),
            revision=sha(("revisionowner/" + i).encode())[:40],
        )

    a = row("a", "train", "def f(x): return x + 1", "def f(x): return x + 2")
    b = row("b", "train", "def q(x): return x.lower()", "def q(x): return x.upper()")
    e = row("e", "sealed", "def t(x): return x[:2]", "def t(x): return x[1:]")

    def mapping(rows, roots):
        from .test_verification import snapshot

        revisions = {r["family"]: [r["revision"]] for r in rows}
        if e in rows:
            revisions[e["family"]] = sorted([r["revision"] for r in rows])

        def verify(role, purpose, payload):
            return hid(role)

        verify.ancestry = lambda family: [
            snapshot(family, [a["revision"], b["revision"]] if family == e["family"] else [])
        ]
        return grade.graph(
            sorted(rows, key=lambda r: r["task"]),
            revisions,
            roots,
            tmp_path,
            verify=verify,
        )

    lab = Lab(c, tmp_path)
    lab.until("7a")
    roots = [lab.coordinator.history("7a")[1][lane] for lane in ["open", "evaluation"]]
    local = mapping([a, b], roots[:1])
    assert all(r[-1] for r in local["mapping"])
    projection = {r[0]: r[1] for r in local["mapping"]}
    graph = mapping([a, b, e], roots)
    assert all(not r[-1] for r in graph["mapping"])
    assert projection == {r[0]: r[1] for r in graph["mapping"] if r[5] == "train"}
    original = lab.value

    def authorize(phase, lane, subject, role, purpose):
        if purpose == "graph":
            return local
        return original(phase, lane, subject, role, purpose)

    lab.value = authorize
    lab.prepare("7a")

    # Independent preclaim rederivation must reject even the genuine old local mapping.
    def rederive(entry, verify):
        approved = lab.preflight(entry, verify)
        if entry["phase"] == "7a":
            assert entry["transfer"]["roots"] == roots
            approved[0][-1] = graph
        return approved

    lab.lanes["evaluation"].preflight = rederive
    with pytest.raises(c.Reject):
        lab.stage("7a")
    assert ("7a", "evaluation") not in lab.calls
    assert not any(
        e["task"].encode() in f.read_bytes() for f in (tmp_path / "open").rglob("*") if f.is_file()
    )


def test_transport_replayed_claim_and_signed_aggregate(c, tmp_path):
    lab = Lab(c, tmp_path)
    lab.until(None)
    with pytest.raises(c.Reject):
        lab.stage(8)
    path = tmp_path / "evaluation" / "aggregate.json"
    signed = decode(path.read_bytes())
    signed[0]["body"]["counts"]["starters"] = 700
    path.write_bytes(encode(signed))
    with pytest.raises(c.Reject):
        lab.replay()


def test_stages_peer_permit_never_leaves(c, tmp_path):
    lab = Lab(c, tmp_path)
    lab.until(3)
    lab.prepare(3)
    operator = lab.lanes["open"]
    original = operator.ready

    def inspect(phase, previous, parent, joins):
        for _p, _, packets, _ in joins:
            assert "evaluation" not in packets, "peer permits crossed lanes"
        return original(phase, previous, parent, joins)

    operator.ready = inspect
    lab.stage(3)
    assert lab.calls[-1] == (3, "evaluation")


def test_recovery_parent_changed_after_ready(c, tmp_path):
    lab = Lab(c, tmp_path)
    lab.until(2)
    lab.prepare(2)
    lab.stage(2)
    lab.prepare(3)
    operator = lab.lanes["evaluation"]
    original = operator.ready

    def tamper(*args):
        ready = original(*args)
        (lab.root(2, "open") / "completion.json").write_bytes(b"{}")
        return ready

    operator.ready = tamper
    with pytest.raises(c.Reject):
        lab.stage(3)
    assert (3, "open") not in lab.calls and (3, "evaluation") not in lab.calls


def test_authority_preclaim_missing_support(c, tmp_path):
    lab = Lab(c, tmp_path)
    lab.prepare(0)
    child = lab.lanes["intake"]

    def demand(entry, verify):
        verify("reviewer", "bootstrap", encode(["registered"]))
        return lab.preflight(entry, verify)

    child.preflight = demand
    with pytest.raises(c.Hold):
        lab.stage(0)
    assert lab.calls == []
    child.proof = lambda actor, canonical: signature(actor, b"other purpose")
    with pytest.raises(c.Reject):
        lab.stage(0)
    assert lab.calls == []
    child.proof = signature
    lab.stage(0)
    assert lab.calls == [(0, "intake")]


def test_authority_preclaim_missing_transport(c, tmp_path):
    lab = Lab(c, tmp_path)
    lab.prepare(0)
    del lab.grants["grants"][
        next(i for i, g in enumerate(lab.grants["grants"]) if g["role"] == "coordinator")
    ]
    lab.pin = key("grants", lab.grants)
    lab.setup()
    root = lab.root(0, "intake")
    (root / "grants.json").write_bytes(encode(lab.grants))
    private = decode((root / "private.json").read_bytes())
    private["grants"] = lab.pin
    (root / "private.json").write_bytes(encode(private))
    with pytest.raises(c.Hold):
        lab.stage(0)
    assert not lab.coordinator.claim(None).exists()


def test_stages_missing_issuer_evidence_fails_before_publication(c, tmp_path):
    lab = Lab(c, tmp_path)
    lab.until(3)
    lab.prepare(3)
    legitimate = lab.auth.transport

    def sign(actor, message):
        if decode(message)[1] == "completion":
            return signature(actor, b"not the completion")
        return legitimate(actor, message)

    lab.auth.transport = sign
    with pytest.raises(c.Reject):
        lab.stage(3)
    assert lab.calls[-1] == (3, "open")
    assert not (lab.root(3, "evaluation") / "permit.json").exists()
    assert not (lab.coordinator.claim(lab.previous) / "join.json").exists()


def test_transport_signed_projection_mismatch(c, tmp_path):
    lab = Lab(c, tmp_path)
    lab.until(6)
    valid = lab.value

    def drift(phase, lane, subject, role, purpose):
        value = valid(phase, lane, subject, role, purpose)
        if purpose == "projection":
            value[5] = "616c7465726564"
        return value

    lab.value = drift
    lab.prepare(6)
    with pytest.raises(c.Reject):
        lab.stage(6)
    assert (6, "open") not in lab.calls


def test_authority_registration_needs_protected_context(c, tmp_path, monkeypatch):
    monkeypatch.setattr(c, "SYSTEM_REGISTRY", tmp_path / "missing.json")
    monkeypatch.setattr(c, "_AUDITORS", {})
    with pytest.raises(c.Hold):
        c.register_auditor(hid("caller"), "evaluation", c.Auditor(lambda *_: [], lambda *_: {}))
    assert not c._AUDITORS


def test_transport_no_unconditional_projection(c, tmp_path):
    lab = Lab(c, tmp_path)
    verify = c._lookup(lab.trust, "evaluation", dict(approved=[]), [], signature)
    with pytest.raises(c.Hold):
        verify("training", "projection", encode(projected(hid("other"))))


def test_authority_ancestry_and_native_need_signed_evidence(c, tmp_path):
    from experiments.full_application_rl.v13.local_generation import sources as lg1

    lab = Lab(c, tmp_path)
    snapshot = lg1.Source({}, {}, {})

    def proof(actor, message):
        return signature(actor, message)

    proof.ancestry = lambda _: [snapshot]
    proof.native = lambda _: [{}, {}]
    verify = c._lookup(lab.trust, "open", dict(approved=[]), [], proof)
    assert callable(getattr(verify, "native", None))
    assert callable(getattr(verify, "ancestry", None))
    with pytest.raises((c.Reject, c.Hold)):
        verify.ancestry("other/repo")
    with pytest.raises((c.Reject, c.Hold)):
        verify.native({"request": {}})


class OrdinaryProofs:
    """Controlled archive. Verifying a fake signature is never a release vote."""

    def __init__(self, lab):
        self.lab = lab
        self.unavailable = None
        self.substitute = None
        self.records = {}

    def __call__(self, actor, message):
        if actor == self.unavailable:
            return None
        if actor == self.substitute:
            return signature(self.lab.actor("oracle", "evaluation"), message)
        return signature(actor, message)

    def native(self, raw):
        return decode(encode(self.records[raw["request"]["nonce"]]))


def test_transport_replay_training(c, tmp_path):
    from experiments.full_application_rl.v13.local_generation_v2 import verification as grade

    from . import test_verification as example

    lab = Lab(c, tmp_path)
    archive = OrdinaryProofs(lab)
    source = example.snapshot("open/repo")
    archive.ancestry = lambda family: [source]
    old = lab.intakes[0]
    lab.intakes[0] = source.id
    lab.roles["slots"][0][0] = source.id
    lab.catalogues[source.id] = lab.catalogues.pop(old)
    row = lab.catalogues[source.id][1][0]
    row["behavior"][0] = source.id
    row["subject"] = key("behavior", row["behavior"])
    row["routing"][0][:2] = [row["subject"], source.id]
    lab.roster[0] = [source.id, key("catalogue", lab.catalogues[source.id])]
    lab.grants["roster"] = lab.plan["catalogue"] = key("roster", lab.roster)
    for g in lab.grants["grants"]:
        g["scope"] = g["parents"][1] = lab.plan["catalogue"]
    lab.pin = key("grants", lab.grants)
    lab.setup()
    task = lab.catalogues[lab.intakes[0]][1][0]["subject"]
    lock, variants, _, unseen = example.problem()
    lock.update(task=task, source=lab.intakes[0], producer=lab.producer)
    lock["ticket"] = example.expected_ticket(lock)
    sealed = example.seal(lock, unseen)
    runner = lab.actor("runner", "open")

    def view(role, purpose, payload):
        return lab.actor(role, "open")

    def record(raw):
        entries = example.native(raw)
        for item in entries:
            item["request"]["study"] = lab.study
            item["request_id"] = key("native", item["request"])
        archive.records[raw["request"]["nonce"]] = entries
        return entries

    view.native = record
    run = example.Runner(lock, lambda raw: raw.update(actor=runner))
    ordinary = grade.controls(lock, variants, sealed, verify=view, run=run, seen=set())
    assert ordinary["status"] == "ordinary"
    for raw in ordinary["grades"]:
        record(raw)
    projection = projected(task)
    projection[10] = key("bundle", ordinary)
    authorized = bundle(lab.study, lab.producer, task, "train") | dict(
        controls=encode(ordinary).hex(),
        projection=key("projection", projection),
        approval=lock["source"],
        ancestry=encode(source.ancestry).hex(),
    )
    base = lab.value

    def values(p, lane, s, role, purpose):
        if s == task and p == 6 and purpose == "projection":
            return projection
        if s == task and p == 6 and purpose == "input":
            return authorized
        if s == task and p == 5 and purpose == "ordinary":
            return ordinary
        return base(p, lane, s, role, purpose)

    def reduce_open(request, raw, verify):
        result = outcome(request, raw)
        if request["phase"] == 6:
            result["transfer"]["bundles"][0] = authorized
        return result

    lab.value = values
    lab.lanes["open"].audit = reduce_open
    lab.until("7a")
    lane = lab.lanes["evaluation"]
    lane.proof = archive
    evidence = []

    def before(entry, verify):
        if entry["phase"] == "7a":
            evidence.append(verify)
            assert grade._ordinary(ordinary, verify, set()) == lab.actor("grader", "open")
            assert verify("training", "projection", encode(projection)) == lab.actor(
                "training", "open"
            )
        return lab.preflight(entry, verify)

    lane.preflight = before
    lab.prepare("7a")
    archive.unavailable = lab.actor("oracle", "open")
    with pytest.raises(c.Hold):
        lab.stage("7a")
    assert ("7a", "evaluation") not in lab.calls
    archive.unavailable = None
    archive.substitute = lab.actor("oracle", "open")
    with pytest.raises(c.Reject):
        lab.stage("7a")
    archive.substitute = None
    lab.stage("7a")
    assert lab.calls[-1] == ("7a", "evaluation")
    check = evidence[-1]
    assert check.ancestry("open/repo") == [source]
    with pytest.raises(c.Reject):
        check.ancestry("other/repo")
    archive.unavailable = lab.actor("intake", "intake")
    with pytest.raises(c.Hold):
        check.ancestry("open/repo")
    archive.unavailable = None
    with pytest.raises(c.Reject):
        c._ordinary_view(lab.trust, authorized | {"role": "dev"})
    with pytest.raises(c.Reject):
        c._ordinary_view(
            lab.trust, authorized | {"controls": encode(ordinary | {"grades": []}).hex()}
        )
    with pytest.raises(c.Reject):
        c._ordinary_view(lab.trust, authorized | {"task": hid("alternate")})
    with pytest.raises(c.Reject):
        c._ordinary_view(lab.trust, authorized | {"approval": lab.intakes[8]})
    with pytest.raises(c.Reject):
        c._ordinary_view(lab.trust, authorized | {"expires": 1})
    with pytest.raises(c.Reject):
        c._ordinary_view(lab.trust, authorized | {"purposes": ["original"]})
    bad_projection = projection[:]
    bad_projection[0] = hid("different")
    for role, purpose, payload in [
        ("training", "projection", bad_projection),
        ("oracle", "expectations", [task, "made up"]),
        ("grader", "ordinary", ordinary | {"task": hid("other")}),
        ("grader", "assignment", ordinary),
        ("runner", "physical", ordinary["grades"][0] | {"nonce": "a" * 32}),
    ]:
        with pytest.raises((c.Hold, c.Reject)):
            check(role, purpose, encode(payload))
        with pytest.raises((c.Hold, c.Reject)):
            check.for_task(task)(role, purpose, encode(payload))
    archive.unavailable = runner
    with pytest.raises(c.Hold):
        check.for_task(task).native(ordinary["grades"][0])
    archive.unavailable = None
    # Cold replay must still require the upstream signature.
    lab.prepare("7b")
    lab.stage("7b")
    lab.prepare(8)
    lab.stage(8)
    assert lab.replay()["qualification"] == "hold"
    archive.unavailable = lab.actor("oracle", "open")
    with pytest.raises(c.Hold):
        lab.replay()
    archive.unavailable = None
    pair = archive.records[ordinary["grades"][0]["request"]["nonce"]]
    pair[0]["request"]["study"] = hid("different")
    with pytest.raises(c.Reject):
        check.for_task(task).native(ordinary["grades"][0])


def rating(task, lane):
    from .test_verification import ratings

    return ratings(task, lane + "/repo", 1 if lane == "open" else 2, ["mapping"])


def test_rating_proofs(c, tmp_path, monkeypatch):
    """Full signed handoff and cold audit using the actual mechanism reducer."""
    from experiments.full_application_rl.v13.local_generation_v2 import verification as grade

    lab = Lab(c, tmp_path)
    archive = OrdinaryProofs(lab)
    cases = [
        (lane, rating(lab.catalogues[lab.intakes[n]][1][0]["subject"], lane))
        for n, lane in [(0, "open"), (7, "open"), (9, "evaluation")]
    ]
    rows = [row for _, row in cases]
    observed = set()

    def narrow(method):
        def invoke(operator, *args, **kwargs):
            if operator.lane == "open":
                assert not any(isinstance(v, c.Operator) for v in (*args, *kwargs.values()))
            return method(operator, *args, **kwargs)

        return invoke

    for method in ("send", "inspect"):
        monkeypatch.setattr(c.Operator, method, narrow(getattr(c.Operator, method)))

    def check(verify):
        tags = grade.mechanisms(rows, [], ["evaluation/repo", "new/repo"], verify=verify)
        assert [tag["new"] for tag in tags.values()] == [False, False, True]
        for lane, row in cases:
            task, family, value = row["task"], row["family"], row["first"]
            mechanism = tags[task]["mechanism"]
            scoped = verify.for_task(task)
            for role in ["rater1", "rater2", "runner"]:
                purpose = "witnesses" if role == "runner" else "codebook"
                data = [task, mechanism if role == "runner" else family, value]
                actor = scoped(role, purpose, encode(data))
                assert actor == lab.actor(role, lane)
                other = rows[0 if row is not rows[0] else 1]["task"]
                for bad in [
                    [other, *data[1:]],
                    [task, hid("different") if role == "runner" else "wrong/repo", value],
                    [task, data[1], value | {"trace": hid("substituted")}],
                ]:
                    with pytest.raises(c.Reject):
                        scoped(role, purpose, encode(bad))
                with pytest.raises(c.Reject):
                    verify.for_task(other)(role, purpose, encode(data))
                if lane == "open":
                    with pytest.raises((c.Reject, c.Hold)):
                        verify(role, purpose, encode(data))
        with pytest.raises((c.Hold, c.Reject)):
            verify.for_task(hid("unbound"))("runner", "witnesses", encode(data))

    def before(entry, verify):
        if entry["phase"] == "7a":
            check(verify)
            observed.add("before")
        return lab.preflight(entry, verify)

    def after(request, raw, verify):
        if request["phase"] == "7a":
            check(verify)
            observed.add("after")
        return lab.audit(request, raw, verify)

    def bind():
        evaluation = lab.lanes["evaluation"]
        evaluation.proof = archive
        evaluation.preflight = before
        evaluation.audit = after

    lab.until("7a")
    bind()
    lab.prepare("7a")
    evaluation = lab.lanes["evaluation"]
    original_scope = evaluation._rating_scope
    assert callable(original_scope)
    evaluation._rating_scope = None
    with pytest.raises(c.Hold):
        lab.stage("7a")
    evaluation._rating_scope = lambda receipt, tasks: original_scope(hid("stale"), tasks)
    with pytest.raises(c.Reject):
        lab.stage("7a")
    evaluation._rating_scope = lambda receipt, tasks: original_scope(
        receipt, tasks - {rows[0]["task"]}
    )
    with pytest.raises(c.Reject):
        lab.stage("7a")
    evaluation._rating_scope = original_scope
    archive.unavailable = lab.actor("runner", "open")
    with pytest.raises(c.Hold):
        lab.stage("7a")
    archive.unavailable = None
    archive.substitute = lab.actor("runner", "open")
    with pytest.raises(c.Reject):
        lab.stage("7a")
    archive.substitute = None
    assert ("7a", "evaluation") not in lab.calls
    lab.stage("7a")
    assert observed == {"before", "after"}
    for phase in ["7b", 8]:
        lab.prepare(phase)
        lab.stage(phase)
    observed.clear()
    lab.setup()
    bind()
    assert lab.replay()["qualification"] == "hold"
    assert observed == {"before", "after"}
    archive.unavailable = lab.actor("runner", "open")
    with pytest.raises(c.Hold):
        lab.replay()
    archive.unavailable = None
    archive.substitute = lab.actor("runner", "open")
    with pytest.raises(c.Reject):
        lab.replay()
    archive.substitute = None
    original = lab.auth.verify
    for lane in ["open", "evaluation"]:
        for role in ["rater1", "rater2"]:
            denied = lab.actor(role, lane)
            lab.auth.verify = lambda actor, message, signed, denied=denied: (
                actor != denied and original(actor, message, signed)
            )
            with pytest.raises(c.Reject):
                lab.replay()


@pytest.mark.parametrize("error", ["actor", "missing", "task", "family", "trace", "witness"])
def test_rating_preclaim(c, tmp_path, error):
    lab = Lab(c, tmp_path)
    lab.until(6)
    original = lab.value

    def drift(phase, lane, subject, role, purpose):
        value = original(phase, lane, subject, role, purpose)
        if lane == "open" and purpose == "codebook":
            if error == "task":
                value[0] = hid("other")
            if error == "family":
                value[1] = "other/repo"
            if error == "trace" and role == "rater2":
                value[2]["trace"] = hid("other")
        return value

    lab.value = drift
    lab.prepare(6)
    path = lab.root(6, "open") / "private.json"
    private = decode(path.read_bytes())
    if error == "actor":
        private["envelopes"][1]["actor"] = lab.actor("rater1", "evaluation")
    if error == "missing":
        del private["envelopes"][1]
    if error == "witness":
        lab.lanes["open"].proof = None
    path.write_bytes(encode(private))
    with pytest.raises(c.Hold if error == "witness" else c.Reject):
        lab.stage(6)
    assert (6, "open") not in lab.calls
