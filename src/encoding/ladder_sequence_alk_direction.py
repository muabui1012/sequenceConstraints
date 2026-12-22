"""Isolated ALK-direction ablation for the original two-way Ladder.

Only the full-block lower bound of intermediate blocks changes. Counter
definitions, allocation order, AMK clauses, boundary blocks and crossing-window
glue are unchanged. No original module is patched or registered as a new method.

``suffix`` uses the original full suffix threshold R[w,L]. ``prefix_tail``
uses (R'[w-1,L] OR x_last) AND R'[w-1,L-1], omitting the second clause for L=1.
``both`` posts both representations. All variants allocate the same variables;
the prefix variant does NOT construct the missing full prefix row.

Returns the next free auxiliary ID, as in ladder_sequence. Clause and variable
counts are available from len(clauses) and the returned ID; existing
CNFStatistics.record() can account for any caller-owned constraint span.
"""

from . import ladder_sequence as original
from .ladder_sequence import (
    _Block,
    _SequentialCounter,
    _VariablePool,
    _glue_at_least,
    _glue_at_most,
)


__all__ = [
    "ALK_DIRECTIONS",
    "encode_sequence_at_most",
    "encode_sequence_at_least",
    "encode_sequence_range",
]

ALK_DIRECTIONS = ("suffix", "prefix_tail", "both")

# AMK is deliberately the original function, not another implementation.
encode_sequence_at_most = original.encode_sequence_at_most


def _validate_inputs(variables, window_size, first_auxiliary, alk_direction):
    """Keep the original signed-input contract; reject before adding clauses."""
    if alk_direction not in ALK_DIRECTIONS:
        raise ValueError(f"alk_direction must be one of {ALK_DIRECTIONS}")
    if window_size <= 0:
        raise ValueError("window_size must be positive")
    if any(variable == 0 for variable in variables):
        raise ValueError("variables must contain nonzero SAT literals")
    if len({abs(variable) for variable in variables}) != len(variables):
        raise ValueError("variables must not contain duplicate SAT variable IDs")
    if first_auxiliary <= max((abs(variable) for variable in variables), default=0):
        raise ValueError("first_auxiliary must be greater than every input variable")


def _require_middle_lower(block, lower_bound, clauses, alk_direction):
    """Choose the ALK representation without allocating any variable."""
    if block.suffix is None or block.prefix is None:
        raise RuntimeError("an intermediate block needs both counters")
    if alk_direction in ("suffix", "both"):
        block.suffix.require_at_least(lower_bound, clauses)
    if alk_direction in ("prefix_tail", "both"):
        block.prefix.require_at_least_with_tail(
            lower_bound, block.variables[-1], clauses
        )


def _build_blocks(
    variables, window_size, lower_bound, counter_depth, pool, clauses,
    *, with_upper, alk_direction,
):
    """Retain the two original ALK/range block layouts and clause order.

    The first block has a full suffix counter. The last has a full prefix
    counter, including when shorter than w. Intermediate blocks have a prefix
    of length w-1 followed by a full suffix. Only their final ALK posting varies.
    """
    blocks = [
        _Block(variables[start:start + window_size])
        for start in range(0, len(variables), window_size)
    ]
    for index, block in enumerate(blocks):
        if index == 0:
            block.suffix = _SequentialCounter()
            block.suffix.build(
                block.variables[::-1], counter_depth, pool, clauses
            )
            if len(block.variables) == window_size:
                if with_upper:
                    block.suffix.require_at_most(clauses)
                block.suffix.require_at_least(lower_bound, clauses)
        elif index == len(blocks) - 1:
            block.prefix = _SequentialCounter()
            block.prefix.build(block.variables, counter_depth, pool, clauses)
            if with_upper:
                block.prefix.require_at_most(clauses)
            if len(block.variables) == window_size:
                block.prefix.require_at_least(lower_bound, clauses)
        else:
            block.prefix = _SequentialCounter()
            block.prefix.build(
                block.variables[:-1], counter_depth, pool, clauses
            )
            block.suffix = _SequentialCounter()
            block.suffix.build(
                block.variables[::-1], counter_depth, pool, clauses
            )
            if with_upper:
                block.suffix.require_at_most(clauses)
            _require_middle_lower(block, lower_bound, clauses, alk_direction)
    return blocks


def _encode_nontrivial(
    variables, window_size, lower_bound, counter_depth, first_auxiliary,
    clauses, *, with_upper, alk_direction,
):
    pool = _VariablePool(first_auxiliary)
    blocks = _build_blocks(
        variables, window_size, lower_bound, counter_depth, pool, clauses,
        with_upper=with_upper, alk_direction=alk_direction,
    )
    for left, right in zip(blocks, blocks[1:]):
        if with_upper:
            _glue_at_most(left, right, window_size, counter_depth, clauses)
        _glue_at_least(left, right, window_size, lower_bound, clauses)
    return pool.first_new_var()


def encode_sequence_at_least(
    variables: list[int],
    window_size: int,
    lower_bound: int,
    first_auxiliary: int,
    clauses: list[list[int]],
    *,
    alk_direction: str = "suffix",
) -> int:
    """Encode standalone Sequence-ALK; change only intermediate block bounds."""
    _validate_inputs(variables, window_size, first_auxiliary, alk_direction)
    if len(variables) < window_size or not 0 < lower_bound < window_size:
        return original.encode_sequence_at_least(
            variables, window_size, lower_bound, first_auxiliary, clauses
        )
    return _encode_nontrivial(
        variables, window_size, lower_bound, lower_bound, first_auxiliary,
        clauses, with_upper=False, alk_direction=alk_direction,
    )


def encode_sequence_range(
    variables: list[int],
    window_size: int,
    lower_bound: int,
    upper_bound: int,
    first_auxiliary: int,
    clauses: list[list[int]],
    *,
    alk_direction: str = "suffix",
) -> int:
    """Encode shared AMK/ALK; preserve all non-ALK-middle construction choices."""
    _validate_inputs(variables, window_size, first_auxiliary, alk_direction)
    if (
        len(variables) < window_size
        or lower_bound > upper_bound
        or upper_bound < 0
        or lower_bound > window_size
        or lower_bound <= 0
    ):
        return original.encode_sequence_range(
            variables, window_size, lower_bound, upper_bound,
            first_auxiliary, clauses,
        )
    if upper_bound >= window_size:
        return encode_sequence_at_least(
            variables, window_size, lower_bound, first_auxiliary, clauses,
            alk_direction=alk_direction,
        )
    return _encode_nontrivial(
        variables, window_size, lower_bound, upper_bound, first_auxiliary,
        clauses, with_upper=True, alk_direction=alk_direction,
    )
