import os
import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

from capability_bench.config import load_config
from capability_bench.families.constraints import AllocationFamily
from capability_bench.randomness import derive_seed, digest
from capability_bench.schemas import AllocationPayload, ExperimentConfig, TaskSpec

CONFIG = Path("configs/m1_mock.yaml")


def test_fixture():
    cfg = load_config(CONFIG)
    assert ExperimentConfig.model_validate_json(cfg.model_dump_json()) == cfg
    f = AllocationFamily()
    task = f.generate(cfg, derive_seed(cfg.master_seed, "presentation"))
    assert TaskSpec.model_validate_json(task.model_dump_json()) == task
    g = task.payload
    assert len(g.projects) == len(g.resources) == 6
    assert sum(len(row) for _, row in g.eligibility) == 12
    assert g.fixed == (("P1", "B"),)
    with pytest.raises(TypeError):
        g.eligibility[0][1][0] = "X"
    assert digest(f.render(task)) != digest(f.render(f.generate(cfg, 99)))
    assert digest({"a": 1, "b": 2}) == digest({"b": 2, "a": 1})
    assert 0 <= task.seed < 2**64


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("[3, 3]", "[2, 4]"),
        ("20261213", "'123'"),
        ("20261213", str(2**64)),
        ("attempts: 1", "attempts: true"),
        ("offline", "live"),
    ],
)
def test_strict_yaml(tmp_path, old, new):
    path = tmp_path / "bad.yaml"
    path.write_text(CONFIG.read_text().replace(old, new))
    with pytest.raises(ValidationError):
        load_config(path)


def test_invalid_graphs():
    g = AllocationFamily().generate(load_config(CONFIG), 10).payload
    for changes in (
        dict(projects=("P1",) * 6),
        dict(fixed=(("P1", "C"),)),
        dict(fixed=(("P1", "B"), ("P2", "B"))),
    ):
        with pytest.raises(ValidationError):
            AllocationPayload.model_validate(g.model_dump() | changes)


def test_cross_process():
    script = """
from pathlib import Path
from capability_bench.config import load_config
from capability_bench.families.constraints import AllocationFamily
from capability_bench.randomness import derive_seed
f=AllocationFamily()
c=load_config(Path("configs/m1_mock.yaml"))
t=f.generate(c,derive_seed(c.master_seed,"allocation.presentation","fixture-6",0))
print(t.task_hash,f.render(t).model_dump_json())
"""

    def run(seed):
        return subprocess.check_output(
            [sys.executable, "-c", script],
            env=os.environ | {"PYTHONHASHSEED": seed, "PYTHONPATH": "src"},
        )

    assert run("1") == run("777")
