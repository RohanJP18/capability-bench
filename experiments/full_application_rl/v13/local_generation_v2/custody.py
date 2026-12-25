"""LG2 custody transactions and cold, in-place verification (R4–R6 and R10–R13).

The coordinator exchanges signed commitments only. Each Operator is an operator-local
interface. Its execute(request) owns physical work. Its independent audit(request,raw,
verify) must replay every domain operation from primary records. The same reducer runs
before sealing and offline. Unknown operations or absent auditors must raise Hold.
Only transport signatures are requested here. No key management, actor simulation or
import of caller-selected code. OS isolation and identity proof remain external.
"""

import base64
import os
import re
import secrets
import shutil
import sqlite3
import stat
import subprocess
import time
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass
from functools import wraps
from pathlib import Path

from ..local_generation.sources import HEX, decode, encode, sha

PHASES = (0, 1, 2, 3, 4, 5, 6, "7a", "7b", 8)
SYSTEM_REGISTRY = Path(
    "C:/Program Files/CapabilityBench/lg2/registry.json"
    if os.name == "nt"
    else "/etc/capability-bench/lg2/registry.json"
)
SSH_KEYGEN = Path(
    "C:/Windows/System32/OpenSSH/ssh-keygen.exe" if os.name == "nt" else "/usr/bin/ssh-keygen"
)
LIMIT = 16 << 20
ZERO = "0" * 64
FILES = {
    "grants.json",
    "roles.json",
    "private.json",
    "ready.json",
    "permit.json",
    "completion.json",
    "evidence.sqlite3",
}


class Hold(LookupError, RuntimeError):
    """No independent authority, unavailable prerequisite or interrupted attempt."""


class Reject(ValueError):
    """Present evidence contradicts the approved protocol."""


def _require(condition):
    if not condition:
        raise Reject("invalid custody evidence")


def _need(condition):
    if not condition:
        raise Hold("custody unavailable")


