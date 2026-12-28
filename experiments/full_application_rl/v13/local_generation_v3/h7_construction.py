"""Typed class construction across the attrs 17.3 development history.

The Python snippets below are inert guest inputs. The host reads pinned Git
objects and assembles the existing H7 series contract.
"""

import ast

from ..local_generation import sources
from . import h7_extra, h7_feature, h7_projection, h7_series, key, require
from .source_tasks import _test_inventory, _tree_root

ORIGIN = "python-attrs/attrs"
IDS = (6683, 6664, 6645, 6626, 6607, 6569, 6531, 6512, 6455)
ENDPOINTS = (6645, 6626, 6607, 6569, 6455)
_MAKE = "src/attr/_make.py"
_API = "src/attr/__init__.py"
_ERRORS = "src/attr/exceptions.py"
_ANN = "tests/test_annotations.py"
_DYNAMIC = "tests/test_make.py"
_SLOTS = "tests/test_slots.py"

_REQUESTS = (
    "In attrs, make field declarations typed metadata, separate from class attributes. "
    "Accept type=None on attr.ib and its aliases and on Attribute. Store the explicit type or "
    "the field's class annotation unchanged in Attribute.type, with None for neither. "
    "If both are supplied, raise ValueError('Type annotation and type argument cannot both "
    "be present'). Include type in field equality and serialization. Keep annotations out of "
    "runtime validation. Only collect declared fields, including via these or make_class. "
    "Preserve declaration order, converters, validators, metadata and post-init hooks. "
    "Keep fields available by name and position via attr.fields, but remove field declarations "
    "from ordinary classes and use real slot descriptors for slotted ones.",
    "Make class construction safe for inheritance. Decorate ordinary classes in place, but "
    "build a slotted replacement without installing generated fields or methods on the "
    "original. Preserve the metaclass and qualified name. Subclass hooks must see generated "
    "methods and field metadata on the new class during creation. Repair __class__ and "
    "zero-argument super() in instance, class and static methods, including __init_subclass__. "
    "In a chain, inherit each field once, let a local override replace the inherited entry "
    "at its new declaration position, and slot only local fields. With init=False, retain "
    "the inherited initializer and the same field order. Slotted instances, mutable "
    "or frozen, must save and restore a tuple of values in field order, including inherited "
    "values. Preserve frozen inheritance, generated comparisons, hashing and initialization.",
    "Make attr.make_class results usable with pickle. Set __module__ to the calling module "
    "(default '__main__' for unnamed globals), including when using custom bases, slots, "
    "frozen classes or repr=False. Keep construction working if frame inspection is "
    "unavailable. Instances of classes bound under their name at module level must round-trip "
    "with their type and field values intact, without re-running initialization.",
    "Support auto_attribs=False on attr.s and its aliases, and attr.dataclass as the "
    "auto_attribs=True shorthand, with or without parentheses. In automatic mode use local "
    "annotation order, ignoring typing.ClassVar. Bare fields are required. Treat plain "
    "assignments (including None and attr.Factory) as defaults and keep annotated attr.ib "
    "options. Remove non-None field defaults from ordinary class bodies. Explicit these takes "
    "precedence. Preserve default ordering errors. For unannotated attr.ib declarations raise "
    "attr.exceptions.UnannotatedAttributeError (a RuntimeError) with 'The following "
    "`attr.ib`s lack a type annotation: a, b.' listing their names in declaration order. "
    "Keep field types and initialization semantics across decorated subclasses.",
    "Resolve multiple inheritance consistently, including diamonds and mixed ordinary, "
    "automatic and dynamic definitions. Reserve local names first. Visit bases in Python "
    "method resolution order and traverse each base's complete field list in forward order. "
    "Reuse the first inherited Attribute object for each unreserved name, then append local "
    "fields in declaration order. A shared ancestor contributes once. Do not recollect "
    "inherited annotations on an unannotated child. Use the same winning fields for signatures, "
    "defaults, slots, conversion, validation, representation, comparisons and state. "
    "Enforce the required-after-default rule on this final order.",
)

