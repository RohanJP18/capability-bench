"""Scoped PR13 generation CLI. No command here can start a model or publish data."""

import argparse
import hashlib
import json
import re
import sqlite3
import sys
from collections import Counter
from dataclasses import asdict
from fractions import Fraction
from time import perf_counter_ns

from . import (
    attacks,
    benchmark,
    coupling,
    evidence,
    features,
    history,
    mutation,
    partition,
    records,
    replay,
    selection,
    stateful,
)
from .benchmark import _path, _source, cpu_scan
from .records import ROOT, digest, roster


def compare_runs(a, b):
    if digest(a) != digest(b):
        raise ValueError("nonreproducible projected results")
    return True


def feature_experiment(cpu):
    rows = []
    for row in cpu["history"]:
        if not row["feature_lead"] and not (row["history_lead"] and len(row["links"]) == 1):
            continue
        outcome = {"child": row["child"], "feature": row["feature_lead"], "reconstructed": False}
        rows.append(outcome)
        try:
            change = history.reconstruct(_path(cpu["source"]["origin"]), row)
            outcome["reconstructed"] = True
            if not row["feature_lead"]:
                continue
            isolated = features.isolate((change,))
            outcome["closure"] = list(isolated.order)
            outcome["proof"] = digest(
                [
                    isolated.parent,
                    isolated.child,
                    isolated.tests,
                    {p: hashlib.sha256(b).hexdigest() for p, b in isolated.restored.items()},
                ]
            )
        except (ValueError, SyntaxError, UnicodeError, RecursionError) as err:
            outcome["rejection"] = str(err)[:180]
    for issue, interval in history.linked_intervals(cpu["history"]):
        ids = [row["child"] for row in interval]
        outcome = dict(
            child=ids[-1],
            parent=interval[0]["parent"],
            interval=ids,
            issue=issue,
            verified_issue_revision=False,
            qualified=False,
            feature=True,
            reconstructed=False,
            all_mention=all(issue in row["issues"] for row in interval),
        )
        rows.append(outcome)
        try:
            changes = []
            total = 0
            for row in interval:
                c = history.reconstruct(_path(cpu["source"]["origin"]), row)
                total += sum(
                    len(blob)
                    for side in (c.before, c.after, c.tests_before, c.tests_after)
                    for blob in side.values()
                )
                if total > 16 * 1024 * 1024:
                    raise ValueError("linked history exceeds reconstruction memory bound")
                changes.append(c)
            outcome["images"] = [
                {
                    side: {path: records.blob_id(blob) for path, blob in getattr(c, side).items()}
                    for side in ("before", "after", "tests_before", "tests_after")
                }
                for c in changes
            ]
            outcome["reconstructed"] = True
            isolated = features.isolate(tuple(changes))
            outcome["closure"] = list(isolated.order)
            outcome["proof"] = digest(
                [ids, issue, outcome["images"], isolated.tests, isolated.order]
            )
        except (ValueError, SyntaxError, UnicodeError, RecursionError) as err:
            outcome["rejection"] = str(err)[:180]
    return rows


