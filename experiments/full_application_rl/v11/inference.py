"""One frozen local policy per child. The child receives only formatted public input."""

from pathlib import Path

from .. import policy
from ..v9 import train
from . import draw


def serve(conn, name, identity):
    model, tok = policy.c.initialize()
    if name == "base":
        policy.load(model, "base", 0)
    elif name == "clean-17":
        train.load_adapter(
            model, Path("results/full-application-rl/v10/adapters/clean-17"), identity
        )
    else:
        raise ValueError("policy")
    conn.send("ready")
    while True:
        try:
            prompt, keys, letter, limit = conn.recv()
        except EOFError:
            break
        result = draw.generate(model, tok, prompt, keys, letter, limit)
        conn.send(result)
