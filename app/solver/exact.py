"""Exact TSP solver (Held-Karp dynamic programming).

O(2^n · n²): instant for the app's limit of 10 stops (~46k steps).
Used as a benchmark so the GA's result can be reported as a gap to the
true optimum.
"""

from app.core.routing import leg, tour_length


def solve_exact(matrix):
    """Return (order, length) of the shortest closed tour starting at node 0."""
    n = len(matrix)
    if n <= 2:
        return list(range(n)), tour_length(matrix, range(n))

    # best[(mask, j)] = (cost of path 0 → … → j visiting `mask`, previous node)
    best = {(1 << j, j): (leg(matrix, 0, j), 0) for j in range(1, n)}
    for mask in range(2, 1 << n, 2):          # even masks: node 0 never in mask
        for j in range(1, n):
            state = best.get((mask, j))
            if state is None:
                continue
            for k in range(1, n):
                if mask & (1 << k):
                    continue
                key  = (mask | (1 << k), k)
                cost = state[0] + leg(matrix, j, k)
                if key not in best or cost < best[key][0]:
                    best[key] = (cost, j)

    full = (1 << n) - 2
    last = min(range(1, n), key=lambda j: best[(full, j)][0] + leg(matrix, j, 0))
    length = best[(full, last)][0] + leg(matrix, last, 0)

    order, mask, j = [], full, last
    while j != 0:
        order.append(j)
        mask, j = mask ^ (1 << j), best[(mask, j)][1]
    return [0] + order[::-1], length