def _legacy():
    base = ROOT.parent.parent / "v12/completion"
    release = "3704940fd3df739e6104b92f576b9c0fcf8f66c6906c74e67c4f3d250c1424db"
    path = base / "releases" / release / "train.jsonl"
    ledger = base / "evidence.sqlite3"
    if not path.is_file() or not ledger.is_file():
        return {"state": "missing"}
    db = sqlite3.connect(ledger.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
    try:
        db.execute("PRAGMA query_only=ON")
        prompts = json.loads(
            db.execute(
                "SELECT body FROM evidence WHERE stage='protocol' AND id='paired'"
            ).fetchone()[0]
        )["prompts"]
        replies = dict(db.execute("SELECT id,body FROM evidence WHERE stage='response'"))
        labels = dict(db.execute("SELECT id,body FROM evidence WHERE stage='paired_grade'"))
    finally:
        db.close()
    guesses = {
        k: set(re.findall(r"m\.(\w+)\(", str(json.loads(p.split("\n", 1)[1])["reports"])))
        for k, p in prompts.items()
    }
    matches = [
        k
        for k, guess in guesses.items()
        if guess
        and all(
            guess == set(json.loads(json.loads(v)["text"])["locations"])
            and json.loads(labels[key])["localization"]
            for key, v in replies.items()
            if key.startswith(k + "/")
        )
        and sum(t.startswith(k + "/") for t in replies) == 6
    ]
    return dict(
        release=release,
        lookup=attacks.v12_audit(path.read_text("utf8").splitlines()),
        prompts=len(guesses),
        name_hits=len(matches),
        draws=len(labels),
        passed=sum(json.loads(x)["reward"] for x in labels.values()),
    )


def _ties():
    jobs = tuple(
        selection.Demo(
            f"{i:02}",
            f"{i:02}",
            f"{i:02}",
            str(i % 5),
            str(i % 10),
            ("Astra", "Sol")[i % 2],
            "HBD"[i % 3],
            i % 2 == 0,
            6,
        )
        for i in range(60)
    )
    result = selection.select(jobs)
    if not result.optimal or result.selected != tuple(f"{i:02}" for i in range(50)):
        raise ValueError("tie bound failure")
    return {"scope": "controlled fixture", "result": asdict(result)}


def _docker(cpu, write=None, attempt=""):
    def observe(label, request, fn):
        key = attempt + "/" + label
        if benchmark.detect(ROOT)["disk"] < 1280:
            raise ValueError("insufficient free space")
        if write:
            write("begin", key, request)
        output = fn()
        if write:
            write("observed", key, output)
        return output

    from ..v12 import sandbox

    _, memory = sandbox.call("info", "--format", "{{.MemTotal}}", timeout=10)
    if int(memory) < 1024**3:
        raise ValueError("Docker reservation unavailable")
    sandbox.call("image", "inspect", sandbox.BASE, "--format", "{{.Id}}", timeout=10)
    out = {}
    for row in cpu:
        if row["role"] == "sealed":
            continue
        origin = row["source"]["origin"]
        identity, files = _source(origin)
        compare_runs(row["source"], identity)
        units, answers = observe(
            origin, row["projected_input"], lambda f=files: mutation.run_projection(f)
        )
        hits = mutation.screen(units, answers)
        out[origin] = dict(units=units, answers=answers, hits=hits, tree=identity["tree"])
    return {
        "image": sandbox.BASE,
        "results": out,
        "stateful": observe("stateful", records.LOCK["psf/requests"], stateful.discovery),
        "coupled": observe("coupled", records.LOCK["pallets/click"], coupling.discovery),
        "historical": observe("historical", records.LOCK["python-babel/babel"], features.discovery),
    }


def _effects(run):
    rows = []
    for origin, entry in run["results"].items():
        hits = {v["site"] for v in entry["hits"]}
        for u in entry["units"]:
            for v in u["variants"]:
                if v["id"] in hits:
                    rows.append(
                        partition.Content(
                            v["id"],
                            origin,
                            dict(roster())[origin],
                            sources=(v["code"],),
                            repairs=((v["code"], u["code"]),),
                            parents=(u["id"],),
                        )
                    )
    clusters = partition.cluster(rows)
    return {**asdict(clusters), "transfer": projection_diagnostics(rows, clusters)}


def projection_diagnostics(rows, clusters):
    """Exact text reproduction only. Never run a transferred payload."""
    trusted = attacks.register_projections(rows, clusters)
    queries = []
    index = []
    for row in rows:
        if row.role not in ("train", "dev") or len(row.repairs) != 1:
            raise ValueError("ineligible projection")
        component = clusters.components[row.task]
        ((before, after),) = row.repairs
        functions, edits = attacks.align_functions({"f.py": before}, {"f.py": after})
        if row.role == "train" and row.task not in clusters.quarantined:
            index.append(attacks.Reference(row.task, row.role, row.family, component, "", edits))
        query = attacks.Query(row.task, row.family, component, "", functions)
        (name,) = functions
        queries.append((query, {name: after}))
    results = []
    for query, answers in sorted(queries, key=lambda pair: pair[0].task):
        out = attacks.evaluate(query, index, answers, lambda *_: None, trusted=trusted)
        results.extend(out)
    return dict(
        status="ungraded",
        attempted=len(queries),
        train_refs=len(index),
        exact=sorted({x.task for x in results if x.result == "exact_unknown"}),
        queries_with_proposal=len(
            {x.task for x in results if x.rule != "noop" and x.result != "no_match"}
        ),
        results=[x._asdict() for x in results],
    )


def _observation(batch, label):
    if label in batch["results"]:
        entry = batch["results"][label]
        return [entry["units"], entry["answers"]]
    return batch[label]


def _validate_fragment(rows, label, payload):
    sources = {x["source"]["origin"]: x for x in rows if x["role"] != "sealed"}
    if label in sources:
        record = sources[label]
        units, answers = payload
        ids = {e["edit"]["id"] for e in record["sites"] if "starter" in e}
        for unit in units:
            if not all(v["id"] in ids for v in unit["variants"]):
                raise ValueError("unregistered edit")
        if digest(units) != record["projected_input"]:
            raise ValueError("projection input drift")
        return mutation.screen(units, answers)
    if label == "stateful":
        if (
            not stateful.recheck(payload)
            or payload["tree"] != sources["psf/requests"]["source"]["tree"]
        ):
            raise ValueError("unbound stateful observations")
    elif label == "historical":
        compare_runs(features.discovery(recorded=payload), payload)
    elif label == "coupled":
        if payload["source"] != sources["pallets/click"]["graph"]["tree"] or not coupling.recheck(
            payload
        ):
            raise ValueError("coupled observations invalid")
    else:
        raise ValueError("unknown projection")


def check_observations(data):
    """Reconstruct each completed batch even when a later observation failed."""
    from ..v12 import sandbox

    claimed = {k for k in data if k.startswith("docker-") or k == "effect_groups"}
    if not data["configuration"]["docker"]:
        if claimed or data["failures"]:
            raise ValueError("unrequested Docker data")
        return
    first = {"docker-1", "effect_groups", "docker-ns-1"}
    both = first | {"docker-2", "docker-ns-2"}
    if data["failures"]:
        if claimed == first | {"docker-quarantine", "docker-ns-2"}:
            quarantined = data["docker-quarantine"]
            if digest(quarantined) == digest(data["docker-1"]):
                raise ValueError("no observed divergence")
            _validate_batch(data["cpu"], quarantined, sandbox.BASE)
        elif claimed not in (set(), first):
            raise ValueError("invalid Docker failure prefix")
        if not claimed:
            return
    elif claimed != both:
        raise ValueError("missing independent repeat")
    else:
        compare_runs(data["docker-1"], data["docker-2"])
    run = data["docker-1"]
    _validate_batch(data["cpu"], run, sandbox.BASE)
    compare_runs(_effects(run), data["effect_groups"])
    if any(type(data[k]) is not int or data[k] <= 0 for k in claimed if k.startswith("docker-ns-")):
        raise ValueError("missing timing")


def _validate_batch(cpu, run, image):
    if (
        set(run) != {"results", "image", "stateful", "coupled", "historical"}
        or run["image"] != image
    ):
        raise ValueError("Docker profile drift")
    sources = {x["source"]["origin"]: x for x in cpu if x["role"] != "sealed"}
    if set(run["results"]) != set(sources):
        raise ValueError("incomplete projection census")
    for origin, batch in run["results"].items():
        if sources[origin]["source"]["tree"] != batch["tree"]:
            raise ValueError("source identity drift")
        compare_runs(_validate_fragment(cpu, origin, _observation(run, origin)), batch["hits"])
    for label in ("stateful", "coupled", "historical"):
        _validate_fragment(cpu, label, run[label])


def _check_batch_attempt(tag, data, seen, children):
    run = data[tag] if tag in data else data["docker-quarantine"]
    compare_runs(seen.get(tag), run)
    for key in children:
        label = key.split("/", 1)[1]
        compare_runs(seen.get(key), _observation(run, label))


def _widths(config):
    pairs, workers, memory = config["pairs"], config["workers"], config["memory_mib"]
    if (
        type(pairs) is not int
        or not 1 <= pairs <= 4
        or type(workers) is not int
        or not 1 <= workers <= 8
        or type(memory) is not int
        or type(config["docker"]) is not bool
    ):
        raise ValueError("invalid discovery schedule")
    return [
        w
        for i in range(pairs)
        for w in (([workers, 1] if i % 2 else [1, workers]) if workers > 1 else [1])
    ]


def _timing(timing, name):
    if timing["origin"] != name or any(
        type(timing[k]) is not int or timing[k] < 0 for k in ("wall_ns", "cpu_ns", "peak_bytes")
    ):
        raise ValueError("measurement identity")


def _trial_check(trial, config, width, rows):
    if (
        trial["hash"] != digest(rows)
        or trial["requested"] != width
        or trial["limit_mib"] != config["memory_mib"]
        or trial["admitted"]
        != benchmark.capacity(**trial["host"], workers=width, memory=trial["limit_mib"])
        or trial["admitted"] < 1
        or trial["queue_cap"] != 2 * trial["admitted"]
        or trial["items"] != len(rows)
        or not rows
        or type(trial["wall_ns"]) is not int
        or trial["wall_ns"] <= 0
        or trial["scope"] != "cpu-discovery"
    ):
        raise ValueError("capacity or trial census mismatch")
    for row, timing in zip(rows, trial["cpu_tasks"], strict=True):
        _timing(timing, row["source"]["origin"])
    if trial["peak_process_bytes"] != max(t["peak_bytes"] for t in trial["cpu_tasks"]):
        raise ValueError("peak memory drift")


def _derived(data, rows):
    compare_runs(
        data["features"],
        [r for row in rows if row["role"] != "sealed" for r in feature_experiment(row)],
    )
    compare_runs(data["legacy"], _legacy())
    compare_runs(data["tie"], _ties())


def _schedule(data):
    failures = data["failures"]
    if type(failures) is not list or len(failures) > 1:
        raise ValueError("invalid failure census")
    phase = None
    if failures:
        failure = failures[0]
        phase = failure.get("phase")
        if (
            phase not in ("cpu-discovery", "reconstruction", "docker-discovery")
            or set(failure) != {"phase", "class", "reason"}
            or not re.fullmatch("[A-Za-z_][A-Za-z0-9_]*", failure["class"])
            or failure["reason"]
            != (
                "Docker observation unavailable or inconsistent"
                if phase == "docker-discovery"
                else "discovery incomplete"
            )
        ):
            raise ValueError("invalid failure record")
    cpu_failed = phase in ("cpu-discovery", "reconstruction")
    config = data["configuration"]
    if cpu_failed != ("partial_cpu" in data) or (
        phase == "docker-discovery" and not config["docker"]
    ):
        raise ValueError("invalid failure stage")
    widths = _widths(config)
    compare_runs(
        config,
        _configuration(config["workers"], config["memory_mib"], config["pairs"], config["docker"]),
    )
    rows = data["partial_cpu"] if cpu_failed else data["cpu"]
    trials = data["trials"]
    if bool(trials) != bool(rows) or (
        config["memory_mib"] < 512 and (rows or phase != "cpu-discovery")
    ):
        raise ValueError("inventory without matching CPU trials")
    if len(trials) > len(widths) or (phase != "cpu-discovery" and len(trials) != len(widths)):
        raise ValueError("incomplete trial prefix")
    for t, trial in enumerate(trials):
        _trial_check(trial, config, widths[t], rows)
    return widths, rows, cpu_failed


def replay_derivations(run, data):
    """Recompute every completed prefix. Retain unknown work as unknown on HOLD."""
    widths, rows, cpu_failed = _schedule(data)
    config = data["configuration"]
    trials = data["trials"]
    failed = bool(data["failures"])
    if not cpu_failed:
        check_observations(data)
    if not failed and not rows:
        raise ValueError("no completed rows")
    items = roster()
    inputs = {}
    for t in range(len(widths)):
        for i, item in enumerate(items):
            inputs[f"cpu/{t}/{i}"] = list(item)
    if not cpu_failed and config["docker"]:
        for tag in ("docker-1", "docker-2"):
            inputs[tag] = digest(rows)
            inputs.update(
                {
                    tag + "/" + x["source"]["origin"]: x["projected_input"]
                    for x in rows
                    if x["role"] != "sealed"
                }
            )
            for label, name in (
                ("stateful", "psf/requests"),
                ("coupled", "pallets/click"),
                ("historical", "python-babel/babel"),
            ):
                inputs[tag + "/" + label] = records.LOCK[name]
    attempts = evidence.inspect_attempts(run)
    if attempts and config["memory_mib"] < 512:
        raise ValueError("attempts under inadmissible budget")
    prefix = dict(list(inputs.items())[: len(attempts)])
    if (not failed and prefix != inputs) or list(prefix) != [key for key, _, _ in attempts]:
        raise ValueError("attempt prefix inconsistent")
    evidence.inspect_attempts(run, inputs=prefix)
    seen = {key: payload for key, state, payload in attempts if state == "observed"}
    logged = [key for key, _, _ in attempts if key.startswith("cpu/")]
    if not len(trials) * len(items) <= len(logged) <= (len(trials) + 1) * len(items):
        raise ValueError("unbound trial")
    observed = [key for key in logged if key in seen]
    if observed != logged[: len(observed)]:
        raise ValueError("noncontiguous worker observations")
    if rows and len(rows) != len(items):
        raise ValueError("incomplete CPU inventory")
    if len(logged) - len(observed) > 2 * widths[min(len(trials), len(widths) - 1)]:
        raise ValueError("pending work exceeds queue")
    if rows or observed:
        replayed, _ = benchmark.measure(
            cpu_scan, items if rows else items[: len(observed)], ROOT, 1, config["memory_mib"]
        )
        derived = [r[0] for r in replayed]
        if rows:
            compare_runs(rows, derived)
        for key in observed:
            _, t, i = key.split("/")
            value, timing = seen[key]
            _timing(timing, items[int(i)][0])
            compare_runs(derived[int(i)], value)
    for t, trial in enumerate(trials):
        for i, timing in enumerate(trial["cpu_tasks"]):
            compare_runs(seen.get(f"cpu/{t}/{i}"), [rows[i], timing])
    if cpu_failed:
        return
    _derived(data, rows)
    if not config["docker"]:
        return
    for tag in ("docker-1", "docker-2"):
        children = [k for k in inputs if k.startswith(tag + "/")]
        if tag in data or (tag == "docker-2" and "docker-quarantine" in data):
            _check_batch_attempt(tag, data, seen, children)
        elif tag in seen:
            raise ValueError("unattached Docker observation")
        else:
            if any(
                b in prefix and a not in seen for a, b in zip(children, children[1:], strict=False)
            ):
                raise ValueError("noncontiguous Docker observations")
            for key in children:
                if key in seen:
                    label = key.split("/", 1)[1]
                    _validate_fragment(rows, label, seen[key])
                    if tag == "docker-2":
                        compare_runs(_observation(data["docker-1"], label), seen[key])
            if tag == "docker-1" and "docker-2" in prefix:
                raise ValueError("missing first batch")


def _inventory(cpu):
    if [(x["source"]["origin"], x["role"]) for x in cpu] != roster():
        raise ValueError("role drift")
    for row in cpu:
        if row["role"] == "sealed":
            if set(row) != {"source", "role"}:
                raise ValueError("sealed inventory has additional records")
            current, _ = _source(row["source"]["origin"])
            if digest(current) != digest(row["source"]):
                raise ValueError("sealed metadata drift")

    for row in cpu:
        if row["source"].get("revision") != records.LOCK[row["source"]["origin"]]:
            raise ValueError("unverified repository revision")
    records.check_ancestry(x["source"] for x in cpu)


def summarize(events):
    data = dict(events)
    if (
        len(data) == len(events)
        and set(data) == {"partial_cpu", "trials", "failures", "configuration"}
        and data["failures"]
    ):
        if data["partial_cpu"]:
            _inventory(data["partial_cpu"])
        _schedule(data)
        return dict(
            status="HOLD",
            scope="incomplete-discovery",
            provider_spend_usd=0,
            failures=data["failures"],
            source_families=len(data["partial_cpu"]),
            cpu_trials=data["trials"],
            independent_qualified=0,
        )
    if len(data) != len(events) or "cpu" not in data:
        raise ValueError("incomplete evidence")
    cpu = data["cpu"]
    _inventory(cpu)
    required = {"configuration", "cpu", "trials", "features", "legacy", "tie", "failures"}
    if not required <= data.keys() or type(data["configuration"].get("docker")) is not bool:
        raise ValueError("unbound campaign")
    _schedule(data)
    if any(
        k not in required and not k.startswith("docker-") and k != "effect_groups" for k in data
    ):
        raise ValueError("event census drift")
    compare_runs(data["tie"], _ties())
    compare_runs(data["legacy"], _legacy())
    check_observations(data)
    rows = [x for x in cpu if x["role"] != "sealed"]
    sites = [p for x in rows for p in x["sites"]]
    history_rows = [r for x in rows for r in x["history"]]
    features_seen = data["features"]
    dynamic = data.get("docker-1", {}).get("results", {}) if not data["failures"] else {}
    units = [u for r in dynamic.values() for u in r["units"]]
    markers = [p for p in sites if p.get("marker_lines")]
    exposed = {p["edit"]["id"] for p in markers}
    first_hits = {v["site"] for r in dynamic.values() for v in r["hits"]}
    slice_probes = [p for p in sites if "slice_probe" in p]
    restored = {p["edit"]["id"] for p in slice_probes if p["slice_probe"]["restored"]}
    blocked = [
        "C02 full reproducible builds and reviewed rights",
        "C04 live isolation and reset trials",
        "C05 independent oracle and native proxy",
        "C06 admitted quota and split attestations",
        "C07 fresh policy calibration",
        "C08-C09 verified expert rollouts and recovery",
        "C12 live capacity measurements",
    ]
    result = dict(
        status="HOLD",
        scope="discovery",
        provider_spend_usd=0,
        blockers=blocked,
        source_families=len(cpu),
        analyzed=len(rows),
        sealed_inventory_only=2,
        parsed_definitions=sum(len(x["graph"]["definitions"]) for x in rows),
        parse_errors=sum(len(x["graph"]["parse_errors"]) for x in rows),
        static_edges=sum(len(x["graph"]["edges"]) for x in rows),
        cross_file_site_edges=sum(len(x["candidate_edges"]) for x in rows),
        scanned_commits=len(history_rows),
        historical_leads=sum(x["history_lead"] for x in history_rows),
        unique_closing_reference=sum(
            x["history_lead"] and len(x["links"]) == 1 for x in history_rows
        ),
        feature_leads=sum(x["feature_lead"] for x in history_rows),
        history_objects_restored=sum(
            x["reconstructed"] for x in features_seen if "interval" not in x
        ),
        linked_intervals=sum("interval" in x for x in features_seen),
        linked_restorations=sum(x["reconstructed"] for x in features_seen if "interval" in x),
        feature_closures=sum("closure" in x for x in features_seen),
        feature_attrition=dict(
            Counter(x.get("rejection", "structural") for x in features_seen if x["feature"])
        ),
        docker_wall_ns=[data[n] for n in ("docker-ns-1", "docker-ns-2") if n in data],
        proposal_count=len(sites),
        distinct_parseable_starters=len({p["starter"] for p in sites if "starter" in p}),
        structural_operations=dict(Counter(p["edit"]["op"] for p in sites)),
        slice_probe=dict(
            attempted=len(slice_probes),
            invalid=len(sites) - len(slice_probes),
            unique=sum(p["slice_probe"]["matches"] == 1 for p in slice_probes),
            abstained=sum(p["slice_probe"]["matches"] != 1 for p in slice_probes),
            excluded=sum(p["slice_probe"]["matches"] > 0 for p in slice_probes),
            exact=len(restored),
            differing_exposed=len(first_hits & restored),
        ),
        guard_probe=dict(
            attempted=len(sites),
            unknown=sum(p.get("marker_lines") is None for p in sites),
            excluded=len(markers),
            unmarked=sum(p.get("marker_lines") == [] for p in sites),
            exact_unique=sum(
                p["marker_lines"] == [[p["edit"]["path"], p["edit"]["line"]]] for p in markers
            ),
            differing_exposed=len(exposed & first_hits),
        ),
        structural_located=sum(x["location_control"]["localized"] for x in rows),
        structural_whole_precision_millionths_by_family={
            x["source"]["origin"]: round(
                1000000 * Fraction(x["location_control"]["whole_precision"])
            )
            for x in rows
            if x["location_control"]["localized"]
        },
        projection_functions=len(units),
        projected_variants=sum(len(u["variants"]) for u in units),
        different_and_preserved=sum(len(r["hits"]) for r in dynamic.values()),
        projected_components=0
        if data["failures"]
        else len(set(data.get("effect_groups", {}).get("components", {}).values())),
        projection_repositories=sum(bool(r["units"]) for r in dynamic.values()),
        docker_repeats=int("docker-1" in data) + int("docker-2" in data),
        independent_qualified=0,
        empirical_difficulty=None,
        approved_trajectories=0,
        verified_expert_recovery=None,
        cost_per_qualified=None,
        legacy=data["legacy"],
        tie_states=data["tie"]["result"]["states"],
        cpu_trials=data["trials"],
        failures=data["failures"],
    )
    if "docker-1" in data and not data["failures"]:
        result["historical_projection"] = data["docker-1"]["historical"]["results"]
        if "effect_groups" in data:
            result["transfer_audit"] = {
                k: v for k, v in data["effect_groups"]["transfer"].items() if k != "results"
            }
        result["confirmed_projection_edges"] = data["docker-1"]["coupled"]["confirmed"]
        attempts = data["docker-1"]["coupled"]["attempts"]
        result["coupled_projection"] = dict(
            attempts=len(attempts),
            matrices=sum(a["matrix"] for a in attempts),
            traces=[
                dict(matrix=a["matrix"], values=[o["actual"] for o in a["observations"]])
                for a in attempts
            ],
        )
        state = data["docker-1"]["stateful"]
        result["stateful_projection"] = {
            k: v for k, v in state.items() if k not in {"traces", "projection", "raw_resets"}
        }
    return result


def _configuration(workers, memory, pairs, docker):
    import subprocess

    return dict(
        python=sys.version,
        git=subprocess.check_output(["git", "--version"], timeout=10).decode().strip(),
        sqlite=sqlite3.sqlite_version,
        platform=sys.platform,
        workers=workers,
        memory_mib=memory,
        pairs=pairs,
        docker=docker,
        seed=13,
    )


def collect(workers, memory, pairs, docker, write=None):
    tools = _configuration(workers, memory, pairs, docker)
    events = []
    corpus = None
    trials = []
    phase = "cpu-discovery"
    try:
        for i in range(pairs):
            widths = [1, workers] if workers > 1 else [1]
            if i % 2:
                widths.reverse()
            for w in widths:
                res, trial = benchmark.measure(
                    cpu_scan, roster(), ROOT, w, memory, write, len(trials)
                )
                rows = [x[0] for x in res]
                records.check_ancestry(x["source"] for x in rows)
                if corpus is None:
                    corpus = rows
                else:
                    compare_runs(corpus, rows)
                trial["peak_process_bytes"] = max(x[1]["peak_bytes"] for x in res)
                trial["cpu_tasks"] = [x[1] for x in res]
                trial["hash"] = digest(rows)
                trials.append(trial)
                print("CPU", trial["admitted"], trial["wall_ns"], trial["hash"], flush=True)
        events.extend([("cpu", corpus), ("trials", trials), ("configuration", tools)])
        phase = "reconstruction"
        checks = [r for row in corpus if row["role"] != "sealed" for r in feature_experiment(row)]
        events.extend([("features", checks), ("legacy", _legacy()), ("tie", _ties())])
    except Exception as exc:
        failure = dict(phase=phase, **{"class": type(exc).__name__}, reason="discovery incomplete")
        return [
            ("partial_cpu", corpus or []),
            ("trials", trials),
            ("failures", [failure]),
            ("configuration", tools),
        ]
    errors = []
    if docker:
        initial = None
        for num in (1, 2):
            try:
                start = perf_counter_ns()
                if write:
                    write("begin", f"docker-{num}", digest(corpus))
                payload = _docker(corpus, write, f"docker-{num}")
                if write:
                    write("observed", f"docker-{num}", payload)
                elapsed = perf_counter_ns() - start
                if initial is not None:
                    if digest(initial) != digest(payload):
                        events.append(("docker-quarantine", payload))
                        events.append(("docker-ns-2", elapsed))
                        raise ValueError("divergent repeat")
                else:
                    initial = payload
                    events.append(("effect_groups", _effects(payload)))
                events.append((f"docker-{num}", payload))
                events.append((f"docker-ns-{num}", elapsed))
            except Exception as exc:
                errors.append(
                    {
                        "phase": "docker-discovery",
                        "class": type(exc).__name__,
                        "reason": "Docker observation unavailable or inconsistent",
                    }
                )
                break
    events.append(("failures", errors))
    return events


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if any(arg.startswith("--study") for arg in argv) or (
        len(argv) > 1 and argv[1].startswith("T")
    ):
        from . import pipeline

        return pipeline.command(argv)
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("command", choices=["acquire", "check", "verify", "execute"])
    parser.add_argument("--run", default="local")
    parser.add_argument("--workers", type=int, choices=range(1, 9), default=1)
    parser.add_argument("--memory-mib", type=int, default=512)
    parser.add_argument("--pairs", type=int, choices=range(1, 5), default=1)
    parser.add_argument("--docker", action="store_true")
    parser.add_argument("--lock")
    args = parser.parse_args(argv)
    if not re.fullmatch("[a-z0-9][a-z0-9_-]{0,49}", args.run) or args.run == "inputs":
        print("invalid run identifier", file=sys.stderr)
        return 2
    run = ROOT / args.run
    if args.command == "execute":
        print("HOLD: missing approved live worker, qualified study and campaign grant")
        return 2
    if args.command == "acquire":
        records.acquire()
        return 0
    if args.command == "verify":
        if not args.lock or not (run / "manifest.json").is_file():
            return 2
        replay.verify(run, args.lock)
        rows = evidence.read(run)
        replay_derivations(run, dict(rows))
        compare_runs(summarize(rows), json.loads((run / "report.json").read_bytes()))
        for r in dict(rows).get("cpu", dict(rows).get("partial_cpu", [])):
            current, _ = _source(r["source"]["origin"])
            compare_runs(current, r["source"])
        if dict(rows)["failures"]:
            print("Discovery prefix verified. Incomplete run. Production HOLD.")
            return 2
        print("Discovery integrity verified. Production HOLD.")
        return 0
    if run.exists():
        raise FileExistsError(run)
    initial = evidence.fingerprint()
    with evidence.Journal(run) as write:
        events = collect(args.workers, args.memory_mib, args.pairs, args.docker, write)
    report = summarize(events)
    compare_runs(initial, evidence.fingerprint())
    lock = evidence.record(run, events, report, journal=write)
    print(json.dumps({"lock": lock, "status": report["status"], "failures": report["failures"]}))
    return 1 if report["failures"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
