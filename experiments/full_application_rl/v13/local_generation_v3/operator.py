"""Fail-closed LG3 authority, custody, and serial-store validation.

Production trust is loaded only from the fixed, administrator-provisioned root.
The underscored validators accept a verifier argument for focused protocol tests;
the production entry point never exposes that seam to a caller.
"""

import base64
import hashlib
import os
import re
import shutil
import stat
import subprocess
import time
from pathlib import Path

from . import Hold, encode, key, need, require, valid_id

ZERO = "0" * 64
PHASES = (0, 1, 2, 3, 4, 5, 6, "7a", "7b", 8)
_LANES = {
    0: ("intake",),
    1: ("intake",),
    2: ("open", "evaluation"),
    3: ("open", "evaluation"),
    4: ("open", "evaluation"),
    5: ("open", "evaluation"),
    6: ("open", "evaluation"),
    "7a": ("evaluation",),
    "7b": ("evaluation",),
    8: ("evaluation",),
}
_REGISTRY_FIELDS = {
    "version",
    "study",
    "producer",
    "catalogue",
    "archive",
    "roles",
    "grants",
    "quotas",
    "external",
    "roots",
    "final",
}
_ROOT_NAMES = {"intake", "open", "evaluation", "coordinator"}
MAX_STORE_FILE_BYTES = 1 << 30
COLD_PAYLOAD_KINDS = frozenset({"grade-plan", "grade-outcome", "reuse-phase-input"})
MAX_COLD_PAYLOAD_BYTES = 3 * 16 * 1024 * 1024
_PLAN_SALTS = {"input", "envelopes", "projection", "output", "ledger"}
_ITEM_FIELDS = ("kind", "subject", "role", "task", "limit", "expected", "approval")
_SUPPORTED_ROLES = {
    "control",
    "archive",
    "intake",
    "curator",
    "reviewer",
    "open",
    "evaluation",
    "oracle",
    "peer",
    "generator",
    "runner",
    "custodian",
    "alternative",
    "test",
    "challenger",
    "validator",
    "grader",
    "rater1",
    "rater2",
    "training",
    "inspector",
    "auditor1",
    "auditor2",
}
_ROLE_VIEWS = {
    "control": {"control"},
    "archive": {"evaluation"},
    "intake": {"intake"},
    "reviewer": {"intake"},
    "open": {"open"},
    "evaluation": {"evaluation"},
    "training": {"open"},
    "inspector": {"public"},
    "auditor1": {"evaluation"},
    "auditor2": {"evaluation"},
    **{
        role: {"open", "evaluation"}
        for role in (
            "curator",
            "oracle",
            "peer",
            "generator",
            "runner",
            "custodian",
            "alternative",
            "test",
            "challenger",
            "validator",
            "grader",
            "rater1",
            "rater2",
        )
    },
}
AUTHORITY_ROOT = Path(
    "C:/Program Files/CapabilityBench/lg3" if os.name == "nt" else "/etc/capability-bench/lg3"
)
_LG3_SOURCE_PATHS = (
    "experiments/full_application_rl/v13/local_generation_v3/__init__.py",
    "experiments/full_application_rl/v13/local_generation_v3/__main__.py",
    "experiments/full_application_rl/v13/local_generation_v3/assembly.py",
    "experiments/full_application_rl/v13/local_generation_v3/agent_runner.py",
    "experiments/full_application_rl/v13/local_generation_v3/evidence.py",
    "experiments/full_application_rl/v13/local_generation_v3/execution.py",
    "experiments/full_application_rl/v13/local_generation_v3/operator.py",
    "tests/full_application_rl/v13/local_generation_v3/__init__.py",
    "tests/full_application_rl/v13/local_generation_v3/test_assembly.py",
    "tests/full_application_rl/v13/local_generation_v3/test_cli.py",
    "tests/full_application_rl/v13/local_generation_v3/test_evidence.py",
    "tests/full_application_rl/v13/local_generation_v3/test_execution.py",
    "tests/full_application_rl/v13/local_generation_v3/test_operator.py",
    "specs/008-production-repair/local-generation-v3/checklist.md",
    "specs/008-production-repair/local-generation-v3/contracts.md",
    "specs/008-production-repair/local-generation-v3/plan.md",
    "specs/008-production-repair/local-generation-v3/spec.md",
    "specs/008-production-repair/local-generation-v3/tasks.md",
)


def store_order():
    """Return the frozen R11 phase/lane order (15 stores)."""
    return [(phase, lane) for phase in PHASES for lane in _LANES[phase]]


def measure_registry_volumes(registry):
    """Derive stable-in-run volume IDs and free bytes from every fixed root."""
    _exact_dict(registry, _REGISTRY_FIELDS, "invalid volume registry")
    _exact_dict(registry["roots"], _ROOT_NAMES, "invalid registry roots")
    by_root = {}
    by_volume = {}
    for name, raw_path in registry["roots"].items():
        path = _valid_path(raw_path)
        try:
            device = path.stat().st_dev
            free = shutil.disk_usage(str(path)).free
        except OSError as exc:
            raise Hold("registry volume unavailable") from exc
        require(type(device) is int and device >= 0, "invalid volume device identity")
        volume_id = key("volume", [device])
        need(type(free) is int and free >= 0, "invalid volume free-space measurement")
        by_root[name] = volume_id
        if volume_id in by_volume:
            need(by_volume[volume_id] == free, "inconsistent shared-volume measurement")
        by_volume[volume_id] = free
    rows = [[volume_id, free] for volume_id, free in sorted(by_volume.items())]
    return {"root_volumes": by_root, "volume_free_bytes": rows}


def registry_store_quotas(registry, measured_volumes):
    """Bind every frozen quota to its actual registry-root volume identity."""
    require(
        type(measured_volumes) is dict
        and set(measured_volumes) == {"root_volumes", "volume_free_bytes"},
        "invalid measured volume record",
    )
    roots = measured_volumes["root_volumes"]
    _exact_dict(roots, _ROOT_NAMES, "invalid root volume identities")
    require(
        type(registry.get("quotas")) is list and len(registry["quotas"]) == 15,
        "invalid registry quotas",
    )
    return [
        [phase, lane, registry["quotas"][index], roots[lane]]
        for index, (phase, lane) in enumerate(store_order())
    ]


def admit_production_reuse_capacity(
    project_root,
    phase_inputs,
    *,
    physical_receipt_limit_bytes,
    cold_payload_operation_limits,
    now=None,
):
    """Run reuse admission from verified registry quotas and measured root volumes."""
    registry = load_production_registry(project_root, now=now)
    measured = measure_registry_volumes(registry)
    from .assembly import admit_reuse_capacity

    return admit_reuse_capacity(
        phase_inputs,
        registry_store_quotas(registry, measured),
        measured["volume_free_bytes"],
        registry["external"],
        measured["root_volumes"]["coordinator"],
        physical_receipt_limit_bytes=physical_receipt_limit_bytes,
        cold_payload_operation_limits=cold_payload_operation_limits,
    )


def _exact_dict(value, fields, reason="invalid record"):
    require(type(value) is dict and set(value) == set(fields), reason)


def _valid_path(path):
    require(type(path) is str and bool(path), "invalid registry root")
    candidate = Path(path)
    require(candidate.is_absolute() and ".." not in candidate.parts, "invalid registry root")
    for part in (*reversed(candidate.parents), candidate):
        try:
            if part.exists() or part.is_symlink() or getattr(part, "is_junction", lambda: False)():
                info = part.lstat()
                require(not stat.S_ISLNK(info.st_mode), "aliased registry root")
                require(
                    not getattr(info, "st_file_attributes", 0)
                    & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400),
                    "aliased registry root",
                )
        except OSError as exc:
            raise Hold("registry root unavailable") from exc
    resolved = candidate.resolve(strict=False)
    require(candidate == resolved, "noncanonical registry root")
    return resolved


def _contains(parent, child):
    try:
        child.relative_to(parent)
        return True
    except ValueError:
        return False


