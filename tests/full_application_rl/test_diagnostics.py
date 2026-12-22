from experiments.full_application_rl import diagnostics as d


def test_fence_and_exact_types():
    assert d.echo('```json\n{"x":1}\n```', {"x": 1}) is False
    assert d.echo('```\n{"x":1}\n```', {"x": 1})
    assert not d.echo('{"x":true}', {"x": 1})
    assert not d.echo("test", {"x": 1})


def test_submit_in_menu():
    assert d.submit_line("read worker.py\nsubmit")
    assert not d.submit_line("I will submit now")


def test_multi_line_echo():
    assert d.echo('{\n"x": 1\n}', {"x": 1})
    assert not d.echo('{"x":0,"x":1}', {"x": 1})