_COMMON = """import inspect
import pickle
import types
from typing import ClassVar, Optional
import pytest
import attr

def names(cls):
    return tuple(a.name for a in attr.fields(cls))

def roundtrip(cls, instance):
    globals()[cls.__name__] = cls
    try:
        for protocol in (2, pickle.HIGHEST_PROTOCOL):
            recovered = pickle.loads(pickle.dumps(instance, protocol))
            assert type(recovered) is cls and recovered == instance
            assert attr.astuple(recovered) == attr.astuple(instance)
    finally:
        del globals()[cls.__name__]
"""

_CHECKS = (
    """def test_feature():
    for slots in (False, True):
        @attr.s(slots=slots)
        class Reading:
            unit: ClassVar[str] = "ft"
            value: "distance" = attr.ib()
            raw = attr.ib(type=Optional[bytes])
            other = attr.ib(default=None)
        fields = attr.fields(Reading)
        assert names(Reading) == ("value", "raw", "other")
        assert fields.value.type == "distance" and fields.raw.type is Optional[bytes]
        assert fields.other.type is None and Reading.unit == "ft"
        assert Reading(1, "flexible").raw == "flexible"
        if slots:
            assert isinstance(Reading.value, types.MemberDescriptorType)
        else:
            assert "value" not in vars(Reading)
        same = attr.Attribute("raw", attr.NOTHING, None, True, True, None, True,
                              type=Optional[bytes])
        assert fields.raw == same and hash(fields.raw) == hash(same)

def test_edge():
    first, second = attr.attr(), attr.attrib(default=9, metadata={"unit":"m"})
    @attr.attributes(these={"end": second, "start": first})
    class Interval:
        start: int
        end: float
    fields = attr.fields(Interval)
    assert names(Interval) == ("start", "end")
    assert fields.start.type is int and fields.end.type is float
    assert pickle.loads(pickle.dumps(fields.end)) == fields.end
    assert dict(fields.end.metadata) == {"unit": "m"}
    assert fields.start != attr.fields(attr.make_class("Other", {"start": attr.ib(type=str)})).start

def test_joint():
    seen = []
    @attr.s
    class Amount:
        _value: int = attr.ib(convert=int, validator=lambda obj, field, v:
                                seen.append((obj, field, v, obj.unit)))
        unit = attr.ib(type=str, default="kg")
        def __attrs_post_init__(self):
            seen.append(self.unit)
    x = Amount(value="35")
    f = attr.fields(Amount)
    assert seen == [(x, f._value, 35, "kg"), "kg"] and seen[0][1] is f[0]
    assert f[0].type is int and attr.asdict(x) == {"_value": 35, "unit":"kg"}
    assert not hasattr(Amount, "_value") and attr.evolve(x, value="2")._value == 2
""",
    """def test_feature():
    class Registry:
        @classmethod
        def tag(cls):
            return "base", cls
    class Child(Registry):
        name = attr.ib()
        @classmethod
        def tag(cls):
            return __class__, super().tag()
    wrapped = attr.s(Child, slots=True)
    assert wrapped is not Child and wrapped.tag() == (wrapped, ("base", wrapped))
    assert "__attrs_attrs__" not in vars(Child) and "__init__" not in vars(Child)
    class Original:
        @staticmethod
        def owner():
            return __class__
    final = attr.s(Original, slots=True)
    assert final.owner() is final
    @attr.s(slots=True)
    class Base:
        def __init_subclass__(cls, tag):
            super().__init_subclass__()
            cls.tag = tag
    class Plain(Base, tag="ok"):
        pass
    assert Plain.tag == "ok"

def test_edge():
    observed = []
    class Meta(type):
        pass
    class Parent(metaclass=Meta):
        __slots__ = ()
        def __init_subclass__(cls):
            if "__attrs_attrs__" in vars(cls):
                observed.append((cls, names(cls), "__init__" in vars(cls)))
    class Row(Parent):
        left = attr.ib()
        right = attr.ib()
    result = attr.s(Row, slots=True)
    assert observed == [(result, ("left", "right"), True)]
    assert result.__qualname__ == Row.__qualname__ and type(result) is Meta
    obj = result(2, 3)
    assert obj.__getstate__() == (2, 3)
    obj.__setstate__((7, 11))
    assert attr.astuple(obj) == (7, 11) and not hasattr(obj, "__dict__")

def test_joint():
    @attr.s(slots=True, frozen=True)
    class Root:
        code: str = attr.ib()
        rev = attr.ib(type=int, default=0)
    @attr.s(slots=True)
    class Branch(Root):
        extra = attr.ib(default=2)
        rev: str = attr.ib(default="b")
    @attr.s(slots=True, init=False)
    class View(Branch):
        pass
    assert names(View) == ("code", "extra", "rev") and View.__slots__ == ()
    assert View.__init__ is Branch.__init__ and attr.astuple(View("z")) == ("z", 2, "b")
    @attr.s(slots=True)
    class Leaf(Branch):
        size = attr.ib(default=9)
        @classmethod
        def origin(cls):
            return __class__
    x = Leaf("z")
    assert Leaf.origin() is Leaf and Leaf.__slots__ == ("size",)
    assert hash(Root("z")) == hash(Root("z")) and Root("z") != Root("y")
    assert x < Leaf("z", size=11)
    assert names(Leaf) == ("code", "extra", "rev", "size")
    assert x.__getstate__() == ("z", 2, "b", 9) and attr.fields(Leaf).rev.type is str
    with pytest.raises(attr.exceptions.FrozenInstanceError):
        x.rev = "oops"
""",
    """def test_feature():
    cls = attr.make_class("Packet", ["a", "b"], repr=False)
    assert cls.__module__ == __name__
    roundtrip(cls, cls(3, 5))

def test_edge():
    @attr.s(slots=True, frozen=True)
    class Header:
        tag = attr.ib()
    Header.__module__ = "wire.headers"
    sub = attr.make_class("Envelope", ["payload"], bases=(Header,), slots=True)
    assert sub.__module__ == __name__ and sub.__slots__ == ("payload",)
    x = sub("ok", b"abc")
    roundtrip(sub, x)
    assert x.__getstate__() == ("ok", b"abc")

def test_joint():
    calls = []
    attrs = {"_n": attr.ib(type=int, convert=int),
             "__attrs_post_init__": lambda self: calls.append(self._n)}
    cls = attr.make_class("Counter", attrs, frozen=True, slots=True)
    x = cls(n="4")
    assert attr.fields(cls)._n.type is int and x.__getstate__() == (4,)
    roundtrip(cls, x)
    assert calls == [4]
    with pytest.raises(attr.exceptions.FrozenInstanceError):
        x._n = 3
""",
    """def test_feature():
    @attr.dataclass
    class Record:
        kind: ClassVar[str] = "entry"
        index: int
        data: list = attr.Factory(list)
        label: Optional[str] = None
    assert names(Record) == ("index", "data", "label")
    assert Record(1).data is not Record(1).data and Record.kind == "entry"
    assert attr.fields(Record).label.type is Optional[str]
    assigned = attr.ib(default=7)
    @attr.attrs(auto_attribs=True)
    class Ordered:
        tail: int = attr.ib(default=3)
        head: int = assigned
    assert attr.astuple(Ordered()) == (3, 7)
    assert not hasattr(Record, "data") and Record(3).label is None

def test_edge():
    @attr.s(auto_attribs=True, these={"quota": attr.ib(default=5)})
    class Flags:
        extra: int
        quota: int
    assert names(Flags) == ("quota",) and Flags().quota == 5
    with pytest.raises(attr.exceptions.UnannotatedAttributeError) as caught:
        @attr.dataclass(slots=True)
        class Broken:
            z = attr.ib()
            ok: int
            a = attr.ib()
    assert isinstance(caught.value, RuntimeError)
    assert str(caught.value) == "The following `attr.ib`s lack a type annotation: z, a."
    with pytest.raises(ValueError):
        @attr.dataclass
        class BadOrder:
            value: int = 1
            tail: int

def test_joint():
    events = []
    parent = attr.make_class("Tag", {"tag": attr.ib(type=str)}, slots=True, frozen=True)
    @attr.dataclass(slots=True, frozen=True)
    class Label(parent):
        _seq: int = attr.ib(convert=int, validator=lambda i, a, v: events.append((a.type,v)))
        parts: list = attr.Factory(lambda x: [x.tag, x._seq], takes_self=True)
        @classmethod
        def owner(cls):
            return __class__
    assert parent.__module__ == __name__ and Label.owner() is Label
    value = Label("v", seq="13")
    assert value.__getstate__() == ("v", 13, ["v", 13]) and events == [(int, 13)]
    assert attr.fields(Label).tag.type is str and Label.__slots__ == ("_seq", "parts")
""",
    """def test_feature():
    @attr.s
    class Root:
        x = attr.ib()
    @attr.s
    class L(Root):
        y = attr.ib()
    @attr.s
    class R(Root):
        z = attr.ib()
    @attr.s
    class Join(L, R):
        w = attr.ib()
    assert names(Join) == ("x", "y", "z", "w")
    assert repr(Join(1, 2, 3, 4)) == "Join(x=1, y=2, z=3, w=4)"

def test_edge():
    events = []
    @attr.dataclass
    class A:
        label: int = attr.ib(convert=int, validator=lambda i, a, v: events.append((a.type,v)))
    @attr.dataclass
    class B:
        label: str = attr.ib(default="wrong")
        suffix: str = "!"
    @attr.dataclass
    class Both(A, B):
        pass
    assert tuple(inspect.signature(Both).parameters) == ("label", "suffix")
    assert Both("7").label == 7 and events == [(int, 7)]
    assert attr.fields(Both).label is attr.fields(A).label
    @attr.dataclass
    class Reverse(B, A):
        pass
    assert Reverse().label == "wrong" and attr.fields(Reverse).label.type is str
    with pytest.raises(ValueError):
        @attr.s
        class Bad(B, A):
            new = attr.ib()

def test_joint():
    @attr.dataclass
    class Entity:
        key: int
        old: int = 0
    @attr.s
    class Left(Entity):
        unit = attr.ib(type=str, default="kg")
    right = attr.make_class("Right", {"code": attr.ib(type=int, default=4)}, bases=(Entity,))
    @attr.dataclass(slots=True)
    class Final(Left, right):
        old: str = "ok"
        size: int = attr.ib(default="5", convert=int)
        @classmethod
        def owner(cls):
            return __class__
    assert right.__module__ == __name__ and Final.owner() is Final
    assert names(Final) == ("key", "unit", "code", "old", "size")
    assert Final.__slots__ == ("old", "size") and attr.fields(Final).old.type is str
    x = Final(2)
    assert x.__getstate__() == (2, "kg", 4, "ok", 5)
    assert attr.evolve(x, unit="lb") == Final(2, "lb")
    assert attr.fields(Final).code.type is int
""",
)


