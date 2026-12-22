"""Static public byte contracts. No evaluator files are required for grading."""

import hashlib
import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from capability_bench.design import IDS, Batch
from capability_bench.families.planning import replay
from capability_bench.probes import Graph, State, verify
from capability_bench.schemas import VerificationResult

ROOT = Path(__file__).resolve().parents[2]
LAB = ROOT / "results/m7d5-v1"
NAME = "discovery-d5-v1"
STAGE = "discovery_d5_v1"


@dataclass(frozen=True)
class Recipe:
    stage: str = STAGE
    design: str = "full_inventory_v1"


@dataclass(frozen=True)
class Task:
    code: str
    text: str
    metadata: str

    @property
    def data(self):
        return self

    def prompt_bytes(self):
        return self.text.encode()


def compile_inventory(recipe, tasks):
    if recipe != Recipe():
        raise ValueError("Unexpected D5 recipe")
    rows = []
    for i, t in enumerate(tasks):
        meta = json.loads(t.metadata)
        raw = t.prompt_bytes()
        if not 0 < len(raw) <= 4880:
            raise ValueError("Outside TPM")
        h = hashlib.sha256(raw).hexdigest()
        if meta["cell"] != t.code or meta["prompt"] != h or meta["prompt_bytes"] != len(raw):
            raise ValueError("Prompt drift")
        rows.append(dict(meta, position=i))
    if any(len({x[k] for x in rows}) != len(rows) for k in ("cell", "prompt", "structure")):
        raise ValueError("Unreviewed duplicate")
    return Batch(
        recipe,
        tuple(tasks),
        dict(
            version="inventory-d5-v1",
            recipe=vars(recipe),
            rows=rows,
            jobs=len(rows) * 2,
            models=list(IDS),
            order="alternate-model-v1",
            repeats=1,
            retries=0,
            mode="static",
            scoring="strict-v2+d5",
            max_output=4096,
            effort="medium",
            tools=False,
            timeout=120,
            transport=115,
        ),
    )


def restore(path):
    m = json.loads((path / "manifest.json").read_bytes())
    tasks = []
    for row in m["rows"]:
        code = row["cell"]
        if not code.isascii() or not code.isalnum():
            raise ValueError("Invalid cell")
        file = path / "public" / (code + ".txt")
        if file.resolve() != file.absolute() or file.stat().st_nlink != 1:
            raise ValueError("Redirected input")
        tasks.append(
            Task(
                code,
                file.read_bytes().decode(),
                json.dumps({k: v for k, v in row.items() if k != "position"}, sort_keys=True),
            )
        )
    batch = compile_inventory(Recipe(), tasks)
    if batch.fingerprint != hashlib.sha256((path / "manifest.json").read_bytes()).hexdigest():
        raise ValueError("Manifest mismatch")
    return batch


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate")
    return obj


def reject(_):
    raise ValueError("Non-finite")


def parse(text):
    return json.loads(text, object_pairs_hook=unique, parse_constant=reject)


def result(reason):
    return VerificationResult(
        format_valid=reason != "format", violations=() if reason == "success" else (reason,)
    )


def allocation(key, d, a):
    fields = {"RA1": "offers", "RA2": "eligible", "RA3": "jobs", "RA4": "packages"}
    if type(a) is not dict or a.keys() != set(d[fields[key]]):
        return "format"
    if key == "RA4":
        if any(type(x) is not int for x in a.values()):
            return "format"
        if set(a.values()) - {1, 2, 3}:
            return "version"
        if any(
            f"{a[x]}{a[y]}" not in allowed.split() for (x, y), allowed in d["compatibility"].items()
        ):
            return "incompatible"
    elif key == "RA2":
        if any(type(v) is not list or any(type(k) is not str for k in v) for v in a.values()):
            return "format"
        if Counter(k for v in a.values() for k in v) != Counter(d["devices"].keys()):
            return "device_count_or_reuse"
        for g, v in a.items():
            if len(v) != 4 or set(v) - set(d["eligible"][g]):
                return "ineligible"
            if any(len({d["devices"][k][axis] for k in v}) != 4 for axis in range(2)):
                return "diversity"
    elif any(type(x) is not str for x in a.values()):
        return "format"
    elif key == "RA1":
        if any(x not in d["offers"][k] for k, x in a.items()):
            return "unlisted_offer"
        slots = [x[0] + c for x in a.values() for c in ("ab" if x[1] == "*" else x[1])]
        if len(set(slots)) != len(slots):
            return "slot_collision"
    else:
        if any(
            len(x) != 1 or x not in d["limits"] or x not in d["jobs"][k][2] for k, x in a.items()
        ):
            return "ineligible"
        for h, cap in d["limits"].items():
            if any(
                sum(d["jobs"][k][axis] for k in a if a[k] == h) > limit
                for axis, limit in enumerate(cap)
            ):
                return "capacity"
        if any(a[x] == a[y] for x, y in (p.split() for p in d["separate"])):
            return "separation"
    return "success"


def schedule(d, a):
    if type(a) is not list or any(type(k) is not str for k in a):
        return "format"
    ops = {n: (pre, need, give) for n, pre, need, give in d["actions"]}
    if Counter(a) != Counter(ops.keys()):
        return "action_coverage"
    stock = list(d["free"])
    done = set()
    for i, name in enumerate(a, 1):
        pre, need, give = ops[name]
        if set(pre) - done:
            return f"prerequisite_at_step_{i}"
        for token in need:
            if token not in stock:
                return f"insufficient_units_at_step_{i}"
            stock.remove(token)
        stock.extend(give)
        done.add(name)
    return "success"


