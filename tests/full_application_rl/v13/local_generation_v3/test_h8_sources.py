import pytest

from experiments.full_application_rl.v13.local_generation_v3.h8_sources import qualify, register


def test_ancestry_and_fork():
    a = {"origin": "a", "revision": "r1", "ancestors": ["top", "r1"], "split": "development"}
    b = dict(a, origin="b", revision="r2", ancestors=["top", "r2"])
    assert len({x["family"] for x in register([b, a], [], {})}) == 1
    with pytest.raises(ValueError, match="exposure"):
        register([a, dict(b, split="confirmation")], [], {})
    with pytest.raises(ValueError):
        register([dict(a, split="confirmation")], ["a"], {})


def test_stale_or_changed_inventory():
    r = dict(tests=["a"], passed=["a"], failed=[], skipped=[], code=0, nonce="1")
    assert qualify("tree", [r, dict(r, nonce="2")])
    for other in [r, dict(r, nonce="2", tests=[]), dict(r, nonce="2", failed=["a"])]:
        with pytest.raises(ValueError):
            qualify("tree", [r, other])


def test_existing_project_and_fork_exposures_are_transitive():
    old = dict(origin="Owner/old", revision="old", ancestors=["old", "root"], split="development")
    alias = dict(
        origin="fork/a", revision="second", ancestors=["second", "old"], split="development"
    )
    reserved = dict(
        origin="fork/b", revision="new", ancestors=["new", "second"], split="confirmation"
    )
    with pytest.raises(ValueError):
        register([reserved, alias, old], [], {})
    with pytest.raises(ValueError):
        register([reserved], ["FORK/B"], {})
    with pytest.raises(ValueError):
        register([reserved], [{"origin": "prior/old", "ancestors": ["second"]}], {})
    with pytest.raises(ValueError):
        register([dict(reserved, ancestors=["new", "new"])], [], {})


@pytest.mark.parametrize(
    "change",
    [
        {"collection": ["missing dependency"]},
        {"truncated": ["events"]},
        {"code": False},
        {"tests": ["a", "a"], "skipped": ["a"]},
        {"nonce": ""},
        {"errors": {"a": "failed"}},
    ],
)
def test_unhealthy_intact_snapshot(change):
    base = dict(tests=["a"], passed=["a"], failed=[], skipped=[], code=0)
    with pytest.raises(ValueError):
        qualify("tree", [base | dict(nonce="one") | change, base | dict(nonce="two") | change])


def test_legacy_and_dynamic_catalog_without_mining_confirmation(monkeypatch):
    from experiments.full_application_rl.v13.local_generation_v3 import h8_sources as src

    rows = [
        dict(origin="public/extra", revision="a" * 40, split="development"),
        dict(origin="public/private", revision="b" * 40, split="confirmation"),
    ]
    monkeypatch.setattr(src, "_registered", lambda: rows)
    assert "hukkin/tomli" in src.catalog()
    assert src.catalog()["public/extra"]["revision"] == "a" * 40
    assert "public/private" not in src.catalog()
    with pytest.raises(ValueError, match="reserved"):
        src.load("public/private")
    with pytest.raises(ValueError, match="exposure"):
        src.preflight(["public/extra"], ["hukkin/tomli"])
    assert src.preflight(["public/extra"], ["public/private"])["pins"] == {
        "public/extra": "a" * 40,
        "public/private": "b" * 40,
    }
    with pytest.raises(ValueError, match="ten"):
        src.preflight(["public/extra"], ["public/private"], pilot=True)


def test_disallow_unpinned_and_unsafe_origins():
    from experiments.full_application_rl.v13.local_generation_v3 import h8_sources as src

    row = dict(origin="a/b", revision="a" * 40, split="development")
    for change in (
        dict(origin="../repo"),
        dict(origin="a/../../c"),
        dict(origin="x/y.git"),
        dict(revision="HEAD"),
        dict(split="train"),
        dict(tests=["chosen"]),
    ):
        with pytest.raises(ValueError):
            src.mirror(row | change)
    assert src.mirror(row).parent == src.INTAKE / "mirrors"


