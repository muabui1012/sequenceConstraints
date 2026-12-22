"""One forward sequential counter per block, including a shorter final block.

Inputs are nonzero signed SAT literals over distinct variables. Every full
window must satisfy L <= sum(window) <= U. Input validation and the next-ID
contract match ladder_sequence. No two-way encoder is used for any case.

Counter definitions are reused unchanged from ladder_sequence. For a cut q
between adjacent blocks, let T be the total of the full left block, A its
first-q sum, and B the first-q sum of the right block. The crossing window
has sum T - A + B. All three counts come from existing forward counter rows.
No reverse-counter variables or additional variables for subtraction exist.
Only q <= len(right block) yields a full window. Every full block receives
both bounds; a shorter final block receives only the upper bound. That bound
is implied by its inclusion in the last full window and nonnegative counts.

Bounds are normalized to 0 <= L <= U <= w after handling vacuous windows
and impossible bounds. For a lower-only constraint, the current construction
uses depth w and omits upper-bound glue; complement-based size optimization
is not performed. Trivial bounds use no counters.

Write T_t, A_a and B_b for the corresponding at-least threshold literals.
Given both block totals <= U, the upper bound is equivalent to

    AND (not T_t OR not B_b OR A_(t+b-U)),
        1 <= t <= U, 1 <= b <= min(q,U), t+b > U.

Indeed, T >= t and B >= b require A >= t+b-U. Conversely, a violating
assignment falsifies the clause with t=T and b=B.

For the lower bound, for every c in 1..L require

    (T-A >= c) OR (B >= L-c+1).

The first disjunct is equivalent to AND_a (not A_a OR T_(a+c)), where
0 <= a <= min(q,U). Distributing the second disjunct gives ternary clauses.
A_0 is true; thresholds above the count's length or U are false. The latter
uses the posted block upper bounds, not an assumption that truncated states
alone forbid overflow. Only constants, repeated literals and tautologies
inside a clause are simplified; duplicate clauses are not globally removed.
"""

from .ladder_sequence import _CounterVariables, _SequentialCounter, _VariablePool


__all__ = ["encode_sequence_range", "encode_sequence_at_most", "encode_sequence_at_least"]


def _threshold(counter: _CounterVariables, length: int, required: int) -> int | bool:
	"""Return an existing threshold literal, or a justified constant."""
	if required <= 0:
		return True
	if required > min(length, counter.get_bound()):
		return False
	return counter.r(length, required)


def _negate(literal: int | bool) -> int | bool:
	return not literal if isinstance(literal, bool) else -literal


def _append_clause(clauses: list[list[int]], *literals: int | bool) -> None:
	"""Append a clause without allocating any Tseitin variables."""
	clause = []
	seen = set()
	for literal in literals:
		if literal is True:
			return
		if literal is False:
			continue
		if -literal in seen:
			return
		if literal not in seen:
			seen.add(literal)
			clause.append(literal)
	clauses.append(clause)


def _glue(
	left: _CounterVariables,
	right: _CounterVariables,
	window_size: int,
	lower_bound: int,
	upper_bound: int,
	clauses: list[list[int]],
) -> None:
	for cut in range(1, min(window_size - 1, right.get_n()) + 1):
		# Every crossing window is left[cut:] followed by right[:cut].
		if upper_bound < window_size:
			for total_required in range(1, upper_bound + 1):
				for right_required in range(
					upper_bound - total_required + 1, min(cut, upper_bound) + 1
				):
					_append_clause(
						clauses,
						-left.r(window_size, total_required),
						-right.r(cut, right_required),
						_threshold(left, cut, total_required + right_required - upper_bound),
					)

		for suffix_required in range(1, lower_bound + 1):
			right_literal = _threshold(right, cut, lower_bound - suffix_required + 1)
			for prefix_required in range(min(cut, upper_bound) + 1):
				_append_clause(
					clauses,
					_negate(_threshold(left, cut, prefix_required)),
					_threshold(left, window_size, prefix_required + suffix_required),
					right_literal,
				)


def encode_sequence_range(
	variables: list[int],
	window_size: int,
	lower_bound: int,
	upper_bound: int,
	first_auxiliary: int,
	clauses: list[list[int]],
) -> int:
	"""Append the Sequence CNF and return the next unused auxiliary ID.

	Malformed input IDs, a nonpositive width, or allocation overlapping the
	input IDs raise ValueError before appending clauses. With no full window,
	the constraint is vacuously true, even when the bounds are contradictory.
	Existing clauses and the input list are preserved; only new clauses append.
	"""
	if window_size <= 0:
		raise ValueError("window_size must be positive")
	if any(variable == 0 for variable in variables):
		raise ValueError("variables must contain nonzero SAT literals")
	if len({abs(variable) for variable in variables}) != len(variables):
		raise ValueError("variables must not contain duplicate SAT variable IDs")
	if first_auxiliary <= max((abs(variable) for variable in variables), default=0):
		raise ValueError("first_auxiliary must exceed every input variable ID")
	if len(variables) < window_size:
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

	pool = _VariablePool(first_auxiliary)
	blocks = []
	for start in range(0, len(variables), window_size):
		block_variables = variables[start:start + window_size]
		counter = _SequentialCounter()
		counter.build(block_variables, upper_bound, pool, clauses)
		counter.require_at_most(clauses)
		if len(block_variables) == window_size and lower_bound > 0:
			counter.require_at_least(lower_bound, clauses)
		blocks.append(counter.counter_variables)

	for left, right in zip(blocks, blocks[1:]):
		_glue(left, right, window_size, lower_bound, upper_bound, clauses)

	return pool.first_new_var()


def encode_sequence_at_most(
	variables: list[int],
	window_size: int,
	upper_bound: int,
	first_auxiliary: int,
	clauses: list[list[int]],
) -> int:
	"""Encode the upper bound using only forward counters."""
	return encode_sequence_range(variables, window_size, 0, upper_bound, first_auxiliary, clauses)


def encode_sequence_at_least(
	variables: list[int],
	window_size: int,
	lower_bound: int,
	first_auxiliary: int,
	clauses: list[list[int]],
) -> int:
	"""Encode the lower bound using only forward counters."""
	return encode_sequence_range(variables, window_size, lower_bound, window_size, first_auxiliary, clauses)