def state(key, d):
    vals = d.get("initial", {}).copy()
    refs = {k: k for k in vals}
    free = d.get("free", [])[:]
    held = {k: [0] * 4 for k in d.get("owners", [])}
    rejected = []
    snapshots = []
    callbacks = []
    live = {}
    reads = []
    for i, event in enumerate(d["events"], 1):
        number, cmd = event.split(" | ")
        if int(number) != i:
            raise ValueError("Wrong event numbering")
        op, *args = cmd.split()
        if key == "RS1":
            x, y = args
            if op == "swap":
                refs[x], refs[y] = refs[y], refs[x]
            elif op == "link":
                refs[x] = refs[y]
            elif op == "copy":
                vals[i] = vals[refs[y]]
                refs[x] = i
            elif op == "set":
                vals[refs[x]] = int(y)
            elif op in ("bump", "add"):
                vals[refs[x]] += int(y) if op == "bump" else vals[refs[y]]
            else:
                raise ValueError(op)
        elif key == "RS2":
            who, *nums = args
            if op == "TRY":
                want = list(map(int, nums))
                remain = [j - k for j, k in zip(free, want, strict=True)]
                if min(remain) < 0:
                    rejected.append(i)
                else:
                    free = remain
                    held[who] = [j + k for j, k in zip(held[who], want, strict=True)]
            elif op in ("ABORT", "COMMIT"):
                if op == "ABORT":
                    free = [j + k for j, k in zip(free, held[who], strict=True)]
                held[who] = [0] * 4
            else:
                raise ValueError(op)
        elif key == "RS3":
            if op == "BEGIN":
                snapshots.append((vals.copy(), len(callbacks)))
            elif op == "ROLLBACK":
                vals, cut = snapshots.pop()
                del callbacks[cut:]
            elif op == "COMMIT":
                snapshots.pop()
                if not snapshots:
                    for x, v in callbacks:
                        vals[x] += vals[v] if type(v) is str else v
                    callbacks.clear()
            else:
                x, y = args
                if op == "COPY":
                    vals[x] = vals[y]
                elif op == "ADD":
                    vals[x] += int(y)
                elif op in ("QUEUE", "CAPTURE"):
                    callbacks.append((x, y if op == "QUEUE" else vals[y]))
                else:
                    raise ValueError(op)
        elif key == "RS4":
            now = int(op)
            op, x, *rest = args
            for k in list(live):
                if 0 < live[k][1] <= now:
                    del live[k]
            if op == "READ":
                reads.append(live.get(x, [0])[0])
            elif op == "PUT" or (op == "NX" and x not in live):
                v, ttl = map(int, rest)
                live[x] = [v, now + ttl if ttl else 0]
            elif x in live and op != "NX":
                (y,) = rest
                if op == "MOVE":
                    live[y] = live.pop(x)
                elif op == "CLONE":
                    live[y] = list(live[x])
                elif op == "ADD":
                    live[x][0] += int(y)
                elif op == "TTL":
                    live[x][1] = now + int(y) if int(y) else 0
                else:
                    raise ValueError(op)
        else:
            raise ValueError(key)
    if snapshots:
        raise ValueError("Unbalanced")
    if key == "RS1":
        return {k: vals[v] for k, v in refs.items()}
    if key == "RS2":
        return dict(free=free, held=held, rejected=rejected)
    if key == "RS3":
        return vals
    return dict(live=live, reads=reads)


def shape(a, b):
    if type(a) is not type(b):
        return False
    if type(b) is dict:
        return a.keys() == b.keys() and all(shape(a[k], v) for k, v in b.items())
    if type(b) is list:
        return all(type(v) is int for v in a)
    return type(a) is int


def grade(task, text):
    key = task.code
    if key.startswith("R"):
        try:
            a = parse(text)
        except (ValueError, TypeError, RecursionError):
            return result("format")
        d = json.loads(task.text.split("\nDATA\n")[1])
        if key.startswith("RA"):
            return result(allocation(key, d, a))
        if key.startswith("RP"):
            return result(schedule(d, a))
        expected = state(key, d)
        if key == "RS4":
            ok = (
                type(a) is dict
                and a.keys() == expected.keys()
                and type(a["live"]) is dict
                and shape(a["reads"], [])
                and all(shape(v, []) and len(v) == 2 for v in a["live"].values())
            )
        else:
            ok = shape(a, expected)
            if ok and key == "RS2":
                ok = len(a["free"]) == 4 and all(len(v) == 4 for v in a["held"].values())
        if not ok:
            return result("format")
        return result("success" if a == expected else "state_mismatch")
    if key.startswith("P"):
        d = json.loads(task.text.splitlines()[-1])
        done = d.get("completed", "")
        d["recipes"] = {
            n: (x, y, "" if req in done else req, g)
            for n, (x, y, req, g) in d["recipes"].items()
            if n not in d.get("spent", []) and (not g or g not in done)
        }
        d["goals"] = "".join(g for g in d["goals"] if g not in done)
        ok, reason = replay(d, text)
        return result("success" if ok else str(reason))
    d = json.loads(task.text)
    payload = (
        Graph.model_validate_json(json.dumps(dict(graph=d["data"])))
        if key.startswith("A")
        else State.model_validate_json(json.dumps({k: d[k] for k in ("initial", "operations")}))
    )
    return verify(payload, text)