def test_automatic_project_layout():
    from experiments.full_application_rl.v13.local_generation_v3 import h8_sources as src

    files = {
        "src/demo/__init__.py": b"",
        "src/demo/logic.py": b"def fn(): pass",
        "tests/test_fn.py": b"",
        "tests/data.csv": b"fixture",
        "conftest.py": b"",
        "examples/demo.py": b"",
        "src/demo/tests/test_other.py": b"",
    }
    roots = src.roots(files)
    assert roots == ["src/demo"]
    public, private, suites = src.project(files, roots)
    assert set(private) == {
        "tests/test_fn.py",
        "tests/data.csv",
        "conftest.py",
        "src/demo/tests/test_other.py",
    }
    assert set(public) == {"src/demo/__init__.py", "src/demo/logic.py"}
    assert suites == ["src/demo/tests/", "tests/"]
    with pytest.raises(ValueError):
        src.project(public, roots)


def test_health_records_both_rounds_and_blocks_on_collection(monkeypatch):
    from experiments.full_application_rl.v13.local_generation_v3 import h8_sources as src

    monkeypatch.setattr(
        src,
        "load",
        lambda origin: ({"origin": origin}, {"a.py": b""}, {"tests/test_a.py": b""}, ["ancestry"]),
    )
    calls = []

    def execute(files, production):
        calls.append((sorted(files), sorted(production)))
        return dict(
            code=0,
            tests=["test_a"],
            passed=["test_a"],
            failed=[],
            skipped=[],
            collection=[] if len(calls) <= 2 else ["import failed"],
            nonce=str(len(calls)),
        )

    environment = src.digest(b"runtime")
    result = src.health("abc/repo", execute, environment)
    assert result["eligible"] and len(result["runs"]) == 2 and result["proof"]
    assert calls == [(["a.py", "tests/test_a.py"], ["a.py"])] * 2
    bad = src.health("abc/repo", execute, environment)
    assert not bad["eligible"] and "baseline" in bad["reason"] and len(bad["runs"]) == 1


def test_reserved_pin_never_reaches_project_reader(monkeypatch):
    from experiments.full_application_rl.v13.local_generation_v3 import h8_sources as src

    pin = dict(origin="x/y", revision="a" * 40, split="confirmation")
    monkeypatch.setattr(src, "_registered", lambda: [])
    monkeypatch.setattr(src, "_history", lambda: [])
    monkeypatch.setattr(src, "_prior", lambda: [])
    monkeypatch.setattr(src, "_publish", lambda *args: None)
    monkeypatch.setattr(src, "_provenance", lambda p: dict(p, ancestors=[p["revision"]]))
    monkeypatch.setattr(src, "_development", lambda p: pytest.fail("reserved source opened"))
    assert src.register_mirrors([pin])[0]["family"] == "x/y"


def test_detect_bad_origin_and_partial_history(monkeypatch):
    from experiments.full_application_rl.v13.local_generation_v3 import h8_sources as src

    pin = dict(origin="x/y", revision="a" * 40, split="development")
    from pathlib import Path

    monkeypatch.setattr(src, "mirror", lambda p: Path(__file__).parent)

    def git(path, *args):
        if args[0] == "remote":
            return b"https://github.com/x/other.git"
        return b"true"

    monkeypatch.setattr(src, "_git", git)
    with pytest.raises(ValueError, match="origin"):
        src._provenance(pin)


