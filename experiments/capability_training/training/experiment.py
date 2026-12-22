"""SFT stage, frozen adapter identities and replay guards."""

import hashlib
import json
import time
from pathlib import Path

from experiments.coding_rl_v2.package import digest

from ..pilot import ROOT, Ledger
from ..verification.audit import LOCK, frozen
from . import compute as c
from .public_data import validate
from .records import Study

SPECS = Path("specs/002-capability-training")
CODE = Path(__file__).resolve().parents[1]


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def require_controls(rows, ts):
    from ..execution import key

    desired = {
        (t["id"], v, int(v != "old"), "mismatch" if v == "old" else "pass", key(t, t[v]))
        for t in ts
        for v in ("old", "new", "alternate")
    }
    actual = {(r["id"], r["version"], r["reward"], r["reason"], r["grade_key"]) for r in rows}
    if len(rows) != 270 or len(desired) != 270 or actual != desired:
        raise ValueError("missing or unexpected control")


def environment():
    from ..fetch import REV

    weights = json.loads((ROOT / "weights.json").read_bytes())
    if (
        weights["rev"] != REV
        or len(weights["files"]) != 10
        or any(sha(ROOT / "model" / n) != h for n, h in weights["files"].items())
    ):
        raise ValueError("model files changed")

    controls = json.loads((ROOT / "generation/docker-controls.json").read_bytes())
    assert controls["manifest"] == LOCK and not controls["bad"] and controls["count"] == 270
    require_controls(controls["controls"], frozen())
    with Ledger() as ledger:
        for name in ("q1", "q2", "s10", "s20"):
            r = ledger.db.execute("SELECT record FROM runs WHERE id=?", (name,)).fetchone()
            assert r and r[0] and json.loads(r[0])["reward"] in (0, 1)
    assert len(json.loads((ROOT / "development.json").read_bytes())) == 20
    files = [
        SPECS / "protocol.md",
        SPECS / "spec.md",
        ROOT / "weights.json",
        ROOT / "public/control.jsonl",
        CODE / "execution.py",
        CODE / "training/compute.py",
        CODE / "training/experiment.py",
        CODE / "training/records.py",
        CODE / "training/public_data.py",
        CODE / "verification/audit.py",
        ROOT / "generation/docker-controls.json",
        ROOT / "development.json",
        CODE / "training/policy.py",
        CODE / "evaluation/paired.py",
        CODE / "evaluation/STATISTICS.md",
        CODE / "requirements-win.txt",
        ROOT / "generation/manifest.json",
    ]
    config = {f.name: sha(f) for f in files}
    path = ROOT / "freeze-final.json"
    if path.exists():
        if config != json.loads(path.read_bytes()):
            raise ValueError("pre-registration drift")
    else:
        with path.open("x") as f:
            json.dump(config, f, indent=2)
    return digest(config)


def logits_hash(model, check):
    import torch

    with torch.no_grad():
        ids = torch.tensor([check["prefix"]], device="cuda")
        logits = model.get_base_model()(input_ids=ids, use_cache=False, logits_to_keep=1).logits
        return hashlib.sha256(logits.float().cpu().numpy().tobytes()).hexdigest()


def checkpoint(model, tok, arm, seed, check):
    """PEFT format. Perturb weights, reload, then compare log probabilities."""
    import torch
    from peft import get_peft_model_state_dict, set_peft_model_state_dict
    from safetensors.torch import load_file

    path = ROOT / "adapters" / f"{arm}-{seed}"
    path.mkdir(parents=True)
    model.eval()
    with torch.no_grad():
        before = c.likelihood(model, tok, [check])[0].cpu()
    probe_hash = logits_hash(model, check)
    model.save_pretrained(path, safe_serialization=True, save_embedding_layers=False)
    file = path / "adapter_model.safetensors"
    c.reset(model, seed + 1)
    state = load_file(file)
    if set(state) != set(get_peft_model_state_dict(model)):
        raise RuntimeError("adapter keys")
    set_peft_model_state_dict(model, state)
    model.eval()
    with torch.no_grad():
        after = c.likelihood(model, tok, [check])[0].cpu()
    error = (before - after).abs().max().item()
    if probe_hash != logits_hash(model, check):
        raise ValueError("logit mismatch")
    if not torch.allclose(before, after, rtol=1e-5, atol=1e-5):
        raise ValueError("adapter verification")
    return dict(
        file=str(file.as_posix()),
        sha256=sha(file),
        logp=before.tolist(),
        logits_sha256=probe_hash,
        probe=check["id"],
        reload_max_abs=error,
    )


def load(model, db, arm, seed):
    from peft import set_peft_model_state_dict
    from safetensors.torch import load_file

    obj = db.read(f"{arm}-{seed}")["adapter"]
    path = Path(obj["file"])
    if obj["sha256"] != sha(path):
        raise ValueError("adapter drift")
    set_peft_model_state_dict(model, load_file(path))
    model.eval()
    return obj["sha256"]


def run():
    import torch

    config = environment()
    model, tok = c.initialize()
    pub = sorted([c.encode(tok, r) for r in validate()], key=lambda r: (len(r["label"]), r["id"]))[
        :40
    ]
    our = [c.encode(tok, r) for r in frozen() if r["split"] == "train"]
    if max(len(r["prefix"]) + len(r["label"]) for r in pub + our) > c.WIDTH:
        raise ValueError("SFT pad budget")
    with Study() as db:
        for seed in c.SEEDS:
            plan = c.sft_plan(pub, our, seed)
            for arm in ("public", "ours"):
                name = f"{arm}-{seed}"
                if db.done(name):
                    db.read(name)
                    continue
                c.reset(model, seed)
                before = time.monotonic()
                torch.cuda.reset_peak_memory_stats()
                db.claim(name, dict(seed=seed, arm=arm, plan_hash=digest(plan), protocol=config))
                trace = c.supervise(model, tok, plan, arm)
                adapter = checkpoint(model, tok, arm, seed, our[0])
                result = dict(
                    arm=arm,
                    seed=seed,
                    trace=trace,
                    adapter=adapter,
                    elapsed=time.monotonic() - before,
                    peak_gpu=torch.cuda.max_memory_allocated(),
                    trainable=sum(p.numel() for p in c.trained(model)),
                    tokens=sum(r["tokens"] for r in trace),
                    plan_hash=digest(plan),
                    padded_tokens=c.WIDTH * 160,
                    protocol=config,
                )
                db.commit(name, result)
                print("verified", name, result["tokens"], result["elapsed"], flush=True)
            assert db.read(f"public-{seed}")["tokens"] == db.read(f"ours-{seed}")["tokens"]


if __name__ == "__main__":
    run()
