"""Route length helpers shared by the baseline, the GA and the exact solver."""

# OSRM returns None for unreachable pairs; treat them as 1,000,000 km.
UNREACHABLE = 1_000_000_000


def leg(matrix, i, j):
    value = matrix[i][j]
    return UNREACHABLE if value is None else value


def tour_length(matrix, order):
    """Length of a closed tour visiting `order` and returning to order[0]."""
    order = list(order)
    return sum(leg(matrix, a, b) for a, b in zip(order, order[1:] + order[:1]))
