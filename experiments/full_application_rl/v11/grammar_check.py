"""Differential CPU check of the frozen V9 processor and a separate timing harness."""

import json
import math
import platform
import time
from pathlib import Path
from statistics import median

import torch
import transformers

from .. import core, policy, replay
from ..replay import require
from ..v9 import grammar
from .objective import log_policy

MODEL = policy.V7 / "model"
WIDTH = 151936  # Qwen3-1.7B output head, including padded columns


def tokenizer():
    manifest = json.loads((policy.V7 / "weights.json").read_bytes())
    for name in (
        "config.json",
        "merges.txt",
        "vocab.json",
        "tokenizer.json",
        "tokenizer_config.json",
    ):
        require(policy.sha(MODEL / name) == manifest["files"][name], "tokenizer drift")
    require(json.loads((MODEL / "config.json").read_bytes())["vocab_size"] == WIDTH, "width")
    return replay.tokenizer()


class Reference:
    """Enumerate legal headers for tiny files. Decode whole payloads for EOS.

    This uses neither V9's compressed decimal branches nor its byte fragments.
    For a nonterminal payload continuation, only ASCII delimiters and NUL
    matter. Evaluate those over each vocabulary piece via the actual decoder.
    """

    def __init__(self, tok):
        self.tok = tok
        self.vocab_size = len(tok)
        self.special = set(tok.all_special_ids)
        pieces = tok.backend_tokenizer.decode_batch(
            [[i] for i in range(self.vocab_size)], skip_special_tokens=False
        )
        self.payload = {}
        for sep in (" ", "\n"):
            for first in (False, True):
                allowed = [
                    i not in self.special
                    and bool(text)
                    and "\0" not in text
                    and (not first or text.startswith(sep))
                    and (sep == "\n" or ("\n" not in text and "\r" not in text))
                    for i, text in enumerate(pieces)
                ]
                self.payload[sep, first] = torch.tensor(
                    allowed + [False] * (WIDTH - self.vocab_size)
                )

    def encode(self, text):
        return self.tok.encode(text, add_special_tokens=False)

    def _headers(self, files):
        commands = [(name, "") for name in ("ls", "test", "submit", "diff")]
        commands += [("find", " "), ("run", " ")]
        for name, count in files:
            commands.append((f"write {name}", "\n"))
            if count:
                commands.append((f"read {name}", ""))
            for n in range(1, count + 1):
                commands.extend([(f"read {name} {n}", ""), (f"edit {name} {n}", " ")])
        return [(self.encode(text), sep) for text, sep in commands]

    def mask(self, files, ids):
        out = torch.zeros(WIDTH, dtype=torch.bool)
        if self.special.intersection(ids) or any(i < 0 or i >= self.vocab_size for i in ids):
            return out
        shape = tuple(sorted((k, len(v.splitlines())) for k, v in files.items()))
        for header, sep in self._headers(shape):
            if len(ids) < len(header):
                if header[: len(ids)] == ids:
                    out[header[len(ids)]] = True
                continue
            if ids[: len(header)] != header:
                continue
            tail = ids[len(header) :]
            if not sep:
                if not tail:
                    out[self.tok.eos_token_id] = True
                continue
            body = self.tok.decode(tail, clean_up_tokenization_spaces=False)
            if tail and (
                not body.startswith(sep)
                or "\0" in body
                or (sep == " " and ("\r" in body or "\n" in body))
            ):
                continue
            out |= self.payload[sep, not tail]
            if body.strip():
                out[self.tok.eos_token_id] = True
        return out


def _long(oracle):
    return oracle.encode("run") + oracle.encode(" x") * 159


