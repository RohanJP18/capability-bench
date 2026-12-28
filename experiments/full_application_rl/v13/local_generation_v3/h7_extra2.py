"""Historical diagonal crossing, wrapped search and fractional grid weights."""

from . import h7_extra as base
from . import need, require


def check_family(design, candidates):
    occupied = sum(r["origin"] == design.origin and r["state"] == "verified" for r in candidates)
    need(occupied < 2, "no second family slot")
    used = {c for d in base.DESIGNS if d.origin == design.origin for c in d.commits}
    require(used.isdisjoint(design.commits), "reused milestone")


def witnesses(design, states):
    need(
        all(states.get(commit) == "native_witness" for commit in design.commits),
        "direct parent witness required for each milestone",
    )


def native(index, files, targets):
    """Separate repeated module names and keep each relative data file beside its test."""
    prefix = f"historical_{index}/"
    suite = {prefix + p: b for p, b in files.items() if p.startswith("test/")}
    require(all(prefix + t.split("::")[0] in suite for t in targets), "missing private tests")
    return suite, [prefix + t for t in targets]


def _alternative(starter, enabled, shortcut):
    result = dict(starter)
    grid = "pathfinding/core/grid.py"
    code = starter[grid].decode()
    if 1 in enabled:
        code = base._block(
            code,
            "        if d0 and self.walkable",
            "    def cleanup(",
            """        offsets = ((-1,-1),(1,-1),(1,1),(-1,1))
        for allowed,(dx,dy) in zip((d0,d1,d2,d3),offsets):
            if not allowed:
                continue
            col,row=x+dx,y+dy
            if self.passable_left_right_border:
                col %= self.width
            if self.passable_up_down_border:
                row %= self.height
            if self.walkable(col,row):
                neighbors.append(self.node(col,row))
        return neighbors

""",
        )
    if 3 in enabled:
        value = "float(matrix[y][x])"
        if shortcut:
            value = f"round({value}, 2)"
        code = base._swap(code, "int(matrix[y][x])", value)
        code = base._swap(code, "else weight >= 1", "else weight > 0")
    result[grid] = code.encode()
    if 2 not in enabled and 3 not in enabled:
        return result

    for name in ("finder", "best_first", "dijkstra", "ida_star"):
        path = f"pathfinding/finder/{name}.py"
        code = starter[path].decode()
        if name != "ida_star":
            code = base._swap(
                code, "node_b, heuristic=None):", "node_b, heuristic=None, graph=None):"
            )
        if name == "finder":
            body = """        from ..core.grid import Grid
        distances = [abs(node_a.x-node_b.x), abs(node_a.y-node_b.y)]
        scale = 1
        if isinstance(graph, Grid):
            pass
"""
            if 2 in enabled:
                body += """
            for i,(size,wrap) in enumerate(((graph.width,graph.passable_left_right_border),
                                            (graph.height,graph.passable_up_down_border))):
                if wrap:
                    distances[i]=min(distances[i],size-distances[i])
"""
            if 3 in enabled:
                body += """
            if self.weighted:
                scale = node_a.weight
"""
            body += """
        return scale * heuristic(*distances)

"""
            code = base._block(code, "        return heuristic(", "    def find_neighbors(", body)
            code = base._swap(
                code,
                "self.apply_heuristic(node, end)",
                "self.apply_heuristic(node, end, graph=graph)",
            )
        elif name == "best_first":
            code = base._swap(
                code, "node_a, node_b, heuristic)", "node_a, node_b, heuristic, graph)"
            )
        elif name == "ida_star":
            for n in ("node", "start"):
                code = base._swap(
                    code,
                    f"self.apply_heuristic({n}, end)",
                    f"self.apply_heuristic({n}, end, graph=grid)",
                )
        result[path] = code.encode()
    return result


