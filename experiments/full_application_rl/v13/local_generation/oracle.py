"""Reversible, type-exact frames. The acquisition prefix also runs inside the pinned worker."""

import json


def frame(value):
    count = 0

    def visit(x, d):
        nonlocal count
        count += 1
        if count > 4096 or d > 32:
            raise ValueError("frame too large")
        if x is None:
            return ["none", None]
        if type(x) is bool:
            return ["bool", x]
        if type(x) is int and -(2**63) <= x < 2**63:
            return ["int", x]
        if type(x) is str:
            x.encode()
            return ["str", x]
        if type(x) in (tuple, list):
            return [type(x).__name__, [visit(e, d + 1) for e in x]]
        if type(x) is dict and all(type(k) is str for k in x):
            for k in x:
                k.encode()
            return ["record", [[k, visit(v, d + 1)] for k, v in x.items()]]
        raise ValueError("unsupported value")

    result = visit(value, 0)
    if len(json.dumps(result, separators=(",", ":"))) > 65536:
        raise ValueError("oversize")
    return result


# Controller boundary
from dataclasses import dataclass  # noqa: E402 - excluded from the standalone worker


@dataclass(frozen=True)
class Raised:
    """A declared observation outside the ordinary return-value domain."""

    name: str


def unframe(data, *, declared=()):
    if type(data) is list and len(data) == 2 and data[0] == "exception":
        label = data[1]
        if (
            type(label) is not str
            or "." not in label
            or not all(p.isidentifier() for p in label.split("."))
            or type(declared) not in (tuple, list, frozenset)
            or label not in declared
            or len(json.dumps(data, ensure_ascii=True, separators=(",", ":"))) > 65536
        ):
            raise ValueError("undeclared exception")
        return Raised(label)

    def read(x, d):
        if d > 32 or type(x) is not list or len(x) != 2:
            raise ValueError("invalid frame")
        tag, v = x
        if tag in ("list", "tuple") and type(v) is list:
            seq = [read(e, d + 1) for e in v]
            return seq if tag == "list" else tuple(seq)
        if tag == "record" and type(v) is list:
            out = {}
            for row in v:
                if (
                    type(row) is not list
                    or len(row) != 2
                    or type(row[0]) is not str
                    or row[0] in out
                ):
                    raise ValueError("invalid field")
                out[row[0]] = read(row[1], d + 1)
            return out
        if type(v) in (int, bool, str, type(None)) and frame(v)[0] == tag:
            return v
        raise ValueError("invalid frame")

    result = read(data, 0)
    frame(result)
    return result


def _declared(domain):
    if type(domain) is not dict or "exceptions" not in domain:
        return ()
    labels = domain["exceptions"]
    if (
        type(labels) is not list
        or not labels
        or any(type(v) is not str for v in labels)
        or sorted(set(labels)) != labels
    ):
        raise ValueError("invalid exception declaration")
    for label in labels:
        unframe(["exception", label], declared=labels)
    return tuple(labels)


def behavior(source, requirements, public, domain, invariant, preservation, *, declared=()):
    from .sources import HEX, encode, key, require

    require(HEX.fullmatch(source) and HEX.fullmatch(requirements) and domain and invariant)
    seen = set()
    require(public and preservation)
    if declared:
        require(type(declared) in (list, tuple) and not _declared(domain))
        domain = dict(inputs=domain, exceptions=list(declared))
    allowed = _declared(domain)
    for arg, expected in public + preservation:
        unframe(arg)
        unframe(expected, declared=allowed)
        token = encode(arg)
        require(token not in seen)
        seen.add(token)
    payload = [source, requirements, public, domain, invariant, preservation]
    return dict(id=key("behavior", payload), payload=payload)


def ticket(spec, candidate, argument, observed, clean, kept):
    from .sources import HEX, encode, key, require

    require(behavior(*spec["payload"]) == spec and HEX.fullmatch(candidate))
    unframe(argument)
    allowed = _declared(spec["payload"][3])
    for item in (observed, clean):
        unframe(item, declared=allowed)
    expected = {encode(arg): v for arg, v in spec["payload"][2]}.get(encode(argument))
    require(expected is not None and encode(expected) == encode(clean))
    require(encode(observed) != encode(clean) and encode(kept) == encode(spec["payload"][-1]))
    return key(
        "ticket",
        [
            spec["id"],
            candidate,
            key("input", argument),
            key("failure", observed),
            key("preservation", kept),
            key("clean", clean),
            key("expectation", expected),
        ],
    )


def independent(roles):
    from .sources import require

    require(len(roles) >= 2)
    for k in ("actor", "role", "key"):
        require(all(type(r[k]) is str and r[k] for r in roles))
        require(len({r[k] for r in roles}) == len(roles), "shared authority")
    return True


def authorize(grants, keys, parents, now):
    import base64
    import hashlib
    import re

    from .sources import require

    independent(grants)
    actors = {}
    for grant in grants:
        name = grant["actor"]
        require(re.fullmatch("[a-zA-Z0-9_-]{1,64}", name) and name in keys)
        require(set(grant) == set("actor key role view expires scope parents".split()))
        require(
            grant["parents"] == parents and type(grant["expires"]) is int and now < grant["expires"]
        )
        raw = keys[name]
        require(re.fullmatch("ssh-ed25519 [A-Za-z0-9+/=]+", raw))
        keydata = base64.b64decode(raw.split()[1], validate=True)
        digest = base64.b64encode(hashlib.sha256(keydata).digest()).decode().rstrip("=")
        require(grant["key"] == "SHA256:" + digest)
        actors[name] = grant
    return actors


def verify_ssh(actor, public_key, message, signature):
    """Caller has pinned actor keys. This method never loads a private key."""
    import re
    import subprocess
    from pathlib import Path
    from tempfile import TemporaryDirectory

    from .sources import require

    require(re.fullmatch("[a-zA-Z0-9_-]{1,64}", actor))
    require(re.fullmatch("ssh-ed25519 [A-Za-z0-9+/=]+", public_key))
    require(type(signature) is str and len(signature) < 8192)
    with TemporaryDirectory() as folder:
        allow = Path(folder) / "allow"
        sig = Path(folder) / "sig"
        allow.write_bytes((actor + " " + public_key + "\n").encode("ascii"))
        sig.write_bytes(signature.encode("ascii"))
        result = subprocess.run(
            [
                "ssh-keygen",
                "-Y",
                "verify",
                "-f",
                str(allow),
                "-I",
                actor,
                "-n",
                "lg1",
                "-s",
                str(sig),
            ],
            input=message,
            capture_output=True,
            timeout=8,
        )
        require(result.returncode == 0, "detached receipt verification failed")


def range_panel():
    """Finite open development control. Two derivations share an author, so no authority."""
    from itertools import product

    from .sources import require

    bounds = [None, -2, -1, 0, 1, 2]
    output = {}
    for v, lo, hi in product([None, *range(-3, 4)], bounds, bounds):
        if lo is None and hi is None:
            continue
        if lo is not None and hi is not None and lo > hi:
            continue
        if (v, lo, hi) in ((0, 0, 0), (0, -1, 3)):
            continue
        first = v is not None and (lo is None or v >= lo) and (hi is None or v <= hi)
        start = -3 if lo is None else lo
        stop = 4 if hi is None else hi + 1
        require(first == (v in set(range(start, stop))), "oracle disagreement")
        output[v, lo, hi] = first
    return output
