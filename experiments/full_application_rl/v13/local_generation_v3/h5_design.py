"""Supported historical contracts. These controls never create new H defects."""

from . import need

_QUERY = """
from jmespath import ast, lexer, search
import ply.lex

def test_operator():
    scan = ply.lex.lex(module=lexer.LexerDefinition())
    scan.input('origin or next')
    assert [t.type for t in scan] == ['IDENTIFIER','OR','IDENTIFIER']

def test_choose():
    choose = ast.ORExpression(ast.Field('first'), ast.Field('other'))
    assert choose.search({'other': 17}) == 17
    assert choose.search({'first': False, 'other': 17}) is False

def test_combined():
    assert search('origin or next', {'next': 23}) == 23
    assert search('left or next', {'left': 0, 'next': 23}) == 0
"""

_IDENTIFIERS = """
from validators import fi_ssn, fr_ssn, ind_pan, ValidationError

# Exactly one field is changed per group. Each function checks its own country.
"""
_COUNTRIES = [
    ("fi_ssn", "171206E947R", "171206E9٤7R", "validators.i18n.fi._ssn_pattern"),
    ("fr_ssn", "2 71 03 974 38 962 21", "2 71 03 974 3๘ 962 21", "validators.i18n.fr._ssn_pattern"),
    ("ind_pan", "KZQPL4073W", "KZQPL4０73W", "validators.i18n.ind.ind_pan"),
]


def _validators(paths, fixed):
    stages, checks = [], _IDENTIFIERS
    for i, (name, valid, invalid, fn) in enumerate(_COUNTRIES):
        test = "test_" + name
        stages.append(dict(test=test + "_" + str(i), function=fn, path=paths[i], effect=name))
        for j in range(3):
            expr = (
                f"isinstance({name}({invalid!r}), ValidationError)"
                if i == j
                else f"{name}({valid!r}) is True"
            )
            checks += f"\ndef {test}_{j}():\n    assert {expr}\n"
    # Only guarding the Indian ID format leaves the other local formats exposed.
    return dict(
        units=[[p] for p in paths],
        stages=stages,
        checks=checks,
        shortcut={
            paths[2]: fixed[paths[2]].replace(b", re.ASCII)", b")", 1),
            paths[0]: fixed[paths[0]],
        },
        effect_witness=None,
    )


def _mutate(files, name, before, after):
    path = next(p for p in files if p == name)
    raw = files[path]
    need(before in raw, "unsupported control version")
    return {path: raw.replace(before, after)}


def design(task):
    src = task["source"]
    origin = src["origin"]
    paths = src["production_paths"]
    fixed = {p: task["reference_files"][p] for p in paths}
    if origin == "python-validators/validators":
        return _validators(paths, fixed)
    if origin == "jmespath/jmespath.py":
        return dict(
            units=[paths[1:], paths[:1]],
            stages=[
                dict(
                    function="jmespath.lexer.LexerDefinition.t_IDENTIFIER",
                    path=paths[1],
                    effect="fallback operator token",
                    test="test_operator",
                ),
                dict(
                    function="jmespath.ast.ORExpression.search",
                    path=paths[0],
                    effect="fallback value",
                    test="test_choose",
                ),
            ],
            checks=_QUERY,
            effect_witness="test_combined",
            shortcut={
                **fixed,
                **_mutate(fixed, paths[0], b"if matched is None:", b"if not matched:"),
            },
        )
    if origin == "python-hyper/h11":
        from . import h5_headers

        return h5_headers.design(task)
    if origin == "tkem/cachetools":
        from . import h5_lfu

        return h5_lfu.design(task)
    if origin == "pallets/click":
        # Updating formatting without using it in errors.
        del fixed["src/click/exceptions.py"]
        shortcut = fixed
    elif origin == "pypa/packaging":
        # A global opt-in ignores interval-specific prerelease decisions.
        shortcut = {
            **fixed,
            **_mutate(
                fixed,
                "src/packaging/_ranges.py",
                b"if prereleases is None:",
                b"if prereleases is None:\n        prereleases = True\n    if prereleases is None:",
            ),
        }
    elif origin == "pytest-dev/iniconfig":
        shortcut = {
            **fixed,
            **_mutate(fixed, "src/iniconfig/_parse.py", b"if strip_inline_comments:", b"if True:"),
        }
    elif origin == "hukkin/tomli":
        shortcut = _mutate(fixed, paths[0], b"> MAX_KEY_PARTS:", b"> MAX_KEY_PARTS + 1:")
    elif origin == "tartley/colorama":
        shortcut = {
            **fixed,
            **_mutate(
                fixed,
                paths[1],
                b'if paramstring.count(";") == 1:',
                b'if paramstring.count(";") <= 1:',
            ),
        }
    elif origin == "pallets/markupsafe":
        shortcut = _mutate(fixed, paths[0], b'r"<!--.*?-->", re.DOTALL', b'r"<!--.*?-->"')
    else:
        raise ValueError("unsupported historical behavior")
    return dict(units=[paths], stages=[], checks="", shortcut=shortcut, effect_witness=None)
