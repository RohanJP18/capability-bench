"""Local shell demonstrations. Never execute user actions through the batch worker."""

import json
import uuid
from concurrent.futures import ThreadPoolExecutor

from .curation import SENSITIVE
from .evaluation import native_gate, start_tree, validate_submission
from .generation import CONTRACTS, checks, materialize, task_view, tree
from .sandbox import Episode, InfrastructureError, batch, native, public_tree, run
from .sources import REPOS, ROOT, dump, snapshot_id
from .verification import connect, expected, read, replace, score

PROBE = r"""
import importlib,json
from pathlib import Path
importlib.invalidate_caches()
out={}
for key,(module,expr) in json.loads(Path("cases.json").read_text()).items():
    m=importlib.import_module(module)
    try:out[key]=repr(eval(expr,{"m":m}))[:1024]
    except Exception as exc:out[key]="!"+type(exc).__name__
print(json.dumps(out))
"""


def valid_actions(actions):
    if not isinstance(actions, list) or not 1 <= len(actions) <= 16:
        raise ValueError("action budget")
    if any(
        not isinstance(a, str) or not a.strip() or len(a) > 16000 or SENSITIVE.search(a)
        for a in actions
    ):
        raise ValueError("empty, oversized or sensitive action")
    return actions


def grade(row, changes):
    """Independent fresh containers for hidden behavior and native regression checks."""
    validate_submission(row["files"], changes)
    repo = row["repo"]
    files = {**tree(repo), **changes}
    requests = {k: v[:2] for k, v in checks(repo).items()}
    obs = json.loads(run({**public_tree(files), "cases.json": dump(requests)}, PROBE))
    if not score(expected(repo), obs, True):
        return 0
    out = native(repo, files)
    label = repo + ("-fixed" if REPOS[repo][2] else "")
    reference = json.loads((ROOT / "baseline.json").read_text())[label]
    return int(
        not out["code"]
        and out["tests"] == reference["tests"]
        and out["passed"] == reference["passed"]
    )


def session(row, actions):
    events = []
    with Episode(start_tree(row), row["files"]) as episode:
        for command in actions:
            result = episode.act(command)
            if SENSITIVE.search(dump(result)):
                raise ValueError("sensitive observation")
            events.append(
                dict(action="shell", arguments={"command": command}, observation=dump(result))
            )
        changes = episode.submit()
    events.append(dict(action="submit", arguments={}, observation="accepted for grading"))
    return dict(
        prompt=dump(task_view(row)),
        events=events,
        submission=snapshot_id(changes),
        reward=grade(row, changes),
        status="graded",
    )


def record(row, actions, author, session=session):
    if row["split"] != "train" or author not in ("scripted", "human_declared", "model_declared"):
        raise ValueError("training data only, declare provenance")
    valid_actions(actions)
    rec = dict(
        id=uuid.uuid4().hex,
        author=author,
        task=row["id"],
        split=row["split"],
        functions=row["functions"],
    )
    try:
        rec.update(session(row, actions))
    except (InfrastructureError, json.JSONDecodeError) as err:
        rec.update(status="infrastructure", reward=None, error=type(err).__name__)
    return rec


def collect(task_id, actions, author):
    """Capture locally declared actions for manual review, with no automatic expert promotion."""
    db = connect()
    row = read(db, "partition")[task_id]
    result = record(row, actions, author)
    with db:
        db.execute(
            "INSERT INTO evidence VALUES (?,?,?)", ("shell_review", result["id"], dump(result))
        )
    db.close()
    return result


def joint(repo):
    alt = {k: c.alternate for k, c in CONTRACTS.items() if c.repo == repo}
    return repo, native_gate((repo, materialize(repo, alt)))


def controls():
    # Only fixed maintenance probes are executed here. No action or submission enters BuildKit.
    check = """import pathlib,subprocess,json
p=pathlib.Path('sample.py')
assert p.read_text()=='old' and os.getuid()==65534
assert not pathlib.Path('tests').exists()
assert not pathlib.Path('/var/run/docker.sock').exists()
subprocess.run(['sh','-c','printf new > sample.py'],check=True)
assert subprocess.check_output(['cat','sample.py'])==b'new'
print(json.dumps(dict(uid=os.getuid(),initial='old',written='new')))
"""
    files = public_tree({"sample.py": "old", "tests/test_secret.py": "private"})
    persisted = [json.loads(batch(files, check)) for _ in range(2)]
    with ThreadPoolExecutor(2) as pool:
        proof = dict(pool.map(joint, REPOS))
    if not all(p["pass"] for p in proof.values()):
        raise ValueError("joint alternate failed")
    db = connect()
    replace(db, "joint_alternate", proof)
    result = dict(batch_reset=persisted, native_alternate=proof)
    try:
        with Episode(files, ["sample.py"]) as episode:
            exitcode = episode.act("printf new > sample.py")["exit"]
            if exitcode or episode.submit() != {"sample.py": "new"}:
                raise ValueError("episode write")
        with Episode(files, ["sample.py"]) as episode:
            if episode.submit() != {"sample.py": "old"}:
                raise ValueError("episode reset")
        result["live_shell"] = "verified"
    except InfrastructureError as err:
        result["live_shell"] = "unavailable"
        result["error"] = type(err).__name__
    replace(db, "runtime", {"report": result})
    (ROOT / "runtime.json").write_text(dump(result))
    db.close()
    print(dump(result))


if __name__ == "__main__":
    controls()
