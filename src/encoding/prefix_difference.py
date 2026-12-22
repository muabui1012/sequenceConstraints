"""Apply bounds to one segment using rows of the same forward counter.

This is an isolated check of the prefix-difference construction, not a new
Sequence encoder. With P_i = sum(x_1, ..., x_i), the segment after position
a through position b has sum P_b - P_a. Its upper-bound clauses have the
form not R[b,j] or R[a,j-U], following Artigues et al. (2014), Section 5.2,
clause (6). The lower-bound clauses below are the dual implication derived
here; they are not attributed to that paper.

The caller supplies exact threshold literals from one existing counter.
If its depth is less than its length, its total must already be constrained
to that depth: only then are omitted higher thresholds false. A full-depth
counter needs no extra restriction. No auxiliary variables are allocated.
The counter definitions themselves still contain ternary clauses.
"""

from .ladder_sequence import _CounterVariables
from .ladder_sequence_forward import _append_clause, _negate, _threshold


def append_segment_range(
    counter: _CounterVariables,
    prefix_length: int,
    end_length: int,
    lower_bound: int,
    upper_bound: int,
    clauses: list[list[int]],
) -> None:
    """Require L <= P_end - P_prefix <= U with clauses of length <= 2.

    Positions are prefix lengths, so (2, 6) selects x_3, ..., x_6.
    The two rows must refer to the same counter and counting origin.
    This asserts the segment bounds; it does not produce a Boolean literal
    representing a segment threshold for use in another constraint.
    """
    if not 0 <= prefix_length <= end_length <= counter.get_n():
        raise ValueError("require 0 <= prefix_length <= end_length <= counter length")

    length = end_length - prefix_length
    if lower_bound > upper_bound or upper_bound < 0 or lower_bound > length:
        clauses.append([])
        return

    lower_bound = max(0, lower_bound)
    upper_bound = min(length, upper_bound)

    if upper_bound < length:
        # P_end >= j implies P_prefix >= j-U.
        for required in range(upper_bound + 1, min(end_length, counter.get_bound()) + 1):
            _append_clause(
                clauses,
                _negate(_threshold(counter, end_length, required)),
                _threshold(counter, prefix_length, required - upper_bound),
            )

    if lower_bound > 0:
        # P_prefix >= j implies P_end >= j+L; j=0 gives the initial unit.
        for required in range(min(prefix_length, counter.get_bound()) + 1):
            _append_clause(
                clauses,
                _negate(_threshold(counter, prefix_length, required)),
                _threshold(counter, end_length, required + lower_bound),
            )
