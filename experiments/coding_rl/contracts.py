"""Strict actions and deterministic task identity, independent of API clients."""

import hashlib
import json
import os
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path

VERSION = "repair-v1"
FAMILIES = ("rack", "billing")
SPLITS = ("development", "profile", "train", "validation", "pilot", "confirmation", "test")
BASE = Path(__file__).resolve().parent


def encode(v):
    return json.dumps(v, allow_nan=False, ensure_ascii=True, sort_keys=True, separators=(",", ":"))


def digest(v):
    return hashlib.sha256(encode(v).encode()).hexdigest()


def fingerprint():
    return digest(
        {
            p.relative_to(BASE).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(BASE.rglob("*.py"))
        }
    )


def write(path, data):
    path = Path(path)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(
        json.dumps(data, allow_nan=False, indent=2, sort_keys=True) + "\n", encoding="utf8"
    )
    os.replace(tmp, path)


@dataclass(frozen=True)
class Job:
    family: str
    level: int
    split: str
    index: int

    def __post_init__(self):
        if (
            self.family not in FAMILIES
            or self.split not in SPLITS
            or type(self.level) is not int
            or not 1 <= self.level <= 3
            or type(self.index) is not int
            or self.index < 0
        ):
            raise ValueError("invalid job")

    @property
    def seed(self):
        return int(digest([VERSION, self.family, self.level, self.split, self.index])[:15], 16)

    @property
    def module(self):
        return import_module("." + self.family, __package__)

    def build(self):
        return self.module.generate(self.seed, self.level)


def jobs(split, n):
    for i in range(n):
        yield Job(FAMILIES[i % 2], i // 2 % 3 + 1, split, i // 6)


def action(mask):
    if type(mask) is not int or mask not in range(16):
        raise ValueError("invalid mask")
    return {"apply": [i for i in range(4) if mask & 1 << i]}


def parse(a):
    if type(a) is not dict or set(a) != {"apply"}:
        return None
    ids = a["apply"]
    if (
        type(ids) is not list
        or len(ids) > 4
        or any(type(i) is not int or i not in range(4) for i in ids)
        or len(set(ids)) != len(ids)
    ):
        return None
    return sum(1 << i for i in ids)


def unpack(raw):
    def unique(pairs):
        if len(pairs) != len(dict(pairs)):
            raise ValueError("duplicate key")
        return dict(pairs)

    try:
        return json.loads(raw, object_pairs_hook=unique)
    except (ValueError, TypeError, RecursionError):
        return None