# Preserve whole native methods, including decorators. Import only their dependencies.
# The historical collection modules also import a future exception and unrelated
# Hypothesis strategies at module scope, which the starter cannot import.
_METHODS = (
    {
        _ANN: (
            "test_basic_annotations",
            "test_catches_basic_type_conflict",
            "test_typing_annotations",
        ),
        _DYNAMIC: ("test_simple", "test_dict", "test_bases", "test_catches_wrong_attrs_type"),
    },
    {
        _ANN: ("test_only_attrs_annotations_collected",),
        _SLOTS: ("test_closure_cell_rewriting_cls_static",),
    },
    {_DYNAMIC: ("test_attr_args", "test_missing_sys_getframe")},
    {_ANN: ("test_auto_attribs",)},
    {_ANN: ("test_auto_attribs_subclassing",), _DYNAMIC: ("test_multiple_inheritance",)},
)


def _suites(stages):
    """Retain the first version of every selected check, byte for byte."""
    suite = {
        _ANN: b"import pytest, types, typing, attr\n\nclass TestAnnotations:\n",
        _DYNAMIC: b"import pytest, sys, attr\nfrom attr import make_class\n"
        b"\nclass TestMakeClass:\n",
        "tests/__init__.py": b"",
    }
    for n, (stage, additions) in enumerate(zip(stages, _METHODS, strict=True), 1):
        native = stage["native_files"]
        require(native["tests/__init__.py"] == b"", "unexpected test package initialization")
        if n == 1:
            suite[_SLOTS] = native[_SLOTS]
        for path, names in additions.items():
            raw = native[path]
            lines = raw.splitlines(True)
            inventory = _test_inventory(raw, path)
            for name in names:
                matches = [k for k in inventory if k[-1] == name]
                require(len(matches) == 1, "ambiguous native method")
                node = inventory[matches[0]]
                start = min(d.lineno for d in [node, *node.decorator_list]) - 1
                if name == "test_multiple_inheritance":
                    suite[path] += b"\nclass TestTransformAttrs:\n"
                suite[path] += b"\n" + b"".join(lines[start : node.end_lineno])
                restored = _test_inventory(suite[path], path)
                require(
                    matches[0] in restored and ast.dump(restored[matches[0]]) == ast.dump(node),
                    "changed native method",
                )
        stage["native_files"] = suite.copy()


