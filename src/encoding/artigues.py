"""Artigues et al. (2014), sections 5.1 and 5.2, with interval totals.

The inputs are signed SAT literals. Every cell s[i,j] is a real variable,
including row zero, column zero, j>i and the overflow column. No x[0]
occurs in the clauses. The lower-window implication is a nurse-model
extension. The fixed-demand GAC theorem is not assumed for this adaptation.
"""


def cardinality(xs, lower, upper, first, clauses):
    """Clauses 1-5. Return the row-major grid and the first unused ID."""
    stride = upper + 2
    stop = first + (len(xs) + 1) * stride
    grid = [list(range(start, start + stride)) for start in range(first, stop, stride)]
    add = clauses.append
    for i, x in enumerate(xs, 1):
        prev, curr = grid[i - 1], grid[i]
        for j in range(stride):
            add([-prev[j], curr[j]])               # 1
            add([x, -curr[j], prev[j]])            # 2
        for j in range(1, stride):
            add([-curr[j], prev[j - 1]])           # 3
            add([-x, -prev[j - 1], curr[j]])       # 4
    # 5. The remaining impossible cells follow from 1 and 3.
    clauses.extend([[grid[0][0]], [-grid[0][1]], [grid[-1][lower]], [-grid[-1][upper + 1]]])
    return grid, stop


class Encoder:
    def __init__(self, *, local_counters=False):
        self.local_counters = local_counters

    def encode_sequence_at_least(self, variables, window_size, lower_bound, first_auxiliary, clauses):
        # A lower-only rule becomes AMK on the complemented signed stream.
        return self.encode_sequence_at_most([-x for x in variables], window_size,
                                            window_size - lower_bound, first_auxiliary, clauses)

    def encode_sequence_at_most(self, variables, window_size, upper_bound, first_auxiliary, clauses):
        return self.encode_sequence_range(variables, window_size, 0, upper_bound, first_auxiliary, clauses)

    def encode_sequence_range(self, variables, window_size, lower_bound, upper_bound, first_auxiliary, clauses):
        n, w = len(variables), window_size
        ids = {abs(x) for x in variables}
        if w <= 0 or 0 in ids or len(ids) != n or first_auxiliary <= max(ids, default=0):
            raise ValueError("Invalid window, signed input stream or auxiliary ID range")
        if n < w:
            return first_auxiliary
        low, up = max(0, lower_bound), min(w, upper_bound)
        if low > up:
            clauses.append([])
            return first_auxiliary

        blocks, tail = divmod(n, w)
        total_low = blocks * low
        total_up = blocks * up + min(tail, up)
        grid, stop = cardinality(variables, total_low, total_up, first_auxiliary, clauses)
        add = clauses.append
        for i in range(w, n + 1):
            prev, curr = grid[i - w], grid[i]
            for j in range(up, total_up + 2):       # 6, inclusive of j=u
                add([-curr[j], prev[j - up]])
            if low:
                # The prefix ending at i-w contains at most total_up-up
                # truths by the upper windows, hence at most total_up-low.
                for j in range(total_up - low + 1):
                    add([-prev[j], curr[j + low]])
        if self.local_counters:
            # Optional SAT(3). One fresh C_A per window. On two-sided
            # ranges use the same local grid for both endpoints of [L,U].
            for i in range(w, n + 1):
                _, stop = cardinality(variables[i - w:i], low, up, stop, clauses)
        return stop
