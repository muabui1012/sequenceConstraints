"""Experimental Sequence encoding with one global forward counter.

For every full window (a, b], assert L <= P_b - P_a <= U using existing
threshold rows with the same origin. The upper-bound connection follows
Artigues et al. (2014), Section 5.2, clause (6); the lower-bound connection
is the dual implication derived in prefix_difference. This is an adaptation
for two-sided windows without a prescribed exact global cardinality d.
It does not implement all the encodings or propagation guarantees in that
paper. Counter definitions may be ternary; only window clauses are binary
or unit. No claim about runtime follows from that clause-length property.

The counter does not reset at block boundaries. Its safe total upper bound
is floor(n/w)*U + min(n mod w, U): each complete aligned block is a window,
and the remaining suffix is contained in the final full window. This bound
is posted explicitly before omitted higher thresholds are treated as false.
Consequently the count depth can be much larger than the local window U.
This prototype does not prune rows using additional position-specific bounds
and does not complement lower-only constraints.

Only this standalone encoder and dedicated tests/counting tools use it.
Original Ladder, the block-forward prototype and official runners are kept
unchanged.
"""

from .ladder_sequence import _SequentialCounter, _VariablePool
from .prefix_difference import append_segment_range


__all__ = ["encode_sequence_range", "encode_sequence_at_most", "encode_sequence_at_least"]


def encode_sequence_range(
    variables: list[int],
    window_size: int,
    lower_bound: int,
    upper_bound: int,
    first_auxiliary: int,
    clauses: list[list[int]],
) -> int:
    """Append a Sequence CNF and return the next unused auxiliary ID.

    The input, signed-literal, allocation and vacuous-window contracts match
    ladder_sequence_forward. Existing clauses and inputs are not modified.
    """
    if window_size <= 0:
        raise ValueError("window_size must be positive")
    if any(variable == 0 for variable in variables):
        raise ValueError("variables must contain nonzero SAT literals")
    if len({abs(variable) for variable in variables}) != len(variables):
        raise ValueError("variables must not contain duplicate SAT variable IDs")
    if first_auxiliary <= max((abs(variable) for variable in variables), default=0):
        raise ValueError("first_auxiliary must exceed every input variable ID")
    n = len(variables)
    if n < window_size:
        return first_auxiliary
    if lower_bound > upper_bound or upper_bound < 0 or lower_bound > window_size:
        clauses.append([])
        return first_auxiliary

    lower_bound = max(0, lower_bound)
    upper_bound = min(window_size, upper_bound)
    if lower_bound == 0 and upper_bound == window_size:
        return first_auxiliary
    if upper_bound == 0:
        clauses.extend([[-variable] for variable in variables])
        return first_auxiliary
    if lower_bound == window_size:
        clauses.extend([[variable] for variable in variables])
        return first_auxiliary

    complete_blocks, remainder = divmod(n, window_size)
    total_upper = complete_blocks * upper_bound + min(remainder, upper_bound)
    pool = _VariablePool(first_auxiliary)
    counter = _SequentialCounter()
    counter.build(variables, total_upper, pool, clauses)
    counter.require_at_most(clauses)

    for start in range(n - window_size + 1):
        append_segment_range(counter.counter_variables, start, start + window_size,
            lower_bound, upper_bound, clauses)
    return pool.first_new_var()


def encode_sequence_at_most(variables, window_size, upper_bound, first_auxiliary, clauses):
    return encode_sequence_range(variables, window_size, 0, upper_bound, first_auxiliary, clauses)


def encode_sequence_at_least(variables, window_size, lower_bound, first_auxiliary, clauses):
    return encode_sequence_range(variables, window_size, lower_bound, window_size, first_auxiliary, clauses)
