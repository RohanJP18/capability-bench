"""A positive intervention, negative controls and legacy path checks on synthetic data."""

import math
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from experiments.full_application_rl.v9 import train

torch = pytest.importorskip("torch")
from experiments.full_application_rl.v11 import control  # noqa: E402


def test_real_step_changes_only_adapter_and_improves_rewarded_probability():
    model = control.Tiny()
    baseline = model.base.detach().clone()
    rows = control.collect(model)
    result = control.step(model, rows)
    assert result["updated"] and result["policy_before"] != result["policy_after"]
    assert torch.equal(model.base, baseline) and model.base.grad is None
    assert model.adapter.tolist() == pytest.approx([0.25, -0.25])
    assert result["grad_norm"] == pytest.approx(math.sqrt(2) * 0.625)
    before, after = result["before"], result["after"]
    assert before["ratios"] == [1] * 8
    assert before["reward_probability"] == 0.5
    assert before["kl"] == before["clip_fraction"] == before["loss"] == 0
    assert before["entropy"] == pytest.approx(math.log(2))
    assert after["reward_probability"] == pytest.approx(1 / (1 + math.exp(-0.625)))
    assert after["kl"] > 0 and after["entropy"] < before["entropy"]
    assert after["clip_fraction"] == 1 and after["loss"] == pytest.approx(-0.2)
    snapshot = model.adapter.detach().clone()
    assert not control.step(model, rows)["updated"]
    assert torch.equal(snapshot, model.adapter)


def test_reversing_rewards_reverses_step():
    model = control.Tiny()
    rows = control.collect(model, target=1)
    assert control.step(model, rows, target=1)["updated"]
    assert model.adapter.tolist() == pytest.approx([-0.25, 0.25])


@pytest.mark.parametrize(
    "corruption",
    [
        {"policy": "stale"},
        {"task": "other"},
        {"prompt": "different"},
        {"split": "test"},
        {"reward": None},
        {"slot": 1},
        {"reason": "agent_deadline"},
        {"reason": "infrastructure"},
    ],
)
def test_reject_mixed_or_unqualified_identities_without_step(corruption):
    model = control.Tiny()
    rows = control.collect(model)
    rows[0] = replace(rows[0], **corruption)
    assert not control.step(model, rows)["updated"]
    assert model.adapter.tolist() == [0, 0] and model.adapter.grad is None


def test_missing_constant_and_forged_support_never_update():
    model = control.Tiny()
    rows = control.collect(model)
    assert not control.step(model, rows[:-1])["updated"]
    for reward in (0, 1):
        silent = [replace(x, reward=reward) for x in rows]
        assert not control.step(model, silent)["updated"]
        assert not control.step(model, silent[:4] + rows[4:])["updated"]
    rows[0] = replace(rows[0], action=replace(rows[0].action, temperature=1))
    assert not control.step(model, rows)["updated"]
    rows = control.collect(model)
    rows[0].action.behavior[0, 2] = -10
    assert not control.step(model, rows)["updated"]
    assert model.adapter.tolist() == [0, 0] and model.adapter.grad is None


@pytest.mark.parametrize("support", [None, [2, 0], [1]])
def test_v11_sampler_and_scoring_agree_on_logged_behavior_and_entropy(support):
    from experiments.full_application_rl.v11 import draw, objective

    sampler = draw.Draw([101, 207], support)
    scores = torch.tensor([[0.3, 3.5, -0.7], [-1.75, 0.1, 0.55]])
    chosen = sampler(None, scores).argmax(-1)
    mask = torch.ones_like(scores, dtype=torch.bool)
    if support:
        mask.fill_(False)
        mask[:, support] = True
    lp = objective.log_policy(scores, mask, 0.8)
    for i, ((token, logged, entropy),) in enumerate(sampler.stats()):
        assert token == chosen[i]
        assert logged == pytest.approx(lp[i, int(token)].item(), abs=1e-6)
        valid = lp[i, mask[i]]
        assert entropy == pytest.approx(-(valid.exp() * valid).sum().item(), abs=1e-6)


def test_nonfinite_gradient_prevents_step():
    model = control.Tiny()
    model.adapter.register_hook(lambda g: g * math.nan)
    with pytest.raises(RuntimeError, match="non-finite"):
        control.step(model, control.collect(model))
    assert model.adapter.tolist() == [0, 0]


