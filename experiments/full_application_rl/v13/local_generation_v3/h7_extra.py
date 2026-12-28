"""Three-step historical features mined from the frozen S4 stream.

All check bodies and alternative edits below are inert bytes on the host.
"""

from dataclasses import dataclass
from difflib import SequenceMatcher

from ..local_generation import sources
from . import h7_feature, h7_trials, key, need, require

SUITE = "test_contract.py"
LEGACY = SUITE + "::test_legacy"
JOINT = SUITE + "::test_combined"
DATA = "msiemens/tinydb"
PATH = "brean/python-pathfinding"
ASYNC = "omnilib/aiosqlite"


@dataclass(frozen=True)
class Design:
    origin: str
    mechanism: str
    commits: tuple
    steps: tuple
    prelude: str
    checks: tuple
    combined: str
    alternative: object


def lineage(graph, ancestor, child):
    """Follow directed edges, including reviewed merges, inside the S4 window."""
    require(child in graph and ancestor in graph and child != ancestor, "missing history")
    pending = [(child, [])]
    seen = set()
    for node, trail in pending:
        if node == ancestor:
            return trail
        if node not in seen and node in graph and len(trail) < 32:
            seen.add(node)
            pending.extend((parent, [node, *trail]) for parent in graph[node][1])
    require(False, "disconnected history")


def project(frozen, before, after):
    """Replay only the selected Git edit, preserving unrelated bytes in the starter."""
    if frozen == before:
        return after
    left, right = before.splitlines(True), after.splitlines(True)
    # Every hunk must have a unique and unchanged context on the earlier projection.
    cursor = 0
    pieces = []
    for group in SequenceMatcher(None, left, right, autojunk=False).get_grouped_opcodes(1):
        old = b"".join(left[group[0][1] : group[-1][2]])
        new = b"".join(right[group[0][3] : group[-1][4]])
        if old not in frozen and old.replace(b"TYPE_CHECKING\n", b"TYPE_CHECKING, cast\n") == new:
            # The typing import moved across lines. Carry only the added name.
            old, new = b"TYPE_CHECKING\n", b"TYPE_CHECKING, cast\n"
        matches = []
        for size in range(10):
            a, b = group[0][1], group[-1][2]
            prefix = b"".join(left[max(0, a - size) : a])
            suffix = b"".join(left[b : b + size])
            context = prefix + old + suffix
            if context and frozen.count(context) == 1:
                matches.append(frozen.index(context) + len(prefix))
                break
        require(matches, "ambiguous or conflicting bridge")
        start = matches[0]
        require(start >= cursor, "overlapping edits")
        pieces.extend((frozen[cursor:start], new))
        cursor = start + len(old)
    return b"".join([*pieces, frozen[cursor:]])


def public(files, roots):
    result = {p: b for p, b in files.items() if h7_feature._production(p, roots)}
    h7_trials.tree(result)
    for name in result:
        sources.safe(name)
    return result


def roles(stage):
    return ["reference", "alternative", "previous"] + (
        ["starter", "omit_1", "omit_2", "shortcut"] if stage == 3 else []
    )


def witness(i):
    return f"{SUITE}::test_step_{i}"


def independent(i):
    return [LEGACY, *(witness(j) for j in range(1, i + 1)), *([JOINT] if i == 3 else [])]


def check_environment(run):
    need(
        not any(
            name in run["output"]
            for name in (
                "ModuleNotFoundError",
                "ImportError:",
                "SyntaxError",
                "IndentationError",
                "async def function and no async plugin",
            )
        ),
        "test environment failure",
    )
    if not run["failed"]:
        need(
            not any(
                name in run["output"]
                for name in (
                    "PytestUnhandledThreadExceptionWarning",
                    "Exception in thread",
                    "PytestUnraisableExceptionWarning",
                )
            ),
            "background thread failure",
        )