def _history(rows):
    """Restore the contiguous series, then replay only four reviewed edits across gaps."""
    tests = [_ANN, _DYNAMIC, _SLOTS]
    chain = h7_feature.materialize(ORIGIN, [rows[i - 1]["fix"] for i in IDS[:5]], native=tests)
    spec = next(s for s in sources.H_SOURCE_POOL if s["origin"] == ORIGIN)
    source, repo = sources._read(spec), sources.repo(ORIGIN)
    modes, stages = chain["starter_modes"], chain["stages"]
    upstream = {}
    for i in IDS[5:]:
        row = rows[i - 1]
        prior = stages[-1]
        parent, commit = row["parent"], row["fix"]
        require(source.ancestry[commit] == [parent], "not a direct historical edit")
        gap = h7_projection.ancestry(source.ancestry, prior["commit"], parent)
        before, after = (h7_feature._snapshot(repo, oid, spec, tests) for oid in (parent, commit))
        require(modes == before["modes"] == after["modes"], "changed source boundary")
        require(prior["license"] == before["license"] == after["license"], "license drift")
        current = prior["reference_files"]
        old, new = before["files"], after["files"]
        changed = sorted(p for p in old if old[p] != new[p])
        current = current | {p: h7_extra.project(current[p], old[p], new[p]) for p in changed}
        private = after["native_files"]
        stages.append(
            dict(
                commit=commit,
                parent=parent,
                bridge=gap,
                parent_root=before["root"],
                reference_root=after["root"],
                license=after["license"],
                production_paths=changed,
                native_changes=sorted(
                    p for p in private if private[p] != before["native_files"].get(p)
                ),
                excluded_paths=sorted(p for p in old if current[p] != new[p]),
                projected_root=_tree_root(current, modes),
                upstream_root=_tree_root(new, modes),
                reference_files=current,
                native_files=private,
            )
        )
        if i in ENDPOINTS and new != current:
            upstream[ENDPOINTS.index(i) + 1] = new
    for i, stage in zip(IDS, stages, strict=True):
        row = rows[i - 1]
        require(
            row["candidate_index"] == i
            and row["origin"] == ORIGIN
            and row["revision"] == chain["revision"]
            and row["source_id"] == chain["source_id"]
            and row["fix"] == stage["commit"]
            and row["parent"] == stage["parent"]
            and row["production_paths"] == stage["production_paths"]
            and set(row["test_paths"]) <= set(stage["native_changes"]),
            "unrecognized class construction change",
        )
    _suites([s for i, s in zip(IDS, stages, strict=True) if i in ENDPOINTS])
    return chain, upstream


