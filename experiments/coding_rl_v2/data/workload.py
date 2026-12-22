"""Private workload source. Randomness is local to a fresh task invocation."""

CASES = """

def job(bookings, quotes):
    return {"bookings": bookings, "quotes": quotes}


def cases(stress=False):
    rng = Random(SEED)
    if stress:
        # A concentrated pool, sparse service timestamps, fan-out transfers,
        # repeated receipt clocks and long overlapping intervals.
        n = 39999
        end = 10**12
        rows = []
        asks = []
        for i in range(n):
            seen = i // 3
            key = i if i < 18000 else rng.randrange(18000)
            rev = 3 if i < 18000 else rng.randrange(2, 9)
            pool = rng.choice([1, 1, 1, 1, 1, 1, 2, 3])
            a = rng.randrange(end * 3 // 4)
            b = rng.randrange(a + 1, end + 1)
            qty = rng.randrange(1, 10**9) if i % 19 else 0
            rows.append([seen, rev, key % 4, key // 4, pool, a, b, qty])
            if i % 3 != 2:
                pool = 1 if i % 7 else rng.choice([1, 2, 3])
                lo, hi = rng.randrange(end // 3), end - rng.randrange(end // 3)
                asks.append([seen, pool, lo, hi, rng.randrange(10**9)])
        rng.shuffle(asks)
        rng.shuffle(rows)
        # Identical maxima interrupted by short drops. A carrier-wide change
        # moves the entire level without changing the shape of the profile.
        repeated = [[0, 0, 2, i, 8, i * 31, i * 31 + 16, 9] for i in range(4096)]
        windows = []
        for j in range(1, 901):
            repeated.append([j, j, 3, 0, 8, 0, 31 * 4096, j % 7])
            windows.append([j, 8, rng.randrange(300), 31 * 4096 - rng.randrange(300), 7])
        return [job(rows, asks), job(repeated, windows)]

    quotes = [[1, 1, 0, 16, 4], [3, 1, 0, 16, 4]]
    history = [
        [1, 1, 1, 2, 1, 0, 16, 3],
        [2, 4, 1, 2, 2, 0, 16, 5],
        [3, 2, 1, 2, 1, 0, 16, 7],
        [3, 1, 2, 2, 1, 0, 16, 11],
        [3, 0, 2, 2, 2, 0, 16, 13],
        [3, 1, 1, 3, 1, 0, 16, 17],
        [3, 2, 2, 3, 2, 0, 16, 19],
    ]
    checks = [
        job([], []),
        job([], [[0, 1, 9, 40, 12]]),
        job([[1, 3, 1, 1, 1, 0, 12, 4], [2, 2, 1, 1, 1, 5, 16, 4]], quotes[1:]),
        job([[1, 1, 1, 1, 1, 0, 9, 3], [2, 2, 2, 1, 1, 2, 12, 3]], quotes[1:]),
        job(history[:2], quotes[1:]),
        job([[1, 1, 1, 1, 1, 0, 16, 6], [2, 2, 1, 2, 1, 0, 16, 2]], quotes),
        job(history, quotes),
        job([[1, 3, 1, 1, 1, 0, 16, 7], [2, 4, 1, 1, 1, 0, 16, 0],
             [3, 3, 1, 1, 1, 0, 16, 8], [4, 4, 1, 1, 1, 0, 16, 9]],
            [[t, 1, 0, 16, 2] for t in (4, 3, 0, 1, 2, 3)]),
        job([[8, 7, 9, 0, 1, 0, 17, 4], [8, 7, 9, 0, 1, 0, 16, 8],
             [8, 7, 9, 0, 1, 0, 16, 8]], [[8, 1, 0, 17, 6]]),
        job([[0, 0, 0, 0, 0, 0, 10**12, 10**9],
             [0, 0, 0, 1, 0, 3, 10**12 - 1, 10**9]],
            [[0, 0, 1, 10**12, 0], [0, 0, 1, 2, 10**9]]),
    ]
    for width in [1, 15, 16, 29]:
        runs = [[0, 1, 0, k, 5, left, right, 4] for k, (left, right) in
                enumerate([(width, width + 1), (width + 1, width + 2),
                           (2 * width + 2, 2 * width + 4)])]
        checks.append(job(runs, [[0, 5, 0, 3 * width + 4, 2],
                                 [0, 5, 1, 2 * width + 3, 6]]))
    for _ in range(7):
        rows = []
        for _ in range(18):
            a = rng.randrange(60)
            rows.append([rng.randrange(6), rng.randrange(5), rng.randrange(2),
                         rng.randrange(5), rng.randrange(2), a, rng.randrange(a + 1, 94),
                         rng.choice([0, 2, 3, 7, 7])])
        windows = [[rng.randrange(7), rng.randrange(2), rng.randrange(36),
                    rng.randrange(36, 100), rng.randrange(16)] for _ in range(9)]
        checks.append(job(rows, windows))
    return checks
"""