def validate_roots(roots, *, project_root, system_root):
    """Validate four nonoverlapping absolute roots outside the project/system root."""
    _exact_dict(roots, _ROOT_NAMES, "invalid registry roots")
    normalized = {name: _valid_path(value) for name, value in roots.items()}
    project = _valid_path(str(Path(project_root).absolute()))
    system = _valid_path(str(Path(system_root).absolute()))
    values = list(normalized.values())
    for index, left in enumerate(values):
        require(not _contains(project, left) and not _contains(left, project), "project root alias")
        require(not _contains(system, left) and not _contains(left, system), "system root alias")
        for right in values[index + 1 :]:
            require(not _contains(left, right) and not _contains(right, left), "overlapping roots")
    return normalized


def validate_grants(grants, *, now=None, complete=False):
    """Check exact grant rows, order, uniqueness, fixed role names, and expiry."""
    if now is None:
        now = int(time.time())
    require(type(now) is int and now >= 0, "invalid clock")
    require(type(grants) is list and bool(grants), "missing grants")
    actors, fingerprints, scopes = set(), set(), set()
    previous_actor = None
    for row in grants:
        require(type(row) is list and len(row) == 5, "invalid grant")
        actor, fingerprint, view, role, expiry = row
        require(valid_id(actor) and valid_id(fingerprint), "invalid grant identity")
        require(view in {"control", "intake", "open", "evaluation", "public"}, "invalid grant view")
        require(type(role) is str and role in _SUPPORTED_ROLES, "invalid grant role")
        require(view in _ROLE_VIEWS[role], "role not authorized for view")
        require(type(expiry) is int and expiry > now, "expired grant")
        require(previous_actor is None or previous_actor < actor, "unsorted grants")
        require(actor not in actors and fingerprint not in fingerprints, "grant identity alias")
        require((view, role) not in scopes, "grant role alias")
        actors.add(actor)
        fingerprints.add(fingerprint)
        scopes.add((view, role))
        previous_actor = actor
    if complete:
        expected = {(view, role) for role, views in _ROLE_VIEWS.items() for view in views}
        require(scopes == expected, "incomplete fixed grant roster")
    return grants


def _check_registry_body(body, *, manifest, now, project_root, system_root):
    _exact_dict(body, _REGISTRY_FIELDS, "invalid registry")
    require(body["version"] == "lg3", "unsupported registry")
    for name in ("study", "producer", "catalogue", "archive", "roles", "final"):
        require(valid_id(body[name]), "invalid registry pin")
    require(body["roles"] == ZERO and body["final"] == ZERO, "initial registry is not open")
    require(type(manifest) is list and manifest, "missing producer manifest")
    normalized_manifest = []
    last = None
    for item in manifest:
        require(type(item) is list and len(item) == 2, "invalid producer manifest")
        path, fingerprint = item
        require(
            type(path) is str and path and not path.startswith("/") and ".." not in Path(path).parts
        )
        require(valid_id(fingerprint), "invalid producer fingerprint")
        require(last is None or last < path, "unsorted producer manifest")
        normalized_manifest.append(item)
        last = path
    require(body["producer"] == key("producer", normalized_manifest), "producer pin mismatch")
    validate_grants(body["grants"], now=now, complete=True)
    require(type(body["quotas"]) is list and len(body["quotas"]) == 15, "invalid quota vector")
    require(
        all(type(quota) is int and quota >= 8 << 20 for quota in body["quotas"]), "invalid quota"
    )
    require(type(body["external"]) is int and body["external"] >= 0, "invalid external quota")
    require(sum(body["quotas"]) + body["external"] <= 8 << 30, "aggregate quota too large")
    validate_roots(body["roots"], project_root=project_root, system_root=system_root)
    return body


def pinned_producer_manifest(project_root):
    """Rebuild the exact LG2 plus frozen LG3 source/test/design producer pin."""
    root = Path(project_root).resolve(strict=True)
    require(root.is_dir(), "invalid project root")
    from ..local_generation_v2 import audit as lg2_audit

    rows = [["@lg2/audit.producer", key("lg2-producer", lg2_audit.producer())]]
    for relative in _LG3_SOURCE_PATHS:
        path = root / relative
        try:
            info = path.lstat()
            require(
                stat.S_ISREG(info.st_mode) and not stat.S_ISLNK(info.st_mode),
                "producer path invalid",
            )
            require(info.st_nlink == 1, "producer path linked")
            rows.append([relative, hashlib.sha256(path.read_bytes()).hexdigest()])
        except OSError as exc:
            raise Hold("producer input unavailable") from exc
    rows.sort(key=lambda row: row[0])
    return rows


def authorize(registry, actor, view, role, *, now=None):
    """Resolve one exact, currently valid actor grant; never accept aliases."""
    if now is None:
        now = int(time.time())
    validate_grants(registry["grants"], now=now, complete=True)
    require(valid_id(actor), "invalid actor")
    matches = [row for row in registry["grants"] if row[0] == actor]
    need(len(matches) == 1, "actor grant unavailable")
    row = matches[0]
    require(row[2:4] == [view, role], "actor purpose mismatch")
    return row[1]


class FixedTrust:
    """Read-only OpenSSH verifier rooted at the administrator provisioned files."""

    def __init__(self, root, fingerprints):
        self.root = Path(root)
        self.fingerprints = dict(fingerprints)
        self.allowed = self.root / "allowed_signers"
        self.signature_dir = self.root / "signatures"
        self.ssh_keygen = Path(
            "C:/Windows/System32/OpenSSH/ssh-keygen.exe"
            if os.name == "nt"
            else "/usr/bin/ssh-keygen"
        )

    def verify(self, actor, domain, message, armor):
        require(valid_id(actor) and type(domain) is str and bool(domain), "invalid signature scope")
        require(type(message) is bytes and len(message) <= 16 << 20, "invalid signature message")
        require(
            type(armor) is str
            and len(armor) <= 16384
            and re.fullmatch(
                r"-----BEGIN SSH SIGNATURE-----\r?\n(?:[A-Za-z0-9+/=]+\r?\n)+"
                r"-----END SSH SIGNATURE-----(?:\r?\n)?",
                armor,
            ),
            "invalid signature armor",
        )
        try:
            allowed_info = self.allowed.lstat()
            require(
                stat.S_ISREG(allowed_info.st_mode) and allowed_info.st_nlink == 1,
                "invalid trust file",
            )
            lines = self.allowed.read_text("ascii").splitlines()
            found = {}
            for line in lines:
                fields = line.split()
                require(len(fields) == 3, "invalid trust line")
                principal, key_type, encoded = fields
                require(valid_id(principal), "invalid trust principal")
                blob = base64.b64decode(encoded, validate=True)
                require(
                    blob.startswith(len(key_type).to_bytes(4, "big") + key_type.encode("ascii")),
                    "invalid trust key",
                )
                fingerprint = hashlib.sha256(blob).hexdigest()
                require(principal not in found, "duplicate trust principal")
                found[principal] = fingerprint
            require(found == self.fingerprints, "trust roster mismatch")
            require(actor in found, "untrusted signer")
            signature_path = self.signature_dir / (
                hashlib.sha256(armor.encode("ascii")).hexdigest() + ".sig"
            )
            signature_info = signature_path.lstat()
            require(
                stat.S_ISREG(signature_info.st_mode) and signature_info.st_nlink == 1,
                "invalid signature file",
            )
            require(signature_path.read_bytes() == armor.encode("ascii"), "signature copy mismatch")
            need(self.ssh_keygen.is_file(), "signature verifier unavailable")
            result = subprocess.run(
                [
                    str(self.ssh_keygen),
                    "-Y",
                    "verify",
                    "-n",
                    "lg3",
                    "-f",
                    str(self.allowed),
                    "-I",
                    actor,
                    "-s",
                    str(signature_path),
                ],
                input=message,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=10,
                check=False,
            )
            return result.returncode == 0
        except (FileNotFoundError, PermissionError, subprocess.TimeoutExpired, OSError) as exc:
            raise Hold("signature trust unavailable") from exc


def _fixed_trust(root, registrar, registrar_fingerprint, grants):
    require(valid_id(registrar) and valid_id(registrar_fingerprint), "invalid registrar pin")
    fingerprints = {registrar: registrar_fingerprint}
    values = {registrar_fingerprint}
    for grant in grants:
        require(type(grant) is list and len(grant) == 5, "invalid grant")
        actor, fingerprint = grant[:2]
        require(valid_id(actor) and valid_id(fingerprint), "invalid grant identity")
        require(actor not in fingerprints and fingerprint not in values, "trust identity alias")
        fingerprints[actor] = fingerprint
        values.add(fingerprint)
    return FixedTrust(root, fingerprints)


