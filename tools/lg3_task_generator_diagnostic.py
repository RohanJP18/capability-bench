import argparse
import hashlib
import json
import sys
import tempfile
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from experiments.full_application_rl.v13.local_generation_v3 import key
from experiments.full_application_rl.v13.local_generation_v3.agent_runner import (
    run_codex_diagnostic,
)
from experiments.full_application_rl.v13.local_generation_v3.assembly import (
    expand_task_templates,
    task_diversity_report,
)
from experiments.full_application_rl.v13.local_generation_v3.execution import (
    generate_task_packages,
    verify_task_generation,
)

family = key("family", "controlled-agent-run-family")
core_id, advanced_id = (
    key("candidate", name) for name in ("controlled-core", "controlled-advanced")
)
core_prompt = "\n".join(
    [
        "Implement `normalize_tag(value)` in `pkg/normalizer.py`.",
        "Return None unless value is a string containing an ASCII letter or digit.",
        "Trim ASCII whitespace, lowercase ASCII A-Z, and hyphenate internal whitespace runs.",
        "Reject results with edge hyphens, non-ASCII letters, digits, or other symbols.",
        "Do not modify other files. This task instance domain is {{domain}}.",
        "Keep the public function signature.",
    ]
)
advanced_prompt = "\n".join(
    [
        "Implement a transaction ledger and report across `pkg/ledger.py` and `pkg/report.py`.",
        "`ledger.parse_rows(lines)` accepts CSV strings with exactly three fields.",
        "The fields are kind, code, and amount.",
        "Trim ASCII whitespace. Accept kind `sale` or `refund`; normalize code to ASCII lowercase.",
        "Codes contain 1-32 ASCII letters, digits, or internal hyphens, with no edge hyphens.",
        "Amounts are nonnegative decimals with exactly two fractional digits and no exponent.",
        "Skip invalid lines. Keep accepted rows in order with duplicates as (code, signed cents).",
        "Sales are positive and refunds negative.",
        "`report.summarize(lines)` counts and sums `parse_rows` results by sorted code.",
        "Return dictionaries with keys `code`, `count`, and `net_cents`.",
        "Do not modify other files. This task instance domain is {{domain}}.",
        "Keep these public function names and signatures.",
    ]
)


def template(task_family, prompt, domain):
    body = [family, task_family, prompt, "pkg", {"domain": [domain]}]
    return {
        "source_family_id": family,
        "template_id": key("task-template", body),
        "task_family": task_family,
        "prompt_template": prompt,
        "workspace": "pkg",
        "parameter_axes": {"domain": [domain]},
    }


templates = [
    template("inventory-tag-normalization", core_prompt, "inventory_tag"),
    template("transaction-ledger-reporting", advanced_prompt, "sales_refunds"),
]
# Template order is canonical in the generator, so nominate candidates after sorting the templates.
templates.sort(key=lambda item: item["template_id"])
nomination = {
    "enrollment_id": key("enrollment", "controlled-agent-run"),
    "catalogue_id": key("catalogue", "controlled-agent-run"),
    "families": {
        family: {
            "selected": [
                {
                    "cid": core_id,
                    "route": ["behavior", key("source", "controlled-core"), "B", "", "", None],
                    "starter": {
                        "pkg/normalizer.py": b"def normalize_tag(value):\n    return value\n"
                    },
                    "edits": [],
                },
                {
                    "cid": advanced_id,
                    "route": ["behavior", key("source", "controlled-advanced"), "B", "", "", None],
                    "starter": {
                        "pkg/ledger.py": b"def parse_rows(lines):\n    raise NotImplementedError\n",
                        "pkg/report.py": b"def summarize(lines):\n    raise NotImplementedError\n",
                    },
                    "edits": [],
                },
            ]
        }
    },
}
contracts = expand_task_templates(nomination["families"], {family: templates})["contracts"]
for row in nomination["families"][family]["selected"]:
    selected_contract = contracts[row["cid"]]
    if selected_contract["task_family"] == "inventory-tag-normalization":
        row["starter"] = {"pkg/normalizer.py": b"def normalize_tag(value):\n    return value\n"}
    else:
        row["starter"] = {
            "pkg/ledger.py": b"def parse_rows(lines):\n    raise NotImplementedError\n",
            "pkg/report.py": b"def summarize(lines):\n    raise NotImplementedError\n",
        }
contracts = expand_task_templates(nomination["families"], {family: templates})["contracts"]