# Independent construction path: build an ordered mapping and use the starter's
# method generators on a detached namespace. No upstream solution bytes are used.
_COLLECT = """def _collect(cls, these, automatic):
    namespace = vars(cls)
    annotations = namespace.get("__annotations__", {})
    declared = {name: field for name, field in namespace.items()
                if isinstance(field, _CountingAttr)}
    order = lambda pair: pair[1].counter
    if these is not None:
        items = sorted(these.items(), key=order)
    elif automatic:
        from typing import ClassVar, get_origin
        from .exceptions import UnannotatedAttributeError
        items = []
        for name, annotation in annotations.items():
            if annotation is ClassVar or get_origin(annotation) is ClassVar:
                continue
            declaration = declared.pop(name, None)
            if declaration is None:
                declaration = attr(default=namespace.get(name, NOTHING))
            items.append((name, declaration))
        if declared:
            missing = ", ".join(name for name, value in sorted(declared.items(), key=order))
            raise UnannotatedAttributeError(
                "The following `attr.ib`s lack a type annotation: " + missing + ".")
    else:
        items = sorted(declared.items(), key=order)

    own = {}
    for name, field in items:
        annotated = annotations.get(name)
        if annotated is not None and field.type is not None:
            raise ValueError("Type annotation and type argument cannot both be present")
        own[name] = Attribute.from_counting_attr(name, field, annotated)

    inherited = {}
    for base in cls.__mro__[1:]:
        for field in getattr(base, "__attrs_attrs__", ()):
            if field.name not in own:
                inherited.setdefault(field.name, field)
    inherited.update(own)
    fields = _make_attr_tuple_class(cls.__name__, tuple(inherited))(inherited.values())
    optional = False
    for field in fields:
        if field.init:
            if optional and field.default is NOTHING:
                raise ValueError("No mandatory attributes allowed after a default")
            optional = field.default is not NOTHING
    return fields, tuple(own)


"""