def load_production_registry(project_root, *, now=None):
    """Load and verify the fixed registry; no caller-selected trust or paths."""
    root = fixed_authority_root()
    registrar_path = root / "registrar.json"
    try:
        info = registrar_path.lstat()
        need(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, "registrar pin unavailable")
        from . import decode

        registrar_row = decode(registrar_path.read_bytes())
    except (OSError, ValueError) as exc:
        raise Hold("registrar pin unavailable") from exc
    require(type(registrar_row) is list and len(registrar_row) == 2, "invalid registrar pin")
    registrar, fingerprint = registrar_row
    require(valid_id(registrar) and valid_id(fingerprint), "invalid registrar pin")
    try:
        registry_path = root / "registry.json"
        raw = registry_path.read_bytes()
        from . import decode

        envelopes = decode(raw)
    except OSError as exc:
        raise Hold("registry unavailable") from exc
    require(type(envelopes) is list and len(envelopes) == 3, "invalid registry chain")
    initial_body = envelopes[0].get("body") if type(envelopes[0]) is dict else None
    require(type(initial_body) is dict, "invalid registry body")
    trust = _fixed_trust(root, registrar, fingerprint, initial_body.get("grants", []))
    return _verify_registry_chain(
        envelopes,
        registrar=registrar,
        authenticate=trust.verify,
        manifest=pinned_producer_manifest(project_root),
        now=now if now is not None else int(time.time()),
        project_root=project_root,
        system_root=root,
    )


def claim_once(project_root, phase, previous, ready_envelopes, claim_envelope, *, now=None):
    """Production-only atomic claim using the fixed root and coordinator grant."""
    registry = load_production_registry(project_root, now=now)
    root = fixed_authority_root()
    from . import decode

    try:
        registrar = decode((root / "registrar.json").read_bytes())
    except OSError as exc:
        raise Hold("registrar pin unavailable") from exc
    require(type(registrar) is list and len(registrar) == 2, "invalid registrar pin")
    trust = _fixed_trust(root, registrar[0], registrar[1], registry["grants"])
    rows = [row for row in registry["grants"] if row[2:] and row[2:4] == ["control", "control"]]
    need(len(rows) == 1, "coordinator grant unavailable")
    return _claim_once(
        registry["roots"]["coordinator"],
        study=registry["study"],
        producer=registry["producer"],
        phase=phase,
        previous=previous,
        ready_envelopes=ready_envelopes,
        claim_envelope=claim_envelope,
        coordinator=rows[0][0],
        authenticate=trust.verify,
    )


def _verify_envelope(envelope, domain, authenticate):
    _exact_dict(envelope, {"actor", "body", "signature"}, "invalid signed envelope")
    require(valid_id(envelope["actor"]), "invalid signer")
    require(type(envelope["signature"]) is str and bool(envelope["signature"]), "missing signature")
    message = encode(["lg3", domain, envelope["body"]])
    require(
        authenticate(envelope["actor"], domain, message, envelope["signature"]), "invalid signature"
    )
    return envelope


def _verify_registry_chain(
    envelopes,
    *,
    registrar,
    authenticate,
    manifest,
    now,
    project_root,
    system_root,
    require_chain=True,
):
    """Verify initial/placed/closed registry signatures and their hash links.

    The verifier parameter is intentionally private. Only production construction
    below binds it to OpenSSH plus the pinned system trust files.
    """
    require(valid_id(registrar), "invalid registrar")
    count = 3 if require_chain else 1
    require(type(envelopes) is list and len(envelopes) == count, "incomplete registry chain")
    initial = _verify_envelope(envelopes[0], "initial", authenticate)
    require(initial["actor"] == registrar, "wrong registrar")
    body = _check_registry_body(
        initial["body"],
        manifest=manifest,
        now=now,
        project_root=project_root,
        system_root=system_root,
    )
    if not require_chain:
        return body
    placed = _verify_envelope(envelopes[1], "placed", authenticate)
    closed = _verify_envelope(envelopes[2], "closed", authenticate)
    require(placed["actor"] == registrar and closed["actor"] == registrar, "wrong registrar")
    require(type(placed["body"]) is list and len(placed["body"]) == 3, "invalid placed registry")
    require(placed["body"][0] == key("initial", initial), "stale initial registry")
    require(valid_id(placed["body"][1]) and valid_id(placed["body"][2]), "invalid placement pins")
    require(type(closed["body"]) is list and len(closed["body"]) == 2, "invalid closed registry")
    require(closed["body"][0] == key("placed", placed), "stale placed registry")
    require(valid_id(closed["body"][1]), "invalid final join")
    resolved = dict(body)
    resolved["roles"] = placed["body"][2]
    resolved["final"] = closed["body"][1]
    return resolved


def validate_plan(plan, *, phase, lane, previous, local):
    """Validate a frozen preclaim plan and every item identity without dispatch."""
    _exact_dict(plan, {"salts", "items", "root"}, "invalid plan")
    require(
        type(phase) in (int, str) and phase in _LANES and lane in _LANES[phase],
        "invalid store scope",
    )
    require(previous is None or valid_id(previous), "invalid previous join")
    require(local is None or valid_id(local), "invalid lane parent")
    _exact_dict(plan["salts"], _PLAN_SALTS, "invalid plan salts")
    salts = list(plan["salts"].values())
    require(all(valid_id(salt) and salt != ZERO for salt in salts), "invalid plan salt")
    require(len(set(salts)) == len(salts), "reused plan salt")
    require(plan["root"] == ZERO, "stale preclaim plan")
    require(type(plan["items"]) is list, "invalid plan items")
    seen = set()
    for item in plan["items"]:
        require(type(item) is list and len(item) == len(_ITEM_FIELDS), "invalid plan item")
        kind, subject, role, task, limit, expected, approval = item
        require(
            type(kind) is str and bool(kind) and type(role) is str and bool(role),
            "invalid plan item",
        )
        require(valid_id(subject), "invalid subject digest")
        require(task is None or valid_id(task), "invalid task identity")
        require(type(limit) is int and limit >= 0, "invalid item limit")
        require(valid_id(expected) and valid_id(approval), "invalid item commitment")
        token = encode([kind, subject, role, task])
        require(token not in seen, "duplicate plan operation")
        seen.add(token)
    return plan["items"]