def _boundary(fn):
    """Keep paths, data, actor IDs and signature tool diagnostics out of public errors."""

    @wraps(fn)
    def checked(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except (
            Hold,
            FileNotFoundError,
            PermissionError,
            TimeoutError,
            InterruptedError,
            subprocess.TimeoutExpired,
        ):
            raise Hold("custody unavailable") from None
        except (
            KeyError,
            IndexError,
            ValueError,
            TypeError,
            AttributeError,
            OverflowError,
            sqlite3.Error,
            RecursionError,
            FileExistsError,
        ):
            raise Reject("invalid custody evidence") from None
        except OSError:
            raise Hold("custody unavailable") from None

    return checked


def key(domain, value):
    return sha(encode(["lg2", domain, value]))


def _copy(x):
    return decode(encode(x))


def _match(x, y):
    _require(encode(x) == encode(y))


def _schema(x, fields):
    _require(type(x) is dict and set(x) == set(fields.split()))


def _id(x):
    _require(type(x) is str and HEX.fullmatch(x))
    return x


def lanes(phase):
    _require(type(phase) in (str, int) and phase in PHASES)
    if phase in (0, 1):
        return ["intake"]
    if phase in ("7a", "7b", 8):
        return ["evaluation"]
    return ["open", "evaluation"]


def _local(path):
    p = Path(path)
    _require(p.is_absolute() and ".." not in p.parts and not p.drive.startswith("\\"))
    for part in (*reversed(p.parents), p):
        _require(not part.is_symlink() and not part.is_junction())
        if part.exists():
            _require(
                not getattr(part.lstat(), "st_file_attributes", 0)
                & stat.FILE_ATTRIBUTE_REPARSE_POINT
            )
    return p


def _file(path, limit):
    path = _local(path)
    s = path.stat()
    _require(stat.S_ISREG(s.st_mode) and s.st_nlink == 1 and s.st_size <= limit)
    return path


def _read(path):
    return decode(_file(path, LIMIT).read_bytes())


def _put(path, value):
    data = encode(value)
    _require(len(data) <= LIMIT)
    with _local(path).open("xb") as f:
        _require(f.write(data) == len(data))
        f.flush()
        os.fsync(f.fileno())


def _directory(path):
    _local(path).mkdir(mode=0o700, parents=True, exist_ok=False)
    if os.name != "nt":
        fd = os.open(path.parent, os.O_DIRECTORY | os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


class OpenSSH:
    """Verify existing detached copies using only an out-of-band public map.

    The operator provisions 'allowed_signers' (one plain principal per key) and
    signatures/<sha256 of exact armor>.sig. The retained file avoids writing a
    scratch file during immutable verification. Verify each map entry against the
    enrolled SHA256 of the binary SSH public blob, before invoking the system tool.
    """

    def __init__(self, root, fingerprints):
        self.root = _local(root)
        self.fingerprints = fingerprints

    @_boundary
    def verify(self, actor, message, signed):
        _id(actor)
        _require(type(message) is bytes and len(message) <= LIMIT)
        _require(
            type(signed) is str
            and len(signed) <= 16384
            and re.fullmatch(
                r"-----BEGIN SSH SIGNATURE-----\r?\n(?:[A-Za-z0-9+/=]+\r?\n)+"
                r"-----END SSH SIGNATURE-----(?:\r?\n)?",
                signed,
            )
        )
        allowed = _file(self.root / "allowed_signers", 1 << 20)
        text = allowed.read_bytes().decode("ascii")
        found = {}
        for line in text.splitlines():
            principal, kind, data = line.split()
            _id(principal)
            _require(
                principal not in found
                and kind
                in {
                    "ssh-ed25519",
                    "ssh-rsa",
                    "ecdsa-sha2-nistp256",
                    "ecdsa-sha2-nistp384",
                    "ecdsa-sha2-nistp521",
                }
            )
            blob = base64.b64decode(data, validate=True)
            _require(blob.startswith(len(kind).to_bytes(4, "big") + kind.encode("ascii")))
            found[principal] = sha(blob)
        _match(found, self.fingerprints)
        _require(actor in found and len(set(found.values())) == len(found))
        raw = signed.encode("ascii")
        sig = _file(self.root / "signatures" / (sha(raw) + ".sig"), 16384)
        _require(sig.read_bytes() == raw)
        _need(SSH_KEYGEN.is_file())
        result = subprocess.run(
            [
                str(SSH_KEYGEN),
                "-Y",
                "verify",
                "-f",
                str(allowed),
                "-I",
                actor,
                "-n",
                "lg2",
                "-s",
                str(sig),
            ],
            input=message,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
            timeout=10,
            env=({"SystemRoot": "C:\\Windows"} if os.name == "nt" else {}),
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        _require(result.returncode == 0)
        return True


class Registry:
    """Independent trust inputs. A command line locator never populates this registry."""

    @_boundary
    def __init__(self, plan, roster, grants, roles, auth):
        self.plan, self.roster, self.grants, self.roles = _copy([plan, roster, grants, roles])
        self.auth = auth
        self.study = _id(plan["study"])
        _schema(plan, "study producer profile catalogue")
        _require(plan["profile"] == "scored" and plan["catalogue"] == key("roster", roster))
        _id(plan["producer"])
        _require(type(roster) is list and len(roster) >= 10)
        self.catalogues = {_id(i): _id(root) for i, root in roster}
        _require(len(self.catalogues) == len(roster) == len(set(self.catalogues.values())))
        _schema(grants, "study producer roster grants")
        _match(
            [grants["study"], grants["producer"], grants["roster"]],
            [self.study, plan["producer"], plan["catalogue"]],
        )
        self.by_role = {}
        self.fingerprints = {}
        last = ""
        for row in grants["grants"]:
            _schema(row, "actor key role view expires scope parents")
            actor, view, role = _id(row["actor"]), row["view"], row["role"]
            _require(
                actor > last
                and (role, view) not in self.by_role
                and type(role) is str
                and role
                and view in ("open", "evaluation", "intake", "control")
            )
            _require(
                row["scope"] == plan["catalogue"]
                and row["parents"] == [plan["producer"], plan["catalogue"]]
            )
            _require((role == "coordinator") == (view == "control"))
            if role in ("intake", "open", "evaluation", "training"):
                _require(view == ("open" if role == "training" else role))
            self.fingerprints[actor] = _id(row["key"])
            self.by_role[role, view] = row
            last = actor
        _require(len(set(self.fingerprints.values())) == len(self.fingerprints))
        self.pin = key("grants", grants)
        self.sources = {"intake": list(self.catalogues), "open": [], "evaluation": []}
        self.validate()
        if roles is None:
            # Initial intake predates placement. All subsequent phases need the signed lock.
            return
        _schema(roles, "study baseline slots pair")
        _require(roles["study"] == self.study and len(roles["slots"]) == 10)
        _id(roles["baseline"])
        ranks = set()
        fresh = {}
        for j, (intake, rank, slot, role, new) in enumerate(roles["slots"], 1):
            _require(
                intake in self.catalogues
                and type(rank) is int
                and rank > 0
                and rank not in ranks
                and type(slot) is int
                and slot == j
            )
            _require(role == ("train" if j <= 5 else "dev" if j <= 8 else "sealed"))
            self.sources["evaluation" if j > 8 else "open"].append(intake)
            ranks.add(rank)
            if new is not None:
                _require(type(new) is int and new > 0 and new not in fresh)
                fresh[new] = intake
            if j > 8:
                _require(new is not None)
        _require(len(set(self.sources["open"] + self.sources["evaluation"])) == 10)
        _require(len(fresh) >= 3 and sorted(fresh) == list(range(1, len(fresh) + 1)))
        _match(roles["pair"], [fresh[1], fresh[2]])
        _match(roles["pair"], self.sources["evaluation"])

    def validate(self):
        _need(callable(getattr(self.auth, "verify", None)) and self.by_role)
        _require(key("grants", self.grants) == self.pin)
        now = int(time.time())
        for row in self.by_role.values():
            _require(type(row["expires"]) is int and row["expires"] > now)

    def actor(self, role, lane):
        grant = self.by_role.get((role, lane))
        _need(grant is not None)
        _require(grant["expires"] > int(time.time()))
        return grant["actor"]

    def check(self, actor, message, sig):
        _require(type(sig) is str and 0 < len(sig) <= 16384)
        _require(self.auth.verify(actor, encode(message), sig) is True)

    def sign(self, kind, body, actor):
        sign = getattr(self.auth, "transport", None)
        _need(callable(sign))
        message = ["lg2", kind, body]
        sig = sign(actor, encode(message))
        self.check(actor, message, sig)
        return {"body": body, "signature": sig}

    def verify(self, kind, packet, actor):
        _schema(packet, "body signature")
        body = packet["body"]
        self.check(actor, ["lg2", kind, body], packet["signature"])
        return body


def _shared(reg, phase, previous, lane, parent):
    return dict(
        study=reg.study,
        phase=phase,
        lane=lane,
        previous=previous,
        local=parent,
        operator=reg.actor(lane, lane),
    )


def _ready(reg, shared, record):
    body = reg.verify("ready", record, shared["operator"])
    _match(body, shared | {k: _id(body[k]) for k in ("projection", "input", "envelopes")})
    return body


def _permit(reg, ready, position):
    body = ready["body"]
    return {k: v for k, v in body.items() if k != "envelopes"} | {
        "ready": key("ready", ready),
        "position": position,
    }


def _completed(reg, permit, record):
    p = permit["body"]
    body = reg.verify("completion", record, p["operator"])
    _match(
        body,
        {k: v for k, v in p.items() if k not in ("position", "ready")}
        | {
            "permit": key("permit", permit),
            "coverage": p["input"],
            "output": _id(body["output"]),
            "ledger": _id(body["ledger"]),
            "status": "complete",
        },
    )
    return body


class Coordinator:
    """One exclusive claim per previous join. Fixed-size transport only."""

    def __init__(self, trust, root):
        self.trust = trust
        self.root = _local(root)

    def claim(self, previous):
        return self.root / key("claim", [self.trust.study, previous])

    def history(self, until=None):
        if until is not None:
            lanes(until)
        reg = self.trust
        reg.validate()
        previous = None
        local = {}
        history = []
        for phase in PHASES:
            if phase == until:
                break
            root = self.claim(previous)
            children = []
            packets = {}
            files = {"join.json"}
            for index, lane in enumerate(lanes(phase)):
                ordered = []
                for kind in ("ready", "permit", "completion"):
                    name = f"{lane}-{kind}.json"
                    files.add(name)
                    ordered.append(_read(root / name))
                ready, permit, completion = ordered
                shared = _shared(reg, phase, previous, lane, local.get(lane))
                _ready(reg, shared, ready)
                _match(
                    reg.verify("permit", permit, reg.actor("coordinator", "control")),
                    _permit(reg, ready, index),
                )
                body = _completed(reg, permit, completion)
                children.append(completion)
                packets[lane] = ordered
                local[lane] = body["output"]
                if phase == 1:
                    for dest in ("open", "evaluation"):
                        local[dest] = key("role projection", [local["intake"], dest])
            _require({p.name for p in root.iterdir()} == files)
            joined = key("join", [reg.study, phase, previous, children])
            _match(_read(root / "join.json"), joined)
            history.append((phase, previous, packets, joined))
            previous = joined
        return previous, local, history

    @_boundary
    def parent(self, phase, lane):
        _require(lane in lanes(phase))
        return self.history(phase)[1].get(lane)


_APPROVALS = {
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


def _catalogue(reg, lane, artifacts, used):
    """Reconstruct the precommitted behavior inventory, including exclusions."""
    subjects = []
    excluded = set()
    salts = set()
    for intake in reg.sources[lane]:
        root = reg.catalogues[intake]
        _need(root in artifacts)
        catalog = artifacts[root]
        _match(key("catalogue", catalog), root)
        used.add(root)
        salt, rows = catalog
        _require(_id(salt) not in salts and type(rows) is list and rows)
        salts.add(salt)
        last = ""
        for item in rows:
            _schema(item, "subject behavior disposition reason routing")
            subject = _id(item["subject"])
            _require(last < subject)
            last = subject
            kind = item["disposition"]
            behavior = item["behavior"]
            if kind == "PROPOSED":
                _require(
                    type(behavior) is list
                    and len(behavior) == 8
                    and behavior[0] == intake
                    and subject == key("behavior", behavior)
                    and item["reason"] is None
                )
                _require(type(item["routing"]) is list and item["routing"])
                for b, source, origin, example, node, issue in item["routing"]:
                    _require(b == subject and source == intake and origin in ("H", "B", "D"))
                    _id(example)
                    _id(node)
                    if origin == "H":
                        _id(issue)
                    else:
                        _require(issue is None)
            else:
                _require(
                    kind in ("EXCLUDED", "EMPTY")
                    and type(item["reason"]) is str
                    and item["reason"].strip()
                    and item["routing"] == []
                )
                if kind == "EMPTY":
                    _require(len(rows) == 1 and behavior is None)
                excluded.add(subject)
            subjects.append(subject)
    return subjects, excluded


def _scope(reg, shared, prior, artifacts, used):
    p, lane = shared["phase"], shared["lane"]
    if p == 2:
        return _catalogue(reg, lane, artifacts, used)
    if p in (0, 1):
        return reg.sources[lane], set()
    _need(prior is not None)
    if p in ("7a", "7b", 8):
        return [key("universe", [shared["previous"], shared["local"]])], set()
    subjects = []
    retired = set()
    for subject, status, _, successors in prior["records"]:
        if status == "accepted":
            subjects.extend(successors)
        else:
            retired.add(subject)
            subjects.append(subject)
    return subjects, retired


def _duties(p, lane, retired, placement):
    if retired:
        return [("curator" if p == 2 else lane, "disposition")]
    rules = _APPROVALS[p].copy()
    if p == 6:
        if placement == "train":
            rules.append(("training", "projection"))
        rules.append((lane, "input"))
    return rules


def _authorize(reg, shared, directory, prior):
    phase, lane = shared["phase"], shared["lane"]
    roles = reg.roles if phase != 0 else dict(study=reg.study, baseline=None, slots=[], pair=[])
    _need(roles is not None)
    _match(_read(directory / "roles.json"), roles)
    _match(_read(directory / "grants.json"), reg.grants)
    private = _read(directory / "private.json")
    _schema(private, "study phase previous roles grants envelopes artifacts")
    items = private["envelopes"]
    artifacts = private["artifacts"]
    _require(type(items) is list and type(artifacts) is dict)
    _match(
        private,
        dict(
            study=reg.study,
            phase=phase,
            previous=shared["previous"],
            roles=key("roles", roles),
            grants=reg.pin,
            envelopes=items,
            artifacts=artifacts,
        ),
    )
    used = set()
    subjects, retired = _scope(reg, shared, prior["output"] if prior else None, artifacts, used)
    _require(subjects and len(set(subjects)) == len(subjects))
    placement = {}
    routes = {}
    if phase == 2:
        for intake, _, _, role, _ in roles["slots"]:
            if intake in reg.sources[lane]:
                for row in artifacts[reg.catalogues[intake]][1]:
                    placement[row["subject"]] = role
                    routes[row["subject"]] = row
    elif phase in (3, 4, 5, 6):
        for subject, status, _, successors in prior["output"]["records"]:
            for child in successors if status == "accepted" else [subject]:
                placement[child] = prior["request"]["placement"][subject]
    index = 0
    approved = []
    for subject in subjects:
        parents = [i for i in (shared["previous"], shared["local"]) if i is not None]
        for role, purpose in _duties(phase, lane, subject in retired, placement.get(subject)):
            _require(index < len(items))
            env = items[index]
            index += 1
            _schema(env, "actor subject purpose evidence parents seq signature")
            actor = reg.actor(role, lane)
            evidence = _id(env["evidence"])
            _match(
                env,
                dict(
                    actor=actor,
                    subject=subject,
                    purpose=purpose,
                    evidence=evidence,
                    parents=parents,
                    seq=index,
                    signature=env["signature"],
                ),
            )
            _need(evidence in artifacts)
            payload = artifacts[evidence]
            _require(evidence == key(purpose, payload))
            reg.check(
                actor,
                [
                    reg.study,
                    phase,
                    lane,
                    shared["previous"],
                    shared["local"],
                    subject,
                    role,
                    purpose,
                    evidence,
                    parents,
                    index,
                ],
                env["signature"],
            )
            used.add(evidence)
            approved.append([subject, role, purpose, payload, actor])
            parents = [*parents, key("envelope", env)]
    _require(index == len(items) and used == set(artifacts))
    if phase == 6 and lane == "open":
        projections = {s: v for s, r, p, v, _ in approved if r == "training" and p == "projection"}
        for subject, _, purpose, bundle, _ in approved:
            if purpose != "input":
                continue
            _match([bundle["task"], bundle["role"]], [subject, placement[subject]])
            if placement[subject] == "train":
                projection = projections[subject]
                _match(key("projection", projection), bundle["projection"])
                _require(
                    len(projection) == 12 and projection[0] == subject and projection[8] == "train"
                )
    return dict(
        placement=placement,
        routes=routes,
        subjects=subjects,
        retired=sorted(retired),
        approved=approved,
        envelopes=items,
        private=key("private", private),
        catalogue=reg.plan["catalogue"],
        roles=private["roles"],
        producer=reg.plan["producer"],
    )


@dataclass(frozen=True)
class Auditor:
    """Independent local bindings, provisioned outside the study.

    preflight(entry, verify) -> ordered [subject,role,purpose,payload] rows
    independently derived from catalogue and local parent evidence.
    replay(request, raw, verify) -> terminal disposition for every subject.
    proof(actor, canonical_bytes) -> retained detached signature for a subordinate
    physical observation or underlying bootstrap, projection or codebook receipt.
    proof.native(raw) resolves the two physical F3 records, proof.ancestry(family)
    the enrolled source snapshots. Returned bytes need independent verification.
    No signing occurs at any of these interfaces.
    """

    preflight: Callable
    replay: Callable
    proof: Callable | None = None


_SUPPORT = {
    ("coordinator", "registration"): "control",
    ("coordinator", "placement"): "control",
    ("curator", "bootstrap"): "intake",
    ("reviewer", "bootstrap"): "intake",
    ("intake", "baseline"): "intake",
    ("intake", "inventory"): "intake",
    ("curator", "codebook"): None,
    ("runner", "physical"): None,
    ("evaluation", "inventory"): "evaluation",
    ("evaluation", "prompt"): "evaluation",
    ("evaluation", "detector"): "evaluation",
    ("evaluation", "cohort"): "evaluation",
    ("evaluation", "unsupported"): "evaluation",
    ("evaluation", "abstention"): "evaluation",
}


def _attest(reg, proof, view, role, purpose, value):
    _need(callable(proof))
    actor = reg.actor(role, view)
    message = [
        "lg2",
        "observation",
        reg.study,
        reg.plan["producer"],
        reg.pin,
        view,
        role,
        purpose,
        key(purpose, value),
    ]
    signed = proof(actor, encode(message))
    _need(signed is not None)
    reg.check(actor, message, signed)
    return actor


def _authorized(reg, lane, phase, history):
    """Only post-6 evaluation receives these capabilities. The original signed
    receipt, copy and salt are carried in local replay memory, never from argv."""
    if lane != "evaluation" or phase not in ("7a", "7b", 8):
        return {}
    previous = [row for row in history if row["request"]["phase"] == 6]
    _need(len(previous) == 1 and "authority" in previous[0])
    stage6 = previous[0]
    copy, signed = stage6["authority"]
    receipt = reg.verify("completion", signed, reg.actor("open", "open"))
    _match(
        [receipt["study"], receipt["operator"], receipt["status"]],
        [reg.study, reg.actor("open", "open"), "complete"],
    )
    _match(receipt["previous"], stage6["request"]["previous"])
    transfer = _transfer(reg, copy, receipt)
    _match(transfer, stage6["request"]["transfer"])
    data = transfer["bundle"]
    tasks = {b["task"]: b for b in data["bundles"]}
    _require(set(tasks) <= set(data["subjects"]))
    _require(not set(tasks).intersection(stage6["request"]["subjects"]))
    return tasks


@_boundary
def _ordinary_view(reg, bundle):
    """No generic cross-lane lookups. Derive every permitted byte string from
    exactly one signed execution bundle, without accessing the open store."""
    from .verification import registrations

    _bundles(reg.study, reg.plan["producer"], [bundle])
    task = bundle["task"]
    placements = {s[0]: s[3] for s in reg.roles["slots"]}
    _require(placements.get(bundle["approval"]) == bundle["role"])
    ordinary = decode(bytes.fromhex(bundle["controls"]))
    _require(
        type(ordinary) is dict and ordinary["task"] == task and ordinary["status"] == "ordinary"
    )
    lock = ordinary["lock"]
    _match(
        [lock[k] for k in ("task", "role", "producer", "source")],
        [task, bundle["role"], reg.plan["producer"], bundle["approval"]],
    )
    records = registrations(lock, ordinary["variants"], ordinary["sealed"])
    _require(len(ordinary["grades"]) == 2 * len(ordinary["variants"]))
    actors = [reg.actor(role, "open") for role, _, _ in records]
    _match(ordinary["actors"], actors)
    records.append(("grader", "ordinary", ordinary))
    for raw in ordinary["grades"]:
        request = raw["request"]
        _match(
            [request[k] for k in ("task", "purpose", "source", "producer", "role", "control")],
            [task, "ordinary", lock["source"], lock["producer"], lock["role"], ordinary["control"]],
        )
        _match(raw["actor"], reg.actor("runner", "open"))
        records.append(("runner", "physical", raw))
    return {(role, purpose, encode(value)) for role, purpose, value in records}


_RATING_ROLES = {("rater1", "codebook"), ("rater2", "codebook"), ("runner", "witnesses")}


def _ratings(reg, lane, request, *, authenticate=None):
    """Project the two original signed envelopes to exact payload commitments.

    Only called on locally verified stage-six records. The execution witness is
    a subordinate runner observation, never a signature inferred from a rating.
    """
    _require(request["phase"] == 6 and request["lane"] == lane)
    subjects = set(request["subjects"]) - set(request["retired"])
    ratings = {}
    projections = {}
    for task, role, purpose, value, actor in request["approved"]:
        if (role, purpose) == ("training", "projection"):
            projections[task] = value[1]
        if role not in ("rater1", "rater2"):
            continue
        _require(task in subjects and purpose == "codebook" and actor == reg.actor(role, lane))
        _require(type(value) is list and len(value) == 3 and value[0] == task)
        _require(type(value[1]) is str and value[1])
        pair = ratings.setdefault(task, {})
        _require(role not in pair)
        pair[role] = value
    _require(set(ratings) == subjects)
    scope = set()
    for task, pair in ratings.items():
        _require(set(pair) == {"rater1", "rater2"})
        _match(pair["rater1"], pair["rater2"])
        _, family, rating = pair["rater1"]
        if request["placement"][task] == "train":
            _match(family, projections[task])
        _schema(rating, "canonical distinguish trace capabilities stateful feature")
        _id(rating["trace"])
        _id(rating["distinguish"])
        triple = rating["canonical"]
        _require(type(triple) is list and len(triple) == 3)
        witness = [task, key("mechanism", [_id(item) for item in triple]), rating]
        if authenticate is not None:
            _attest(reg, authenticate, lane, "runner", "witnesses", witness)
        for role, payload in pair.items():
            scope.add((task, role, "codebook", sha(encode(payload))))
        scope.add((task, "runner", "witnesses", sha(encode(witness))))
    return frozenset(scope)


def _rating_binding(reg, receipt, request):
    """An in-process exact-match capability derived inside the open operator.

    Only the immutable proof fingerprints, subjects and receipt ID are captured.
    No store, signature, ordinal, signing capability or private rating is shared.
    """
    authorized = _ratings(reg, "open", request)
    subjects = frozenset(task for task, *_ in authorized)
    completion = key("completion", receipt)

    def contains(fingerprint):
        return fingerprint in authorized

    def resolve(receipt_id, tasks):
        _require(receipt_id == completion and tasks == subjects)
        return contains

    return resolve


def _lookup(reg, lane, entry, history, proof, rating_scope=None):
    """Replay adapter for intake and verification. No signing capability."""
    proofs = {}
    approved = [item for e in history for item in e["request"]["approved"]]
    approved.extend(entry["approved"])
    for _, role, purpose, value, actor in approved:
        identity = (role, purpose, encode(value))
        _require(proofs.setdefault(identity, actor) == actor)
    imported = _authorized(reg, lane, entry.get("phase"), history)
    local = frozenset()
    for request in [row["request"] for row in history] + [entry]:
        if request.get("phase") == 6:
            if request is entry:
                _need(callable(proof))
            local = _ratings(reg, lane, request, authenticate=proof if request is entry else None)
    transferred = None
    if imported:
        _need(callable(rating_scope))
        (signed,) = [row["authority"][1] for row in history if row["request"]["phase"] == 6]
        transferred = rating_scope(key("completion", signed), frozenset(imported))
        _need(callable(transferred))

    def native(raw, view, authenticate):
        _need(callable(getattr(proof, "native", None)))
        _require(authenticate("runner", "physical", encode(raw)) == reg.actor("runner", view))
        _require(raw.get("actor") == reg.actor("runner", view))
        receipts = proof.native(_copy(raw))
        _need(receipts is not None)
        _require(type(receipts) is list and len(receipts) == 2)
        for record, (nonce, _) in zip(receipts, raw["native"], strict=True):
            _schema(record, "request request_id data wall")
            q = record["request"]
            _match(record["request_id"], key("native", q))
            _match(
                [q["study"], q["producer"], q["nonce"], q["source"], q["tree"]],
                [
                    reg.study,
                    reg.plan["producer"],
                    nonce,
                    raw["request"]["source"],
                    raw["request"]["tree"],
                ],
            )
            _attest(reg, proof, view, "runner", "physical", [key("physical", raw), record])
        return _copy(receipts)

    def ancestry(family):
        from . import intake

        _need(callable(getattr(proof, "ancestry", None)))
        rows = proof.ancestry(family)
        _need(rows)
        _require(type(rows) is list and type(family) is str)
        grants = {}
        for b in imported.values():
            _match(grants.setdefault(b["approval"], b["ancestry"]), b["ancestry"])
        for source in rows:
            _require(isinstance(source, intake.Source))
            _require(source.id in reg.sources[lane] or source.id in grants)
            if source.id in grants:
                _match(encode(source.ancestry).hex(), grants[source.id])
            _require(set(intake.revisions([source])) == {family})
        ids = [s.id for s in rows]
        _require(len(ids) == len(set(ids)))
        _attest(reg, proof, "intake", "intake", "inventory", [family, ids])
        return rows

    def for_task(task):
        _id(task)
        external = task in imported
        view = "open" if external else lane
        allowed = None

        def scoped(role, purpose, payload):
            nonlocal allowed
            _require(type(payload) is bytes)
            if (role, purpose) in _RATING_ROLES:
                fingerprint = (task, role, purpose, sha(payload))
                _require(transferred(fingerprint) is True if external else fingerprint in local)
                if purpose == "witnesses":
                    return _attest(reg, proof, view, role, purpose, decode(payload))
                # Both original rater signatures were checked by _authorize.
                return reg.actor(role, view)
            if not external:
                return verify(role, purpose, payload)
            if allowed is None:
                allowed = _ordinary_view(reg, imported[task])
            _require((role, purpose, payload) in allowed)
            return _attest(reg, proof, "open", role, purpose, decode(payload))

        scoped.native = lambda raw: native(raw, view, scoped)
        return scoped

    def verify(role, purpose, payload):
        _require(type(payload) is bytes)
        actor = proofs.get((role, purpose, payload))
        if actor is not None:
            return actor
        if (role, purpose) == ("training", "projection"):
            _need(imported)
            row = decode(payload)
            _require(type(row) is list and len(row) == 12 and row[8] == "train")
            bundle = imported.get(row[0])
            _require(bundle is not None and bundle["role"] == "train")
            _match(bundle["projection"], key("projection", row))
            _match(row[10], key("bundle", decode(bytes.fromhex(bundle["controls"]))))
            return _attest(reg, proof, "open", role, purpose, row)
        _need((role, purpose) in _SUPPORT)
        view = _SUPPORT[role, purpose] or lane
        _require(view == lane or (view == "control" and lane == "intake"))
        value = decode(payload)
        if (role, purpose) == ("runner", "physical"):
            _require(value.get("actor") == reg.actor(role, view))
        return _attest(reg, proof, view, role, purpose, value)

    verify.ancestry = ancestry
    verify.native = lambda raw: native(raw, lane, verify)
    verify.for_task = for_task
    verify.history = _copy([{k: v for k, v in row.items() if k != "authority"} for row in history])
    return verify


_SALTS = ("scope", "envelopes", "projection", "output", "ledger")


def _commitments(shared, entry, salts):
    _require(set(salts) == set(_SALTS) and len({_id(v) for v in salts.values()}) == len(_SALTS))
    return shared | dict(
        projection=key("projection", [salts["projection"], entry["roles"], shared["lane"]]),
        input=key("scope", [salts["scope"], entry["subjects"]]),
        envelopes=key("envelopes", [salts["envelopes"], entry["private"], entry["envelopes"]]),
    )


_BUNDLE_FIELDS = (
    "source license suite starter tests probes grader oracle expected panel controls "
    "recipe runtime ancestry"
)


def _bundles(study, producer, bundles):
    _need(type(bundles) is list and bundles)
    tasks = set()
    for b in bundles:
        _schema(
            b,
            "study producer task role expires purposes modes approval projection " + _BUNDLE_FIELDS,
        )
        _require(b["study"] == study and b["producer"] == producer)
        _require(type(b["expires"]) is int and b["expires"] > int(time.time()))
        _require(b["role"] in ("train", "dev") and _id(b["task"]) not in tasks)
        tasks.add(b["task"])
        _id(b["approval"])
        _id(b["projection"])
        _match(b["purposes"], ["original", "selected"])
        _match(b["modes"], ["primary", "comparison"])
        for field in _BUNDLE_FIELDS.split():
            _require(b[field] and bytes.fromhex(b[field]).hex() == b[field])


def _result(request, result):
    """A disposition must survive every subsequent phase, including attrition."""
    p, lane = request["phase"], request["lane"]
    fields = "records"
    if p == 6 and lane == "open":
        fields += " transfer"
    if p == 8:
        fields += " counts checks"
    _schema(result, fields)
    used = []
    seen = set()
    retained = set(request["retired"])
    for subject, status, reason, children in result["records"]:
        used.append(_id(subject))
        if status == "accepted":
            _require(
                subject not in retained and reason is None and type(children) is list and children
            )
            if p != 2:
                _match(children, [subject])
            for child in children:
                _require(_id(child) not in seen and child not in retained)
                seen.add(child)
        else:
            _require(
                status in ("rejected", "excluded", "quarantine", "retired")
                and type(reason) is str
                and reason.strip()
                and children == []
            )
    _match(used, request["subjects"])
    if p == 6 and lane == "open":
        transfer = result["transfer"]
        _schema(transfer, "subjects bundles purposes modes")
        _match(transfer["subjects"], request["subjects"])
        _match(transfer["purposes"], ["original", "selected"])
        _match(transfer["modes"], ["primary", "comparison"])
        # Export only the exact pre-authorized bytes in subject order.
        material = [
            value
            for _, role, purpose, value, _ in request["approved"]
            if role == "open" and purpose == "input"
        ]
        _match(transfer["bundles"], material)
        _bundles(request["study"], request["producer"], material)
        _match([b["task"] for b in material], [s for s in request["subjects"] if s not in retained])
    if p == 8:
        _require(_shape(result["counts"], result["checks"]))
    return used


def _insert(db, seq, kind, job, body, prev):
    raw = encode(body)
    _require(len(raw) <= LIMIT)
    tip = key("event", [prev, seq, kind, job, body])
    with db:
        db.execute("INSERT INTO events VALUES(?,?,?,?,?)", (seq, kind, job, raw.decode(), tip))
    return tip


def _record(db_path, intent, execute, reducer):
    _need(callable(execute) and callable(reducer))
    _need(shutil.disk_usage(db_path.parent).free >= (1 << 30) + 2 * LIMIT + (1 << 20))
    # Exclusive permit consumption. An uncertain child leaves its durable intent in place.
    with db_path.open("xb"):
        pass
    with closing(sqlite3.connect(db_path)) as db:
        _require(db.execute("PRAGMA journal_mode=WAL").fetchone() == ("wal",))
        db.execute("PRAGMA synchronous=FULL")
        db.execute(
            "CREATE TABLE events(seq INTEGER PRIMARY KEY,kind TEXT,job TEXT,"
            "body TEXT,hash TEXT UNIQUE,UNIQUE(kind,job))"
        )
        job = key("job", intent)
        tip = _insert(db, 1, "intent", job, intent, ZERO)
        request = intent["request"]
        raw = execute(_copy(request))
        _need(type(raw) is dict and raw)
        output = reducer(request, raw)
        terminal = {"raw": raw, "output": output}
        _insert(db, 2, "result", job, terminal, tip)
        _require(db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0] == 0)
        _require(db.execute("PRAGMA integrity_check").fetchall() == [("ok",)])
    return output


def _records(path):
    # Read the exact signed bytes. Never recover or create a WAL during cold verification.
    path = _file(path, 2 * LIMIT + (1 << 20))
    _need(not any(Path(str(path) + ext).exists() for ext in ("-wal", "-shm", "-journal")))
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        _require(db.execute("PRAGMA integrity_check").fetchall() == [("ok",)])
        rows = db.execute(
            "SELECT seq,kind,job,body,hash FROM events ORDER BY seq LIMIT 3"
        ).fetchall()
    _need(len(rows) >= 2)
    _require(len(rows) == 2)
    tip = ZERO
    events = []
    for n, (seq, kind, job, text, actual) in enumerate(rows, 1):
        _require(n == seq and kind == ("intent" if n == 1 else "result"))
        body = decode(text.encode())
        _require(job == key("job", events[0] if events else body))
        tip = key("event", [tip, seq, kind, job, body])
        _require(tip == actual)
        events.append(body)
    return events


def _finish(permit, output, salts, path):
    p = permit["body"]
    consumed = [row[0] for row in output["records"]]
    coverage = key("scope", [salts["scope"], consumed])
    _match(coverage, p["input"])
    return {k: v for k, v in p.items() if k not in ("ready", "position")} | dict(
        status="complete",
        permit=key("permit", permit),
        coverage=coverage,
        output=key("output", [salts["output"], output]),
        ledger=key(
            "ledger", [salts["ledger"], sha(_file(path, 2 * LIMIT + (1 << 20)).read_bytes())]
        ),
    )


def _transfer(reg, copy, receipt):
    _schema(copy, "data salt")
    _require(receipt["lane"] == "open" and receipt["phase"] == 6)
    _match(key("output", [_id(copy["salt"]), copy["data"]]), receipt["output"])
    data = copy["data"]["transfer"]
    _match(data["subjects"], [row[0] for row in copy["data"]["records"]])
    _require(len(set(data["subjects"])) == len(data["subjects"]))
    _bundles(reg.study, reg.plan["producer"], data["bundles"])
    _match(data["purposes"], ["original", "selected"])
    _match(data["modes"], ["primary", "comparison"])
    reg.actor("training", "open")
    reg.actor("evaluation", "evaluation")
    return {"source": receipt["output"], "bundle": data}


def _lane_joins(joins, lane):
    """A local operator gets its own transport plus strictly permitted projections."""
    records = []
    for p, previous, packets, joined in joins:
        local = {}
        if lane in packets:
            local[lane] = packets[lane]
        if p == 1 and lane != "intake":
            local["placement"] = key(
                "role projection", [packets["intake"][2]["body"]["output"], lane]
            )
        if p == 6 and lane == "evaluation":
            # The one-way transfer allows the signed open receipt, never the permit.
            local["transfer"] = packets["open"][2]
        records.append((p, previous, _copy(local), joined))
    return records


class Operator:
    """Private lane endpoint. Never hand an Operator's local files to the coordinator.

    A replay auditor gets only its own lane's signed history. Physical receipts, rule
    execution, projected graph and assignment proofs are checked by the same pinned
    domain auditor on execution and cold replay. Any unsupported operation must hold.
    """

    def __init__(self, trust, lane, root, audit, execute=None):
        self.reg = trust
        self.lane = lane
        self.root = _local(root)
        self.audit = audit.replay if isinstance(audit, Auditor) else audit
        self.preflight = getattr(audit, "preflight", None)
        self.proof = getattr(audit, "proof", None)
        self.execute = execute
        self._pending = None
        self._import = None
        self._rating_scope = None

    def _path(self, p):
        _require(self.lane in lanes(p))
        return _local(self.root / str(p) / self.lane)

    def _reduce(self, request, raw, history):
        _need(callable(self.audit) and type(raw) is dict and raw)
        # Only the independent auditor receives past private evidence and verification.
        verifier = _lookup(self.reg, self.lane, request, history, self.proof, self._rating_scope)
        try:
            output = self.audit(_copy(request), _copy(raw), verifier)
        except LookupError:
            raise Hold("domain evidence unavailable") from None
        _need(output is not None)
        _result(request, output)
        return _copy(output)

    def _context(self, phase, previous, local, history):
        shared = _shared(self.reg, phase, previous, self.lane, local)
        prior = history[-1] if history else None
        entry = _authorize(self.reg, shared, self._path(phase), prior)
        _need(callable(self.preflight))
        verifier = _lookup(
            self.reg, self.lane, shared | entry, history, self.proof, self._rating_scope
        )
        transfer = self._prior_transfer(phase, local, history)
        try:
            planned = self.preflight(_copy(shared | entry | {"transfer": transfer}), verifier)
        except LookupError:
            raise Hold("missing preclaim evidence") from None
        _need(planned is not None)
        _match([row[:4] for row in entry["approved"]], planned)
        if phase == 6 and self.lane == "open":
            material = [
                value
                for _, role, purpose, value, _ in entry["approved"]
                if role == "open" and purpose == "input"
            ]
            _bundles(self.reg.study, self.reg.plan["producer"], material)
        return shared, entry

    def _prior_transfer(self, phase, local, history):
        if phase not in ("7a", "7b", 8):
            return None
        transfer = history[-1]["request"]["transfer"]
        _need(transfer is not None)
        if phase == "7a":
            _require(history[-1]["request"]["phase"] == 6)
            return transfer | {"roots": [transfer["source"], local]}
        return transfer

    def _request(self, shared, entry, permit, nonce, transfer, history):
        _require(type(nonce) is str and re.fullmatch("[0-9a-f]{32}", nonce))
        p = shared["phase"]
        required = p == 6 and self.lane == "evaluation"
        _require((transfer is not None) == required)
        if not required:
            transfer = self._prior_transfer(p, shared["local"], history)
        return shared | entry | dict(permit=key("permit", permit), nonce=nonce, transfer=transfer)

    def _replay(self, joins):
        history = []
        salts_seen = set()
        nonces = set()
        local = None
        for p, previous, packets, _ in joins:
            if self.lane not in packets:
                if p == 1:
                    local = packets["placement"]
                continue
            root = self._path(p)
            names = {x.name for x in root.iterdir()}
            _require(names <= FILES)
            _need(names == FILES)
            ready, permit, completion = packets[self.lane]
            for kind, record in zip(
                ("ready", "permit", "completion"), packets[self.lane], strict=True
            ):
                _match(_read(root / (kind + ".json")), record)
            shared, entry = self._context(p, previous, local, history)
            path = root / "evidence.sqlite3"
            intent, terminal = _records(path)
            _schema(intent, "salts request imported")
            _schema(terminal, "raw output")
            salts = intent["salts"]
            _match(_commitments(shared, entry, salts), ready["body"])
            _require(not salts_seen.intersection(salts.values()))
            salts_seen.update(salts.values())
            imported = intent["imported"]
            transfer = None
            if p == 6 and self.lane == "evaluation":
                _need(imported is not None)
                receipt = self.reg.verify(
                    "completion", packets["transfer"], self.reg.actor("open", "open")
                )
                transfer = _transfer(self.reg, imported, receipt)
            else:
                _require(imported is None)
            nonce = intent["request"]["nonce"]
            _require(nonce not in nonces)
            nonces.add(nonce)
            request = self._request(shared, entry, permit, nonce, transfer, history)
            _match(intent["request"], request)
            _match(_finish(permit, terminal["output"], salts, path), completion["body"])
            output = self._reduce(request, terminal["raw"], history)
            _match(output, terminal["output"])
            history.append(dict(request=request, raw=terminal["raw"], output=output))
            if imported is not None:
                history[-1]["authority"] = (imported, packets["transfer"])
            local = completion["body"]["output"]
        return history

    def ready(self, phase, previous, parent, joins):
        _need(callable(self.audit) and callable(self.execute))
        root = self._path(phase)
        _require({p.name for p in root.iterdir()} <= {"private.json", "grants.json", "roles.json"})
        history = self._replay(joins)
        shared, entry = self._context(phase, previous, parent, history)
        salts = {name: secrets.token_hex(32) for name in _SALTS}
        ready = self.reg.sign("ready", _commitments(shared, entry, salts), shared["operator"])
        self._pending = ready, salts, joins
        return ready

    def consume(self, phase, permit):
        _need(self._pending is not None)
        ready, salts, joins = self._pending
        self._pending = None
        self.reg.validate()
        body = self.reg.verify("permit", permit, self.reg.actor("coordinator", "control"))
        _match(body, _permit(self.reg, ready, lanes(phase).index(self.lane)))
        # Ready can precede permit by an entire sibling execution. Reread parents.
        history = self._replay(joins)
        root = self._path(phase)
        shared, entry = self._context(phase, body["previous"], body["local"], history)
        _match(_commitments(shared, entry, salts), ready["body"])
        _put(root / "ready.json", ready)
        _put(root / "permit.json", permit)
        transfer = None
        imported = None
        if phase == 6 and self.lane == "evaluation":
            _need(self._import is not None)
            imported, transfer = self._import
            self._import = None
        request = self._request(shared, entry, permit, secrets.token_hex(16), transfer, history)
        intent = dict(salts=salts, request=request, imported=imported)
        path = root / "evidence.sqlite3"
        output = _record(path, intent, self.execute, lambda r, raw: self._reduce(r, raw, history))
        completion = self.reg.sign(
            "completion", _finish(permit, output, salts, path), shared["operator"]
        )
        _put(root / "completion.json", completion)
        return completion

    def _receive_ratings(self, resolve):
        _require(self.lane == "evaluation" and callable(resolve))
        self._rating_scope = resolve

    def send(self, receive, receipt, *, bind):
        _require(self.lane == "open")
        body = self.reg.verify("completion", receipt, self.reg.actor("open", "open"))
        _require(body["phase"] == 6 and self._path(6).is_dir())
        path = self._path(6) / "evidence.sqlite3"
        intent, terminal = _records(path)
        _match(
            body,
            _finish(_read(path.parent / "permit.json"), terminal["output"], intent["salts"], path),
        )
        copy = dict(data=terminal["output"], salt=intent["salts"]["output"])
        receive(copy, receipt)
        bind(_rating_binding(self.reg, receipt, intent["request"]))

    def receive(self, copy, receipt):
        _require(self.lane == "evaluation" and self._import is None)
        body = self.reg.verify("completion", receipt, self.reg.actor("open", "open"))
        _need(self._pending is not None)
        ready = self._pending[0]["body"]
        _require(ready["phase"] == 6 and ready["previous"] == body["previous"])
        self._import = copy, _transfer(self.reg, copy, body)

    def inspect(self, joins, *, seal=False, bind=None):
        """In-place audit. Summary remains with evaluation after the stage 8 join."""
        history = self._replay(joins)
        if bind is not None:
            _require(self.lane == "open")
            (receipt,) = [packets["open"][2] for p, _, packets, _ in joins if p == 6]
            bind(_rating_binding(self.reg, receipt, history[-1]["request"]))
        if self.lane != "evaluation":
            return None
        final = history[-1]["output"]
        # Even a correctly signed tally cannot draw from more subjects than actually
        # entered the two stage 6 ledgers. Rejected subjects remain in attrition.
        (stage6,) = [event for event in history if event["request"]["phase"] == 6]
        local = stage6["request"]
        imported = local["transfer"]["bundle"]
        tasks = local["subjects"] + imported["subjects"]
        _require(len(set(tasks)) == len(tasks))
        training = sum(item["role"] == "train" for item in imported["bundles"])
        development = len(imported["bundles"]) - training
        sealed = sum(row[1] == "accepted" for row in stage6["output"]["records"])
        counts = final["counts"]
        passed = (
            counts["assigned"] <= len(tasks)
            and counts["primary_original_queries"] <= sealed + training + development
            and counts["comparison_original_queries"] <= training
            and training >= 90
            and development >= 30
            and sealed >= 30
            and eligible(counts, final["checks"])
        )
        summary = dict(
            study=self.reg.study,
            producer=self.reg.plan["producer"],
            stage8=joins[-1][3],
            counts=final["counts"],
            checks=final["checks"],
            qualification="pending" if passed else "hold",
            production=False,
        )
        path = self.root / "aggregate.json"
        actors = [
            self.reg.actor(role, "evaluation") for role in ("evaluation", "auditor1", "auditor2")
        ]
        if seal:
            _put(path, [self.reg.sign("aggregate", summary, actor) for actor in actors])
        records = _read(path)
        _require(type(records) is list and len(records) == len(actors))
        for record, actor in zip(records, actors, strict=True):
            _match(self.reg.verify("aggregate", record, actor), summary)
        return summary


def _disjoint(coordinator, operators):
    roots = [coordinator.root]
    for lane, operator in operators.items():
        _require(operator.lane == lane)
        _match(operator.reg.plan, coordinator.trust.plan)
        _match(operator.reg.roles, coordinator.trust.roles)
        _match(operator.reg.pin, coordinator.trust.pin)
        p = _local(operator.root)
        _require(all(not (p.is_relative_to(r) or r.is_relative_to(p)) for r in roots))
        roots.append(p)


@_boundary
def stage(plan, phase, previous, envelopes, custody, grants_lock):
    """R10 transaction. 'envelopes' maps exactly the required lanes to their local
    operators. External actors pre-place the immutable grants, roles and private
    envelope files. The coordinator is never given those private documents.
    """
    order = lanes(phase)
    reg = custody.trust
    _match(plan, reg.plan)
    _match(grants_lock, reg.pin)
    _require(type(envelopes) is dict and set(envelopes) == set(order))
    _disjoint(custody, envelopes)
    latest, parents, joins = custody.history(phase)
    _match(previous, latest)
    reg.actor("coordinator", "control")
    _need(callable(getattr(reg.auth, "transport", None)))
    if phase == 8:
        for role in ("auditor1", "auditor2"):
            reg.actor(role, "evaluation")
    claim = custody.claim(previous)
    _require(not _local(claim).exists())
    approved = {}
    for lane in order:
        ready = envelopes[lane].ready(phase, previous, parents.get(lane), _lane_joins(joins, lane))
        _ready(reg, _shared(reg, phase, previous, lane, parents.get(lane)), ready)
        approved[lane] = ready
    reg.validate()
    # No retry path from here. A missing join permanently consumes this predecessor.
    _directory(claim)
    for lane in order:
        _put(claim / (lane + "-ready.json"), approved[lane])
    children = []
    for position, lane in enumerate(order):
        reg.validate()
        actor = reg.actor("coordinator", "control")
        permit = reg.sign("permit", _permit(reg, approved[lane], position), actor)
        _put(claim / (lane + "-permit.json"), permit)
        completion = envelopes[lane].consume(phase, permit)
        _completed(reg, permit, completion)
        _put(claim / (lane + "-completion.json"), completion)
        children.append(completion)
        if phase == 6 and lane == "open":
            evaluation = envelopes["evaluation"]
            envelopes["open"].send(evaluation.receive, completion, bind=evaluation._receive_ratings)
    joined = key("join", [reg.study, phase, previous, children])
    _put(claim / "join.json", joined)
    if phase == 8:
        envelopes["evaluation"].inspect(_lane_joins(custody.history()[2], "evaluation"), seal=True)
    return joined


@_boundary
def replay(custody, operators, lock):
    """For final owner/auditors only. Reverify complete, ordered raw child histories."""
    _require(set(operators) == {"intake", "open", "evaluation"})
    _disjoint(custody, operators)
    latest, _, joins = custody.history()
    _match(_id(lock), latest)
    _require(
        {p.name for p in custody.root.iterdir()}
        == {custody.claim(prev).name for _, prev, _, _ in joins}
    )
    for lane in ("intake", "open", "evaluation"):
        operator = operators[lane]
        names = {str(p) for p in PHASES if lane in lanes(p)}
        if lane == "evaluation":
            names.add("aggregate.json")
        actual = {p.name for p in operator.root.iterdir()}
        _require(actual <= names)
        _need(actual == names)
        for p in PHASES:
            if lane in lanes(p):
                _require([f.name for f in (operator.root / str(p)).iterdir()] == [lane])
        bind = operators["evaluation"]._receive_ratings if lane == "open" else None
        summary = operator.inspect(_lane_joins(joins, lane), bind=bind)
    return summary


_COUNTS = set(
    "starters H B D stateful feature mechanisms effective_numerator effective_denominator "
    "novel capabilities assigned rejected resolved survivors references alternates "
    "valid_rejections nop_passes primary_original_solves primary_original_queries "
    "comparison_original_solves comparison_original_queries primary_selected_solves "
    "primary_selected_queries comparison_selected_solves comparison_selected_queries".split()
)


def _shape(c, checks):
    return (
        type(c) is dict
        and set(c) == _COUNTS
        and all(type(x) is int and x >= 0 for x in c.values())
        and type(checks) is list
        and len(checks) == 11
        and all(
            type(row) is list and len(row) == 10 and all(type(x) is bool for x in row)
            for row in checks
        )
    )


def eligible(counts, checks):
    """Necessary floors on independently rederived counts. No enrollment authority."""
    c = counts
    if not _shape(c, checks) or not all(all(row) for row in checks):
        return False
    return (
        c["starters"] >= 500
        and [c["H"], c["B"], c["D"]] == [45, 45, 60]
        and 30 <= c["stateful"] <= 150
        and 15 <= c["feature"] <= 45
        and 30 <= c["mechanisms"] <= 150
        and 5 <= c["novel"] <= c["mechanisms"]
        and c["capabilities"] >= 10
        and c["effective_numerator"] == 22500
        and 150 <= c["effective_denominator"] <= 1125
        and c["effective_denominator"] * c["mechanisms"] >= 22500
        and c["assigned"] == c["resolved"] == c["rejected"] + c["survivors"]
        and c["rejected"] >= 150
        and c["rejected"] * 100 >= 95 * c["assigned"]
        and c["references"] == c["alternates"] == 150
        and c["valid_rejections"] == c["nop_passes"] == 0
        and 150 <= c["primary_original_queries"] <= c["rejected"]
        and c["primary_original_solves"] * 20 <= c["primary_original_queries"]
        and c["primary_original_queries"] - c["primary_original_solves"] >= 150
        and 90 <= c["comparison_original_queries"] <= c["primary_original_queries"]
        and c["comparison_original_solves"] <= c["comparison_original_queries"] - 90
        and c["primary_selected_queries"] == 150
        and c["comparison_selected_queries"] == 90
        and c["primary_selected_solves"] == c["comparison_selected_solves"] == 0
    )


# Independent, already running operators register callable replay bindings in their
# own trusted process. Files cannot supply callbacks, adapters or dynamic imports.
_AUDITORS = {}


@_boundary
def register_auditor(study, lane, auditor):
    _require(lane in ("intake", "open", "evaluation") and isinstance(auditor, Auditor))
    _require(callable(auditor.preflight) and callable(auditor.replay))
    doc = _read(SYSTEM_REGISTRY)
    _match(_id(study), doc["plan"]["study"])
    _system(doc["roots"]["evaluation"])
    identity = (os.getpid(), key("registry", doc), lane)
    _require(identity not in _AUDITORS)
    _AUDITORS[identity] = auditor


def _system(custody):
    doc = _read(SYSTEM_REGISTRY)
    _schema(doc, "plan grants roles roster keys roots custody_lock grants_lock roles_lock")
    _need(custody is not None)
    roots = doc["roots"]
    _schema(roots, "intake open evaluation coordinator")
    for path in roots.values():
        path = _local(path)
        project = Path(__file__).resolve().parents[4]
        _require(not (project.is_relative_to(path) or path.is_relative_to(project)))
    _require(_local(custody) == Path(roots["evaluation"]))
    auth = OpenSSH(SYSTEM_REGISTRY.parent, doc["keys"])
    reg = Registry(doc["plan"], doc["roster"], doc["grants"], doc["roles"], auth)
    _match(reg.fingerprints, doc["keys"])
    _match(reg.pin, doc["grants_lock"])
    _match(key("roles", reg.roles), doc["roles_lock"])
    _id(doc["custody_lock"])
    return doc, reg


@_boundary
def scored_plan(custody):
    """Return only the public scored plan after resolving independent system pins."""
    return _system(custody)[1].plan


@_boundary
def assemble(*, custody, custody_lock, grants_lock, roles_lock, plan, operation):
    """Read-only final assembly. Both operations require the same independent proofs."""
    _require(operation in ("check", "verify"))
    doc, reg = _system(custody)
    for name, value in [
        ("custody_lock", custody_lock),
        ("grants_lock", grants_lock),
        ("roles_lock", roles_lock),
    ]:
        _need(value is not None)
        _match(doc[name], _id(value))
    _match(reg.plan, plan)
    identity = (os.getpid(), key("registry", doc))
    _need(all((*identity, lane) in _AUDITORS for lane in ("intake", "open", "evaluation")))
    roots = doc["roots"]
    coordinator = Coordinator(reg, roots["coordinator"])
    ops = {
        lane: Operator(reg, lane, roots[lane], _AUDITORS[*identity, lane])
        for lane in ("intake", "open", "evaluation")
    }
    summary = replay(coordinator, ops, custody_lock)
    _need(summary["qualification"] == "pending")
    final = coordinator.history()[2][-1][2]
    return {"stage8": summary["stage8"], "children": [final["evaluation"][2]]}
