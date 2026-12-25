"""Versioned local generation pipeline with strict replay boundaries."""

import hashlib

from ..local_generation.sources import decode, encode


class Reject(ValueError):
    """A supplied record contradicts the frozen protocol."""


class Hold(RuntimeError):
    """Required evidence, authority, or resources are unavailable."""


def require(condition, reason="invalid record"):
    if not condition:
        raise Reject(reason)


def need(condition, reason="required evidence unavailable"):
    if not condition:
        raise Hold(reason)


def digest(raw):
    require(type(raw) is bytes)
    return hashlib.sha256(raw).hexdigest()


def key(domain, value):
    require(type(domain) is str and bool(domain))
    return digest(encode(["lg3", domain, value]))


def valid_id(value):
    return (
        type(value) is str
        and len(value) == 64
        and all(character in "0123456789abcdef" for character in value)
    )


__all__ = ["Hold", "Reject", "decode", "digest", "encode", "key", "need", "require", "valid_id"]