def make_evidence(task_id, contract):
    task_family = contract["task_family"]
    class_field = key("field", [task_id, "input-class"])
    if task_family == "inventory-tag-normalization":
        target = key("target", [task_id, "normalized-result"])
        fixture_ids = [key("fixture", [task_id, "valid"]), key("fixture", [task_id, "invalid"])]
        fixtures = [
            {"fixture_id": fixture_ids[0], "values": {class_field: "all", target: True}},
            {"fixture_id": fixture_ids[1], "values": {class_field: "all", target: False}},
        ]
        advanced = False
    else:
        targets = [key("target", [task_id, index]) for index in range(3)]
        fixture_ids = [key("fixture", [task_id, mask]) for mask in range(8)]
        fixtures = []
        for mask, fixture_id in enumerate(fixture_ids):
            values = {class_field: "all"}
            values.update(
                {target: bool(mask & (1 << index)) for index, target in enumerate(targets)}
            )
            fixtures.append({"fixture_id": fixture_id, "values": values})
        advanced = True
    fixture_ids.sort()
    predicate = {"op": "eq", "field": class_field, "value": "all"}
    class_id = key("input-class", [task_id, predicate, fixture_ids])
    input_classes = [
        {"input_class_id": class_id, "predicate": predicate, "fixture_ids": fixture_ids}
    ]
    criteria, changes = {}, {}
    evidence_targets = targets if advanced else [target]
    for index, target in enumerate(evidence_targets):
        pre = {"op": "eq", "field": class_field, "value": "all"}
        post = {"op": "eq", "field": target, "value": True}
        criterion = {
            "observable_target": target,
            "precondition": pre,
            "expected_postcondition": post,
            "input_class_ids": [class_id],
            "fixture_ids": fixture_ids,
        }
        criterion_id = key(
            "acceptance-criterion", [task_id, target, pre, post, [class_id], fixture_ids]
        )
        criteria[criterion_id] = criterion
        functions = (
            [f"pkg.ledger.behavior_{index}"] if advanced else ["pkg.normalizer.normalize_tag"]
        )
        paths = ["pkg/ledger.py" if advanced else "pkg/normalizer.py"]
        if advanced and index == 2:
            paths = ["pkg/report.py"]
        node = {
            "criterion_ids": [criterion_id],
            "function_ids": functions,
            "file_paths": paths,
            "produces": [],
            "consumes": [],
            "depends_on": [],
        }
        change_id = key("change-node", [task_id, [criterion_id], functions, paths, [], [], []])
        changes[change_id] = node
    acceptance = {"commands": ["python -m pytest"]}
    contract_digest, acceptance_digest = (
        key("task-contract", contract),
        key("acceptance-checks", acceptance),
    )
    criteria_digest = key("complexity-criteria", [contract_digest, changes, acceptance_digest])
    tier = "advanced" if advanced else "core"
    limits = {
        "actions": 32,
        "tokens": 8192,
        "seconds": 1200 if advanced else 600,
        "context": 16384,
        "per_turn": 2048,
        "command_seconds": 60,
    }
    attestations = []
    for label in ("one", "two"):
        reviewer = key("rater", [task_id, label])
        payload = [task_id, tier, key("policy-limits", limits), criteria_digest]
        attestations.append(
            {
                "reviewer_id": reviewer,
                "payload": payload,
                "signature": key("rater-attestation", [reviewer, payload]),
            }
        )
    return {
        "fixtures": fixtures,
        "input_classes": input_classes,
        "criteria": criteria,
        "change_map": changes,
        "invariants": {},
        "transitions": {},
        "transition_traces": {},
        "boundary_pairs": [],
        "acceptance_checks": acceptance,
        "attestations": attestations,
    }


manifests = {
    candidate: make_evidence(candidate, contract) for candidate, contract in contracts.items()
}


def verify_rater(reviewer, payload, signature):
    return signature == key("rater-attestation", [reviewer, payload])


generation = generate_task_packages(nomination, manifests, verify_rater, {family: templates})
assert (
    verify_task_generation(generation, nomination, verify_rater, {family: templates}) == generation
)
packages = generation["packages"]["packages"]
assert {row["complexity"]["tier"] for row in packages} == {"core", "advanced"}
report = task_diversity_report(packages)
print(
    json.dumps(
        {
            "generation_root": generation["generation_root"],
            "tiers": [row["complexity"]["tier"] for row in packages],
            "diversity": report,
        },
        indent=2,
    ),
    flush=True,
)
parser = argparse.ArgumentParser(
    description="Generate and grade controlled V13 tasks with local Codex."
)
parser.add_argument(
    "--output-root", type=Path, help="fresh directory for workspaces and run evidence"
)
args = parser.parse_args()
output_root = args.output_root or Path(tempfile.mkdtemp(prefix="lg3-task-diagnostic-"))
output_root = output_root.expanduser().resolve()
output_root.mkdir(parents=True, exist_ok=True)
results = []
for package in packages:
    task = package["task_contract"]["task_family"]
    slug = "core" if package["complexity"]["tier"] == "core" else "advanced"
    result = run_codex_diagnostic(package, str(output_root / slug))
    results.append(result)
    print(
        json.dumps(
            {
                "tier": slug,
                "exit_code": result["exit_code"],
                "timed_out": result["timed_out"],
                "elapsed_seconds": round(result["elapsed_ns"] / 1e9, 2),
                "usage": result["usage"],
                "workspace": result["workspace"],
                "task_family": task,
            }
        ),
        flush=True,
    )


