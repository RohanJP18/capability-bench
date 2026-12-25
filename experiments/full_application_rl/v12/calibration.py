"""V12 paid development protocol. Run only with the owner's specific authorization."""

import ast
import json
import math
import time
import urllib.error
import urllib.request
from collections import Counter
from functools import lru_cache
from pathlib import Path

from . import experts as ex
from .evaluation import start_tree
from .generation import CONTRACTS
from .provision import database, persist
from .sources import dump, snapshot_id
from .verification import read

MODELS = ("gpt-6.2-astra", "gpt-6.2-sol")
LIMIT = 30_000_000
MAX_BYTES = 8500
OUTPUT = 1800
# USD per million tokens, in units of microdollars per token. Reserve both
# full input and worst short-context 12h cache-write plus all output.
PRICES = {MODELS[0]: (8, 20, 40), MODELS[1]: (2, 5, 10)}
ENDPOINT = "https://api.openai.com/v1/responses"
INSTRUCTIONS = (
    "Fix a Python inflection library. Study the public symptoms and source. "
    "Preserve existing behavior. Use the test_patch tool once by returning only "
    "a JSON object with fields locations (array of defective function names), "
    "causes (map from each defective function to one category), and edits (array "
    "of [function_name, exact_unique_old_substring, replacement_substring]). "
    "Categories: missing_exception, wrong_argument, word_boundary, "
    "incorrect_delimiter, other. Select the most specific one. No explanation. "
    "Do not change signatures, docstrings or imports. Each old substring must be "
    "unique in that function body. The tool runs the visible examples. Passing "
    "automatically submits. A failing result allows one revised answer from the "
    "original source."
)
CAUSES = dict(
    ordinal="missing_exception",
    ordinalize="wrong_argument",
    dasherize="incorrect_delimiter",
    humanize="incorrect_delimiter",
    underscore="incorrect_delimiter",
)


@lru_cache(maxsize=1)
def development():
    candidates = [
        r for r in ex.corpus().values() if r["split"] == "development" and len(r["functions"]) == 2
    ]
    groups = {}
    for r in sorted(candidates, key=lambda r: snapshot_id([12, "paired", r["id"]])):
        groups.setdefault(tuple(r["functions"]), r)
    if len(groups) != 10:
        raise ValueError("population drift")
    return list(groups.values())


def schedule():
    return [
        (r["id"], m, i)
        for i in range(3)
        for j, r in enumerate(development())
        for m in (MODELS if (i + j) % 2 == 0 else MODELS[::-1])
    ]


def prompt(row):
    if row["split"] != "development" or row["repo"] != "inflection":
        raise ValueError("wrong split")
    scope = start_tree(row)
    symbols = {}
    for c in CONTRACTS.values():
        if c.repo == row["repo"]:
            s = scope[c.path]
            symbols[c.function] = ex.section(s, c.function)[3]
    cases = [
        {k: x[k] for k in ("requirement", "example", "expected")}
        for x in ex.packet(row)["requirements"]
    ]
    payload = INSTRUCTIONS + "\n" + dump({"reports": cases, "functions": symbols})
    if ex.SENSITIVE.search(payload):
        raise ValueError("unsafe prompt")
    return payload


def request(model, text):
    if model not in MODELS or len(text.encode()) > MAX_BYTES or ex.SENSITIVE.search(text):
        raise ValueError("unapproved request")
    return dict(
        model=model,
        input=text,
        max_output_tokens=OUTPUT,
        reasoning={"effort": "low"},
        store=False,
        service_tier="default",
    )


def reserve_max(model):
    a, b, c = PRICES[model]
    return (MAX_BYTES + 1500) * (a + b) + OUTPUT * c


def spent(db):
    return sum(r["bound"] for r in read(db, "reservation").values())


def reserve(db, key, req):
    try:
        db.execute("BEGIN IMMEDIATE")
        amount = reserve_max(req["model"])
        if (
            req != request(req["model"], req["input"])
            or spent(db) + amount > LIMIT
            or key in read(db, "reservation")
        ):
            raise ValueError("budget or duplicate")
        db.execute(
            "INSERT INTO evidence VALUES (?,?,?)",
            ("reservation", key, dump(dict(request=req, bound=amount, start=time.time()))),
        )
        db.commit()
    except BaseException:
        db.rollback()
        raise