_WRAP = """        from types import SimpleNamespace
        fields, local = _collect(cls, these, auto_attribs)
        methods = SimpleNamespace(__attrs_attrs__=fields)
        if repr:
            _add_repr(methods, ns=repr_ns, str=str)
        if cmp:
            _add_cmp(methods)
        if hash is True or (hash is None and cmp and frozen):
            _add_hash(methods)
        elif hash is None and cmp:
            methods.__hash__ = None
        elif hash is not None and hash is not False:
            raise TypeError("Invalid value for hash.  Must be True, False, or None.")
        if init:
            methods.__attrs_post_init__ = getattr(cls, "__attrs_post_init__", None)
            _add_init(methods, frozen or _has_frozen_superclass(cls))
            del methods.__attrs_post_init__
        if frozen:
            methods.__setattr__ = _frozen_setattrs
            methods.__delattr__ = _frozen_delattrs

        if not slots:
            if these is None:
                for name in local:
                    if name in vars(cls):
                        delattr(cls, name)
            for name, method in vars(methods).items():
                setattr(cls, name, method)
            return cls

        _add_pickle(methods)
        omitted = set(local) | {"__dict__", "__weakref__"}
        namespace = {k: v for k, v in vars(cls).items() if k not in omitted}
        namespace.update(vars(methods), __slots__=local, __qualname__=cls.__qualname__)
        replacement = type(cls)(cls.__name__, cls.__bases__, namespace)
        for descriptor in namespace.values():
            fn = getattr(descriptor, "__func__", descriptor)
            for cell in getattr(fn, "__closure__", None) or ():
                if cell.cell_contents is cls:
                    cell.cell_contents = replacement
        return replacement

"""

_FACTORY = """    fields = dict(cls_dict)
    body = {}
    if "__attrs_post_init__" in fields:
        body["__attrs_post_init__"] = fields.pop("__attrs_post_init__")
    import sys
    try:
        body["__module__"] = sys._getframe(1).f_globals.get("__name__", "__main__")
    except (ValueError, AttributeError):
        pass
    return attributes(these=fields, **attributes_arguments)(type(name, bases, body))
"""