def load_module(path, name):
    import importlib.util

    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


graded = []
for result in results:
    workspace = Path(result["workspace"])
    if result["exit_code"] != 0 or result["timed_out"]:
        raise SystemExit(f"Codex run failed for {result['task_id']}")
    if result["tier"] == "core":
        module = load_module(workspace / "pkg/normalizer.py", "lg3_diag_normalizer")
        cases = [
            (None, None),
            ("", None),
            ("  A  B  ", "a-b"),
            ("x\ty", "x-y"),
            ("A1", "a1"),
            ("é", None),
            (" a_b ", None),
            ("-tag", None),
        ]
        actual = [module.normalize_tag(value) for value, _expected in cases]
        expected = [expected for _value, expected in cases]
        passed = actual == expected
    else:
        package_name = f"lg3_generated_{result['task_id'][:12]}"
        package = types.ModuleType(package_name)
        package.__path__ = [str(workspace / "pkg")]
        sys.modules[package_name] = package
        ledger = load_module(workspace / "pkg/ledger.py", f"{package_name}.ledger")
        report_module = load_module(workspace / "pkg/report.py", f"{package_name}.report")
        lines = [
            "sale, A-1, 1.20",
            "sale,a-1,0.00",
            "refund,A-1,0.20",
            "sale,b-2,0.05",
            "refund,b-2,0.05",
            "sale,z-0,0.00",
            "sale,a-1,1",
            "sale,a-1,1.2",
            "sale,a-1,1.200",
            "charge,a-1,2.00",
            "sale,-bad,1.00",
            "sale,bad-,1.00",
            "sale,extra,1.00,field",
            "sale,exp,1e2",
        ]
        expected_rows = [
            ("a-1", 120),
            ("a-1", 0),
            ("a-1", -20),
            ("b-2", 5),
            ("b-2", -5),
            ("z-0", 0),
        ]
        expected_summary = [
            {"code": "a-1", "count": 3, "net_cents": 100},
            {"code": "b-2", "count": 2, "net_cents": 0},
            {"code": "z-0", "count": 1, "net_cents": 0},
        ]
        actual_rows = ledger.parse_rows(lines)
        actual_summary = report_module.summarize(lines)
        passed = actual_rows == expected_rows and actual_summary == expected_summary
    if not passed:
        raise SystemExit(f"Hidden diagnostic checks failed for {result['task_id']}")
    graded.append({"task_id": result["task_id"], "tier": result["tier"], "hidden_checks": "passed"})

evidence_path = output_root / "agent-runs.json"
evidence_path.write_text(
    json.dumps(
        {
            "generation_root": generation["generation_root"],
            "diversity": report,
            "runs": results,
            "hidden_grades": graded,
        },
        indent=2,
    ),
    encoding="utf-8",
)
inputs_path = output_root / "generation-inputs.json"
inputs_path.write_text(
    json.dumps(
        {
            "nomination": nomination,
            "templates": {family: templates},
            "manifests": manifests,
            "generation": generation,
        },
        default=lambda value: (
            {"bytes_hex": value.hex()} if isinstance(value, bytes) else str(value)
        ),
        indent=2,
        sort_keys=True,
    ),
    encoding="utf-8",
)
script_digest = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
manifest = {
    "command": (
        "TMPDIR=/private/tmp .venv/bin/python -B tools/lg3_task_generator_diagnostic.py "
        "--output-root /private/tmp/lg3-taskdiag-repeat-<unique>"
    ),
    "qualification": "controlled diagnostic only; synthetic source family and test-only raters",
    "generator_script_sha256": script_digest,
    "generation_inputs": inputs_path.name,
    "files": {},
}
for path in sorted(output_root.rglob("*")):
    if path.is_file() and path.name != "manifest.json":
        manifest["files"][str(path.relative_to(output_root))] = hashlib.sha256(
            path.read_bytes()
        ).hexdigest()
(output_root / "manifest.json").write_text(
    json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
)
print(json.dumps({"evidence": str(evidence_path), "hidden_grades": graded}, indent=2), flush=True)