def test_exact_release_metadata_from_declared_backend(monkeypatch):
    from experiments.full_application_rl.v13.local_generation_v3 import h8_sources as src

    pin = dict(origin="example/demo", revision="e" * 40, split="development")
    base = b'[project]\nname="demo"\ndynamic=["version"]\n'
    setup = (
        base + b'[build-system]\nbuild-backend="setuptools.build_meta"\n'
        b"[tool.setuptools-git-versioning]\nenabled=true\n"
    )
    hatch = (
        base + b'[build-system]\nbuild-backend="hatchling.build"\n'
        b'[tool.hatch]\nversion.source="vcs"\n'
        b'build.hooks.vcs.version-file="src/demo/_version.py"\n'
    )
    monkeypatch.setattr(src, "_tag", lambda p: ("v2.3.4", "f" * 40))
    binding, assets = src.runtime(pin, {"pyproject.toml": setup}, ["demo"])
    assert binding["version"] == "2.3.4"
    assert b"Name: demo\nVersion: 2.3.4\n" in assets["demo-2.3.4.dist-info/METADATA"]
    binding, assets = src.runtime(pin, {"pyproject.toml": hatch}, ["src/demo"])
    assert b"2.3.4" in assets["src/demo/_version.py"]
    with pytest.raises(ValueError):
        src.runtime(pin, {"pyproject.toml": hatch, "src/demo/_version.py": b"other"}, ["src/demo"])
    with pytest.raises(ValueError):
        src.runtime(pin, {"pyproject.toml": hatch.replace(b"src/demo/", b"../")}, ["src/demo"])
    monkeypatch.setattr(src, "_tag", lambda p: ("v1\nBad", "f" * 40))
    with pytest.raises(ValueError):
        src.runtime(pin, {"pyproject.toml": setup}, ["demo"])
    with pytest.raises(ValueError):
        src.runtime(pin | dict(split="confirmation"), {"pyproject.toml": setup}, ["demo"])
    assert src.runtime(pin, {}, ["demo"]) == ({}, {})


def test_untagged_head_cannot_claim_the_nearest_release(monkeypatch):
    from experiments.full_application_rl.v13.local_generation_v3 import h8_sources as src

    pin = dict(origin="example/demo", revision="e" * 40, split="development")
    monkeypatch.setattr(src, "_git", lambda *args: b"")
    with pytest.raises(ValueError):
        src._tag(pin)


def test_top_level_tests_and_imported_project_helpers():
    from experiments.full_application_rl.v13.local_generation_v3 import h8_sources as src

    files = {
        "demo/__init__.py": b"",
        "test_api.py": b"from local_helper import x",
        "local_helper.py": b"x=1",
        "setup.py": b"unrelated",
        "example.py": b"unrelated",
    }
    public, private, suite = src.project(files, src.roots(files))
    assert set(public) == {"demo/__init__.py"}
    assert set(private) == {"test_api.py", "local_helper.py"}
    assert suite == ["test_api.py"]


def test_registration_replay_keeps_current_development_pin_and_reserve(monkeypatch):
    from experiments.full_application_rl.v13.local_generation_v3 import h8_sources as src

    pin = dict(origin="org/demo", revision="b" * 40, split="development")
    old = pin | dict(family="org/demo", ancestors=["b" * 40, "a" * 40])
    new = old | dict(
        revision="a" * 40, ancestors=["a" * 40], previous=src.key("h8/v1/registration", old)
    )
    monkeypatch.setattr(src, "_history", lambda: [new, old, old])
    monkeypatch.setattr(src, "_prior", lambda: [])
    monkeypatch.setattr(src, "_provenance", lambda p: dict(p, ancestors=old["ancestors"]))
    monkeypatch.setattr(src, "_publish", lambda *args: pytest.fail("wrote duplicate"))
    assert src.register_mirrors([pin]) == [new]
    assert src.catalog()["org/demo"] == new
    fork = dict(new, revision="b" * 40)
    monkeypatch.setattr(src, "_history", lambda: [old, new, fork])
    with pytest.raises(ValueError):
        src.catalog()


