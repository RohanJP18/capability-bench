import subprocess
import sys
from pathlib import Path

from experiments.coding_rl_v2 import cli


def test_cli(tmp_path):
    res = subprocess.run(
        [
            sys.executable,
            "-B",
            "-m",
            "experiments.coding_rl_v2.cli",
            "generate",
            "--root",
            str(tmp_path),
            "--count",
            "8",
            "--workers",
            "1",
        ],
        capture_output=True,
        check=True,
    )
    assert b'"evaluated": 8' in res.stdout
    cli.main(["freeze", "--root", str(tmp_path)])
    assert (tmp_path / "release/tasks/task-2/tests/judge.py").exists()
    assert Path(cli.__file__).is_file()
