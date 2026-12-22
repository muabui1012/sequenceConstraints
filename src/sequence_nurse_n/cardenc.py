"""Build and solve sequenceNurse-N using one CardEnc choice for windows/demand.

Reuse the single-nurse CardEnc window helpers and the N daily/day/shift-off helpers.
Append to one global CNF; instance reading and result IO belong to the caller.
"""

from ..sequence_nurse import cardenc as _single_nurse
from ..validate_sequence_nurse_n import validate_sequence_nurse_n_instance, validate_sequence_nurse_n_dimensions
from ..validate_sequence_nurse_n_shift_off import SCHEMA as SHIFT_OFF_SCHEMA, validate_sequence_nurse_n_shift_off_instance
from . import ladder as _nurse_n


__all__ = ["build_sequence_nurse_n_cardenc_base", "build_sequence_nurse_n_cardenc",
	"build_sequence_nurse_n_cardenc_shift_off", "solve_sequence_nurse_n_cardenc"]


def _encode_nurse_sequences(
	shift_variables: list[list[int]],
	en_variables: list[int],
	first_new_variable: int,
	encoding: int,
	clauses: list[list[int]],
) -> int:
	"""Append all seven CardEnc rules to the shared CNF, returning the next ID."""
	off = [day[3] for day in shift_variables]
	night = [day[2] for day in shift_variables]
	evening = [day[1] for day in shift_variables]
	_single_nurse._encode_work_at_most_six_per_seven_days(off, clauses)
	_single_nurse._encode_night_at_most_one_per_two_days(night, clauses)
	first_new_variable = _single_nurse._encode_off_at_least_four_per_fourteen_days(
		off, first_new_variable, encoding, clauses
	)
	first_new_variable = _single_nurse._encode_evening_between_four_and_eight_per_fourteen_days(
		evening, first_new_variable, encoding, clauses
	)
	first_new_variable = _single_nurse._encode_night_between_one_and_four_per_fourteen_days(
		night, first_new_variable, encoding, clauses
	)
	first_new_variable = _single_nurse._encode_en_between_two_and_four_per_seven_days(
		en_variables, first_new_variable, encoding, clauses
	)
	# Exactly-one makes work >= 20/28 equivalent to O <= 8/28.
	return _single_nurse._encode_work_at_least_twenty_per_twenty_eight_days(
		off, first_new_variable, encoding, clauses
	)


def build_sequence_nurse_n_cardenc_base(nurses: int, horizon: int, card_encoding: str = "seqcounter"):
	"""Build N independent rows with the selected CardEnc window encoding."""
	validate_sequence_nurse_n_dimensions(nurses, horizon)
	if card_encoding not in _single_nurse._CARD_ENCODINGS:
		raise ValueError(f"card_encoding must be one of {tuple(_single_nurse._CARD_ENCODINGS)}")
	encoding = _single_nurse._CARD_ENCODINGS[card_encoding]
	shift_variables, en_variables, clauses, first_new_variable = _nurse_n._build_base_cnf(
		nurses, horizon
	)
	for nurse_shifts, nurse_en in zip(shift_variables, en_variables):
		first_new_variable = _encode_nurse_sequences(
			nurse_shifts, nurse_en, first_new_variable, encoding, clauses
		)
	return shift_variables, en_variables, clauses, first_new_variable


def build_sequence_nurse_n_cardenc(
	instance: dict,
	card_encoding: str = "seqcounter",
) -> tuple[list[list[list[int]]], list[list[int]], list[list[int]], int]:
	"""Build one global CNF; use the chosen encoding for Sequence and demand.

	Return (shift_variables, en_variables, clauses, first_new_variable).
	Allocate all D/E/N/O/EN IDs before auxiliaries. Reuse the seven CardEnc-1
	rules per nurse, then append supplied hard day-off and daily D/E/N minima.
	The six choices match CardEnc-1; no file IO or feasibility filtering here.
	"""
	validate_sequence_nurse_n_instance(instance)
	shift_variables, en_variables, clauses, first_new_variable = build_sequence_nurse_n_cardenc_base(
		instance["nurses"], instance["days"], card_encoding
	)
	_nurse_n._encode_hard_day_off(shift_variables, instance["hard_day_off"], clauses)
	first_new_variable = _nurse_n._encode_demand(
		shift_variables, instance["demand"], first_new_variable, clauses,
		demand_encoding=card_encoding,
	)
	return shift_variables, en_variables, clauses, first_new_variable


def build_sequence_nurse_n_cardenc_shift_off(instance: dict, card_encoding: str = "seqcounter"):
	"""Append enabled shift-off and demand to one CardEnc base CNF.

	Sequence and demand use the same selected CardEnc encoding. Shift-off
	adds negative shift units without auxiliaries; disabled constraints are skipped.
	Return (shift_variables, en_variables, clauses, first_new_variable).
	"""
	validate_sequence_nurse_n_shift_off_instance(instance)
	shifts, en, clauses, next_id = build_sequence_nurse_n_cardenc_base(
		instance["nurses"], instance["days"], card_encoding
	)
	if instance["shift_off_enabled"]:
		_nurse_n._encode_hard_shift_off(shifts, instance["hard_shift_off"], clauses)
	if instance["demand_enabled"]:
		next_id = _nurse_n._encode_demand(
			shifts, instance["demand"], next_id, clauses, demand_encoding=card_encoding
		)
	return shifts, en, clauses, next_id


def _build_cardenc_instance(instance: dict, card_encoding: str = "seqcounter"):
	if instance.get("schema") == SHIFT_OFF_SCHEMA:
		return build_sequence_nurse_n_cardenc_shift_off(instance, card_encoding)
	return build_sequence_nurse_n_cardenc(instance, card_encoding)


def solve_sequence_nurse_n_cardenc(
	clauses: list[list[int]],
	shift_variables: list[list[list[int]]],
	solver_name: str = "g421",
	api: str = "public",
) -> list[list[int]] | None:
	"""Solve once with the shared SAT decoder; return N x H D/E/N/O, or None."""
	return _nurse_n.solve_sequence_nurse_n_ladder(clauses, shift_variables, solver_name, api)


def main(argv: list[str] | None = None) -> int:
	from .shift_off_instance import load_sequence_nurse_n_instance_auto
	return _nurse_n._main(argv, _build_cardenc_instance, build_sequence_nurse_n_cardenc_base,
		solve_sequence_nurse_n_cardenc, __doc__, card_encoding=True, instance_loader=load_sequence_nurse_n_instance_auto)


if __name__ == "__main__":
	raise SystemExit(main())