def test_exposed_alias_cannot_be_added_later_as_confirmation(monkeypatch):
    from experiments.full_application_rl.v13.local_generation_v3 import h8_sources as src

    old = dict(
        origin="org/demo",
        revision="b" * 40,
        split="development",
        family="org/demo",
        ancestors=["b" * 40, "a" * 40],
    )
    new = old | dict(
        revision="a" * 40, ancestors=["a" * 40], previous=src.key("h8/v1/registration", old)
    )
    monkeypatch.setattr(src, "_history", lambda: [new, old])
    monkeypatch.setattr(src, "_prior", lambda: [])
    monkeypatch.setattr(src, "_provenance", lambda p: dict(p, ancestors=[p["revision"], "b" * 40]))
    monkeypatch.setattr(src, "_publish", lambda *args: pytest.fail("exposed family"))
    with pytest.raises(ValueError, match="exposure"):
        src.register_mirrors([dict(origin="org/b", revision="c" * 40, split="confirmation")])


def test_clean_setuptools_scm_release_metadata_and_reject_transform(monkeypatch):
    from experiments.full_application_rl.v13.local_generation_v3 import h8_sources as src

    pin = dict(origin="owner/project", revision="e" * 40, split="development")
    monkeypatch.setattr(src, "_tag", lambda p: ("1.2.3", "a" * 40))
    raw = (
        b'[project]\nname="proj"\ndynamic=["version"]\n'
        b'[build-system]\nbuild-backend="setuptools.build_meta"\n'
        b"[tool.setuptools_scm]\n"
    )
    _, assets = src.runtime(pin, {"pyproject.toml": raw}, ["proj"])
    assert b"Version: 1.2.3" in assets["proj-1.2.3.dist-info/METADATA"]
    with pytest.raises(ValueError):
        src.runtime(pin, {"pyproject.toml": raw + b'version_scheme="custom"'}, ["proj"])


def test_package_named_test_suite_and_project_doctest_helpers_stay_private():
    from experiments.full_application_rl.v13.local_generation_v3 import h8_sources as src

    tree = {
        "pkg/__init__.py": b"",
        "_pkg_tests/__init__.py": b"",
        "_pkg_tests/clock.py": b"",
        "_pkg_tests/test_api.py": b"",
        "pkg/plugin_tests/test_api.py": b"",
        "conftest.py": b"",
    }
    assert src.roots(tree) == ["pkg"]
    public, private, suite = src.project(tree, src.roots(tree))
    assert sorted(public) == ["pkg/__init__.py"]
    assert sorted(private) == sorted(tree.keys() - public.keys())
    assert suite == ["_pkg_tests/", "pkg/plugin_tests/"]


def test_nested_conftest_and_imported_example_package_are_included():
    from experiments.full_application_rl.v13.local_generation_v3 import h8_sources as src

    tree = {
        "graph/__init__.py": b"",
        "graph/conftest.py": b"",
        "graph/sub/conftest.py": b"",
        "graph/sub/tests/test_doc.py": b"from examples.nested import answer",
        "examples/__init__.py": b"",
        "examples/nested.py": b"answer=42",
        "examples/data.bin": b"abc",
    }
    pub, priv, _ = src.project(tree, src.roots(tree))
    assert list(pub) == ["graph/__init__.py"]
    assert set(priv) == tree.keys() - pub.keys()


def test_package_data_and_declared_project_metadata_reach_only_the_guest():
    from experiments.full_application_rl.v13.local_generation_v3 import h8_sources as src

    files = {
        "lib/__init__.py": b"",
        "lib/data/table.gz": b"bytes",
        "lib/i18n/locale.po": b"translations",
        "lib/native.c": b"untrusted",
        "pyproject.toml": b"[project]",
        "tests/test_api.py": b"",
    }
    pub, priv, _ = src.project(files, src.roots(files))
    assert set(pub) == {"lib/__init__.py"}
    assert set(priv) == {
        "pyproject.toml",
        "lib/data/table.gz",
        "lib/i18n/locale.po",
        "tests/test_api.py",
    }