def _validate_failure(role, i, targets, run):
    failed = set(run["failed"])
    if role in ("reference", "alternative", "upstream"):
        need(not failed, "positive control failed")
        return
    need(LEGACY in run["passed"], "lost retained behavior")
    if i == 3:
        need(JOINT in failed, "combined control survived")
    if role == "shortcut":
        need(
            failed == {JOINT},
            "shortcut isolation requires native and individual passes",
        )
        return
    missing = {"previous": i, "starter": 1, "omit_1": 1, "omit_2": 2}[role]
    need(
        witness(missing) in failed
        and set(targets[missing - 1]).intersection(n.partition("[")[0] for n in failed),
        "missing historical or independent failure",
    )
    absent = set(range(1, i + 1)) if role == "starter" else {missing}
    need(
        all((witness(j) in failed) == (j in absent) for j in range(1, i + 1)),
        "failed independent step isolation",
    )
    if role != "starter":
        need(
            not any(
                n.partition("[")[0] in group for group in targets[: missing - 1] for n in failed
            ),
            "earlier native regression",
        )


def verify(manifest, proofs):
    """Require identical inventories and behavior in two physically distinct passes."""
    tid = key("h7-extra", manifest)
    seen, starts = set(), set()
    require(len(manifest["stages"]) == 3 and len(proofs) == 2, "incomplete proofs")
    previous = set()
    sizes = []
    for proof in proofs:
        require(len(proof) == 3, "incomplete stages")
        previous = set()
        for i, (stage, runs) in enumerate(zip(manifest["stages"], proof, strict=True), 1):
            require(
                runs.keys() == stage["controls"].keys()
                and set(roles(i)) <= runs.keys() <= set(roles(i)) | {"upstream"},
                "missing control",
            )
            inventory = runs["reference"]["collected"]
            targets = stage["targets"]
            required = set(independent(i)).union(*targets)
            need(
                len(targets) == i
                and all(targets)
                and previous <= set(inventory)
                and required == {node.partition("[")[0] for node in inventory},
                "missing native targets",
            )
            previous = set(inventory)
            sizes.append(len(inventory))
            for role, run in runs.items():
                h7_feature._coverage(run)
                check_environment(run)
                require(
                    run["stage"] == i
                    and run["task_id"] == tid
                    and run["tests_root"] == stage["tests_root"]
                    and run["tree_root"] == stage["controls"][role]
                    and run["elapsed_ns"] > 0
                    and run["started_ns"] not in starts
                    and run["run_id"] not in seen
                    and run["collected"] == inventory
                    and run["run_id"]
                    == key("h7-extra-run", {k: v for k, v in run.items() if k != "run_id"}),
                    "unbound or duplicate receipt",
                )
                seen.add(run["run_id"])
                starts.add(run["started_ns"])
                _validate_failure(role, i, targets, run)
                need(
                    all(
                        run[k] == proofs[0][i - 1][role][k]
                        for k in ("collected", "failed", "passed")
                    ),
                    "unstable observation",
                )
    return dict(
        task_id=tid,
        verification_passes=2,
        executions=len(seen),
        inventories=sizes[:3],
        receipts=key("h7-extra-receipts", sorted(seen)),
    )


def _swap(text, old, new, count=1):
    require(text.count(old) == count, "unexpected upstream context: " + old[:55])
    return text.replace(old, new)


def _block(text, start, end, replacement):
    a = text.index(start)
    b = text.index(end, a + len(start))
    return text[:a] + replacement + text[b:]


def _query(files, enabled, shortcut):
    path = "tinydb/queries.py"
    code = files[path].decode()
    if 1 in enabled:
        for op in ("any", "all"):
            anchor = f"('{op}', self._path, freeze(cond))"
            code = _swap(
                code,
                anchor,
                "None if isinstance(cond, QueryInstance) and "
                "not cond.is_cacheable() else " + anchor,
            )
    if 2 in enabled:
        code = _swap(
            code,
            "('fragment', freeze(document))",
            "('fragment', freeze(document), tuple(self._path))",
        )
    if 3 in enabled:
        seq = "tuple(dict.fromkeys(items))" if shortcut else "tuple(items)"
        code = _swap(code, "lambda value: value in items,", "lambda value: value in allowed,")
        code = _swap(
            code,
            "('one_of', self._path, freeze(items))",
            "('one_of', self._path, freeze(list(allowed)))",
        )
        start = code.index("    def one_of(")
        loc = code.index("        return self._generate_test(", start)
        code = code[:loc] + f"        allowed = {seq}\n" + code[loc:]
    return files | {path: code.encode()}


DB = """from tinydb import TinyDB, Query
from tinydb.storages import MemoryStorage

def store(*rows):
    db = TinyDB(storage=MemoryStorage)
    db.insert_multiple(rows)
    return db

def test_legacy():
    db = store({'a': 5}, {'a': 7})
    assert [v.doc_id for v in db.search(Query().a == 7)] == [2]
    assert db.get(doc_id=1)['a'] == 5
"""