def metrics(rewards):
    if len(rewards) != 3 or any(x not in [0, 1] for x in rewards):
        raise ValueError("incomplete triplet")
    return [1 - math.comb(3 - sum(rewards), k) / math.comb(3, k) for k in (1, 2, 3)]


def protocol():
    rows = development()
    prompts = {r["id"]: prompt(r) for r in rows}
    if any(len(x.encode()) > MAX_BYTES - 1800 for x in prompts.values()):
        raise ValueError("budget")
    return dict(
        name="v12-dev-paired-r1",
        prompts=prompts,
        order=schedule(),
        prices=PRICES,
        ceiling=LIMIT,
        tool="test_patch",
        output=OUTPUT,
        max_bytes=MAX_BYTES,
        attempts=3,
        action_limit=2,
        endpoint=ENDPOINT,
        effort="low",
        service_tier="default",
        retries=0,
        timeout_seconds=180,
        selection="one fixed seeded example per pair of development functions",
        causes=CAUSES,
        scoring=(
            "binary hidden plus native. Invalid actions and output exhaustion are "
            "failures. Incomplete model pairs excluded from comparisons. No retry for "
            "ambiguous calls."
        ),
        feedback=(
            "revise only after invalid action or failed public example. Rebuild from "
            "initial source. Mask private cases."
        ),
        reasoning="declared diagnosis category and usage only",
    )


def freeze(db):
    cfg = protocol()
    if sum(reserve_max(m) for _, m, _ in schedule()) * 2 > LIMIT:
        raise ValueError("unsafe bound")
    persist(db, "protocol", "paired", cfg)
    ex.immutable(ex.OUT / "paired.json", cfg)
    return snapshot_id(cfg)


def token():
    fields = dict(
        line.split("=", 1)
        for line in Path("results/coding-rl.local.env").read_text(encoding="utf-8-sig").splitlines()
        if "=" in line and not line.startswith("#")
    )
    if fields.get("PROVIDER", "").strip().lower() != "openai":
        raise ValueError("provider")
    return fields["API_KEY"].strip().strip('"').strip("'")


