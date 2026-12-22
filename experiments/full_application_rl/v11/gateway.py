"""Trusted local V11 development release. Share only public_release() with agents."""

import json
import re
import tempfile
from pathlib import Path

from .. import sandbox
from ..core import digest, raw
from ..replay import require
from ..store import Ledger
from . import api, revision, smoke, tasks
from . import submission as s
from .analysis import verify_grade

VERSION = "repair.v2.1"
HELP = api.HELP.replace('"a.py"', '"worker.py"')


def public_release():
    return [
        dict(
            r,
            schema=VERSION,
            tools=HELP,
            id=digest([VERSION, r["id"]]),
            grader=revision.VERSION,
            split="development",
        )
        for r in smoke.export()
    ]


class Episode(api.Session):
    legend = HELP

    def _transition(self, cmd):
        fenced = re.fullmatch(r"```(?:bash|sh|python|text)?[ \t]*\n(.*?)\n```", cmd, re.S)
        bare = fenced[1].strip() if fenced else cmd
        if bare.lower() == "diff":
            return super()._transition("diff")
        return super()._transition(cmd)


def reset(index, *, version, seed, turns=24, tokens=2040):
    require(version == VERSION, "expected repair.v2.1")
    _, view = api.provision(index)
    # Validate budgets before constructing the requested isolated session.
    api.reset(view, seed=seed, version=api.VERSION, turns=turns, tokens=tokens)
    api.configure_worker()
    return Episode(view, seed, turns, tokens, api.isolated)


def grade(index, ep):
    _, view = api.provision(index)
    require(
        type(ep) is Episode and ep._starter == view and ep.reason is not None,
        "expected closed episode with matching public input",
    )
    require(sandbox.ROOT == s.ROOT, "wrong worker")
    files = ep.snapshot().files()
    t = revision.panel(index)
    result = s.grade(t, revision.VERSION, files, ep.reason)
    verify_grade(t, files, revision.VERSION, ep.reason, result)
    return result


def eligible(qualification, screen, *, authorized=False):
    """Necessary local checks only. This release has no approval to train."""
    return (
        authorized is True
        and qualification.get("accepted") is True
        and qualification.get("issues") == []
        and qualification.get("positive_failures") == []
        and qualification.get("controls") == 324
        and qualification.get("version") == revision.VERSION
        and screen.get("primary_signal") is True
        and screen.get("grader") == revision.VERSION
        and screen.get("missing") == 0
        and screen.get("confirmed_mechanisms", 0) >= 2
    )


def run():
    api.configure_worker()
    s.ROOT.mkdir(exist_ok=True, parents=True)
    root = Path(tempfile.mkdtemp(dir=s.ROOT, prefix="release-smoke-"))
    public = public_release()
    (root / "public.jsonl").write_text("".join(raw(v) + "\n" for v in public), encoding="utf8")
    t = tasks.build(0)
    f, good, bad, _ = t["edits"][0]
    actions = [
        "read " + f,
        "test",
        "patch " + raw([dict(file=f, old=bad, new=good)]),
        "test",
        "submit",
    ]
    with Ledger(root) as db:
        db.start("trust", s.contract())
        db.finish("trust", smoke.boundaries())
        receipts = []
        for i in range(2):
            db.start(str(i), dict(schema=VERSION, issuer="scripted control", task=public[0]["id"]))
            e = reset(0, seed=42, version=VERSION)
            for k, cmd in enumerate(actions):
                e.step(str(k), cmd, 1)
            result = grade(0, e)
            require(
                result["official"] == 1 and result["snapshot"] == digest(t["files"]),
                "repair failed",
            )
            db.finish(str(i), dict(events=e.history, grade=result))
            receipts.append(db.get(str(i)))
        require(len({r["grade"]["contract_key"] for r in receipts}) == 1, "grade replay")
        require(
            len({digest([(x["after"], x["output"]) for x in r["events"]]) for r in receipts}) == 1,
            "public replay",
        )
        report = dict(
            version=VERSION,
            grader=revision.VERSION,
            public_tasks=len(public),
            issued=len(receipts),
            reward=[r["grade"]["official"] for r in receipts],
            cases=len(receipts[0]["grade"]["verdict"]["cases"]),
            hashes=digest(receipts),
        )
        (root / "receipt.json").write_text(json.dumps(report, indent=2), encoding="utf8")
        print(root, report)


if __name__ == "__main__":
    run()