def _replay_sealed_ledger(
    directory,
    *,
    binding,
    quota,
    root,
    store_record,
    phase,
    lane,
    previous,
    local,
    authenticate,
    payload_kinds=(),
):
    """Cold-replay one ledger and bind every receipt to one frozen store plan.

    ``authenticate`` is deliberately an underscored test seam. Production callers
    use :func:`replay_production_ledger`, which supplies only fixed system trust.
    The returned rows preserve plan order. Raw payload bytes are retained only
    for the caller's explicitly selected operation kinds, after the ledger
    signature and raw digest have been checked.
    """
    from . import evidence

    require(callable(authenticate), "ledger signature verifier unavailable")
    require(
        type(payload_kinds) in (set, frozenset, tuple, list)
        and all(type(kind) is str and kind for kind in payload_kinds),
        "invalid cold payload selection",
    )
    _exact_dict(binding, set(evidence._BINDING_FIELDS), "invalid ledger binding")
    require(binding["phase"] == str(phase) and binding["lane"] == lane, "ledger scope mismatch")
    _exact_dict(
        store_record,
        {"phase", "lane", "plan", "approvals", "ready", "claim", "permit", "completion"},
        "invalid ledger store record",
    )
    require((store_record["phase"], store_record["lane"]) == (phase, lane), "store scope mismatch")
    permit = _verify_envelope(store_record["permit"], "permit", authenticate)
    permit_body = permit["body"]
    common_fields = {
        "study",
        "producer",
        "catalogue",
        "grants",
        "roles",
        "phase",
        "lane",
        "previous",
        "local",
        "operator",
        "projection",
        "input",
    }
    _exact_dict(
        permit_body,
        common_fields | {"ready", "position", "predecessor", "claim"},
        "invalid ledger permit",
    )
    require(
        type(permit_body) is dict
        and permit_body.get("phase") == phase
        and permit_body.get("lane") == lane
        and permit_body.get("operator") == binding["actor"]
        and permit_body.get("study") == binding["study"]
        and permit_body.get("producer") == binding["producer"]
        and permit_body.get("catalogue") == binding["catalogue"]
        and permit_body.get("grants") == binding["grants"]
        and permit_body.get("roles") == binding["roles"]
        and permit_body.get("previous") == previous
        and permit_body.get("local") == local
        and permit_body.get("ready") == key("ready", store_record["ready"])
        and permit_body.get("position") == _LANES[phase].index(lane)
        and permit_body.get("claim") == key("claim", store_record["claim"])
        and key("permit", permit) == binding["permit"],
        "ledger permit mismatch",
    )
    need(binding["parent"] == (previous or ZERO), "ledger parent binding mismatch")
    planned = validate_plan(
        store_record["plan"],
        phase=phase,
        lane=lane,
        previous=previous,
        local=local,
    )
    require(
        type(store_record["approvals"]) is list and len(store_record["approvals"]) == len(planned),
        "plan approvals missing",
    )
    operations, approval_ids = _plan_ops(
        store_record["plan"],
        study=binding["study"],
        producer=binding["producer"],
        catalogue=binding["catalogue"],
        phase=phase,
        lane=lane,
    )

    receipts = []
    nonces = set()
    salts = set()
    cold_payload_bytes = 0
    with evidence.replay(directory, binding, quota, root) as records:
        for index, record in enumerate(records):
            require(index < len(planned), "ledger has an extra receipt")
            kind, subject, role, task, limit, expected, approval_id = planned[index]
            approval = _verify_envelope(store_record["approvals"][index], "approval", authenticate)
            require(
                key("approval", approval) == approval_id == approval_ids[index],
                "approval digest mismatch",
            )
            body = approval["body"]
            require(type(body) is list and len(body) == 11, "invalid operation approval")
            require(
                body[:8]
                == [
                    binding["study"],
                    phase,
                    lane,
                    previous,
                    local,
                    operations[index],
                    role,
                    kind,
                ]
                and body[8] == expected,
                "operation approval scope mismatch",
            )
            request = record.request
            require(
                request["kind"] == kind and request["subject"] == subject,
                "ledger request differs from plan",
            )
            require(record.limit == limit, "ledger limit differs from plan")
            require(request["parents"] == body[9], "ledger request parents differ from approval")
            require(
                request["nonce"] not in nonces and request["salt"] not in salts,
                "repeated ledger nonce or salt",
            )
            nonces.add(request["nonce"])
            salts.add(request["salt"])

            raw_digest = hashlib.sha256()
            raw_length = 0
            payload = bytearray() if kind in payload_kinds else None
            for chunk in record.chunks():
                raw_digest.update(chunk)
                raw_length += len(chunk)
                if payload is not None:
                    payload.extend(chunk)
                    need(
                        cold_payload_bytes + len(payload) <= MAX_COLD_PAYLOAD_BYTES,
                        "cold payload retention exceeds allowance",
                    )
            need(record._drained, "ledger raw stream was not fully drained")
            require(raw_length > 0, "empty ledger receipt")
            receipt_id = key("receipt", [subject, request["salt"], raw_digest.hexdigest()])
            require(record.output == receipt_id, "ledger output does not bind raw receipt")
            if expected != ZERO:
                require(
                    expected == raw_digest.hexdigest(), "raw receipt differs from planned digest"
                )
            require(
                authenticate(
                    binding["actor"], "lg3", record.message, record.signature.decode("ascii")
                ),
                "invalid ledger operator signature",
            )
            receipt_row = {
                "ordinal": index + 1,
                "phase": phase,
                "lane": lane,
                "kind": kind,
                "subject": subject,
                "role": role,
                "task": task,
                "expected": expected,
                "request": key("request", request),
                "receipt": receipt_id,
                "raw_digest": raw_digest.hexdigest(),
                "status": record.status,
            }
            if payload is not None:
                receipt_row["payload"] = bytes(payload)
                cold_payload_bytes += len(payload)
            receipts.append(receipt_row)
    need(len(receipts) == len(planned), "ledger is missing planned receipts")
    return receipts


def replay_production_ledger(
    directory,
    binding,
    quota,
    root,
    store_record,
    *,
    previous,
    local,
    project_root,
    now=None,
    payload_kinds=(),
):
    """Replay a ledger with fixed registry-pinned production signature trust."""
    require(
        type(payload_kinds) in (set, frozenset, tuple, list)
        and set(payload_kinds).issubset(COLD_PAYLOAD_KINDS),
        "invalid production cold payload selection",
    )
    _exact_dict(
        binding,
        {
            "study",
            "producer",
            "catalogue",
            "grants",
            "roles",
            "parent",
            "phase",
            "lane",
            "actor",
            "permit",
        },
        "invalid ledger binding",
    )
    _exact_dict(
        store_record,
        {"phase", "lane", "plan", "approvals", "ready", "claim", "permit", "completion"},
        "invalid ledger store record",
    )
    registry, trust = _production_trust(project_root, now=now)
    lane = store_record.get("lane") if type(store_record) is dict else None
    require((store_record["phase"], lane) in store_order(), "invalid ledger store scope")
    require(
        binding.get("study") == registry["study"]
        and binding.get("producer") == registry["producer"]
        and binding.get("catalogue") == registry["catalogue"]
        and binding.get("grants") == grant_commitment(registry)
        and binding.get("roles") == registry["roles"],
        "ledger registry pin mismatch",
    )
    require(type(quota) is int, "invalid ledger quota")
    index = store_order().index((store_record.get("phase"), lane))
    require(quota == registry["quotas"][index], "ledger quota mismatch")
    authorize(registry, binding["actor"], lane, lane, now=now)
    return _replay_sealed_ledger(
        directory,
        binding=binding,
        quota=quota,
        root=root,
        store_record=store_record,
        phase=store_record["phase"],
        lane=lane,
        previous=previous,
        local=local,
        authenticate=trust.verify,
        payload_kinds=payload_kinds,
    )


def _production_trust(project_root, *, now=None):
    """Load the production registry and its fixed-root verifier together."""
    registry = load_production_registry(project_root, now=now)
    authority = fixed_authority_root()
    from . import decode

    try:
        registrar = decode((authority / "registrar.json").read_bytes())
    except OSError as exc:
        raise Hold("registrar pin unavailable") from exc
    require(type(registrar) is list and len(registrar) == 2, "invalid registrar pin")
    return registry, _fixed_trust(authority, registrar[0], registrar[1], registry["grants"])


def fixed_grade_receipt_resolver(plan, roster, replayed, *, authenticate, authorized_roles):
    """Build the fixed callback used to verify physical grade receipts.

    A receipt source ID must identify exactly one replayed raw record. The
    sealed operator plan binds the grade key as operation subject and fixes the
    two physical operation positions per grade key. The external grader
    signature binds its plan ID and ordinal to that raw source receipt.
    """
    require(type(plan) is dict and type(roster) is dict, "invalid grade resolver input")
    require(type(replayed) is list, "invalid replayed grade records")
    require(callable(authenticate), "grade receipt signature verifier unavailable")
    require(
        type(authorized_roles) is dict
        and authorized_roles
        and all(
            valid_id(actor) and role in {"grader", "rater1", "rater2"}
            for actor, role in authorized_roles.items()
        ),
        "authorized grader roster unavailable",
    )
    rows_by_receipt = {}
    for row in replayed:
        require(type(row) is dict and valid_id(row.get("receipt")), "invalid replayed receipt")
        rows_by_receipt.setdefault(row["receipt"], []).append(row)

    def resolve(receipt, grade_row, signed_plan):
        candidates = rows_by_receipt.get(receipt["source_receipt_id"], [])
        need(len(candidates) == 1, "grade source receipt missing or ambiguous")
        raw = candidates[0]
        grade_keys = roster["grade_keys"]
        grade_position = next(
            (index for index, row in enumerate(grade_keys) if row[0] == grade_row[0]), None
        )
        need(grade_position is not None, "grade key is absent from frozen roster")
        grade_operations = sorted(
            (row for row in replayed if row.get("kind") == "grades"),
            key=lambda row: row["ordinal"],
        )
        need(
            len(grade_operations) == 2 * len(grade_keys),
            "grade operation count differs from canonical roster",
        )
        expected_raw = grade_operations[2 * grade_position + receipt["ordinal"] - 1]
        need(
            authorized_roles.get(receipt["signer_id"]) == expected_raw.get("role")
            and receipt["run_id"] == signed_plan["run_id"]
            and receipt["plan_id"] == signed_plan["plan_id"]
            and receipt["grade_key"] == grade_row[0]
            and raw.get("kind") == "grades"
            and raw.get("phase") == grade_row[1][0]
            and raw.get("lane") == "evaluation"
            and raw.get("subject") == grade_row[0]
            and raw.get("role") == expected_raw.get("role")
            and raw.get("task") == grade_row[1][1]
            and raw.get("ordinal") == expected_raw.get("ordinal")
            and raw.get("receipt") == expected_raw.get("receipt"),
            "grade receipt operation mismatch",
        )
        unsigned = {name: receipt[name] for name in receipt if name != "signature"}
        return authenticate(
            receipt["signer_id"], key("grade-receipt", unsigned), receipt["signature"]
        )

    return resolve


