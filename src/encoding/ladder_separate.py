"""Ladder-Separate uses disjoint auxiliary variables for the two bounds."""

from .ladder import encode_sequence_at_least, encode_sequence_at_most


__all__ = ["encode_sequence_at_most", "encode_sequence_at_least", "encode_sequence_range"]


def encode_sequence_range(
	variables: list[int],
	window_size: int,
	lower_bound: int,
	upper_bound: int,
	first_auxiliary: int,
	clauses: list[list[int]],
	*,
	statistics=None,
	constraint: str = "range",
	nurse: int | None = None,
) -> int:
	"""Append AMK(X, U) AND ALK(X, L) on every complete sliding window.

	Signed literals, vacuous windows, impossible bounds and caller-owned ID
	allocation follow the existing standalone encoders. In particular, the
	two calls never restart allocation at the same auxiliary variable ID.
	No solver, file IO, counter-definition changes or literal complementation.
	"""
	start = len(clauses)
	next_id = encode_sequence_at_most(
		variables, window_size, upper_bound, first_auxiliary, clauses
	)
	if statistics is not None:
		statistics.record(f"{constraint}.AMK", clauses, start, first_auxiliary, next_id,
			nurse=nurse, parent=constraint)
	start = len(clauses)
	last_id = encode_sequence_at_least(
		variables, window_size, lower_bound, next_id, clauses
	)
	if statistics is not None:
		statistics.record(f"{constraint}.ALK", clauses, start, next_id, last_id,
			nurse=nurse, parent=constraint)
	return last_id
