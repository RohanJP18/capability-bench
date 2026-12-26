"""Private H6 controls for Pluggy hookspec defaults across registration and dispatch."""

from . import need
from .source_tasks import _tree_root

INDEX = 1024
REQUEST = (
    "Pluggy rejects plugins that require a parameter declared with a default in the hook "
    "specification. Accept them whether the plugin or the spec is registered first. Still "
    "reject required parameters absent from the spec. For example, with a spec send(item, "
    "copies=2), an implementation send(item, copies) should receive 2 when called with "
    "only item. Honor multiple positional-or-keyword defaults independently. Explicit "
    "arguments override spec defaults, including falsey values such as None, False, 0 "
    "and the empty string. Apply these rules to direct hook calls, call_extra (including "
    "temporary methods), and call_historic for current plugins and later replay. Keep "
    "implementations that take fewer arguments working. An implementation's own optional "
    "parameters still use its own defaults even when the caller supplies a value."
)
MECHANISM = {
    "rule": "hookspec_defaults",
    "operation": "registering and invoking a plugin that requires a defaulted spec argument",
    "failure": "valid implementations rejected or missing arguments at dispatch",
}

_MANAGER = "src/pluggy/_manager.py"
_HOOKS = "src/pluggy/_hooks.py"
_NATIVE = "testing/test_invocations.py"
_TASK = "9bc6c40cc19d62d4f49d7758bf8c5e1713f4784ae88e7853bbbb80ba8f67831f"
_ROOTS = {
    "starter": "986d2fc23da3272405baec263dc4100509efb9622dba3fc8c38ed07168cd279f",
    "reference": "7166a892b5edac68e6114ceff3e4ffdc41875aeb9c0151b002f3b989570d82a3",
}

# The V12 worker runs these against the same public interface on every mask.
_CHECKS = """from pluggy import HookimplMarker, HookspecMarker, PluginManager

hookspec = HookspecMarker("delivery")
hookimpl = HookimplMarker("delivery")


class Spec:
    @hookspec
    def route(self, parcel, service="ground", signature=True):
        pass


class Carrier:
    @hookimpl
    def route(self, parcel, service, signature):
        return ("carrier", parcel, service, signature)


def _manager():
    manager = PluginManager("delivery")
    manager.add_hookspecs(Spec)
    return manager


def test_registration():
    # Supplying every argument isolates validation from default resolution.
    manager = _manager()
    manager.register(Carrier())
    assert manager.hook.route(parcel="box", service="air", signature=False) == [
        ("carrier", "box", "air", False)
    ]


def test_temporary_delivery():
    # A temporary method participates without going through plugin registration.
    hook = _manager().hook.route
    assert hook.call_extra([Carrier().route], {"parcel": "letter", "service": "express"}) == [
        ("carrier", "letter", "express", True)
    ]


def test_registered_delivery():
    manager = _manager()
    manager.register(Carrier())

    def label(parcel):
        return ("label", parcel)

    # The registered implementation alone needs the omitted earlier default.
    results = manager.hook.route.call_extra([label], {"parcel": "crate", "signature": None})
    assert sorted(results) == [("carrier", "crate", "ground", None), ("label", "crate")]
"""


def design(task) -> dict:
    """Pair the historical registration gate with dispatch to the admitted plugin."""
    source = task["source"]
    need(
        task["task_id"] == _TASK
        and source["origin"] == "pytest-dev/pluggy"
        and source["production_paths"] == [_HOOKS, _MANAGER]
        and source["test_paths"] == source["acceptance_test_paths"] == [_NATIVE],
        "unsupported Pluggy history",
    )
    for tree, root in _ROOTS.items():
        files, modes = task[tree + "_files"], task[tree + "_modes"]
        need(
            files.keys() == modes.keys()
            and _tree_root(files, modes) == source[tree + "_root"] == root,
            f"unverified Pluggy {tree} tree",
        )

    # Supporting just the last default suffices for the native single-default examples.
    fixed = task["reference_files"]
    shortcut = fixed[_HOOKS].replace(
        b"dict(zip(self.kwargnames, defaults or ()))",
        b"{self.kwargnames[-1]: defaults[-1]} if self.kwargnames else {}",
    )
    return {
        "units": [[_MANAGER], [_HOOKS]],
        "stages": [
            {
                "function": "pluggy._manager.PluginManager._verify_hook",
                "path": _MANAGER,
                "effect": "registered implementation requiring defaulted spec parameters",
                "test": "test_registration",
            },
            {
                "function": "pluggy._hooks.HookCaller.call_extra",
                "path": _HOOKS,
                "effect": "arguments delivered to participating implementations",
                "test": "test_temporary_delivery",
            },
        ],
        "checks": _CHECKS,
        "effect_witness": "test_registered_delivery",
        "shortcut": {_MANAGER: fixed[_MANAGER], _HOOKS: shortcut},
    }
