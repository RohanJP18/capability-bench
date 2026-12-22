"""The public projection, including a priced example independent of private fixtures."""

TITLE = "Reconcile regional capacity invoices after supplier corrections"


def ticket(floor, late):
    if floor:
        rule = (
            "Our availability contract pays a shortfall rebate. The watermark is the "
            "**minimum** concurrent capacity, including idle minutes. The rebate in "
            "cents is `max(0, target - watermark) * blocks`."
        )
        example = "[[0,0,17,0,17,8],[64,0,1,8,9,4],[64,0,1,8,9,4]]"
        reasoning = (
            "At receipt 1 the shortfall lasts the full 17 minutes, costing two "
            "blocks of 4 cents. At receipt 2 only minute 8 has zero coverage. "
            "It costs one block of 4 cents."
        )
    else:
        rule = (
            "Our burst contract charges for excess capacity. The watermark is the "
            "**maximum** concurrent capacity, including idle minutes. The debit in "
            "cents is `max(0, watermark - target) * blocks`."
        )
        start = 9 if late else 0
        row = f"[64,4,16,{start},{start + 8},2]"
        example = f"[[0,0,17,0,17,0],{row},{row}]"
        reasoning = (
            "At receipt 1 there is no capacity yet. At receipt 2 the two 8-minute "
            "peaks are separated by one idle minute. They cost one block each at "
            "1 cent per block."
        )
    target = 4 if floor else 3
    return f"""# {TITLE}

Finance needs past quotes to be reproducible after the supplier feed backfills a
region. A corrected reservation can migrate to another pool. We have seen old
capacity stay on invoices, repeat quotes miss changes and a month-end export stall.
Repair the local batch worker. Replacing its in-memory index is in scope.

## Input

Each independent input line is a JSON object with two arrays. Both may be empty.
Supplier receipt times and UTC service minutes are **different clocks**.

* Each `bookings` row is
  `[received, revision, supplier, booking, pool, start, stop, units]`.
  It reserves `units` of capacity throughout service interval `[start, stop)`.
* Each `quotes` row is `[as_of, pool, left, right, target]`.
  Quote that pool across all suppliers for `[left, right)`. A quote may concern
  any service interval, including one in the future relative to receipt time.
* For a quote, use only rows with `received <= as_of`. For each **(supplier,
  booking)** across all pools, keep the lexicographically largest
  `(revision, received, input position)` among those rows. Position increases
  down the bookings array. At a given receipt time all changes are visible
  together. Both arrays may be unsorted. Duplicate rows are allowed.
* The winning row replaces that booking in full, including its pool and interval.
  Zero units cancel it. Such a winner still suppresses lower ranked updates.
  All other bookings add independently, including overlaps. An empty pool has
  capacity zero throughout the window.

## Invoice

Return a JSON array of rows in original quote order, one array per input line.
Each row contains exactly six JSON integers in this order.

1. Capacity-minutes, the sum of concurrent units over **all** window minutes.
2. The contract watermark within the window.
3. Total minutes at that watermark, across all episodes.
4. Start of the longest episode, breaking ties by **{"latest" if late else "earliest"}** start.
5. Its exclusive end.
6. The contract amount in cents.

An episode is a maximal continuous run at the watermark **inside the quote**.
Changes of contributing booking, endpoints and simultaneous changes do not
split it if aggregate capacity stays at the watermark. Clip to the window before
pricing. Each episode of duration d contributes `ceil(d / 15)` blocks. Add these
individually rounded counts to obtain `blocks`. {rule}
Even a zero amount requires the other five fields.

All inputs are nonnegative integers. Time fields are at most 10^12. Every
service interval and quote has positive length. Other values are at most 10^9.
Use exact arithmetic throughout. A request can have 40,000 bookings and
30,000 quotes, including many revisions and wide queries on one busy pool.
Avoid expanding service minutes, rescanning the portfolio per quote or
rebuilding a sorted calendar after each posting. Aim for near-linear space
and near-linear total work up to logarithmic factors.

## Example

Input

```json
{{"bookings":[[2,3,1,7,1,0,8,4],[2,1,1,8,1,9,17,4],[3,2,1,7,2,0,8,7]],"quotes":[[1,1,0,17,4],[2,1,0,17,{target}],[3,1,0,17,{target}]]}}
```

Output

```json
{example}
```

{reasoning} The late move to pool 2 has a lower revision and cannot
replace booking 7. The last quote is unchanged.
"""