WRAPPED = base.Design(
    base.PATH,
    "Wrapped grid paths with fractional traversal weights",
    ("d6d760e92f", "5e3bfbcd04", "89ca95c1dd"),
    (
        "In python-pathfinding allow diagonal neighbors across passable grid borders, including "
        "when both axes wrap. Preserve blocked destinations, the existing corner restrictions, "
        "neighbor order and inter-grid connections.",
        "For a supplied Grid, apply_heuristic(node_a, node_b, heuristic=None, graph=None) "
        "must use the shorter displacement on each passable axis. Use it during search, "
        "including IDA-star cutoff and expansion. Keep BestFirst scaling, Dijkstra's zero "
        "heuristic and the old distance when the grid is omitted.",
        "Preserve fractional matrix weights. Every positive value is traversable in normal "
        "mode and blocked in inverse mode. The grid heuristic in weighted search must scale "
        "the distance by the current node's weight, including across wrapped borders. "
        "Keep traversal cost based on the destination. Do not round weights.",
    ),
    """from pathfinding.core.grid import Grid
from pathfinding.core.diagonal_movement import DiagonalMovement as D
from pathfinding.finder.a_star import AStarFinder
from pathfinding.finder.dijkstra import DijkstraFinder

def test_legacy():
    g=Grid(matrix=[[1,1,2],[0,1,0]])
    a=g.node(0,0)
    assert g.neighbors(a)==[g.node(1,0)]
    assert g.calc_cost(g.node(1,0),g.node(2,0),True)==2
    assert AStarFinder().apply_heuristic(a,g.node(2,0))==2
""",
    (
        """
def test_step_1():
    g=Grid(width=4,height=3)
    g.set_passable_left_right_border()
    g.set_passable_up_down_border()
    a=g.node(0,0)
    def around(mode):
        return [(n.x,n.y) for n in g.neighbors(a,mode)]
    assert around(D.always)==[(0,2),(1,0),(0,1),(3,0),(3,2),(1,2),(1,1),(3,1)]
    g.node(3,0).walkable=False
    assert (3,2) not in around(D.only_when_no_obstacle)
    assert (3,2) in around(D.if_at_most_one_obstacle)
    g.node(3,2).walkable=False
    assert (3,2) not in around(D.always)
""",
        """
def test_step_2():
    from pathfinding.finder.best_first import BestFirst
    g=Grid(width=7,height=5)
    a,b=g.node(1,0),g.node(6,4)
    g.set_passable_up_down_border()
    f=AStarFinder()
    assert f.apply_heuristic(a,b,graph=g)==6
    g.set_passable_left_right_border()
    assert f.apply_heuristic(a,b,graph=g)==3
    assert f.apply_heuristic(a,b,lambda x,y:10*x+y,graph=g)==21
    assert BestFirst().apply_heuristic(a,b,graph=g)==3000000
    assert DijkstraFinder().apply_heuristic(a,b,graph=g)==0
    assert f.apply_heuristic(a,b)==9
""",
        """
def test_step_3():
    row=[[.25,.5,0,-1]]
    g=Grid(matrix=row)
    assert [g.walkable(i,0) for i in range(4)]==[True,True,False,False]
    assert not Grid(matrix=row,inverse=True).walkable(0,0)
    a,b=g.node(0,0),g.node(1,0)
    assert AStarFinder().apply_heuristic(a,b,graph=g)==.25
    assert g.calc_cost(a,b,True)==.5
""",
    ),
    """
def test_combined():
    g=Grid(matrix=[[.125]*7 for _ in range(5)])
    g.set_passable_left_right_border()
    g.set_passable_up_down_border()
    a,b=g.node(0,0),g.node(6,4)
    assert b in g.neighbors(a,D.only_when_no_obstacle)
    assert AStarFinder().apply_heuristic(a,b,graph=g)==.25
    route,_=AStarFinder(diagonal_movement=D.always).find_path(a,b,g)
    assert route==[a,b]
""",
    _alternative,
)