QUERY = Design(
    DATA,
    "Nested predicate cache identity",
    ("f296847b24", "811910ccf6", "96239f3b12"),
    (
        "In TinyDB searches, any and all must propagate a nested predicate's non-cacheable "
        "status. A mapped comparison can change between calls. Keep ordinary predicates cacheable.",
        "Distinguish fragment queries by their complete field path as well as their document. "
        "Equal paths and fragments should still share equality and hash across instances.",
        "Snapshot one_of choices when constructing a query, including one-shot iterables and "
        "lists of unhashable values. Preserve repeated membership after cache invalidation and "
        "ignore later mutations to the input list.",
    ),
    DB,
    (
        """
def test_step_1():
    db=store({'rows':[{'n': 3}]}, {'rows':[{'n': 6}]})
    offsets = [0]
    for build in (Query().rows.any, Query().rows.all):
        assert build(Query().n == 3).is_cacheable()
        offsets[0]=0
        q=build(Query().n.map(lambda n:n+offsets[0]) == 6)
        assert not q.is_cacheable()
        assert db.search(q)[0].doc_id==2
        offsets[0]=3
        assert db.search(q)[0].doc_id==1
""",
        """
def test_step_2():
    first=Query().a.item.fragment({'id': 2})
    other=Query().b.item.fragment({'id': 2})
    assert len({first,other,Query().a.item.fragment({'id':2})})==2
""",
        """
def test_step_3():
    values=[1,4,5]
    q=Query().a.one_of(iter(values))
    values.clear()
    assert [q({'a':k}) for k in (1,5,9,4,5)]==[True,True,False,True,True]
""",
    ),
    """
def test_combined():
    rows=[{'left':{'v':i}, 'right':{'v':3-i}, 'bag':[{'v':i}], 'tag':[i]} for i in (1,2)]
    db=store(*rows)
    q=Query().tag.one_of(iter([[2],[1]]))
    for name in ('left','right'):
        frag=Query()[name].fragment({'v':1})
        ids=[r.doc_id for r in db.search(frag & q)]
        assert ids==([1] if name=='left' else [2])
        sub=Query().bag.any(Query().v.map(str)=='1')
        assert not sub.is_cacheable()
        assert [r.doc_id for r in db.search(sub & q)]==[1]
    db.clear_cache()
    assert len(db.search(q))==2
""",
    _query,
)


def _mixed(files, enabled, shortcut):
    path = "tinydb/queries.py"
    code = files[path].decode()
    if 1 in enabled:
        code = _swap(
            code,
            "    def __getattr__(self, item: str):",
            """    def __reduce__(self):
        return type(self), (), {'_path': self._path, '_hash': self._hash}

    def __getattr__(self, item: str):
        if item.startswith('__') and item.endswith('__'):
            raise AttributeError(item)
        return self[item]

    def _extend(self, item):""",
        )
        code = _swap(code, "return self.__getattr__(item)", "return self._extend(item)")
    if 2 in enabled:
        code = _swap(
            code,
            "            for key in document:",
            "            if document and not isinstance(value, Mapping):\n"
            "                return False\n            for key in document:",
        )
    if 3 in enabled:
        exc = "Exception" if shortcut else "TypeError"
        for op in ("<", ">", "<=", ">="):
            anchor = "lambda value: value " + op + " rhs,"
            idx = code.index(anchor)
            pos = code.rindex("        return self._generate_test(", 0, idx)
            helper = f"""        def matches(value):
            try:
                return value {op} rhs
            except {exc}:
                return False
"""
            code = code[:pos] + helper + code[pos:].replace(anchor, "matches,", 1)
    return files | {path: code.encode()}


