"""Quality gates shared by offline campaigns and live evaluation."""

from dataclasses import asdict

from .contracts import FAMILIES, Job, digest, encode


def mutations():
    by = {f: Job(f, 1, "development", 0).module.mutation_report() for f in FAMILIES}
    if any(
        not report or any(killed is not True for killed in report.values())
        for report in by.values()
    ):
        raise RuntimeError("verifier mutant survived")
    return by


def inspect_job(job, sweep=False):
    row = {"job": asdict(job), "seed": job.seed}
    try:
        t = job.build()
        p = t["public"]
        a = job.module.audit(t)
        checks = {
            "schema": set(p) == {"instruction", "starter", "example", "edits"}
            and len(p["edits"]) == 4
            and all(
                set(e) == {"old", "new"} and p["starter"].count(e["old"]) == 1 for e in p["edits"]
            ),
            "deterministic": digest(t) == digest(job.build()),
            "independent": a["compared"] > 0,
            "audit": a["ok"] and not a["reasons"],
            "edit_count": a["mask"].bit_count() == job.level,
            "reference": job.module.verify(t, job.module.trusted(t, a["mask"])),
            "starter_rejected": not job.module.verify(t, job.module.trusted(t, 0)),
            "empty_rejected": not job.module.verify(t, []),
        }
        if sweep:
            passing = [m for m in range(16) if job.module.verify(t, job.module.trusted(t, m))]
            checks["unique"] = passing == [a["mask"]]
            row["passing"] = passing
        row.update(
            audit=a,
            checks=checks,
            public=digest(p),
            task=digest(t),
            lineage=job.family + "-" + str(t["lineage"]),
            cases=len(t["cases"]),
            bytes=len(encode(t)),
            ok=all(checks.values()),
        )
    except Exception as exc:
        row.update(ok=False, failure=type(exc).__name__)
    return row
