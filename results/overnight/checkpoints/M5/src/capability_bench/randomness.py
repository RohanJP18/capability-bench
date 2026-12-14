import hashlib
import json

from pydantic import BaseModel


def canonical_json(value: object) -> bytes:
    def encode(obj):
        if isinstance(obj, BaseModel):
            return obj.model_dump(mode="json")
        raise TypeError(type(obj).__name__)

    return json.dumps(
        value,
        default=encode,
        ensure_ascii=False,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode()


def digest(value: object) -> str:
    return hashlib.sha256(canonical_json(value)).hexdigest()


def derive_seed(master: int, namespace: str, *parts: object) -> int:
    return int.from_bytes(
        hashlib.sha256(canonical_json([master, namespace, *parts])).digest()[:8], "big"
    )