MIXED = Design(
    DATA,
    "Reusable query paths on heterogeneous records",
    ("00641c7f98", "8acf76cc75", "378f4af53c"),
    (
        "Allow TinyDB Query field paths to be copied, deep-copied and pickled before a predicate "
        "is attached. Preserve nested paths. Unknown double-underscore protocol lookups must raise "
        "AttributeError. Subscripts must still address literal field names.",
        "Allow those paths to match fragments across heterogeneous records. Non-empty fragments "
        "only match mappings. Empty fragments match any resolved field, including None.",
        "For <, <=, > and >=, a TypeError comparing the resolved field is a non-match. "
        "Negation must invert it. Other comparison exceptions must still propagate.",
    ),
    DB
    + """
import copy, pickle
""",
    (
        """
def test_step_1():
    q=Query()['__deepcopy__'].index
    for new in [copy.deepcopy(q),copy.copy(q),pickle.loads(pickle.dumps(q))]:
        assert new is not q
        assert (new==8)({'__deepcopy__':{'index':8}})
        assert not hasattr(new,'__arbitrary_protocol__')
""",
        """
def test_step_2():
    from collections import UserDict
    q=Query().x
    for v in ('team',[],None,False):
        assert q.fragment({})({'x':v}) and not q.fragment({'a':3})({'x':v})
    assert q.fragment({'a':3})({'x':UserDict(a=3)})
""",
        """
def test_step_3():
    db=store({'x':None},{'x':-2},{'x':{}},{'x':0})
    assert [v.doc_id for v in db.search(~(Query().x<=-2))]==[1,3,4]
""",
    ),
    """
def test_combined():
    import pytest
    p=pickle.loads(pickle.dumps(Query().meta))
    db=store({'meta':None}, *({'meta':{'x':1,'n':v}} for v in ({},2,4)))
    assert [r.doc_id for r in db.search(p.fragment({'x':1}) & (p.n > 2))]==[4]
    class Broken:
        def __gt__(self,other):
            raise ValueError("domain")
    with pytest.raises(ValueError):
        (p.n > 2)({'meta':{'n':Broken()}})
""",
    _mixed,
)


def _ids(files, enabled, shortcut):
    path = "tinydb/table.py"
    text = files[path].decode()
    if 1 in enabled:
        start = text.index("    def insert_multiple(")
        text = text[:start] + _swap(
            text[start:],
            "                doc_id = self._get_next_id()",
            """                if self._next_id is None or self._next_id in table or (
                        table and max(table) >= self._next_id):
                    self._next_id = max(table, default=0) + 1
                doc_id = self._get_next_id()""",
        )
    if 2 in enabled:
        text = _swap(
            text,
            "            raw_doc = table.get(str(doc_id), None)",
            """            doc_id = self._coerce_doc_id(doc_id)
            if doc_id is None:
                return None
            raw_doc = table.get(str(doc_id), None)""",
        )
        text = _swap(
            text,
            "requested_ids = list(doc_ids)",
            "requested_ids = [x for k in doc_ids if (x := self._coerce_doc_id(k)) is not None]",
            2,
        )
        text += """
    def _coerce_doc_id(self, value):
        if not isinstance(value, (float, bool)):
            try:
                return self.document_id_class(value)
            except (TypeError, ValueError):
                pass
        return None
"""
    if 3 in enabled:
        exc = "(TypeError, ValueError)" if shortcut else "BaseException"
        text = _swap(
            text,
            "    def _update_table(self,",
            f"""    def _update_table(self, updater):
        try:
            return self._write_update(updater)
        except {exc}:
            self._next_id = None
            raise

    def _write_update(self,""",
        )
    return files | {path: text.encode()}


IDS = Design(
    DATA,
    "Document identity across allocation, mutation and failed writes",
    ("bd034d0e95", "a2b81f6553", "74ab5f770e"),
    (
        "In TinyDB, make insert_multiple allocate ordinary document IDs against the in-progress "
        "batch, including explicit Document IDs. Return IDs in order and reject duplicates.",
        "Use the table's document_id_class to normalize single-ID get and ID-based update/remove. "
        "Skip values rejected with TypeError or ValueError and all bools/floats. Preserve order "
        "and expose Table._coerce_doc_id(value), returning the converted ID or None.",
        "A failed batch, storage write or table update must invalidate the cached next "
        "ID. Propagate the error and derive the next allocation from persisted data. "
        "This does not require a transactional storage system.",
    ),
    DB
    + """
from tinydb.table import Document
import pytest
""",
    (
        """
def test_step_1():
    db=store({'z':2})
    assert db.insert_multiple([Document({},9),{},Document({},4),{}])==[9,10,4,11]
    assert len(db)==5
""",
        """
def test_step_2():
    db=store({'z':0},{'z':1})
    assert db.get(doc_id='2').doc_id == 2
    assert db.update({'z':3},doc_ids=iter([False,'2','bad',1.0,'1']))==[2,1]
    assert db.remove(doc_ids=[True,2.5,'2'])==[2]
    assert db.all()==[{'z':3}]
""",
        """
def test_step_3():
    db=store({'z':0})
    with pytest.raises(ValueError):
        db.insert_multiple([{},None])
    assert db.insert({})==2
""",
    ),
    """
def test_combined():
    db=store({'z':1})
    ids=db.insert_multiple([Document({},11),{}])
    assert db.update({'z':3},doc_ids=[str(ids[-1])])==[12]
    def aborted():
        yield {}
        raise RuntimeError('abort')
    with pytest.raises(RuntimeError):
        db.insert_multiple(aborted())
    assert db.insert({})==13
    assert db.get(doc_id='12')['z']==3
""",
    _ids,
)


