"""Immutable repository specifications. Defects replace an existing executable line."""

from collections.abc import Callable
from dataclasses import dataclass
from random import Random
from typing import Any


@dataclass(frozen=True)
class Repo:
    name: str
    family: str
    ticket: str
    policy: str
    worker: str
    oracle: Callable[[list], Any]
    examples: list[list]
    generate: Callable[[Random], list]
    # defect lineage, correct implementation, injected bug, second valid implementation
    edits: list[tuple[str, str, str, str]]
