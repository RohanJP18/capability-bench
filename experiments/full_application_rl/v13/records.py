"""Immutable, non-executing Git object ingestion. Local discovery only."""

import hashlib
import json
import os
import re
import subprocess
import unicodedata
from dataclasses import dataclass
from pathlib import Path

ROOT = Path("results/full-application-rl/v13/generation-v1")
LOCK = {
    "jmespath/jmespath.py": "2812594e69d43098ef60f81f4efc404c071b0418",
    "pallets/click": "656c391b60c93f2cb052967f7e9c66a8d678900d",
    "pallets/itsdangerous": "672971d66a2ef9f85151e53283113f33d642dabd",
    "pallets/markupsafe": "4e111271b1494995708a9e878a10829b5e10c7ba",
    "pallets/werkzeug": "48d43973bb934b4dd918a071f88c59deea84fdf0",
    "psf/requests": "76dfda3dbbe33933fa68700320ad889a3b97aa6a",
    "pypa/packaging": "51b50e70b51e377dd3f3de6eb32abffb73918c67",
    "pyparsing/pyparsing": "3e477608609447c4000d49e86ec80a6548450760",
    "python-attrs/attrs": "48e79a8f89ca6b930b7b8524265d82613dfcabec",
    "python-babel/babel": "9406446c506924122ae8766e2ae891bb671a8e97",
    "python-semver/python-semver": "4b634fa144f4d2d065cf00ba723958a1c045de22",
}


def blob_id(data: bytes):
    if type(data) is not bytes:
        raise ValueError("raw bytes required")
    return hashlib.sha256(data).hexdigest()


def canonical(value):
    """No implicit numeric conversion, Unicode normalization or object-key coercion."""

    def check(x):
        if x is None or type(x) in (bool, int):
            return
        if type(x) is str:
            if not x.isascii() and (
                not unicodedata.is_normalized("NFC", x) or re.search(r"[\ud800-\udfff]", x)
            ):
                raise ValueError("invalid canonical string")
        elif isinstance(x, (list, tuple)):
            for child in x:
                check(child)
        elif isinstance(x, dict):
            for k, child in x.items():
                if type(k) is not str:
                    raise ValueError("non-text key")
                check(k)
                check(child)
        else:
            raise ValueError("unsupported canonical record")

    check(value)
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), allow_nan=False, ensure_ascii=True
    )


def digest(value):
    payload = canonical(value).encode("ascii")
    return hashlib.sha256(b"pr13.gen.1\x00" + payload).hexdigest()


def roster():
    ordered = sorted(LOCK, key=lambda k: hashlib.sha256(("pr13-g1/" + k).encode()).digest())
    return list(zip(ordered[:10], ["train"] * 5 + ["dev"] * 3 + ["sealed"] * 2, strict=True))


def check_ancestry(sources):
    seen = set()
    origins = set()
    for row in sources:
        ids = set(row["commits"])
        if not ids or seen & ids or row["origin"].casefold() in origins:
            raise ValueError("ambiguous family or shared commits")
        seen.update(ids)
        origins.add(row["origin"].casefold())


def valid_path(name):
    return (
        type(name) is str
        and 0 < len(name) < 250
        and unicodedata.is_normalized("NFC", name)
        and not any(s in name for s in ("\\", ":", "\x00", "\r", "\n"))
        and all(p not in ("", ".", "..") and p.casefold() != ".git" for p in name.split("/"))
    )


def license_type(text):
    t = " ".join(text.lower().split())
    if "permission is hereby granted, free of charge" in t and "without restriction" in t:
        return "MIT-like"
    if "redistribution and use in source and binary forms" in t and "disclaimer" in t:
        return "BSD-like"
    if all(
        x in t
        for x in (
            "apache license version 2.0",
            "2. grant of copyright license.",
            "9. accepting warranty or additional liability.",
        )
    ):
        return "Apache-2.0-like"
    return None


def _git(repo, *args, payload=None):
    # Only plumbing against owned bare inputs. No working tree or archive filters.
    return subprocess.run(
        ["git", "--no-replace-objects", "-C", str(repo), *args],
        input=payload,
        capture_output=True,
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_NO_LAZY_FETCH": "1"},
        check=True,
        timeout=40,
    ).stdout


def acquire(base=ROOT / "inputs"):
    """Explicit no-credential clone, never fetch or reset an existing local mirror."""
    base = Path(base)
    base.mkdir(parents=True, exist_ok=True)
    for origin, _role in roster():
        dest = base / (origin.replace("/", "--") + ".git")
        if not dest.exists():
            subprocess.run(
                [
                    "git",
                    "-c",
                    "credential.helper=",
                    "clone",
                    "--bare",
                    "--no-tags",
                    "--single-branch",
                    "--depth",
                    "220",
                    "https://github.com/" + origin + ".git",
                    str(dest),
                ],
                check=True,
                timeout=180,
                env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "Never"},
            )
        if _git(dest, "rev-parse", LOCK[origin] + "^{commit}").decode().strip() != LOCK[origin]:
            raise ValueError("pinned revision unavailable")


