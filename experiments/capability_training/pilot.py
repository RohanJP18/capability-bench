"""Single-turn public ticket diagnostics. Never hand the policy the private environment."""

from __future__ import annotations

import json
import sqlite3
import time
from contextlib import AbstractContextManager
from pathlib import Path

from experiments.coding_rl_v2.package import digest, raw, tree_hash

ROOT = Path("results/capability-training")
SOURCE = Path("results/coding-rl-v2/release/tasks")
FROZEN = [
    "42ae7eba9a37fc4c210b4a310ede34a975653fa9029a052accf31a9ba85e6c5b",
    "9f1a917894da5357bb0e27897d6177615faae0dbea0ea57e8829f5cb2d60d8c3",
]
SOL = "gpt-6.1-sol"
RULES = """You are repairing a Python application. You have one submission.
Read the ticket and current files. Fix all defects. Output ONLY a nonempty JSON array of edits.
Each edit is a three-element array [filename, exact_old_substring, replacement_substring].
Use the existing bare .py filenames only. Each search string must match exactly once, with exact
spacing and escaped newlines as needed. Apply edits in order. You can replace any amount of code.
Example format: [["foo.py","return x+1","return x-1"]]
No markdown or explanation.
"""


def public(i):
    path = SOURCE / f"task-{i}"
    if i not in (1, 2) or tree_hash(path) != FROZEN[i - 1]:
        raise ValueError("version")
    files = {
        f.name: f.read_text(encoding="utf8")
        for f in sorted((path / "environment/app").glob("*.py"))
    }
    prompt = RULES + "\n" + (path / "instruction.md").read_text(encoding="utf8")
    for f, text in files.items():
        prompt += f"\n--- {f} ---\n{text}"
    return prompt, files


def apply(files, answer):
    try:
        edits = json.loads(answer)
    except (ValueError, RecursionError) as err:
        raise ValueError("invalid JSON") from err
    if type(edits) is not list or not edits:
        raise ValueError("missing edit")
    updated = files.copy()
    for edit in edits:
        if type(edit) is not list or len(edit) != 3 or not all(isinstance(x, str) for x in edit):
            raise ValueError("bad edit")
        f, old, new = edit
        if f not in files or not old or updated[f].count(old) != 1:
            raise ValueError("file or match")
        updated[f] = updated[f].replace(old, new)
        updated[f].encode("utf8")
    return {k: v for k, v in updated.items() if v != files[k]}


class Ledger(AbstractContextManager):
    def __init__(self, root=ROOT):
        self.db = sqlite3.connect(root / "pilot.sqlite", timeout=60)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("""CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, policy TEXT,
         prompt TEXT,reserved REAL,started REAL,answer TEXT,record TEXT)""")

    def start(self, id, provider, prompt, amount):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            total = self.db.execute("SELECT coalesce(sum(reserved),0) FROM runs").fetchone()[0]
            if (
                not 0 <= amount <= 5 - total
                or self.db.execute("SELECT id FROM runs WHERE id=?", (id,)).fetchone()
            ):
                raise ValueError("duplicate or budget")
            self.db.execute(
                "INSERT INTO runs VALUES(?,?,?,?,?,NULL,NULL)",
                (id, provider, prompt, amount, time.time()),
            )

    def collect(self, id, answer):
        with self.db:
            if (
                self.db.execute(
                    "UPDATE runs SET answer=? WHERE id=? AND answer IS NULL", (raw(answer), id)
                ).rowcount
                != 1
            ):
                raise ValueError("already answered")

    def finish(self, id, receipt):
        with self.db:
            if (
                self.db.execute(
                    "UPDATE runs SET record=? WHERE id=? AND record IS NULL", (raw(receipt), id)
                ).rowcount
                != 1
            ):
                raise ValueError("duplicate score")

    def __exit__(self, *exc):
        self.db.close()


def local():
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    torch.set_num_threads(3)
    tok = AutoTokenizer.from_pretrained(ROOT / "model", local_files_only=True)
    model = AutoModelForCausalLM.from_pretrained(
        ROOT / "model",
        dtype=torch.bfloat16,
        device_map={"": "cuda:0"},
        local_files_only=True,
        use_safetensors=True,
    ).eval()

    def infer(prompt):
        text = tok.apply_chat_template(
            [dict(role="user", content=prompt)],
            tokenize=False,
            add_generation_prompt=True,
            enable_thinking=False,
        )
        x = tok(text, return_tensors="pt").to("cuda:0")
        with torch.inference_mode():
            y = model.generate(
                **x, do_sample=False, max_new_tokens=1536, pad_token_id=tok.pad_token_id
            )
        response = y[0, x.input_ids.shape[1] :].tolist()
        output = tok.decode(response, skip_special_tokens=True)
        if "<think>" in output:
            output = output.split("</think>", 1)[-1] if "</think>" in output else ""
        return dict(
            output=output,
            input_tokens=x.input_ids.shape[1],
            output_tokens=len(response),
            completed=response[-1] in (tok.eos_token_id, 151643),
            peak_gpu=torch.cuda.max_memory_allocated(),
            checkpoint=json.loads((ROOT / "weights.json").read_bytes())["rev"],
        )

    return infer


def submit(name, i, solver, paid=False):
    prompt, _ = public(i)
    with Ledger() as db:
        db.start(name, SOL if paid else "Qwen3-1.7B", prompt, 0.5 if paid else 0)
        t = time.monotonic()
        try:
            res = solver(prompt)
            res["elapsed"] = time.monotonic() - t
            db.collect(name, res)
            print(
                name,
                res["completed"],
                res.get("input_tokens"),
                res.get("output_tokens"),
                res["elapsed"],
                flush=True,
            )
        except Exception as e:
            db.finish(name, dict(reward=None, status=type(e).__name__))
            print(name, type(e).__name__, flush=True)
            raise


def grade(name, i):
    from .rollouts.harbor import run

    with Ledger() as db:
        prompt, answer, r = db.db.execute(
            "SELECT prompt,answer,record FROM runs WHERE id=?", (name,)
        ).fetchone()
        if r or not answer:
            raise ValueError("not ready")
        text, files = public(i)
        if text != prompt:
            raise ValueError("prompt drift")
        data = json.loads(answer)
        if not data["completed"]:
            result = dict(status="incomplete", reward=None)
        else:
            try:
                edits = apply(files, data["output"])
            except ValueError as e:
                result = dict(status="invalid_action", reason=str(e), reward=0)
            else:
                result = run(SOURCE / f"task-{i}", edits, ROOT / "harbor" / name)
                result.update(status=result["reason"], edits=digest(edits))
        db.finish(name, result)
        print(name, result["status"], result["reward"], flush=True)


if __name__ == "__main__":
    solve = local()
    for i in [1, 2]:
        submit(f"q{i}", i, solve)
