"""Generate a compute broker with shared slots and renewable team credits."""

import json
import random


def _reference(request, rules):
    """Pick one candidate at a time and recompute commitments from the accepted rows."""
    grant = dict(request["accounts"])
    previous = dict.fromkeys(grant, 0)
    history = []

    def priority(row):
        key, _, _, size = row
        return {"id": 0, "smallest": size, "largest": -size}[rules["order"]], key

    def charge(row):
        return row[3] * {"cpu": 1, "gpu": rules["gpu"]}[row[2]]

    for slots, jobs in request["days"]:
        opening = {k: g + min(previous[k], rules["rollover"]) for k, g in grant.items()}
        remaining = jobs.copy()
        accepted = []
        while remaining:
            job = min(remaining, key=priority)
            remaining.remove(job)
            if sum(r[3] for r in accepted) + job[3] > slots:
                continue
            spent = sum(charge(r) for r in accepted if r[1] == job[1])
            if spent + charge(job) <= opening[job[1]]:
                accepted.append(job)
        previous = {
            k: start - sum(charge(r) for r in accepted if r[1] == k) for k, start in opening.items()
        }
        history.append(
            {
                "run": [r[0] for r in accepted],
                "idle": slots - sum(r[3] for r in accepted),
                "credits": previous,
            }
        )
    return history


def equivalent(request, rules):
    """Account and job arrays have no order semantics. Day order is significant."""
    return {
        "accounts": request["accounts"][::-1],
        "days": [[capacity, jobs[::-1]] for capacity, jobs in request["days"]],
    }


def _workload(seed):
    # Same requests across all policies, including contention at both resource limits.
    def one_day(grant, capacity, *jobs):
        rows = [[key, "lab", kind, size] for key, kind, size in jobs]
        return {"accounts": [["lab", grant]], "days": [[capacity, rows]]}

    cases = [
        {
            "accounts": [["lab", 6], ["ops", 4]],
            "days": [
                [6, [["c", "lab", "cpu", 3], ["a", "lab", "gpu", 2], ["b", "ops", "cpu", 1]]],
                [4, [["d", "ops", "gpu", 2], ["e", "lab", "cpu", 2]]],
            ],
        },
        {"accounts": [], "days": []},
        {"accounts": [["lab", 7]], "days": [[0, []], [1, []], [0, []]]},
        {"accounts": [["lab", 3]], "days": [[6, [["x", "lab", "cpu", 3]]], [0, []]]},
        one_day(8, 5, ("a", "gpu", 1)),
        one_day(5, 5, ("a", "cpu", 5)),
        one_day(5, 4, ("b", "cpu", 1), ("a", "cpu", 1)),
        # Only one job can be funded. Separate priority effects from repeated reservations.
        one_day(3, 5, ("z", "cpu", 2), ("a", "cpu", 3)),
        one_day(5, 5, ("a", "gpu", 2), ("b", "cpu", 3), ("c", "cpu", 2)),
        one_day(6, 5, ("a", "cpu", 1), ("b", "gpu", 2), ("c", "cpu", 3), ("d", "cpu", 1)),
        one_day(4, 7, ("a", "gpu", 2), ("b", "cpu", 2), ("c", "cpu", 1)),
    ]
    for capacity in (5, 6, 9):
        cases.append(one_day(9, capacity, ("z", "cpu", 1), ("x", "cpu", 3), ("y", "cpu", 2)))

    rng = random.Random(seed)
    for size in range(1, 13):
        teams = [f"t{i}" for i in range(rng.randint(1, 5))]
        accounts = [[team, rng.randint(0, 13)] for team in teams]
        days = []
        for day in range(rng.randint(2, 5)):
            jobs = [
                [f"j{day}-{i}", rng.choice(teams), rng.choice(["cpu", "gpu"]), rng.randint(1, 6)]
                for i in range(size if day == 0 else rng.randrange(11))
            ]
            rng.shuffle(jobs)
            days.append([rng.randrange(23), jobs])
        cases.append({"accounts": accounts, "days": days})
    return cases


_KEYS = {
    "id": "job.id",
    "smallest": "(job.units, job.id)",
    "largest": "(-job.units, job.id)",
}