def snapshot(repo, revision):
    """Read exact regular Python and root license blobs. No extraction or imports."""
    if not re.fullmatch("[0-9a-f]{40}", revision):
        raise ValueError("immutable revision required")
    repo = Path(repo)
    if repo.is_symlink() or _git(repo, "rev-parse", "--is-bare-repository").strip() != b"true":
        raise ValueError("require bare repository")
    origin = _git(repo, "config", "--get", "remote.origin.url").decode().strip()
    resolved = [
        k for k, v in LOCK.items() if v == revision and origin == "https://github.com/" + k + ".git"
    ]
    if len(resolved) != 1:
        raise ValueError("wrong origin or revision")
    manifest = _git(repo, "ls-tree", "-rlz", revision).split(b"\x00")
    if len(manifest) > 20001:
        raise ValueError("file cap")
    wanted = []
    skipped = []
    names = set()
    total = 0
    for record in manifest:
        if not record:
            continue
        meta, name = record.decode("utf8").split("\t", 1)
        mode, kind, oid, size = meta.split()
        if not valid_path(name) or name.casefold() in names:
            raise ValueError("invalid or ambiguous path")
        names.add(name.casefold())
        if kind != "blob" or mode not in {"100644", "100755"}:
            skipped.append(name)
            continue
        total += int(size)
        if total > 256 * 1024**2:
            raise ValueError("byte cap")
        if name.endswith(".py") or re.fullmatch(r"licen[cs]e(?:\..+)?|copying", name, re.I):
            wanted.append((name, oid, int(size)))
    raw = _git(repo, "cat-file", "--batch", payload="".join(x[1] + "\n" for x in wanted).encode())
    pos = 0
    files = {}
    licenses = {}
    blobs = {}
    for name, oid, size in wanted:
        header = f"{oid} blob {size}\n".encode()
        if not raw.startswith(header, pos):
            raise ValueError("invalid Git frame")
        pos += len(header)
        data = raw[pos : pos + size]
        if len(data) != size or raw[pos + size : pos + size + 1] != b"\n":
            raise ValueError("short Git blob")
        pos += size + 1
        blobs[name] = blob_id(data)
        if name.endswith(".py"):
            files[name] = data.decode("utf-8-sig")
        else:
            licenses[name] = {
                "sha256": hashlib.sha256(data).hexdigest(),
                "recognition": license_type(data.decode("utf8", "replace")),
            }
    if not any(x["recognition"] for x in licenses.values()):
        raise ValueError("no recognized root grant")
    if pos != len(raw):
        raise ValueError("trailing objects")
    commits = _git(repo, "rev-list", "--max-count=220", revision).decode().splitlines()
    return {
        "origin": resolved[0],
        "revision": revision,
        "tree": digest(files),
        "raw_blobs": blobs,
        "licenses": licenses,
        "commits": commits,
        "files": len(files),
        "omitted_special": skipped,
        "rights": "discovery-only",
        "qualified": False,
    }, files


class _TestPaths(frozenset):
    pass


def test_files(native):
    """Resolve an externally locked native pytest inventory before proposal generation."""
    if type(native) is _TestPaths:
        return native
    paths = set()
    if type(native) is str:
        raise ValueError("inventory must contain paths or pytest node IDs")
    for item in native:
        if not isinstance(item, str):
            raise ValueError("invalid inventory")
        path = item.partition("::")[0].replace("\\", "/")
        if not valid_path(path):
            raise ValueError("invalid test path")
        paths.add(path.casefold())
    return _TestPaths(paths)


def path_role(name, *, native=()):
    if not valid_path(name) or not name.endswith(".py"):
        return None
    key = name.casefold()
    parts = key.split("/")
    dirs = set(parts[:-1])
    stem = parts[-1][:-3]
    if (
        key in test_files(native)
        or dirs & {"test", "tests", "testing", "testdata", "fixtures", "testsuite"}
        or stem in {"test", "tests", "conftest"}
        or stem.startswith(("test_", "tests_"))
        or stem.endswith(("_test", "_tests"))
    ):
        return "tests"
    if (
        dirs
        & {
            "docs",
            "doc",
            "examples",
            "example",
            "benchmarks",
            "bench",
            "tools",
            "scripts",
            ".github",
            "ci",
        }
        or parts[0] in {"perf", "performance", "tasks", "bin", "dest", "dist", "build", "benchmark"}
        or stem in {"setup", "noxfile", "toxfile", "hatch_build", "bench", "perftest"}
        or (len(parts) == 1 and stem.startswith("update_") and stem.endswith("_timestamp"))
    ):
        return None
    return "production"