def verify_cold_grade_outcome(
    plan,
    roster,
    receipts,
    outcome_record,
    replayed,
    *,
    verify_plan,
    verify_outcome,
    authenticate,
    authorized_roles,
):
    """Cold-verify a signed grade outcome against replayed physical receipts."""
    from . import assembly

    resolver = fixed_grade_receipt_resolver(
        plan, roster, replayed, authenticate=authenticate, authorized_roles=authorized_roles
    )
    return assembly.verify_grade_outcome(
        plan, roster, receipts, outcome_record, verify_plan, verify_outcome, resolver
    )


def verify_production_grade_outcome(
    plan,
    roster,
    receipts,
    outcome_record,
    directory,
    binding,
    quota,
    root,
    store_record,
    *,
    previous,
    local,
    project_root,
    now=None,
):
    """Replay the fixed production ledger before resolving a sealed grade outcome."""
    registry, trust = _production_trust(project_root, now=now)
    replayed = replay_production_ledger(
        directory,
        binding,
        quota,
        root,
        store_record,
        previous=previous,
        local=local,
        project_root=project_root,
        now=now,
    )
    authorized_roles = {
        grant[0]: grant[3]
        for grant in registry["grants"]
        if grant[2] == "evaluation" and grant[3] in {"grader", "rater1", "rater2"}
    }
    need(authorized_roles, "authorized grader roster unavailable")
    return verify_cold_grade_outcome(
        plan,
        roster,
        receipts,
        outcome_record,
        replayed,
        verify_plan=trust.verify,
        verify_outcome=trust.verify,
        authenticate=trust.verify,
        authorized_roles=authorized_roles,
    )


def _fold(domain, salt, values):
    """R1 length-bound fold used for ordered plan commitments."""
    current = key(domain, [salt])
    for index, value in enumerate(values, start=1):
        current = key(domain, [salt, index, value])
    return key(domain, [salt, current, len(values)])


def grant_commitment(registry):
    """Return the exact prework grant-roster pin."""
    return key(
        "grants",
        [
            registry["study"],
            registry["producer"],
            registry["catalogue"],
            registry["archive"],
            registry["grants"],
            registry["quotas"],
            registry["external"],
        ],
    )


def _plan_ops(plan, *, study, producer, catalogue, phase, lane):
    operation_ids = []
    approval_ids = []
    for index, item in enumerate(plan["items"], start=1):
        kind, subject, role, task, limit, expected, approval = item
        require(valid_id(subject), "invalid plan subject digest")
        operation_ids.append(
            key(
                "op",
                [study, producer, catalogue, phase, lane, index, kind, subject, role, task, limit],
            )
        )
        approval_ids.append(approval)
    return operation_ids, approval_ids


def _validate_domain_coverage(required, actual, *, authenticate):
    """Verify ordered domain coverage and each exact signed proof body."""
    require(type(required) is list and type(actual) is list, "invalid domain coverage")
    expected = []
    for row in required:
        _exact_dict(row, {"kind", "subject", "domain", "body"}, "invalid required domain")
        require(type(row["kind"]) is str and type(row["domain"]) is str, "invalid required domain")
        expected.append(encode([row["kind"], row["subject"]]))
    require(len(set(expected)) == len(expected), "duplicate required domain")
    require(len(actual) == len(required), "missing domain proof")
    observed = []
    for row, expectation in zip(actual, required, strict=True):
        _exact_dict(row, {"kind", "subject", "proof"}, "invalid domain proof")
        require(type(row["kind"]) is str, "invalid domain proof")
        observed.append(encode([row["kind"], row["subject"]]))
        proof = _verify_envelope(row["proof"], expectation["domain"], authenticate)
        require(proof["body"] == expectation["body"], "domain proof content mismatch")
    require(
        observed == expected and len(set(observed)) == len(observed),
        "domain order or identity mismatch",
    )
    return actual


class ReceiptReader:
    """Track unique private operation nonce/salt use and require raw receipts."""

    def __init__(self):
        self._nonces = set()
        self._salts = set()
        self._requests = {}

    def accept(self, request, receipt):
        _exact_dict(request, {"kind", "subject", "nonce", "parents", "salt"}, "invalid request")
        require(type(request["kind"]) is str and bool(request["kind"]), "invalid operation kind")
        require(valid_id(request["subject"]), "invalid operation subject")
        require(
            type(request["nonce"]) is str and re.fullmatch(r"[0-9a-f]{32}", request["nonce"]),
            "invalid nonce",
        )
        require(type(request["parents"]) is list, "invalid parents")
        require(all(valid_id(parent) for parent in request["parents"]), "invalid parent")
        require(len(set(request["parents"])) == len(request["parents"]), "duplicate parent")
        require(valid_id(request["salt"]) and request["salt"] != ZERO, "invalid private salt")
        token = encode(request)
        require(
            request["nonce"] not in self._nonces and request["salt"] not in self._salts,
            "reused operation claim",
        )
        need(receipt is not None, "raw receipt missing")
        _exact_dict(receipt, {"wall", "data"}, "invalid raw receipt")
        require(
            type(receipt["wall"]) is int and 0 < receipt["wall"] <= 155_000_000_000,
            "receipt time invalid",
        )
        require(type(receipt["data"]) is dict, "receipt data invalid")
        raw = encode(receipt["data"])
        require(len(raw) < 8 << 20, "receipt data too large")
        self._nonces.add(request["nonce"])
        self._salts.add(request["salt"])
        self._requests[request["nonce"]] = token
        request_id = hashlib.sha256(encode(request)).hexdigest()
        return key(
            "physical-receipt", [request_id, receipt["wall"], hashlib.sha256(raw).hexdigest()]
        )


