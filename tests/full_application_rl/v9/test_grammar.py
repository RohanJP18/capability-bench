"""Offline CPU tests against the actual Qwen tokenizer and generation interface."""

from pathlib import Path

import pytest

from experiments.full_application_rl.v9 import grammar

torch = pytest.importorskip("torch")
transformers = pytest.importorskip("transformers")

MODEL = Path("results/capability-training/model")
FILES = {"worker.py": "x = 1\n" * 12, "__init__.py": "", "a.py": "y\n"}


@pytest.fixture(scope="module")
def tok():
    if not (MODEL / "tokenizer.json").is_file():
        pytest.skip("requires the offline V7 tokenizer")
    return transformers.AutoTokenizer.from_pretrained(
        MODEL, local_files_only=True, padding_side="left"
    )


def encode(tok, text):
    return tok.encode(text, add_special_tokens=False)


@pytest.mark.parametrize(
    "text",
    [
        "test",
        "submit",
        "ls",
        "diff",
        "read worker.py",
        "read worker.py 12",
        "find 123",
        "find \u2002x",
        "run echo \u20ac",
        "run python -c 'print(42)'",
        "edit worker.py 10 return 5",
        "edit worker.py 1 6",
        "edit worker.py 1 x = 1",  # The environment decides no-op edits.
        "edit worker.py 2 # arbitrary payload",
        "write __init__.py\n\nimport os\nx = 4\n",
    ],
)
def test_commands_accept_eos_and_every_nonempty_capped_prefix(tok, text):
    ids = encode(tok, text) + [tok.eos_token_id]
    for i in range(1, len(ids) + 1):
        assert grammar.validate(tok, FILES, ids[:i])


@pytest.mark.parametrize(
    "text",
    [
        "",
        "test now",
        "ls\nsubmit",
        "read private.py",
        "read __init__.py",
        "read worker.py 0",
        "read worker.py 13",
        "read a.py 2",
        "read worker.py 1 extra",
        "edit worker.py 1",
        "edit worker.py 12   ",
        "edit worker.py 13 x",
        "edit worker.py 1 x\nsubmit",
        "find  ",
        "find \u2002",
        "run \u2028",
        "write worker.py\n\u205f",
        "write worker.py\n \u1680",
        "find abc\rdef",
        "run ls\ntest",
        "run \0",
        "write new.py\npass",
        "write a.py x",
        "write a.py\n  \n",
    ],
)
def test_replay_rejects_invalid_or_premature_termination(tok, text):
    assert not grammar.validate(tok, FILES, encode(tok, text) + [tok.eos_token_id])


def test_replay_checks_current_line_counts_and_token_boundaries(tok):
    files = FILES.copy()
    ids = encode(tok, "edit a.py 2 x")
    assert not grammar.validate(tok, files, ids)
    files["a.py"] += "z\n"
    assert grammar.validate(tok, files, ids)
    for suffix in [[-1], [len(tok)], [tok.pad_token_id], [tok.eos_token_id, tok.eos_token_id]]:
        assert not grammar.validate(tok, files, ids + suffix)
    assert not grammar.validate(tok, files, [])


def test_left_padded_batch_independent_eos_and_padded_vocabulary(tok):
    proc = grammar.Processor(tok, [FILES, FILES], prompt_width=3)
    processors = transformers.LogitsProcessorList([proc])
    prompt = torch.tensor([[tok.pad_token_id, 11, 22], [33, 44, 55]])
    logits = torch.zeros(2, 151936)
    logits[:, encode(tok, "submit")] = 2.5
    command = encode(tok, "edit worker.py 1 return 9") + [tok.eos_token_id]
    for i, token in enumerate(command):
        scores = processors(prompt, logits.clone())
        if i == 0:
            assert scores[0, encode(tok, "submit")].item() == 2.5
            assert scores[0, encode(tok, "test")].item() == 0
        else:
            assert torch.isfinite(scores[0]).sum().item() == 1
            assert torch.isfinite(scores[0, tok.eos_token_id])
        assert torch.isneginf(scores[1, len(tok) :]).all()
        assert torch.isfinite(scores[1, token])
        assert torch.isneginf(scores[1, encode(tok, "\n")]).all()
        if i <= len(encode(tok, "edit worker.py 1")):
            assert torch.isneginf(scores[1, tok.eos_token_id])
        first = (encode(tok, "test") + [tok.eos_token_id])[i] if i < 2 else tok.pad_token_id
        prompt = torch.cat([prompt, torch.tensor([[first], [token]])], dim=1)


def test_same_prefix_different_slots_use_their_own_files(tok):
    proc = grammar.Processor(tok, [FILES, {"worker.py": "x\n"}], prompt_width=1)
    ids = [9] + encode(tok, "edit worker.py 1")
    scores = proc(torch.tensor([ids, ids]), torch.zeros(2, len(tok)))
    digit = encode(tok, "2")[0]
    assert torch.isfinite(scores[0, digit])
    assert torch.isneginf(scores[1, digit])
    assert torch.isfinite(scores[:, encode(tok, " return")]).all()


def test_read_can_only_start_a_filename_in_the_current_nonempty_slot_files(tok):
    proc = grammar.Processor(tok, [FILES, {"b.py": "y\n"}], prompt_width=1)
    ids = [9] + encode(tok, "read")
    scores = proc(torch.tensor([ids, ids]), torch.zeros(2, len(tok)))
    expected = [[" a", " worker"], [" b"]]
    for row, names in zip(scores, expected, strict=True):
        allowed = torch.isfinite(row).nonzero().flatten().tolist()
        assert {tok.decode([token]) for token in allowed} == set(names)


@pytest.mark.parametrize("count", [9, 10, 99, 100, 103, 1316, 256000])
def test_decimal_branches_accept_shorter_lines_and_exact_upper_bound(tok, count):
    files = {"worker.py": "\n" * count}
    for n in [1, 9, count - 1, count, count + 1, count * 10]:
        for cmd in (f"read worker.py {n}", f"edit worker.py {n} x"):
            assert grammar.validate(tok, files, encode(tok, cmd) + [tok.eos_token_id]) == (
                n <= count
            )


def test_mask_and_replay_agree_for_write_body_and_blank_separators(tok):
    for prefix, choices in [
        ("write a.py", {"\n": True, "\n\n": True, " x": False}),
        ("write a.py\n", {"\n": True, "x": True, tok.eos_token: False}),
        ("write a.py\nx", {"\n": True, tok.eos_token: True, tok.pad_token: False}),
        ("run", {" x": True, "x": False, " ": True, "\n": False}),
        ("find ", {" x": True, "x": True, tok.eos_token: False}),
        ("find \u2002", {"x": True, tok.eos_token: False}),
    ]:
        # These are separate generations. Retokenizing e.g. "find " with
        # another space can replace the last token of the previous prefix.
        proc = grammar.Processor(tok, [FILES], prompt_width=1)
        ids = encode(tok, prefix)
        scores = proc(torch.tensor([[9, *ids]]), torch.zeros(1, len(tok)))
        for text, expected in choices.items():
            (token,) = encode(tok, text)
            assert torch.isfinite(scores[0, token]).item() == expected
            assert grammar.validate(tok, FILES, ids + [token]) == expected
