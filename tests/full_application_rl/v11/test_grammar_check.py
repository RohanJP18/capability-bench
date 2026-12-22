"""Full-vocabulary differential checks on real offline tokenizer, no model."""

from pathlib import Path

import pytest

from experiments.full_application_rl.v9 import grammar

torch = pytest.importorskip("torch")
pytest.importorskip("transformers")
from experiments.full_application_rl.v11 import grammar_check as check  # noqa: E402


@pytest.fixture(scope="module")
def oracle():
    if not Path("results/capability-training/model/tokenizer.json").exists():
        pytest.skip("offline Qwen tokenizer absent")
    threads = torch.get_num_threads()
    torch.set_num_threads(1)
    try:
        yield check.Reference(check.tokenizer())
    finally:
        torch.set_num_threads(threads)


@pytest.mark.parametrize(
    ("text", "eos"),
    [
        ("", False),
        ("test", True),
        ("read a.py 2", True),
        ("read a.py 3", False),
        ("read a.py 02", False),
        ("edit a.py 2", False),
        ("edit a.py 2 x", True),
        ("edit a.py 2 x\nsubmit", False),
        ("write a.py\n", False),
        ("write a.py\n\nλ = 1", True),
        ("find \u2002", False),
        ("run echo 你好", True),
    ],
)
def test_independent_reference_checks_payload_and_header(oracle, text, eos):
    mask = oracle.mask({"a.py": "a\nb\n"}, oracle.encode(text))
    assert bool(mask[oracle.tok.eos_token_id]) == eos


def test_replay_and_incremental_masks_match_oracle(oracle):
    report = check.verify(oracle)
    assert report["masks"] > 160 and report["width"] > len(oracle.tok)
    assert report["max_logp_error"] < 1e-5
    assert report["line_counts"] == [1, 12, 1]


def test_detects_even_one_spurious_token_in_full_support(monkeypatch, oracle):
    real = grammar.Processor.__call__

    def altered(self, ids, scores):
        masked = real(self, ids, scores)
        masked[0, -1] = 0
        return masked

    monkeypatch.setattr(grammar.Processor, "__call__", altered)
    with pytest.raises(ValueError, match="mask"):
        check.verify(oracle)


def test_benchmark_does_not_replace_incremental_mask_with_replay(oracle):
    result = check.measure(oracle, repeats=2)
    for bucket in ("early", "late"):
        for mode in ("incremental", "replay"):
            sample = result[bucket][mode]
            assert sample["n"] >= 8 and sample["p95_ms"] >= sample["median_ms"] > 0
    assert result["table_bytes"] > 0
