"""Ladder shares block counters across the two bounds of each window."""

from src.encoding import ladder_sequence as original
from src.encoding import ladder_sequence_alk_direction as alk

__all__ = ["encode_sequence_at_most", "encode_sequence_at_least", "encode_sequence_range"]

def _extra_upper(blocks, clauses):
    """Append only NOT tail OR NOT R'[w-1,U]; never post prefix overflow."""
    for block in blocks[1:-1]:
        if block.prefix is None:
            raise RuntimeError("A middle block must have the original prefix counter")
        counter = block.prefix.counter_variables
        clauses.append([-block.variables[-1],
                        counter.not_r(counter.get_n(), counter.get_bound())])


def encode_sequence_at_most(variables, window_size, upper_bound,
                            first_auxiliary, clauses):
    """Encode the upper bound and add the redundant prefix-tail clause."""
    alk._validate_inputs(variables, window_size, first_auxiliary, "both")
    if len(variables) < window_size or not 0 < upper_bound < window_size:
        return original.encode_sequence_at_most(
            variables, window_size, upper_bound, first_auxiliary, clauses)
    pool = original._VariablePool(first_auxiliary)
    blocks = original._build_at_most_blocks(
        variables, window_size, upper_bound, pool, clauses)
    _extra_upper(blocks, clauses)
    for left, right in zip(blocks, blocks[1:]):
        original._glue_at_most(left, right, window_size, upper_bound, clauses)
    return pool.first_new_var()


def encode_sequence_at_least(variables, window_size, lower_bound,
                             first_auxiliary, clauses):
    """Encode the lower bound using both directions."""
    return alk.encode_sequence_at_least(
        variables, window_size, lower_bound, first_auxiliary, clauses,
        alk_direction="both")


def encode_sequence_range(variables, window_size, lower_bound, upper_bound,
                          first_auxiliary, clauses):
    """Share the counters and post both bounds on intermediate blocks."""
    alk._validate_inputs(variables, window_size, first_auxiliary, "both")
    if (len(variables) < window_size or lower_bound > upper_bound
            or upper_bound < 0 or lower_bound > window_size):
        return original.encode_sequence_range(
            variables, window_size, lower_bound, upper_bound, first_auxiliary, clauses)
    if lower_bound <= 0:
        return encode_sequence_at_most(
            variables, window_size, upper_bound, first_auxiliary, clauses)
    if upper_bound >= window_size:
        return encode_sequence_at_least(
            variables, window_size, lower_bound, first_auxiliary, clauses)
    pool = original._VariablePool(first_auxiliary)
    blocks = alk._build_blocks(
        variables, window_size, lower_bound, upper_bound, pool, clauses,
        with_upper=True, alk_direction="both")
    _extra_upper(blocks, clauses)
    for left, right in zip(blocks, blocks[1:]):
        original._glue_at_most(left, right, window_size, upper_bound, clauses)
        original._glue_at_least(left, right, window_size, lower_bound, clauses)
    return pool.first_new_var()