def package_root(files):
    """Conservative discovery for a single conventional source package."""
    roots = set()
    for path in files:
        if path_role(path) != "production" or not path.endswith("/__init__.py"):
            continue
        prefix = path.removesuffix("__init__.py")
        name = prefix.removeprefix("src/").removesuffix("/")
        if name.isidentifier() and name != "src":
            roots.add(prefix)
    if len(roots) != 1:
        raise ValueError("missing or ambiguous package root")
    return roots.pop()


# P1 receipts have a separate domain. Existing generation IDs never acquire authority.
def content_id(domain: str, value) -> str:
    if type(domain) is not str or not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9._-]{0,79}", domain):
        raise ValueError("bad content domain")
    return blob_id(b"pr13.1." + domain.encode("ascii") + b"\x00" + canonical(value).encode("ascii"))


def decode_strict(raw: bytes):
    """Canonical JSON only. Round-trip comparison also rejects duplicate keys."""
    if type(raw) is not bytes:
        raise ValueError("missing bytes")
    try:
        obj = json.loads(raw.decode("utf8"))
        if raw == canonical(obj).encode("ascii"):
            return obj
    except RecursionError as err:
        raise ValueError("excessive nesting") from err
    raise ValueError("noncanonical or duplicate field")


def require_id(value):
    if type(value) is not str or not re.fullmatch("[0-9a-f]{64}", value):
        raise ValueError("invalid ID")
    return value


@dataclass(frozen=True)
class Blob:
    sha: str
    size: int
    media: str = "application/json"
    kind: str = "receipt"

    @classmethod
    def of(cls, raw: bytes):
        return cls(blob_id(raw), len(raw))

    def __post_init__(self):
        require_id(self.sha)
        if (
            type(self.size) is not int
            or not 0 <= self.size < 2**64
            or self.kind != "receipt"
            or self.media != "application/json"
        ):
            raise ValueError("invalid fixture blob")

    def wire(self):
        return {"sha": self.sha, "bytes": self.size, "media": self.media, "class": self.kind}

    def verify(self, raw):
        if self != Blob.of(raw):
            raise ValueError("artifact digest or length")


@dataclass(frozen=True)
class Receipt:
    """Typed fixture record. No external grant, signature or production authority."""

    stage: str
    study: str
    subject: str
    parents: tuple[str, ...]
    producer: str
    config: str
    artifacts: tuple[Blob, ...]
    state: str
    reason: str
    actor: str
    attempt: int
    scope: str = "fixture"

    def __post_init__(self):
        if (
            self.stage not in ("C01", "C12", "C04", "C05", "I")
            or self.scope != "fixture"
            or self.actor != "controller"
            or type(self.attempt) is not int
            or not 0 < self.attempt < 2**32
            or type(self.parents) is not tuple
            or type(self.artifacts) is not tuple
            or not self.artifacts
            or not all(type(x) is Blob for x in self.artifacts)
            or self.state
            not in ("ACCEPT", "REJECT", "QUARANTINE", "BLOCKED", "RUNNING", "SUPERSEDED")
            or type(self.reason) is not str
            or not self.reason.strip()
            or (self.reason == "OK") != (self.state == "ACCEPT")
        ):
            raise ValueError("invalid fixture authority or result")
        for key in (self.study, self.subject, self.producer, self.config, *self.parents):
            require_id(key)
        if len(set(self.parents)) != len(self.parents) or len(set(self.artifacts)) != len(
            self.artifacts
        ):
            raise ValueError("duplicate receipt dependencies")

    @property
    def authorizes_live(self):
        return False

    def wire(self):
        return dict(
            schema="pr13.1",
            stage=self.stage,
            study=self.study,
            subject=self.subject,
            parents=list(self.parents),
            producer=self.producer,
            config=self.config,
            artifacts=[x.wire() for x in self.artifacts],
            state=self.state,
            reason=self.reason,
            actor=self.actor,
            attempt=self.attempt,
            scope=self.scope,
        )

    @property
    def id(self):
        return content_id("receipt", self.wire())

    @classmethod
    def read(cls, obj):
        try:
            args = dict(obj)
            args.pop("schema")
            args["parents"] = tuple(args["parents"])
            args["artifacts"] = tuple(
                Blob(v["sha"], v["bytes"], v["media"], v["class"]) for v in args["artifacts"]
            )
            result = cls(**args)
            if result.wire() != obj:
                raise ValueError("noncanonical receipt")
            return result
        except (KeyError, TypeError) as exc:
            raise ValueError("malformed receipt") from exc