def _verify_store_chain(
    records,
    *,
    registry,
    authenticate,
    operator_for_lane,
    coordinator_actor,
    authorize_actor=None,
    now=None,
):
    """Verify store order and serial parent links from signed ready/permit/completion.

    The input is a cold replay projection. Records must be complete and ordered;
    no missing child, swapped lane, duplicate claim, salt, or stale parent is
    repaired or retried.
    """
    need(type(records) is list and len(records) == len(store_order()), "store chain incomplete")
    require(
        callable(operator_for_lane) and valid_id(coordinator_actor), "store authority unavailable"
    )
    _exact_dict(registry, _REGISTRY_FIELDS, "invalid store registry")
    validate_grants(registry["grants"], now=now, complete=True)
    require(
        all(
            valid_id(registry[name])
            for name in ("study", "producer", "catalogue", "archive", "roles", "final")
        ),
        "invalid store pins",
    )
    registry_grants = grant_commitment(registry)
    previous = None
    local_by_lane = {}
    seen_claims, seen_salts, seen_ledgers = set(), set(), set()
    cursor = 0
    for phase in PHASES:
        lanes = _LANES[phase]
        group = records[cursor : cursor + len(lanes)]
        cursor += len(lanes)
        for record, lane in zip(group, lanes, strict=True):
            _exact_dict(
                record,
                {"phase", "lane", "plan", "approvals", "ready", "claim", "permit", "completion"},
                "invalid store record",
            )
            require((record["phase"], record["lane"]) == (phase, lane), "store order mismatch")
            validate_plan(
                record["plan"],
                phase=phase,
                lane=lane,
                previous=previous,
                local=local_by_lane.get(lane),
            )
        readies = [_verify_envelope(record["ready"], "ready", authenticate) for record in group]
        claim_envelopes = [record["claim"] for record in group]
        require(
            all(envelope == claim_envelopes[0] for envelope in claim_envelopes),
            "sibling claim mismatch",
        )
        claim = _verify_envelope(claim_envelopes[0], "claim", authenticate)
        require(claim["actor"] == coordinator_actor, "wrong coordinator")
        claim_id = key("claim", claim)
        require(claim_id not in seen_claims, "repeated physical claim")
        seen_claims.add(claim_id)
        claim_body = claim["body"]
        require(type(claim_body) is list and len(claim_body) == 5, "invalid coordinator claim")
        study, producer = claim_body[:2]
        require(valid_id(study) and valid_id(producer), "invalid claim scope")
        require(claim_body[2:4] == [phase, previous or ZERO], "claim parent mismatch")
        require(claim_body[4] == [key("ready", ready) for ready in readies], "claim ready mismatch")
        completions = []
        sibling_predecessor = None
        for position, (record, lane, ready) in enumerate(zip(group, lanes, readies, strict=True)):
            permit = _verify_envelope(record["permit"], "permit", authenticate)
            completion = _verify_envelope(record["completion"], "completion", authenticate)
            rb, pb, xb = ready["body"], permit["body"], completion["body"]
            common = {
                "study",
                "producer",
                "catalogue",
                "grants",
                "roles",
                "phase",
                "lane",
                "previous",
                "local",
                "operator",
                "projection",
                "input",
            }
            _exact_dict(rb, common | {"envelopes"}, "invalid ready body")
            require(
                (rb["study"], rb["producer"], rb["phase"], rb["lane"], rb["previous"])
                == (study, producer, phase, lane, previous),
                "stale ready parent",
            )
            require(
                (study, producer, rb["catalogue"], rb["grants"])
                == (
                    registry["study"],
                    registry["producer"],
                    registry["catalogue"],
                    registry_grants,
                ),
                "registry pin mismatch",
            )
            expected_roles = ZERO if phase in (0, 1) else registry["roles"]
            require(rb["roles"] == expected_roles, "role lock mismatch")
            require(rb["local"] == local_by_lane.get(lane), "stale lane parent")
            require(
                valid_id(rb["catalogue"]) and valid_id(rb["grants"]) and valid_id(rb["roles"]),
                "invalid ready pins",
            )
            require(
                valid_id(rb["operator"])
                and valid_id(rb["projection"])
                and valid_id(rb["input"])
                and valid_id(rb["envelopes"]),
                "invalid ready commitment",
            )
            require(ready["actor"] == rb["operator"], "ready signer mismatch")
            require(ready["actor"] == operator_for_lane(lane), "wrong lane operator")
            operations, approval_ids = _plan_ops(
                record["plan"],
                study=study,
                producer=producer,
                catalogue=rb["catalogue"],
                phase=phase,
                lane=lane,
            )
            plan = record["plan"]
            require(
                _fold("input", plan["salts"]["input"], operations) == rb["input"],
                "stale plan input",
            )
            require(
                _fold("envelopes", plan["salts"]["envelopes"], approval_ids) == rb["envelopes"],
                "stale plan approvals",
            )
            require(
                type(record["approvals"]) is list
                and len(record["approvals"]) == len(plan["items"]),
                "plan approvals missing",
            )
            prior_approval = None
            for index, (item, signed_approval, operation) in enumerate(
                zip(plan["items"], record["approvals"], operations, strict=True), start=1
            ):
                need(authorize_actor is not None, "approval role resolver unavailable")
                approval = _verify_envelope(signed_approval, "approval", authenticate)
                kind, _, role, task, limit, expected, approval_id = item
                parents = [
                    parent for parent in (previous, local_by_lane.get(lane)) if parent is not None
                ]
                if prior_approval is not None:
                    parents.append(prior_approval)
                expected_body = [
                    study,
                    phase,
                    lane,
                    previous,
                    local_by_lane.get(lane),
                    operation,
                    role,
                    kind,
                    expected,
                    parents,
                    index,
                ]
                require(approval["body"] == expected_body, "approval scope mismatch")
                require(key("approval", approval) == approval_id, "approval digest mismatch")
                if authorize_actor is not None:
                    require(
                        approval["actor"] == authorize_actor(lane, role, task),
                        "approval role mismatch",
                    )
                prior_approval = approval_id
            _exact_dict(
                pb, common | {"ready", "position", "predecessor", "claim"}, "invalid permit body"
            )
            require(all(pb[name] == rb[name] for name in common), "permit ready mismatch")
            require(
                pb["ready"] == key("ready", ready) and pb["claim"] == claim_id,
                "permit binding mismatch",
            )
            require(
                type(pb["position"]) is int and pb["position"] == position,
                "permit lane position mismatch",
            )
            require(pb["predecessor"] == sibling_predecessor, "permit sibling mismatch")
            require(permit["actor"] == claim["actor"], "permit signer mismatch")
            _exact_dict(
                xb,
                common | {"permit", "coverage", "output", "ledger", "status"},
                "invalid completion body",
            )
            require(all(xb[name] == pb[name] for name in common), "completion permit mismatch")
            require(xb["permit"] == key("permit", permit), "completion permit mismatch")
            require(
                xb["status"] == "complete" and xb["coverage"] == xb["input"], "store incomplete"
            )
            require(valid_id(xb["output"]) and valid_id(xb["ledger"]), "invalid completion root")
            require(xb["ledger"] not in seen_ledgers, "reused ledger root")
            seen_ledgers.add(xb["ledger"])
            for salt in record["plan"]["salts"].values():
                require(salt not in seen_salts, "changed or reused store salt")
                seen_salts.add(salt)
            completion_id = key("completion", completion)
            completions.append(completion_id)
            sibling_predecessor = completion_id
            local_by_lane[lane] = completion_id
        previous = key("join", [study, phase, previous, completions])
    require(previous == registry["final"], "final registry join mismatch")
    return previous


