"""Opt-in V2.1 diagnostic. Public tickets only, no training data or retries."""

import http.client
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .pilot import SOL, submit


def body(prompt):
    if len(prompt.encode()) > 14000:
        raise ValueError("prompt budget")
    return json.dumps(
        dict(
            model=SOL,
            input=prompt,
            reasoning=dict(effort="high"),
            store=False,
            max_output_tokens=16000,
            service_tier="default",
        )
    )


def parse(data):
    usage = data["usage"]
    x, y = usage["input_tokens"], usage["output_tokens"]
    # Conservative estimate above list price, including possible cache writes.
    upper = (x * 3 + y * 11) / 1e6
    if (
        (data["model"] != SOL and not data["model"].startswith(SOL + "-"))
        or upper > 0.5
        or not (0 <= x <= 15000 and 0 <= y <= 16000)
    ):
        raise ValueError("provider drift")
    text = "".join(
        b["text"]
        for item in data["output"]
        if item["type"] == "message"
        for b in item["content"]
        if b["type"] == "output_text"
    )
    return dict(
        provider_id=data["id"],
        model=data["model"],
        completed=data["status"] == "completed" and bool(text),
        output=text,
        input_tokens=x,
        output_tokens=y,
        cost_upper_usd=upper,
        cached_input=usage.get("input_tokens_details", {}).get("cached_tokens", 0),
    )


def solve(prompt):
    cfg = dict(
        line.split("=", 1)
        for line in Path("results/coding-rl.local.env").read_text(encoding="utf-8-sig").splitlines()
        if "=" in line
    )
    if cfg["PROVIDER"] != "openai" or not cfg["API_KEY"].startswith("sk-"):
        raise ValueError("key unavailable")
    connection = http.client.HTTPSConnection("api.openai.com", timeout=420)
    try:
        connection.request(
            "POST",
            "/v1/responses",
            body(prompt),
            headers={
                "Authorization": "Bearer " + cfg["API_KEY"].strip(),
                "Content-Type": "application/json",
            },
        )
        r = connection.getresponse()
        if r.status != 200:
            print("HTTP", int(r.status), flush=True)
            raise RuntimeError("provider status")
        return parse(json.loads(r.read()))
    finally:
        connection.close()


def job(i, k):
    submit(f"s{i}{k}", i, solve, paid=True)


if __name__ == "__main__":
    import sys

    if sys.argv[1:] != ["--cohort-271828-live"]:
        raise ValueError("explicit run required")
    with ThreadPoolExecutor(2) as pool:
        for k in range(5):
            jobs = [pool.submit(job, i, k) for i in (1, 2)]
            for j in jobs:
                j.result()