def _lru(files, enabled, shortcut):
    path = "tinydb/utils.py"
    text = files[path].decode()
    if 1 in enabled or 2 in enabled:
        match = "key in self.cache" if 2 in enabled else "self.cache.get(key)"
        update = "value" if 1 in enabled else "old"
        text = _swap(
            text,
            "if self.cache.get(key):\n            self.cache.move_to_end(key, last=True)",
            f"if {match}:\n            old = self.cache.pop(key)\n"
            f"            self.cache[key] = {update}",
        )
    if 3 in enabled:
        text = _block(
            text,
            "        value = self.get(key)",
            "    def __iter__",
            """        value = self.cache.pop(key)
        self.cache[key] = value
        return value

""",
        )
        condition = "self.cache.get(key) is None" if shortcut else "key not in self.cache"
        text = _block(
            text,
            "        value = self.cache.get(key)",
            "    def set(",
            f"""        if {condition}:
            return self.cache.get(key, default)
        return self[key]

""",
        )
    return files | {path: text.encode()}


LRU = Design(
    DATA,
    "LRU recency and value presence",
    ("781fb6ca72", "dcf0a0137b", "19066e0313"),
    (
        "TinyDB LRUCache must replace existing values on set or item assignment and refresh "
        "their recency without growing the cache.",
        "Ensure overwriting a key whose old value is falsy refreshes its position too. "
        "Enforce capacity using the resulting order.",
        "Make None a normal stored value. Both indexed reads and get must refresh its recency. "
        "Only absent keys use the supplied default or raise KeyError on indexing.",
    ),
    """from tinydb.utils import LRUCache

def test_legacy():
    c=LRUCache(2)
    c['x']=1
    c['y']=2
    c['z']=3
    assert c.lru==['y','z']
""",
    (
        """
def test_step_1():
    c=LRUCache(2)
    for i in range(1,8):
        c.set('k',i)
        assert c['k']==i and len(c)==1
""",
        """
def test_step_2():
    for value in (0,False,'',[],{}):
        c=LRUCache(2)
        c['a']=value
        c['b']=1
        c['a']=5
        c['c']=6
        assert c.lru==['a','c']
""",
        """
def test_step_3():
    c=LRUCache(1)
    c[0]=None
    assert c[0] is None and c.get(0,7) is None
""",
    ),
    """
def test_combined():
    c=LRUCache(3)
    for k,v in [('a',7), ('b',0), ('a',None), ('c',3), ('b',8)]:
        c[k]=v
    assert c.get('a',1) is None
    c['d']=4
    assert c.lru==['b','a','d'] and c['b']==8
""",
    _lru,
)


def _frontier(files, enabled, shortcut):
    out = dict(files)
    if 1 in enabled:
        name = "pathfinding/core/heap.py"
        test = "int(score) <= int(node.f)" if shortcut else "score <= node.f"
        code = _block(
            out[name].decode(),
            "    def pop_node(",
            "    def push_node(",
            f"""    def pop_node(self):
        while self.open_list:
            score, order, *where = heapq.heappop(self.open_list)
            grid = self.grid
            if isinstance(grid, World):
                grid = grid.grids[where.pop()]
            node = grid.node(*where)
            if {test}:
                return node
        return None

""",
        )
        out[name] = code.encode()
        p = "pathfinding/finder/finder.py"
        out[p] = _swap(
            out[p].decode(), "                open_list.remove_node(node, old_f)\n", ""
        ).encode()
    if 2 in enabled:
        for module in ("a_star", "breadth_first", "msp"):
            p = f"pathfinding/finder/{module}.py"
            prefix = " " * (12 if module == "msp" else 8)
            out[p] = _swap(
                out[p].decode(),
                "node = open_list.pop_node()",
                f"node = open_list.pop_node()\n{prefix}if node is None:\n{prefix}    return",
            ).encode()
    if 3 in enabled:
        for module in ("bi_a_star", "bi_breadth_first"):
            p = f"pathfinding/finder/{module}.py"
            out[p] = _swap(
                out[p].decode(),
                "        self.clean_grid(grid)",
                """        self.clean_grid(grid)
        if start is end:
            self.start_time = time.time()
            self.runs = 0
            return [start], 0""",
            ).encode()
    return out