def _claim_once(
    coordinator_root,
    *,
    study,
    producer,
    phase,
    previous,
    ready_envelopes,
    claim_envelope,
    coordinator,
    authenticate,
):
    """Durably reserve the single coordinator slot before any permit exists."""
    require(valid_id(study) and valid_id(producer), "invalid claim scope")
    require(phase in PHASES, "invalid claim phase")
    require(previous is None or valid_id(previous), "invalid claim parent")
    require(valid_id(coordinator), "invalid coordinator")
    lanes = _LANES[phase]
    require(
        type(ready_envelopes) is list and len(ready_envelopes) == len(lanes), "ready set incomplete"
    )
    ready_ids = []
    for lane, envelope in zip(lanes, ready_envelopes, strict=True):
        ready = _verify_envelope(envelope, "ready", authenticate)
        body = ready["body"]
        require(
            type(body) is dict and body.get("phase") == phase and body.get("lane") == lane,
            "wrong ready lane",
        )
        require(
            body.get("study") == study and body.get("producer") == producer, "wrong ready study"
        )
        require(body.get("previous") == previous, "wrong ready parent")
        require(ready["actor"] == body.get("operator"), "ready signer mismatch")
        ready_ids.append(key("ready", ready))
    claim = _verify_envelope(claim_envelope, "claim", authenticate)
    require(claim["actor"] == coordinator, "wrong coordinator signer")
    require(
        claim["body"] == [study, producer, phase, previous or ZERO, ready_ids],
        "claim content mismatch",
    )
    root = _valid_path(str(coordinator_root))
    try:
        root_info = root.lstat()
        need(
            stat.S_ISDIR(root_info.st_mode) and not stat.S_ISLNK(root_info.st_mode),
            "coordinator root unavailable",
        )
        slot = root / key("claim-slot", [study, previous or ZERO])
        slot.mkdir(mode=0o700, exist_ok=False)
        root_fd = os.open(root, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(root_fd)
        finally:
            os.close(root_fd)
        path = slot / "claim.json"
        raw = encode(claim_envelope)
        with path.open("xb") as handle:
            require(handle.write(raw) == len(raw), "claim write incomplete")
            handle.flush()
            os.fsync(handle.fileno())
        slot_fd = os.open(slot, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(slot_fd)
        finally:
            os.close(slot_fd)
    except FileExistsError as exc:
        raise Hold("coordinator claim already consumed") from exc
    except OSError as exc:
        raise Hold("coordinator claim durability unavailable") from exc
    return key("claim", claim)


def fixed_authority_root():
    """Return the protected system root after rejecting aliases and unsafe files."""
    root = AUTHORITY_ROOT
    need(root.is_absolute(), "production authority unavailable")
    try:
        current = root
        while True:
            info = current.lstat()
            need(not stat.S_ISLNK(info.st_mode), "production authority unavailable")
            if current == root:
                need(stat.S_ISDIR(info.st_mode), "production authority unavailable")
                need(
                    info.st_mode & (stat.S_IWGRP | stat.S_IWOTH) == 0,
                    "production authority unavailable",
                )
            if current.parent == current:
                break
            current = current.parent
        need(root.resolve(strict=True) == root, "production authority unavailable")
        for name in ("registry.json", "registrar.json", "allowed_signers"):
            path = root / name
            item = path.lstat()
            need(
                stat.S_ISREG(item.st_mode) and not stat.S_ISLNK(item.st_mode),
                "production authority unavailable",
            )
            need(
                item.st_nlink == 1 and item.st_mode & (stat.S_IWGRP | stat.S_IWOTH) == 0,
                "production authority unavailable",
            )
        signatures = root / "signatures"
        info = signatures.lstat()
        need(
            stat.S_ISDIR(info.st_mode) and not stat.S_ISLNK(info.st_mode),
            "production authority unavailable",
        )
    except (OSError, FileNotFoundError, PermissionError) as exc:
        raise Hold("production authority unavailable") from exc
    return root


def verify_production_store_chain(records, project_root, *, now=None):
    """Cold replay a store chain using only registry-pinned production authority."""
    registry = load_production_registry(project_root, now=now)
    root = fixed_authority_root()
    from . import decode

    try:
        registrar = decode((root / "registrar.json").read_bytes())
    except OSError as exc:
        raise Hold("registrar pin unavailable") from exc
    require(type(registrar) is list and len(registrar) == 2, "invalid registrar pin")
    trust = _fixed_trust(root, registrar[0], registrar[1], registry["grants"])

    def actor_for(view, role):
        matches = [row for row in registry["grants"] if row[2:4] == [view, role]]
        need(len(matches) == 1, "role grant unavailable")
        return matches[0][0]

    lane_roles = {"intake": "intake", "open": "open", "evaluation": "evaluation"}

    def authorize_actor(lane, role, _task):
        return actor_for(lane, role)

    return _verify_store_chain(
        records,
        registry=registry,
        authenticate=trust.verify,
        operator_for_lane=lambda lane: actor_for(lane, lane_roles[lane]),
        coordinator_actor=actor_for("control", "control"),
        authorize_actor=authorize_actor,
        now=now,
    )


def _verify_aggregate_envelopes(
    envelopes, *, authenticate, expected_actors, study, producer, stage8
):
    """Check the three ordered independent aggregate signatures and shared join."""
    require(type(envelopes) is list and len(envelopes) == 3, "aggregate attestations incomplete")
    require(
        type(expected_actors) is list
        and len(expected_actors) == 3
        and len(set(expected_actors)) == 3
        and all(valid_id(actor) for actor in expected_actors),
        "aggregate auditor roster unavailable",
    )
    body_fields = {"study", "producer", "stage8", "counts", "checks", "qualification", "production"}
    bodies = []
    for envelope, actor in zip(envelopes, expected_actors, strict=True):
        signed = _verify_envelope(envelope, "aggregate", authenticate)
        require(signed["actor"] == actor, "aggregate signer order mismatch")
        body = signed["body"]
        _exact_dict(body, body_fields, "invalid aggregate body")
        need(
            body["study"] == study and body["producer"] == producer and body["stage8"] == stage8,
            "aggregate join mismatch",
        )
        require(
            type(body["counts"]) is dict
            and type(body["checks"]) is dict
            and body["qualification"] in ("pending", "hold")
            and type(body["production"]) is bool
            and body["production"] is False,
            "invalid aggregate result",
        )
        bodies.append(body)
    need(all(body == bodies[0] for body in bodies[1:]), "aggregate attestations disagree")
    return key("verified-aggregate", [envelopes, bodies[0]])


def verify_production_aggregate(project_root, stage8, phase_inputs=None, *, now=None):
    """Recompute phase-8 science from cold inputs, then verify fixed-root signatures."""
    need(phase_inputs is not None, "phase 8 cold scientific inputs unavailable")
    registry = load_production_registry(project_root, now=now)
    root = fixed_authority_root()
    from . import decode

    try:
        registrar = decode((root / "registrar.json").read_bytes())
    except OSError as exc:
        raise Hold("registrar pin unavailable") from exc
    require(type(registrar) is list and len(registrar) == 2, "invalid registrar pin")
    trust = _fixed_trust(root, registrar[0], registrar[1], registry["grants"])
    expected_actors = []
    for role in ("evaluation", "auditor1", "auditor2"):
        matches = [row[0] for row in registry["grants"] if row[2:4] == ["evaluation", role]]
        need(len(matches) == 1, "aggregate auditor grant unavailable")
        expected_actors.append(matches[0])
    evaluation = _valid_path(registry["roots"]["evaluation"])
    aggregate = _read_canonical_file(
        _valid_path(str(evaluation / "8" / "store")) / "aggregate.json",
        limit=min(MAX_STORE_FILE_BYTES, registry["quotas"][store_order().index((8, "evaluation"))]),
        label="store aggregate",
    )
    need(type(aggregate) is list and len(aggregate) == 3, "aggregate attestations incomplete")
    first = aggregate[0]
    need(type(first) is dict and type(first.get("body")) is dict, "aggregate body unavailable")
    declared = {name: first["body"].get(name) for name in ("counts", "checks")}
    from .evidence import recompute_reuse_aggregate

    recompute_reuse_aggregate(phase_inputs, declared)
    return _verify_aggregate_envelopes(
        aggregate,
        authenticate=trust.verify,
        expected_actors=expected_actors,
        study=registry["study"],
        producer=registry["producer"],
        stage8=stage8,
    )


def _cold_payload_rows(replayed, kind, fields):
    """Decode exact canonical payloads retained from authenticated operations."""
    from . import decode

    selected = [row for row in replayed if row.get("kind") == kind]
    decoded = []
    for row in selected:
        require(type(row.get("payload")) is bytes, "cold operation payload unavailable")
        value = decode(row["payload"])
        require(type(value) is dict and set(value) == fields, "invalid cold operation payload")
        decoded.append((row, value))
    return decoded


def _read_canonical_file(path, *, limit, label):
    """Read one bounded canonical file without following or accepting hard links."""
    from . import decode, encode

    try:
        info = path.lstat()
        need(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, f"{label} unavailable")
        need(info.st_size <= limit, f"{label} exceeds allowance")
        descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(descriptor, "rb") as stream:
            opened = os.fstat(stream.fileno())
            need(
                stat.S_ISREG(opened.st_mode)
                and opened.st_dev == info.st_dev
                and opened.st_ino == info.st_ino
                and opened.st_nlink == 1,
                f"{label} changed",
            )
            raw = stream.read(limit + 1)
        need(len(raw) <= limit, f"{label} exceeds allowance")
    except OSError as exc:
        raise Hold(f"{label} unavailable") from exc
    try:
        value = decode(raw)
    except (TypeError, ValueError) as exc:
        raise Hold(f"{label} malformed") from exc
    require(encode(value) == raw, f"noncanonical {label}")
    return value


def read_production_store_chain(project_root, *, now=None):
    """Rebuild the 15 records from frozen lane stores and coordinator claim slots."""
    registry = load_production_registry(project_root, now=now)
    stores = store_order()
    records = []
    previous = None
    claim_slots = set()
    for lane in ("intake", "open", "evaluation"):
        root = _valid_path(registry["roots"][lane])
        expected_phases = {str(phase) for phase in PHASES if lane in _LANES[phase]}
        try:
            actual_phases = {child.name for child in root.iterdir()}
        except OSError as exc:
            raise Hold("lane root unavailable") from exc
        need(actual_phases == expected_phases, "lane root directory set mismatch")
    for phase in PHASES:
        phase_lanes = _LANES[phase]
        ready_envelopes = []
        phase_records = []
        for lane in phase_lanes:
            lane_root = _valid_path(registry["roots"][lane])
            directory = _valid_path(str(lane_root / str(phase) / "store"))
            quota = registry["quotas"][stores.index((phase, lane))]
            expected = {
                "evidence.sqlite3",
                "plan.json",
                "approvals.json",
                "ready.json",
                "permit.json",
                "completion.json",
            }
            if phase == 8:
                expected.add("aggregate.json")
            try:
                actual = {child.name for child in directory.iterdir()}
            except OSError as exc:
                raise Hold("lane store unavailable") from exc
            need(actual == expected, "lane store file set mismatch")
            allowance = min(MAX_STORE_FILE_BYTES, quota)
            plan = _read_canonical_file(
                directory / "plan.json", limit=allowance, label="store plan"
            )
            approvals = _read_canonical_file(
                directory / "approvals.json", limit=allowance, label="store approvals"
            )
            ready = _read_canonical_file(
                directory / "ready.json", limit=allowance, label="store ready"
            )
            permit = _read_canonical_file(
                directory / "permit.json", limit=allowance, label="store permit"
            )
            completion = _read_canonical_file(
                directory / "completion.json", limit=allowance, label="store completion"
            )
            if phase == 8:
                _read_canonical_file(
                    directory / "aggregate.json", limit=allowance, label="store aggregate"
                )
            need(type(approvals) is list, "invalid store approvals")
            phase_records.append(
                {
                    "phase": phase,
                    "lane": lane,
                    "plan": plan,
                    "approvals": approvals,
                    "ready": ready,
                    "permit": permit,
                    "completion": completion,
                }
            )
            ready_envelopes.append(ready)
        coordinator = _valid_path(registry["roots"]["coordinator"])
        claim_slot = _valid_path(
            str(coordinator / key("claim-slot", [registry["study"], previous or ZERO]))
        )
        claim_slots.add(claim_slot.name)
        claim_path = claim_slot / "claim.json"
        claim = _read_canonical_file(claim_path, limit=1 << 20, label="coordinator claim")
        for record in phase_records:
            record["claim"] = claim
        records.extend(phase_records)
        completion_ids = [key("completion", row["completion"]) for row in phase_records]
        previous = key("join", [registry["study"], phase, previous, completion_ids])
    coordinator = _valid_path(registry["roots"]["coordinator"])
    try:
        actual_claim_slots = {child.name for child in coordinator.iterdir()}
    except OSError as exc:
        raise Hold("coordinator root unavailable") from exc
    need(actual_claim_slots == claim_slots, "coordinator claim directory set mismatch")
    return records


def verify_production_custody(project_root, *, now=None):
    """Cold-check stores, raw grade packets, and phase-8 scientific inputs."""
    registry = load_production_registry(project_root, now=now)
    records = read_production_store_chain(project_root, now=now)
    final = verify_production_store_chain(records, project_root, now=now)
    receipts = []
    phase_inputs = []
    order = store_order()
    for index, ((phase, lane), record) in enumerate(zip(order, records, strict=True)):
        ready = record["ready"]["body"]
        completion = record["completion"]["body"]
        lane_root = _valid_path(registry["roots"][lane])
        directory = lane_root / str(phase) / "store"
        quota = registry["quotas"][index]
        binding = {
            "study": ready["study"],
            "producer": ready["producer"],
            "catalogue": ready["catalogue"],
            "grants": ready["grants"],
            "roles": ready["roles"],
            "parent": ready["previous"] or ZERO,
            "phase": str(phase),
            "lane": lane,
            "actor": ready["operator"],
            "permit": key("permit", record["permit"]),
        }
        local = ready["local"]
        replayed = replay_production_ledger(
            directory,
            binding,
            quota,
            completion["ledger"],
            record,
            previous=ready["previous"],
            local=local,
            project_root=project_root,
            now=now,
            payload_kinds=(
                COLD_PAYLOAD_KINDS if phase in ("7a", "7b") and lane == "evaluation" else ()
            ),
        )
        if phase in ("7a", "7b") and lane == "evaluation":
            input_rows = _cold_payload_rows(
                replayed,
                "reuse-phase-input",
                {"phase", "rows", "joined", "selected", "views", "proposals"},
            )
            plan_rows = _cold_payload_rows(replayed, "grade-plan", {"plan", "roster"})
            outcome_rows = _cold_payload_rows(replayed, "grade-outcome", {"receipts", "outcome"})
            need(len(input_rows) == 1, "cold phase input operation missing or duplicated")
            need(len(plan_rows) == 1, "cold grade plan operation missing or duplicated")
            need(len(outcome_rows) == 1, "cold grade outcome operation missing or duplicated")
            input_operation, phase_input = input_rows[0]
            plan_operation, plan_packet = plan_rows[0]
            outcome_operation, outcome_packet = outcome_rows[0]
            plan, roster = plan_packet["plan"], plan_packet["roster"]
            outcome = outcome_packet["outcome"]
            require(
                phase_input["phase"] == phase
                and input_operation["subject"] == key("reuse-phase-input", phase)
                and input_operation["task"] is None,
                "cold phase input operation binding mismatch",
            )
            from .assembly import grade_key_roster, reuse_population, reuse_workload

            population = reuse_population(
                phase_input["rows"],
                phase_input["joined"],
                phase,
                phase_input["views"],
                phase_input["selected"],
            )
            workload = reuse_workload(population, phase_input["proposals"])
            recomputed_roster = grade_key_roster(phase_input["proposals"])
            need(roster == recomputed_roster, "cold grade roster differs from proposal matrix")
            need(
                plan.get("proposal_root") == workload["proposal_root"]
                and plan.get("grade_key_root") == workload["grade_key_root"]
                and plan.get("physical_receipts") == workload["physical_receipts"],
                "cold grade plan differs from recomputed workload",
            )
            need(
                plan_operation["subject"] == plan.get("run_id")
                and plan_operation["task"] is None
                and outcome_operation["subject"] == plan.get("run_id")
                and outcome_operation["task"] is None
                and input_operation["ordinal"] < plan_operation["ordinal"]
                and outcome_operation["ordinal"] > plan_operation["ordinal"],
                "cold grade operation binding mismatch",
            )
            grade_operations = [row for row in replayed if row.get("kind") == "grades"]
            expected_grade_operations = [
                (grade_id, full_key[1])
                for grade_id, full_key, _proposal_ids in roster["grade_keys"]
                for _ in (1, 2)
            ]
            actual_grade_operations = [
                (row["subject"], row["task"])
                for row in sorted(grade_operations, key=lambda item: item["ordinal"])
            ]
            need(
                actual_grade_operations == expected_grade_operations,
                "raw grade operation roster differs from signed plan",
            )
            need(
                all(
                    plan_operation["ordinal"] < row["ordinal"] < outcome_operation["ordinal"]
                    for row in grade_operations
                ),
                "grade operations fall outside signed plan and outcome",
            )
            _registry, trust = _production_trust(project_root, now=now)
            authorized_roles = {
                grant[0]: grant[3]
                for grant in registry["grants"]
                if grant[2] == "evaluation" and grant[3] in {"grader", "rater1", "rater2"}
            }
            need(authorized_roles, "authorized grader roster unavailable")
            need(
                plan.get("signer_id") in authorized_roles
                and outcome.get("signer_id") in authorized_roles,
                "grade plan or outcome signer lacks an authorized grader role",
            )
            verified_outcome = verify_cold_grade_outcome(
                plan,
                roster,
                outcome_packet["receipts"],
                outcome,
                replayed,
                verify_plan=trust.verify,
                verify_outcome=trust.verify,
                authenticate=trust.verify,
                authorized_roles=authorized_roles,
            )
            phase_inputs.append(phase_input)
            receipts.append(
                {
                    "phase": phase,
                    "lane": lane,
                    "receipts": len(replayed),
                    "grade_outcome": verified_outcome,
                }
            )
        else:
            receipts.append({"phase": phase, "lane": lane, "receipts": len(replayed)})
    need(
        [item["phase"] for item in phase_inputs] == ["7a", "7b"],
        "both cold reuse phase inputs are required",
    )
    aggregate_id = verify_production_aggregate(project_root, final, phase_inputs, now=now)
    return {"final": final, "stores": receipts, "aggregate": aggregate_id}
