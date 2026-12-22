from pathlib import Path

import pytest

from experiments.capability_training import release


def test_secret_scan():
    for bad in [
        b"sk-" + b"3" * 28,
        b"Authorization: " + b"Bearer " + b"x" * 42,
        b"C:\\Users\\someone\\.env",
    ]:
        with pytest.raises(ValueError):
            release.check(Path("logs.txt"), bad)
    assert release.check(Path("training/public_data.py"), b"no secret") is None


def test_prefix_and_licenses():
    for bad in [
        "results/coding-rl.local.env",
        "results/capability-training/model/shard.safetensors",
        "results/capability-training/v/file.py",
        "results/capability-training/empty-docker/config.json",
    ]:
        assert not release.allowed(Path(bad))
    assert release.allowed(Path("results/capability-training/public/LICENSE"))
    assert release.allowed(Path("results/capability-training/model/LICENSE"))