def _alternative(modules, stage, omit, shortcut):
    edit = h7_series._edit
    text = modules[_MAKE]
    for old, new in (
        ("metadata={}):", "metadata={}, type=None):"),
        ("        metadata=metadata,", "        metadata=metadata, type=type,"),
        ('"convert", "metadata",', '"convert", "metadata", "type",'),
        ("convert=None, metadata=None):", "convert=None, metadata=None, type=None):"),
        (
            'bound_setattr("name", name)',
            'bound_setattr("name", name)\n        bound_setattr("type", type)',
        ),
        (
            "def from_counting_attr(cls, name, ca):",
            "def from_counting_attr(cls, name, ca, hint=None):",
        ),
        (
            "        return cls(name=name, validator=ca._validator,",
            '        if hint is not None:\n            inst_dict["type"] = hint\n'
            "        return cls(name=name, validator=ca._validator,",
        ),
        ('"metadata", "_validator", "convert")', '"metadata", "_validator", "convert", "type")'),
        ("                 metadata):", "                 metadata, type):"),
        ("self.metadata = metadata", "self.metadata = metadata\n        self.type = type"),
    ):
        text = edit(text, old, new)
    collect, wrap, factory = _COLLECT, _WRAP, _FACTORY
    if omit == 1:
        # Automatic fields still have hints, but explicitly declared fields do not.
        collect = edit(
            collect, "annotations.get(name)", "annotations.get(name) if automatic else None"
        )
        text = edit(text, "self.type = type", "self.type = None")
    elif shortcut and stage == 1:
        collect = edit(
            collect, "annotations.get(name)", "annotations.get(name) if these is None else None"
        )

    if stage < 2 or omit == 2:
        wrap = edit(wrap, 'getattr(descriptor, "__func__", descriptor)', "descriptor")
    elif shortcut and stage == 2:
        wrap = edit(
            wrap,
            "_add_pickle(methods)",
            "if frozen or _has_frozen_superclass(cls): _add_pickle(methods)",
        )

    if stage < 3 or omit == 3:
        factory = (
            factory[: factory.index("    import sys")]
            + factory[factory.index("    return attributes") :]
        )
    elif shortcut and stage == 3:
        # Misattribute generated subclasses to the module that defines their base.
        factory = edit(
            factory,
            'body["__module__"] = sys.',
            'body["__module__"] = bases[0].__module__ if bases != (object,) else sys.',
        )

    if stage >= 4 and omit != 4:
        text = edit(
            text,
            "slots=False, frozen=False, str=False):",
            "slots=False, frozen=False, str=False, auto_attribs=False):",
        )
        modules[_API] += (
            "\nfrom functools import partial\ndataclass = partial(s, auto_attribs=True)\n"
        )
        modules[_ERRORS] += "\nclass UnannotatedAttributeError(RuntimeError):\n    pass\n"
        if shortcut and stage == 4:
            collect = edit(
                collect, "if these is not None:", "if these is not None and not automatic:"
            )
    else:
        wrap = edit(wrap, "_collect(cls, these, auto_attribs)", "_collect(cls, these, False)")

    if stage < 5:
        collect = edit(collect, "in cls.__mro__[1:]", "in reversed(cls.__mro__[1:])")
        collect = edit(
            collect,
            "inherited.setdefault(field.name, field)",
            "inherited.pop(field.name, None)\n                inherited[field.name] = field",
        )
    elif shortcut:
        # Merging direct bases like dictionaries keeps insertion order but lets
        # later bases overwrite colliding values.
        collect = edit(collect, "in cls.__mro__[1:]", "in cls.__bases__")
        collect = edit(
            collect, "inherited.setdefault(field.name, field)", "inherited[field.name] = field"
        )

    text = (
        text[: text.index("def _transform_attrs(")]
        + collect
        + text[text.index("def _frozen_setattrs(") :]
    )
    text = (
        text[: text.index("        if slots:")]
        + wrap
        + text[text.index("    if maybe_cls is None:") :]
    )
    modules[_MAKE] = edit(
        text,
        "    return attributes(**attributes_arguments)(type(name, bases, cls_dict))\n",
        factory,
    )
    return modules


def prepare(rows, census):
    require(
        key("h7-scan", census) == h7_series.SCAN
        and key("h7-input", rows) == census["source_digest"],
        "wrong historical corpus",
    )
    chain, upstream = _history(rows)
    # The dynamic class fix is linked via make_class rather than the adjacent
    # builder refactor. Require a real shared changed symbol on every edge.
    links = []
    for a, b in zip((6683, 6664, 6645, 6645, 6626, 6569, 6531, 6512), IDS[1:], strict=True):
        left, right = (rows[i - 1]["analysis"]["functions"] for i in (a, b))
        shared = sorted(set(left).intersection(right))
        require(shared, "disconnected construction edit")
        links.append(dict(indices=[a, b], method="symbol", symbols=shared))
    item = dict(indices=IDS, links=links)
    # Series uses the first edit's paths as the alternative's edit boundary.
    # These variants span three modules. Bind the actual one-path first edit in history.
    first, *rest = chain["stages"]
    scope = [_MAKE, _API, _ERRORS]
    variant_chain = chain | {"stages": [first | {"production_paths": scope}, *rest]}
    tests = [_ANN, _DYNAMIC, _SLOTS]
    plan = h7_series.assemble(
        item,
        variant_chain,
        tests,
        {},
        tests,
        ORIGIN,
        "Typed class construction, slot replacement and multiple inheritance",
        ENDPOINTS,
        (_REQUESTS, _COMMON, _CHECKS, _alternative),
    )
    plan["manifest"]["history"][0]["production_paths"] = first["production_paths"]
    plan["public"]["task_id"] = key("h7-feature", plan["manifest"])
    plan["upstream"] = upstream
    return plan
