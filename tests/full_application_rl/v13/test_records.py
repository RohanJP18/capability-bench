import pytest


def test_locks_are_independent_and_role_stable():
    from experiments.full_application_rl.v13 import records as r

    assert [i[1] for i in r.roster()] == ["train"] * 5 + ["dev"] * 3 + ["sealed"] * 2
    assert r.roster()[-1][0] == "python-semver/python-semver"
    base = {"origin": "org/lib", "commits": ["a", "b"]}
    with pytest.raises(ValueError):
        r.check_ancestry([base, {"origin": "org/fork", "commits": ["c", "a"]}])
    assert r.digest({"z": 1, "a": 2}) == r.digest({"a": 2, "z": 1})
    with pytest.raises(ValueError):
        r.digest({"amount": float("nan")})


def test_reject_bad_names_and_licenses():
    from experiments.full_application_rl.v13 import records as r

    for bad in ["../x", "/x", "a\\b", "foo/.git/b", "x:a", "x//z"]:
        assert not r.valid_path(bad)
    assert r.license_type("Company confidential") is None
    assert r.license_type("MIT") is None
    with pytest.raises(ValueError):
        r.snapshot("not-a-git-path", "main")


def test_apache_core_without_optional_appendix():
    from experiments.full_application_rl.v13.records import license_type

    title = "Apache License\nVersion 2.0"
    assert license_type(title) is None
    assert (
        license_type(
            title + " 2. Grant of Copyright License. 9. Accepting Warranty or Additional Liability."
        )
        == "Apache-2.0-like"
    )


@pytest.mark.parametrize(
    "name",
    [
        "pkg/validator_tests.py",
        "pkg/tests_validation.py",
        "pkg/TESTS.py",
        "pkg/Conftest.py",
        "src/Tests/validator.py",
        "src/testing/lib.py",
        "test.py",
    ],
)
def test_test_paths_never_mutated(name):
    from experiments.full_application_rl.v13 import coupling, graph, history, mutation, records

    tree = {name: "def cost(n):\n return n < 1\n"}
    assert graph.test_path(name) and history._role(name) == "tests"
    assert records.path_role(name) == "tests"
    assert not mutation.proposals(tree)
    assert not coupling.sites(tree)


def test_registered_test_inventory_overrides_path_and_precomputed_edit():
    from experiments.full_application_rl.v13 import coupling, graph, history, mutation

    name = "pkg/validator.py"
    tree = {name: "def cost(n):\n return n < 1\n"}
    native = ("pkg/validator.py::cost[case1]",)
    (site,) = mutation.proposals(tree)
    assert history._role(name, native=native) == "tests"
    assert graph.analyze(tree, native=native)["definitions"][0]["test"]
    assert not mutation.proposals(tree, native=native)
    assert not coupling.sites(tree, native=native)
    assert not mutation.projections(tree, native=native)
    with pytest.raises(ValueError):
        mutation.apply(tree, site, native=native)


@pytest.mark.parametrize(
    "value", [0.1234, {"v": [True, 0.5]}, "e\u0301", {"e\u0301": "text"}, "\ud800", {1: "int-key"}]
)
def test_canonical_records_reject_lossy_or_noncanonical_inputs(value):
    from experiments.full_application_rl.v13 import evidence, records

    with pytest.raises(ValueError):
        records.digest(value)
    with pytest.raises(ValueError):
        evidence.encode(value)


def test_byte_provenance_retains_bom_and_original_normalization():
    from experiments.full_application_rl.v13 import records

    variants = ["é", "e\u0301", "\ufeffé"]
    import hashlib

    assert len({records.blob_id(x.encode()) for x in variants}) == 3
    assert records.blob_id(b"abc") == hashlib.sha256(b"abc").hexdigest()
    assert not records.valid_path("src/e\u0301.py")


@pytest.mark.parametrize(
    "path",
    [
        "perf/perftest.py",
        "tasks/check_frozen_revs.py",
        "hatch_build.py",
        "dest/inv_regex.py",
        "bin/jp.py",
        "bench.py",
        "update_pyparsing_timestamp.py",
    ],
)
def test_ancillary_scripts_are_never_repair_sites(path):
    from experiments.full_application_rl.v13 import coupling, mutation
    from experiments.full_application_rl.v13 import records as r

    fixture = {path: "def equal(x):\n    return x < 1\n"}
    assert r.path_role(path) is None
    assert not mutation.proposals(fixture)
    assert not coupling.sites(fixture)


def test_package_root_screen_rejects_missing_or_ambiguous():
    from experiments.full_application_rl.v13 import records as r

    assert (
        r.package_root(["tests/__init__.py", "src/widgets/__init__.py", "tasks/__init__.py"])
        == "src/widgets/"
    )
    assert (
        r.package_root(["widgets/__init__.py", "widgets/sub/__init__.py", "bench.py"]) == "widgets/"
    )
    for paths in (["tests/__init__.py"], ["a/__init__.py", "b/__init__.py"], ["src/missing.py"]):
        with pytest.raises(ValueError):
            r.package_root(paths)