class Direct(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def dispatch(db, ident, req):
    auth = token()
    post = urllib.request.Request(
        ENDPOINT,
        data=dump(req).encode(),
        headers={"Authorization": "Bearer " + auth, "Content-Type": "application/json"},
    )
    reserve(db, ident, req)
    start = time.monotonic()
    try:
        with urllib.request.build_opener(Direct).open(post, timeout=180) as response:
            reply = json.loads(response.read(2000000))
            rid = response.headers.get("x-request-id")
        text = "\n".join(
            c["text"]
            for m in reply["output"]
            if m["type"] == "message"
            for c in m["content"]
            if c["type"] == "output_text"
        )
        if ex.SENSITIVE.search(text):
            raise ValueError("unsafe output")
        usage = reply["usage"]
        model = req["model"]
        if (
            reply["model"] != model
            or reply.get("service_tier", "default") != "default"
            or usage["input_tokens"] > MAX_BYTES + 1500
            or usage["output_tokens"] > OUTPUT
        ):
            raise ValueError("invalid provider receipt")
        if (
            reply["status"] != "completed"
            and (reply.get("incomplete_details") or {}).get("reason") != "max_output_tokens"
        ):
            raise ValueError("unresolved provider status")
        a, b, c = PRICES[model]
        data = dict(
            status=reply["status"],
            text=text,
            model=model,
            usage=usage,
            provider_id=rid,
            response_id=reply["id"],
            seconds=time.monotonic() - start,
            estimated_micro=usage["input_tokens"] * a + usage["output_tokens"] * c,
            upper_micro=usage["input_tokens"] * (a + b) + usage["output_tokens"] * c,
        )
    except Exception as err:
        data = dict(
            status="infrastructure",
            reward=None,
            code=getattr(err, "code", None),
            error=type(err).__name__,
            seconds=time.monotonic() - start,
        )
        persist(db, "response", ident, data)
        raise RuntimeError(dump(data)) from None
    persist(db, "response", ident, data)
    return data


def decode(row, receipt):
    if receipt["status"] != "completed":
        raise ValueError("truncated")
    try:
        obj = json.loads(receipt["text"])
    except (ValueError, RecursionError) as err:
        raise ValueError("expected JSON") from err
    if (
        not isinstance(obj, dict)
        or not isinstance(obj.get("causes"), dict)
        or not isinstance(obj.get("locations"), list)
        or not all(isinstance(x, str) for x in obj["locations"])
    ):
        raise ValueError("schema")
    edits = ex.apply(row, obj.get("edits"))
    keys = {CONTRACTS[k].function for k in row["functions"]}
    return dict(
        edits=edits,
        localization=set(obj["locations"]) == keys,
        diagnosis=all(obj["causes"].get(k) == CAUSES[k] for k in keys),
        functions=sorted(keys),
    )


def key(k, m, i, turn=0):
    return f"{k}/{m}/{i}/{turn}"


def initial(limit=60):
    db = database()
    digest = freeze(db)
    print(digest, spent(db), flush=True)
    prompts = protocol()["prompts"]
    completed = read(db, "response")
    for n, (k, m, i) in enumerate(schedule()[:limit]):
        name = key(k, m, i)
        if name in completed:
            continue
        if name in read(db, "reservation"):
            raise ValueError("unresolved reservation")
        result = dispatch(db, name, request(m, prompts[k]))
        print(
            n + 1,
            m,
            result["status"],
            result["usage"]["input_tokens"],
            result["usage"]["output_tokens"],
            round(result["seconds"], 2),
            flush=True,
        )
    db.close()


# Approved after inspecting all replacements and reconstructed ASTs. This pin covers
# only this run. Any different cohort must pass source review independently.
INSPECTED = "2de0e1b513e5bca280211ac11baeac23b840ba918b71591bcac36e6d80b39b01"


def price(model, u):
    a, b, c = PRICES[model]
    detail = u["input_tokens_details"]
    hit = detail["cached_tokens"]
    write = detail["cache_write_tokens"]
    ttl = detail["cache_write_tokens_details"]
    short, long = ttl["ttl_30m_tokens"], ttl["ttl_12h_tokens"]
    uncached = u["input_tokens"] - hit - write
    if min(uncached, hit, short, long, u["output_tokens"]) < 0 or short + long != write:
        raise ValueError("usage anomaly")
    return (
        uncached * a + hit * a / 20 + short * a * 1.25 + long * b + u["output_tokens"] * c
    ) / 1e6


def inspected(db):
    from .generation import tree

    ids = set()
    allrows = {}
    responses = read(db, "response")
    requests = read(db, "reservation")
    rows = {r["id"]: r for r in development()}
    if len(requests) != len(responses) or len(responses) != 60:
        raise ValueError("incomplete")
    for k, m, i in schedule():
        name = key(k, m, i)
        reply = responses[name]
        if (
            requests[name]["request"] != request(m, prompt(rows[k]))
            or reply["model"] != m
            or reply["response_id"] in ids
            or not reply["response_id"]
        ):
            raise ValueError("unpaired input, model or receipt")
        ids.add(reply["response_id"])
        choice = decode(rows[k], reply)
        for p, code in choice["edits"].items():
            if ast.dump(ast.parse(code)) != ast.dump(ast.parse(tree("inflection")[p])):
                raise ValueError("review required")
        allrows[name] = choice
    if snapshot_id({k: snapshot_id(x["edits"]) for k, x in allrows.items()}) != INSPECTED:
        raise ValueError("unreviewed material")
    return allrows


def paired_grade():
    from .quality import grade_pinned

    db = database()
    freeze(db)
    selected = inspected(db)
    rows = {r["id"]: r for r in development()}
    for name, choice in selected.items():
        edits = choice["edits"]
        h = snapshot_id(edits)
        if h not in read(db, "paired_native"):
            result = grade_pinned("inflection", edits)
            persist(db, "paired_native", h, result)
            print(h[:8], result["reward"], result["n_pass"], flush=True)
        grade = read(db, "paired_native")[h]
        row = rows[name.split("/")[0]]
        visible = {f"{f}/{n}" for f, n in row["visible"].items()}
        public_pass = not visible.intersection(grade["failed"])
        if not public_pass:
            raise ValueError("revision needed")
        record = dict(
            localization=choice["localization"],
            diagnosis=choice["diagnosis"],
            tool="test_patch",
            submission=h,
            patch_applied=bool(edits),
            public_pass=public_pass,
            recovery_eligible=not public_pass,
            hidden_failed=sorted(set(row["fail_to_pass"]) & set(grade["failed"])),
            regressions=sorted(set(row["pass_to_pass"]) & set(grade["failed"])),
            native_failed=grade["native_failed"],
            reward=grade["reward"],
        )
        persist(db, "paired_grade", name, record)
    profile = summarize(db)
    persist(db, "profiles", "paired", profile)
    ex.immutable(ex.OUT / "calibration.json", profile)
    print(dump(profile["by_model"]))
    db.close()


def recovery(observations):
    eligible = [x["reward"] for x in observations if x["recovery_eligible"]]
    if not all(r in (0, 1) for r in eligible):
        raise ValueError("ungraded recovery")
    return len(eligible), sum(eligible) / len(eligible) if eligible else None


def summarize(db):
    import statistics

    grades = read(db, "paired_grade")
    responses = read(db, "response")
    if set(grades) != set(responses) or len(grades) != 60:
        raise ValueError("incomplete pairs")
    out = {}
    by_task = {}
    for model in MODELS:
        samples = [key(k, m, i) for k, m, i in schedule() if m == model]
        receipts = [responses[x] for x in samples]
        observations = [grades[x] for x in samples]
        seq = []
        for r in development():
            rewards = [grades[key(r["id"], model, i)]["reward"] for i in range(3)]
            p = metrics(rewards)
            by_task.setdefault(r["id"], {})[model] = dict(rewards=rewards, pass_at_k=p)
            seq.append(p)
        secs = sorted(x["seconds"] for x in receipts)
        eligible, rate = recovery(observations)
        out[model] = dict(
            episodes=len(observations),
            successes=sum(x["reward"] for x in observations),
            pass_at_k=[statistics.mean(v) for v in zip(*seq, strict=True)],
            localization=sum(x["localization"] for x in observations),
            diagnosis=sum(x["diagnosis"] for x in observations),
            patch_applied=sum(x["patch_applied"] for x in observations),
            test_actions=sum(x["tool"] == "test_patch" for x in observations),
            visible_passes=sum(x["public_pass"] for x in observations),
            hidden_failures=sum(bool(x["hidden_failed"]) for x in observations),
            native_failures=sum(bool(x["native_failed"]) for x in observations),
            regressions=sum(bool(x["regressions"]) for x in observations),
            recovery_eligible=eligible,
            recovery_rate=rate,
            infra=sum(x["status"] == "infrastructure" for x in receipts),
            median_seconds=statistics.median(secs),
            p95_seconds=secs[math.ceil(0.95 * len(secs)) - 1],
            seconds=sum(secs),
            input_tokens=sum(x["usage"]["input_tokens"] for x in receipts),
            output_tokens=sum(x["usage"]["output_tokens"] for x in receipts),
            reasoning_tokens=sum(
                x["usage"]["output_tokens_details"]["reasoning_tokens"] for x in receipts
            ),
            estimated_usd=round(sum(price(model, x["usage"]) for x in receipts), 8),
        )
    pairs = Counter()
    for task in by_task.values():
        left, right = (task[m]["pass_at_k"][0] for m in MODELS)
        pairs["tie" if left == right else ("astra" if left > right else "sol")] += 1
    return dict(
        by_model=out,
        by_task=by_task,
        paired_pass1=pairs,
        k=[1, 2, 3],
        profile="ceiling" if all(v["successes"] == 30 for v in out.values()) else "mixed",
        native_states=len(read(db, "paired_native")),
        protocol=snapshot_id(read(db, "protocol")["paired"]),
        reserved_ceiling_usd=spent(db) / 1e6,
    )


if __name__ == "__main__":
    paired_grade()
