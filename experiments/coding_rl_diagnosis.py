"""Post-hoc check. Keep the original score. Only execute through pinned Docker."""

import json

from .coding_rl.contracts import digest, encode, write
from .coding_rl.environment import RepairEnv
from .coding_rl.source_run import IMAGE, ROOT, Job, extract


def patch(text):
    for name in ("obj", "req"):
        text = text.replace(f'solve({name}["request"])', f"solve({name})")
    return text


def wire_message(view):
    """Source protocol v2. Show the exact streams with no enclosing wrapper."""
    example = view["example"]
    return (
        view["instruction"].split(" You may combine the proposed edits.")[0]
        + "\nRead the request directly on each line. Output only the answer for each line.\n"
        + "Example stdin\n"
        + encode(example["request"])
        + "\nExpected stdout\n"
        + encode(example["answer"])
        + "\nProgram to repair\n"
        + view["starter"]
    )


def diagnose():
    rows = []
    spec = json.loads((ROOT / "protocol.json").read_text())
    records = [json.loads(t) for t in (ROOT / "responses.jsonl").read_text().splitlines()]
    for i, (card, r) in enumerate(zip(spec["tasks"], records, strict=True)):
        if r["reason"] != "candidate_failure":
            continue
        if card["task"] != r["task"]:
            raise RuntimeError("mismatch")
        job = Job(**card["job"])
        env = RepairEnv()
        source = extract(r["response"])
        revised = patch(source)
        if revised == source:
            raise RuntimeError("unmatched failure pattern")
        env.reset(job)
        original = env.submit_source(source, image=IMAGE)
        env.reset(job)
        result = env.submit_source(revised, image=IMAGE)
        if original.reason != r["reason"] or result.reward is None:
            raise RuntimeError("replay drift")
        rows.append(
            {
                "index": i,
                "task": r["task"],
                "family": r["family"],
                "original": original.reason,
                "before": digest(source),
                "after": digest(revised),
                "outcome": result.reason,
                "counterfactual_reward": result.reward,
            }
        )
    write(
        ROOT / "diagnosis.json",
        {
            "image": IMAGE,
            "rows": rows,
            "recovered": sum(row["counterfactual_reward"] for row in rows),
        },
    )
    return [(row["index"], row["outcome"]) for row in rows]


if __name__ == "__main__":
    print(diagnose())
