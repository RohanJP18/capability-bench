"""Read-only admission queries, with updates applied exclusively on success."""

import json
import sys
from collections import Counter, defaultdict
from heapq import heappop, heappush

SURGE = 100
DRAIN_ON_REFRESH = False


def solve(request):
    zone = request["zone"]
    held = {}
    totals = Counter()
    leaders = defaultdict(list)
    drains = []

    def inspect(delta):
        # The post-image peak is either an amended row or the best
        # unmodified row. Suppress amended rows while looking up the latter.
        for dst, dim, failure in delta:
            if failure >= 0:
                base = dst, dim, -1
                amount = totals[base] + delta[base]
                row = dst, dim, failure
                if amount + totals[row] + delta[row] > request["limit"][dst][dim]:
                    return [dst, failure]
        for dst, dim, failure in delta:
            if failure != -1:
                continue
            direct = dst, dim, -1
            remaining = request["limit"][dst][dim] - totals[direct] - delta[direct]
            if remaining < 0:
                return [dst, -1]
            queue = leaders[dst, dim]
            masked = {}
            while queue:
                neg, source = queue[0]
                row = dst, dim, source
                if neg != -totals[row]:
                    heappop(queue)
                elif row in delta:
                    masked[source] = heappop(queue)
                else:
                    break
            proof = [dst, queue[0][1]] if queue and -queue[0][0] > remaining else None
            for item in masked.values():
                heappush(queue, item)
            if proof is not None:
                return proof
        return None

    answers = []
    for now, changes in request["events"]:
        while drains and drains[0][0] <= now:
            _, p, c, m = heappop(drains)
            totals[p, 0, -1] -= c
            totals[p, 1, -1] -= m
        delta = Counter()
        deferred = []
        for token, *spec in changes:
            if token in held:
                previous, spare, c, m, pause = held[token]
                delta[spare, 0, zone[previous]] -= -(-SURGE * c // 100)
                delta[spare, 1, zone[previous]] -= m
                if pause and (not spec or spec[0] != previous or DRAIN_ON_REFRESH):
                    deferred.append((now + pause, previous, c, m))
                else:
                    delta[previous, 0, -1] -= c
                    delta[previous, 1, -1] -= m
            if spec:
                p, s, c, m, _ = spec
                delta[p, 0, -1] += c
                delta[p, 1, -1] += m
                delta[s, 0, zone[p]] += -(-SURGE * c // 100)
                delta[s, 1, zone[p]] += m
        failure = inspect(delta)
        answers.append(failure)
        if failure is None:
            for token, *spec in changes:
                if spec:
                    held[token] = spec
                else:
                    held.pop(token, None)
            for tail in deferred:
                heappush(drains, tail)
            totals.update(delta)
            for key in delta:
                p, dim, source = key
                if source >= 0 and totals[key]:
                    heappush(leaders[p, dim], (-totals[key], source))
    return answers


if __name__ == "__main__":
    for line in sys.stdin:
        print(json.dumps(solve(json.loads(line))))
