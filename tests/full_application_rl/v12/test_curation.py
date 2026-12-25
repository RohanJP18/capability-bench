from experiments.full_application_rl.v12.curation import curate, messages


def test_quarantine_illegal_actions_and_mask_reverted_edits():
    def trace(actions):
        return dict(
            id="recovery",
            task="sample",
            author="scripted",
            policy="search",
            split="train",
            status="graded",
            reward=1,
            prompt="repair",
            functions=["f"],
            events=[dict(action=a, observation="ok") for a in actions.split()],
        )

    bad = trace("read restore edit test submit")
    good = trace("read test edit test restore edit test submit")
    assert not curate([bad])[0]
    row = curate([good])[0][0]
    assert row["loss_mask"][5] == 0 and row["loss_mask"][11] == 1


def test_selection_and_mask():
    r = dict(
        id="x",
        task="a",
        author="scripted",
        split="train",
        status="graded",
        policy="search",
        reward=1,
        functions=["more.take"],
        prompt="repair",
        events=[
            {"action": a, "observation": "ok"} for a in ("read", "test", "edit", "test", "submit")
        ],
    )
    assert messages(r)["loss_mask"] == [0, 1, 0, 1, 0, 1, 0, 1, 0, 1, 0]
    selected, counts = curate(
        [
            r,
            r,
            {**r, "split": "test"},
            {**r, "prompt": "Bearer abcdefghijklmnopqrstuvwxyz"},
            {**r, "reward": 0},
            {**r, "events": []},
            {**r, "author": "expert"},
        ]
    )
    assert len(selected) == 1
    assert sum(counts.values()) == 6
    assert "hidden" not in str(selected)