@pytest.mark.parametrize("scaled", [False, True])
def test_v9_actual_step_matches_analytic_gradient_with_unequal_trajectory_lengths(
    monkeypatch, scaled
):
    # Replace only the CUDA forward pass. V9 computes the gate, token weights,
    # existing detached ratio, backward, norm, clipping and optimizer update.
    model = control.Tiny()

    def synthetic(m, tok, batch, temp):
        return [(m.adapter * row["scale"] / temp).log_softmax(-1)[row["label"]] for row in batch]

    monkeypatch.setattr(train.p.c, "likelihood", synthetic)
    groups = []
    for i in range(6):
        group = []
        for j in range(4):
            reward = int(i < 2 and j < 2)
            scale = (i + 1) * (j + 1) / 4 if scaled else 1
            group.append(
                dict(
                    id=f"{i}-{j}",
                    prompt=str(i),
                    policy="synthetic",
                    split="train",
                    reward=reward,
                    log=[dict(label=[1 - reward] * (j + 1), scale=scale) for _ in range(i + 1)],
                    tokens=(i + 1) * (j + 1),
                    reason="submitted",
                )
            )
        groups.append(dict(task=str(i), group=group))
    norm = train.step(model, None, groups, [0, 1], math.inf)
    # Equal trajectory weighting gives E[scale] = 1.5 * 2.5 / 4 = 15/16.
    # Global token weighting instead gives 5/4 and must fail this check.
    assert norm == pytest.approx(math.sqrt(2) * 0.625 * (15 / 16 if scaled else 1))
    assert model.adapter.tolist() == pytest.approx([5e-6, -5e-6])
    assert model.base.grad is None


def test_v9_and_v10_actual_likelihood_shift_omits_prefix_but_includes_eos(monkeypatch):
    # Use the shared teacher-forcing function with a tiny predetermined head.
    # Replace only hardcoded CUDA placement, preserving tensor contents.
    cpu = torch.tensor

    def tensor(*args, **kwargs):
        return cpu(*args, **{**kwargs, "device": "cpu"})

    def hidden(input_ids, attention_mask, position_ids, use_cache):
        assert input_ids.tolist() == [[0, 2, 1], [3, 0, 2]]
        assert attention_mask.tolist() == [[0, 1, 1], [1, 1, 1]]
        assert position_ids.tolist() == [[0, 0, 1], [0, 1, 2]]
        return SimpleNamespace(last_hidden_state=torch.nn.functional.one_hot(input_ids, 4))

    head = torch.eye(4, requires_grad=True)
    core = SimpleNamespace(model=hidden, lm_head=lambda x: x.float() @ head)
    rows = [dict(prefix=[2], label=[1, 1]), dict(prefix=[3, 0, 2], label=[1])]
    with monkeypatch.context() as context:
        context.setattr(torch, "tensor", tensor)
        lp = train.p.c.likelihood(
            SimpleNamespace(get_base_model=lambda: core), SimpleNamespace(pad_token_id=0), rows
        )
    normalizer = math.log(math.e + 3)
    assert lp[0].tolist() == pytest.approx([-normalizer, 1 - normalizer])
    assert lp[1].tolist() == pytest.approx([-normalizer])
    (-torch.cat(lp).mean()).backward()
    assert torch.equal(head.grad[[0, 3]], torch.zeros(2, 4))
    assert head.grad[1, 1] < 0 and head.grad[2, 1] < 0


def test_synthetic_evidence_covers_rejected_groups_and_clipping():
    proof = control.proof()
    assert all(not v["updated"] for v in proof["negative"].values())
    assert proof["positive"]["after"]["clip_fraction"] == 1
    assert len(proof["draws"]) == 8
    assert {r["logp"] for r in proof["draws"]} == {-math.log(2)}


@pytest.mark.skipif(
    not Path("results/full-application-rl/v10/jobs.sqlite").exists(), reason="local frozen ledger"
)
def test_audit_recomputes_gate_and_exposure_from_frozen_ledgers():
    pytest.importorskip("transformers")
    audit = control.audit()
    assert audit["v9"]["reinforcement_steps"] == 0
    assert audit["v9"]["mixed_by_seed"] == [1, 0, 0]
    assert audit["v9"]["deadline_groups"] == 5 and audit["v9"]["rewarded"] == 1
    assert audit["v9"]["actions"] == 640 and audit["v9"]["invalid"] == 150
    assert audit["v9"]["reply_caps"] == 1 and audit["v9"]["tokens"] == 5447
    assert audit["v9"]["mixed_length_range"] == [63, 83]
    assert audit["v9"]["arms"]["sft"]["labels"] == 6570
    assert audit["v9"]["arms"]["sft"]["distinct_payloads"] == 19
    assert audit["v9"]["arms"]["sft"]["payload_tokens"] == 2503
    assert audit["v9"]["arms"]["sft"]["steps"] == 288
    for arm in ("clean", "recovery"):
        info = audit["v10"]["arms"][arm]
        assert info["labels"] == 6532 and info["eos"] == 960
        assert info["steps"] == 288 and info["min_labels"] < info["max_labels"]
        assert info["edits"] == 288
        assert info["distinct_payloads"] == 20 and info["payload_tokens"] == 2484
        assert info["mean_payload_weight"] == pytest.approx(0.375479318)
        assert info["mean_eos_weight"] == pytest.approx(0.148489735)
    assert (
        audit["v10"]["arms"]["clean"]["payload_tokens"]
        == (audit["v10"]["arms"]["recovery"]["payload_tokens"])
    )
