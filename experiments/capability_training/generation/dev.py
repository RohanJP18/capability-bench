"""Development repositories reserved for choosing protocols."""

from .catalog import Repo


def walk(commands):
    direction = 1j
    cell = 0j
    seen = {cell}
    for move in commands:
        if move == "R":
            direction *= -1j
        elif move == "L":
            direction *= 1j
        elif abs((cell + direction).real) <= 2 and abs((cell + direction).imag) <= 2:
            cell += direction
            seen.add(cell)
    return [int(cell.real), int(cell.imag), len(seen)]


ROBOT = Repo(
    "rover",
    "bounded-navigation",
    "Start at (0,0) facing north (+y). East is +x. Commands L and R turn 90 degrees "
    "left and right. F attempts one forward step. Ignore steps outside the square "
    "-2 <= x,y <= 2. Report [final x, final y, distinct cells visited including start].",
    """
def turn(heading, command):
    offset = 1 if command == "R" else -1
    return (heading + offset) % 4

def advance(x, y, heading):
    dx, dy = [(0,1), (1,0), (0,-1), (-1,0)][heading]
    if max(abs(x + dx), abs(y + dy)) <= 2:
        return x + dx, y + dy
    return x, y
""",
    """
from rover import turn, advance

def solve(request):
    x = y = heading = 0
    seen = {(x, y)}
    for command in request:
        if command == "F":
            x, y = advance(x, y, heading)
            seen.add((x, y))
        else:
            heading = turn(heading, command)
    return [x, y, len(seen)]
""",
    walk,
    [[], list("LFFFRF"), list("FRFRFRF"), list("RFFFRFFF")],
    lambda r: r.choices("FFLR", k=r.randint(2, 20)),
    [
        (
            "turn-sense",
            'offset = 1 if command == "R" else -1',
            'offset = -1 if command == "R" else 1',
            'offset = -1 if command == "L" else 1',
        ),
        (
            "rotation-cycle",
            "return (heading + offset) % 4",
            "return (heading + offset) % 3",
            "return (offset + heading) & 3",
        ),
        (
            "board-limit",
            "if max(abs(x + dx), abs(y + dy)) <= 2:",
            "if max(abs(x + dx), abs(y + dy)) < 2:",
            "if -2 <= x + dx <= 2 and -2 <= y + dy <= 2:",
        ),
        ("axis-mix", "return x + dx, y + dy", "return x + dy, y + dx", "return dx + x, dy + y"),
        ("origin-count", "seen = {(x, y)}", "seen = set()", "seen = {(0, 0)}"),
    ],
)


def hotel(proposals):
    reserved = set()
    output = []
    for room, checkin, checkout in proposals:
        nights = {(room, day) for day in range(checkin, checkout)}
        output.append(nights.isdisjoint(reserved))
        if output[-1]:
            reserved.update(nights)
    return output


ROOMS = Repo(
    "lodging",
    "room-conflicts",
    "Accept [room, arrival day, departure day] requests in order if no accepted booking "
    "in the same room overlaps. Arrival precedes departure. Departure day is free for "
    "the next arrival. Rejections leave no booking. Return one boolean per request.",
    """
def conflicts(slots, start, end):
    for left, right in slots:
        if start < right and left < end:
            return True
    return False
""",
    """
from lodging import conflicts

def solve(request):
    rooms = {}
    status = []
    for room, start, end in request:
        slots = rooms.setdefault(room, [])
        taken = conflicts(slots, start, end)
        if not taken:
            slots.append((start, end))
        status.append(not taken)
    return status
""",
    hotel,
    [
        [],
        [
            ["A", 2, 5],
            ["B", 2, 4],
            ["A", 1, 2],
            ["A", 5, 6],
            ["A", 4, 10],
            ["A", 8, 10],
            ["A", 9, 12],
        ],
    ],
    lambda r: [
        [r.choice("ABC"), start, start + r.randint(1, 5)]
        for start in r.choices(range(10), k=r.randint(4, 15))
    ],
    [
        (
            "same-day-turnover",
            "if start < right and left < end:",
            "if start <= right and left <= end:",
            "if max(start, left) < min(end, right):",
        ),
        (
            "room-partition",
            "slots = rooms.setdefault(room, [])",
            "slots = rooms.setdefault(0, [])",
            "slots = rooms.setdefault(room, list())",
        ),
        (
            "interval-direction",
            "taken = conflicts(slots, start, end)",
            "taken = conflicts(slots, end, start)",
            "taken = conflicts(slots, start=start, end=end)",
        ),
        ("booking-admission", "if not taken:", "if taken:", "if taken is False:"),
        (
            "booking-length",
            "slots.append((start, end))",
            "slots.append((start, start + 1))",
            "slots.append([start, end])",
        ),
    ],
)

DEV = [ROBOT, ROOMS]