def _files(rules):
    return {
        "worker.py": """import json
import sys

from broker import allocate


if __name__ == "__main__":
    for line in sys.stdin:
        print(json.dumps(allocate(json.loads(line))), flush=True)
""",
        "broker.py": """from admission import admit
from cluster import Cluster
from credits import CreditBook
from jobs import Job
from ranking import ordered
from reports import close_day


def allocate(request):
    book = CreditBook(request["accounts"])
    reports = []
    for capacity, rows in request["days"]:
        book.open_day()
        pool = Cluster(capacity)
        jobs = [Job(*row) for row in rows]
        runs = []
        for job in ordered(jobs):
            if admit(job, pool, book.accounts[job.team]):
                runs.append(job)
        reports.append(close_day(pool, runs, book))
    return reports
""",
        "jobs.py": """from typing import NamedTuple


class Job(NamedTuple):
    id: str
    team: str
    kind: str
    units: int
""",
        "ranking.py": f"""def priority(job):
    return {_KEYS[rules["order"]]}


def ordered(jobs):
    return sorted(jobs, key=priority)
""",
        "credits.py": """from account import Account


class CreditBook:
    def __init__(self, grants):
        self.accounts = {name: Account(grant) for name, grant in grants}

    def open_day(self):
        for account in self.accounts.values():
            account.renew()

    def snapshot(self):
        return {team: a.balance for team, a in self.accounts.items()}
""",
        "account.py": """from rollover import retained


class Account:
    def __init__(self, grant):
        self.daily = grant
        self.balance = None

    def renew(self):
        if self.balance is None:
            self.balance = self.daily
        else:
            self.balance = self.daily + retained(self.balance)

    def charge(self, price):
        self.balance -= price
""",
        "rollover.py": f"""LIMIT = {rules["rollover"]}


def retained(unused):
    return min(unused, LIMIT)
""",
        "cluster.py": """class Cluster:
    def __init__(self, capacity):
        self.capacity = capacity
        self.free = capacity

    def reserve(self, units):
        self.free -= units
""",
        "tariff.py": f"""GPU_RATE = {rules["gpu"]}


def cost(job):
    rate = GPU_RATE if job.kind == "gpu" else 1
    return rate * job.units
""",
        "admission.py": """from tariff import cost


def admit(job, pool, account):
    price = cost(job)
    if job.units > pool.free or price > account.balance:
        return False
    pool.reserve(job.units)
    account.charge(price)
    return True
""",
        "reports.py": """def close_day(pool, runs, book):
    return {
        "run": [job.id for job in runs],
        "idle": pool.free,
        "credits": book.snapshot(),
    }
""",
    }


def _edits(rules):
    if rules["order"] == "id":
        policy = (
            "tariff.py",
            '    rate = GPU_RATE if job.kind == "gpu" else 1',
            '    rate = GPU_RATE if job.kind == "GPU" else 1',
            '    rate = {"cpu": 1, "gpu": GPU_RATE}[job.kind]',
        )
    elif rules["order"] == "smallest":
        policy = (
            "ranking.py",
            "    return (job.units, job.id)",
            "    return (job.id, job.units)",
            "    return job.units, job.id",
        )
    else:
        policy = (
            "ranking.py",
            "    return (-job.units, job.id)",
            "    return (job.units, job.id)",
            "    return (0 - job.units, job.id)",
        )

    if rules["gpu"] == 2:
        capacity = (
            "admission.py",
            "    if job.units > pool.free or price > account.balance:",
            "    if job.units >= pool.free or price > account.balance:",
            "    if account.balance < price or pool.free < job.units:",
        )
    else:
        capacity = (
            "cluster.py",
            "        self.free -= units",
            "        self.free = self.capacity - units",
            "        self.free = self.free - units",
        )
    if rules["rollover"] == 2:
        renewal = (
            "rollover.py",
            "    return min(unused, LIMIT)",
            "    return max(unused, LIMIT)",
            "    return LIMIT if unused > LIMIT else unused",
        )
    else:
        renewal = (
            "account.py",
            "            self.balance = self.daily + retained(self.balance)",
            "            self.balance = self.daily + retained(self.daily)",
            "            self.balance = retained(self.balance) + self.daily",
        )
    return [policy, capacity, renewal]


def build(index: int, *, seed=8191) -> dict:
    if type(index) is not int or not 0 <= index < 12:
        raise ValueError("invalid quota policy")
    rules = {
        "order": ("id", "smallest", "largest")[index % 3],
        "gpu": 2 + index // 3 % 2,
        "rollover": 2 if index < 6 else 5,
    }
    order = {
        "id": "by ascending job ID",
        "smallest": "by fewest units first, then ascending job ID",
        "largest": "by most units first, then ascending job ID",
    }[rules["order"]]
    cases = _workload(seed)
    expected = [_reference(q, rules) for q in cases]
    ticket = f"""Repair the compute broker. Teams report inconsistent allocations.
Run python -B worker.py. Read one JSON request per line, reset and emit one JSON line.
Accounts are [team,daily grant] with unique teams. Process days in order. Each day
is [shared slot capacity,jobs]. Each job is [ID,team,kind,units] for a known team.
Grants and capacities are nonnegative integers. Units are positive integers. IDs
are unique strings within a day and compare lexicographically.

Start day one with each team's grant. On every later day add the full grant to
at most {rules["rollover"]} unused credits from that team's previous closing balance.
Apply this even on empty days. Shared slots reset each day. Process jobs {order}.
Each unit requires one slot and costs 1 credit for cpu or {rules["gpu"]} for gpu.
Run the whole job if both resources suffice, including exact fits. Deduct its slots
and the team's credits immediately. Otherwise skip it without consuming anything.
Jobs never carry forward. Return a list in day order. Each day reports run (job IDs
in execution order), idle (unused slots), and credits (closing balances for every
team before any rollover).
Input {json.dumps(cases[0])}
Output {json.dumps(expected[0])}"""
    return {
        "semantic": rules,
        "ticket": ticket,
        "files": _files(rules),
        "edits": _edits(rules),
        "cases": cases,
        "expected": expected,
    }