@torch.no_grad()
def verify(oracle):
    tok = oracle.tok
    eos = tok.eos_token_id
    scores = torch.linspace(-2, 2, WIDTH).unsqueeze(0)
    total, max_error = 0, 0.0

    def compare(proc, files, ids):
        nonlocal total, max_error
        actual = proc(torch.tensor([[9, *ids]]), scores)
        mask = oracle.mask(files, ids).unsqueeze(0)
        mismatch = torch.isfinite(actual) != mask
        if mismatch.any():
            bad = mismatch[0].nonzero().flatten()[:8].tolist()
            raise ValueError(f"mask differs at prefix {ids}, tokens {bad}")
        require(torch.equal(actual, scores.masked_fill(~mask, -torch.inf)), "changed scores")
        require(grammar.validate(tok, files, ids + [eos]) == bool(mask[0, eos]), "replay EOS")
        if mask.any():
            # Verify constrained scoring uses exactly the live processor's support.
            lp = log_policy(scores, mask, 0.8)
            sampled = (actual / 0.8).log_softmax(-1)
            max_error = max(max_error, (lp[mask] - sampled[mask]).abs().max().item())
        total += 1
        return mask[0]

    episode = core.reset(core.Public("test", {"a.py": "x\n", "empty.py": ""}, [], []), 0)
    counts = []
    for write in (None, "write a.py\n" + "x\n" * 12, "write a.py\ny"):
        if write:
            require(episode.step(write)["status"] == "edited", "file update")
        files = episode.files
        counts.append(len(files["a.py"].splitlines()))
        for text in ("read a.py 1", "edit a.py 1", "read a.py 12", "edit a.py 12 x"):
            ids = oracle.encode(text)
            compare(grammar.Processor(tok, [files], 1), files, ids)
    require(episode.step("edit a.py 1 z")["status"] == "edited", "line edit")
    probes = [
        "ls",
        "submit",
        "test",
        "diff",
        "find \u2002",
        "find \u2002x",
        "run echo 你好",
        "edit a.py 1 return €",
        "edit a.py 1   ",
        "write empty.py\n\u205f",
        "write empty.py\n\nλ = 1\n",
        "read a.py",
        "read a.py 1",
    ]
    for ids in [*(oracle.encode(text) for text in probes), _long(oracle)]:
        proc = grammar.Processor(tok, [files], 1)
        for i in range(len(ids) + 1):
            mask = compare(proc, files, ids[:i])
            if i < len(ids):
                require(bool(mask[ids[i]]), "unexpected rejected prefix")
        if mask[eos]:
            require(not grammar.validate(tok, files, ids + [eos, eos]), "repeated EOS")
    for text in ("read missing.py", "read empty.py", "edit a.py 0 x", "run x\nls", "find \0"):
        ids = oracle.encode(text)
        require(
            not oracle.mask(files, ids).any() and not grammar.validate(tok, files, ids), "invalid"
        )

    # Same prefix in two slots has different legal continuations.
    pair = [files, {"a.py": "x\n" * 12}]
    ids = oracle.encode("edit a.py 1")
    actual = grammar.Processor(tok, pair, 1)(
        torch.tensor([[1, *ids], [2, *ids]]), scores.expand(2, -1)
    )
    for i, workspace in enumerate(pair):
        require(torch.equal(torch.isfinite(actual[i]), oracle.mask(workspace, ids)), "slot mask")
    require(max_error < 1e-5, "masked likelihood drift")
    return dict(masks=total + 2, width=WIDTH, max_logp_error=max_error, line_counts=counts)


def _stats(samples):
    return dict(
        n=len(samples),
        median_ms=median(samples),
        p95_ms=sorted(samples)[math.ceil(len(samples) * 0.95) - 1],
    )


@torch.no_grad()
def measure(oracle, repeats=5):
    """Isolate warm table lookup vs replaying the same prefix at unchanged width."""
    files = {"a.py": "x\n" * 12}
    scores = torch.zeros(1, WIDTH)
    ids = _long(oracle)
    inputs = [torch.tensor([[1, *ids[:i]]]) for i in range(len(ids) + 1)]
    samples = {k: {"incremental": [], "replay": []} for k in ("early", "late")}
    build, tables = [], []
    for _ in range(repeats):
        start = time.perf_counter_ns()
        proc = grammar.Processor(oracle.tok, [files], 1)
        middle = time.perf_counter_ns()
        proc(inputs[0], scores)
        end = time.perf_counter_ns()
        build.append((middle - start) / 1e6)
        tables.append((end - middle) / 1e6)
        for i, prefix in enumerate(inputs[1:], 1):
            start = time.perf_counter_ns()
            incremental = proc(prefix, scores)
            middle = time.perf_counter_ns()
            if i <= 8 or i > len(ids) - 8:
                replayed = proc(prefix, scores)
                end = time.perf_counter_ns()
                require(torch.equal(incremental, replayed), "incremental mask")
                bucket = samples["early" if i <= 8 else "late"]
                bucket["incremental"].append((middle - start) / 1e6)
                bucket["replay"].append((end - middle) / 1e6)
    result = {k: {mode: _stats(v) for mode, v in pair.items()} for k, pair in samples.items()}
    tensors = (proc.columns, proc.transitions, proc.allowed, proc.starts)
    result.update(
        build=_stats(build),
        tables_and_first_mask=_stats(tables),
        positions=len(ids),
        table_bytes=sum(t.numel() * t.element_size() for t in tensors),
    )
    return result


if __name__ == "__main__":
    torch.set_num_threads(1)
    oracle = Reference(tokenizer())
    start = time.perf_counter()
    checked = verify(oracle)
    checked["seconds"] = time.perf_counter() - start
    print(
        json.dumps(
            dict(
                cpu=platform.processor(),
                torch=str(torch.__version__),
                python=platform.python_version(),
                transformers=transformers.__version__,
                threads=torch.get_num_threads(),
                grammar_sha256=policy.sha(Path(grammar.__file__)),
                vocabulary=len(oracle.tok),
                verified=checked,
                warm_cpu=measure(oracle),
            ),
            indent=2,
            allow_nan=False,
        )
    )
