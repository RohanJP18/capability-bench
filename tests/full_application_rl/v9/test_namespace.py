"""The V9 tests must coexist with the repository's other test modules."""


def test_distinct_metrics_namespace():
    from . import test_metrics

    assert test_metrics.__name__.endswith("v9.test_metrics")