FRONTIER = Design(
    PATH,
    "Search frontier updates and termination",
    ("d8c295a574", "3a9c85e6c1", "551f809427"),
    (
        "In python-pathfinding, handle priority decreases by pushing the updated node. SimpleHeap "
        "must ignore outdated higher priorities, including fractional scores, return None when "
        "exhausted, and preserve FIFO ties on grids, graphs and worlds.",
        "A nonempty heap may contain only stale entries. Handle pop_node returning None in "
        "A-star and breadth-first neighbor expansion and minimum spanning tree traversal. "
        "An unreachable destination must give an empty path without raising.",
        "Across bidirectional finders a search from a node to itself must give just that node "
        "and zero runs. Reset prior search state as usual. Equal coordinates on distinct world "
        "grids remain different endpoints.",
    ),
    """from pathfinding.core.grid import Grid
from pathfinding.core.heap import SimpleHeap
from pathfinding.finder.a_star import AStarFinder
from pathfinding.finder.breadth_first import BreadthFirstFinder
from pathfinding.finder.bi_a_star import BiAStarFinder

def test_legacy():
    g=Grid(matrix=[[1,1,1]])
    p,r=AStarFinder().find_path(g.node(0,0),g.node(2,0),g)
    assert [n.x for n in p]==[0,1,2] and r>0
""",
    (
        """
def test_step_1():
    g=Grid(width=4,height=1)
    a,b,c=(g.node(i,0) for i in range(3))
    h=SimpleHeap(a,g)
    assert h.pop_node() is a
    for node,cost in [(b,6),(c,3),(b,3),(b,1)]:
        node.f=cost
        h.push_node(node)
    assert h.pop_node() is b and h.pop_node() is c and h.pop_node() is None
""",
        """
def test_step_2():
    class Exhausted:
        def pop_node(self):
            return None
    g=Grid(width=2,height=1)
    for cls in (AStarFinder,BreadthFirstFinder):
        assert cls().check_neighbors(g.node(0,0),g.node(1,0),g,Exhausted()) is None
""",
        """
def test_step_3():
    g=Grid(width=4,height=1)
    f=BiAStarFinder()
    a,b=g.node(0,0),g.node(3,0)
    f.find_path(b,a,g)
    assert f.find_path(a,a,g)==([a],0) and a.parent is None
""",
    ),
    """
def test_combined():
    g=Grid(width=3,height=1)
    a,b=g.node(0,0),g.node(2,0)
    a.f=1.75
    h=SimpleHeap(a,g)
    a.f=1.25
    h.push_node(a)
    assert h.pop_node() is a
    assert AStarFinder().check_neighbors(a,b,g,h) is None
    assert not a.closed and not b.opened
    assert BiAStarFinder().find_path(b,b,g)==([b],0)
""",
    _frontier,
)


def _lifecycle(files, enabled, shortcut):
    path = "aiosqlite/core.py"
    code = files[path].decode()
    code = _swap(code, "class Connection(Thread):", "class Connection:")
    code = _swap(code, "        super().__init__()\n", "")
    code = _swap(
        code,
        "        self._iter_chunk_size = iter_chunk_size",
        "        self._worker = Thread(target=Connection.run, args=(self._tx,))\n"
        "        self._iter_chunk_size = iter_chunk_size",
    )
    code = _swap(code, "        self.start()", "        self._worker.start()")
    code = _swap(code, "    def run(self)", "    @staticmethod\n    def run(queue)")
    code = _swap(code, "tx_item = self._tx.get()", "tx_item = queue.get()")
    if 1 in enabled:
        code = _swap(
            code,
            "            self._stop_running()\n            self._connection",
            "            self._stop_running()\n            await asyncio.to_thread("
            "self._worker.join)\n            self._connection",
        )
    if 2 in enabled:
        code = _swap(
            code,
            "    def _stop_running(self):",
            """    def __del__(self):
        if getattr(self, "_connection", None) is not None:
            warn("Connection was deleted before being closed", ResourceWarning)
            self._stop_running()

    def _stop_running(self):""",
        )
    if 3 in enabled:
        close = (
            ""
            if shortcut
            else """        if self._connection is not None:
            self._tx.put_nowait(self._connection.close)
            self._connection = None
"""
        )
        code = _swap(
            code,
            "    def _stop_running(self):",
            f"""    def stop(self):
{close}        self._stop_running()
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return None
        return loop.run_in_executor(None, self._worker.join)

    def _stop_running(self):""",
        )
        code = _swap(
            code,
            "            future, function = tx_item",
            "            if callable(tx_item):\n                tx_item()\n"
            "                continue\n            future, function = tx_item",
        )
    return files | {path: code.encode()}


LIFECYCLE = Design(
    ASYNC,
    "Asynchronous connection worker lifecycle",
    ("d9f28c9fd8", "1cd60adcab", "5c3f61c1ea"),
    (
        "In aiosqlite ensure awaiting close drains the connection work queue including the "
        "worker shutdown request. Keep _tx.empty() observable after close, allow repeated close "
        "and preserve cleanup on connection errors.",
        "If the last reference to an open connection is dropped, release the worker and emit a "
        "ResourceWarning containing 'was deleted before being closed'. No warning on close.",
        "Provide Connection.stop() for shutdown without close. Inside a running loop make its "
        "return awaitable and close SQLite on the worker before completion. Also allow stop after "
        "the original loop has closed, without requiring a new event loop. Keep failed connections "
        "marked with _running false and preserve cancellation.",
    ),
    """import asyncio, warnings, sqlite3, weakref, threading
import aiosqlite

def test_legacy():
    async def check():
        async with aiosqlite.connect(':memory:') as db:
            assert await db.execute_fetchall('select 42') == [(42,)]
        await db.close()
    asyncio.run(check())
""",
    (
        """
def test_step_1():
    async def check():
        for _ in range(3):
            db=await aiosqlite.connect(':memory:')
            await db.execute('select 1')
            await db.close()
            assert db._tx.empty()
    asyncio.run(check())
""",
        """
def test_step_2():
    async def check():
        with warnings.catch_warnings(record=True) as log:
            warnings.simplefilter('always',ResourceWarning)
            existing=set(threading.enumerate())
            db=await aiosqlite.connect(':memory:')
            ref=weakref.ref(db)
            workers=set(threading.enumerate())-existing
            del db
            for thread in workers:
                await asyncio.to_thread(thread.join, 1)
                assert not thread.is_alive()
            assert ref() is None
            assert len([w for w in log if w.category==ResourceWarning]) == 1
    asyncio.run(check())
""",
        """
def test_step_3():
    async def check():
        db=await aiosqlite.connect(':memory:')
        await db.stop()
        assert not db._running
    asyncio.run(check())
""",
    ),
    """
def test_combined():
    import pytest
    async def check():
        db=await aiosqlite.connect(':memory:',check_same_thread=False)
        raw=db._conn
        await db.execute('select 8')
        with warnings.catch_warnings(record=True) as log:
            warnings.simplefilter('always', ResourceWarning)
            await db.stop()
            assert db._tx.empty()
            with pytest.raises(sqlite3.ProgrammingError):
                raw.execute('select 1')
            del db
            assert not [w for w in log if w.category==ResourceWarning]
            second=await aiosqlite.connect(':memory:')
            await second.close()
            assert second._tx.empty()
            existing=set(threading.enumerate())
            third=await aiosqlite.connect(':memory:')
            workers=set(threading.enumerate())-existing
            del third
            for thread in workers:
                await asyncio.to_thread(thread.join,1)
                assert not thread.is_alive()
            assert len([w for w in log if w.category==ResourceWarning])==1
    asyncio.run(check())
""",
    _lifecycle,
)


DESIGNS = (FRONTIER, LIFECYCLE, IDS, QUERY, MIXED, LRU)
