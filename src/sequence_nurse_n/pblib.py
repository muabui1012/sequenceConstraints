"""Build and solve sequenceNurse-N using PBLib AMK_BDD windows and demand.

Daily clauses and hard day/shift-off are shared with Ladder N. Sequence windows reuse
the single-nurse PBLib helpers; demand calls native PBLib, without CardEnc calls.
"""

from pypblib import pblib

from ..sequence_nurse import pblib as _single_nurse
from ..validate_sequence_nurse_n import validate_sequence_nurse_n_instance, validate_sequence_nurse_n_dimensions
from ..validate_sequence_nurse_n_shift_off import SCHEMA as SHIFT_OFF_SCHEMA, validate_sequence_nurse_n_shift_off_instance
from . import ladder as _nurse_n


__all__ = ["build_sequence_nurse_n_pblib_base", "build_sequence_nurse_n_pblib",
	"build_sequence_nurse_n_pblib_shift_off", "solve_sequence_nurse_n_pblib"]


def _encode_nurse_sequences(
	shift_variables: list[list[int]],
	en_variables: list[int],
	first_new_variable: int,
	encoder: pblib.Pb2cnf,
	clauses: list[list[int]],
) -> int:
	"""Append all seven PBLib rules to the shared CNF, returning the next ID."""
	off = [day[3] for day in shift_variables]
	night = [day[2] for day in shift_variables]
	evening = [day[1] for day in shift_variables]
	_single_nurse._encode_work_at_most_six_per_seven_days(off, clauses)
	_single_nurse._encode_night_at_most_one_per_two_days(night, clauses)
	first_new_variable = _single_nurse._encode_off_at_least_four_per_fourteen_days(
		off, first_new_variable, encoder, clauses
	)
	first_new_variable = _single_nurse._encode_evening_between_four_and_eight_per_fourteen_days(
		evening, first_new_variable, encoder, clauses
	)
	first_new_variable = _single_nurse._encode_night_between_one_and_four_per_fourteen_days(
		night, first_new_variable, encoder, clauses
	)
	first_new_variable = _single_nurse._encode_en_between_two_and_four_per_seven_days(
		en_variables, first_new_variable, encoder, clauses
	)
	# Exactly-one makes work >= 20/28 equivalent to O <= 8/28.
	return _single_nurse._encode_work_at_least_twenty_per_twenty_eight_days(
		off, first_new_variable, encoder, clauses
	)


def _encode_at_least_k(
	lits: list[int],
	k: int,
	first_new_variable: int,
	encoder: pblib.Pb2cnf,
	clauses: list[list[int]],
) -> int:
	"""Append sum(lits)>=k with native PBLib and keep auxiliary IDs increasing."""
	if type(k) is not int:
		raise ValueError("k must be an integer")
	if any(type(lit) is not int or lit == 0 for lit in lits):
		raise ValueError("lits must contain nonzero integer SAT literals")
	if len({abs(lit) for lit in lits}) != len(lits):
		raise ValueError("lits must not repeat SAT variable IDs")
	if type(first_new_variable) is not int or first_new_variable <= max((abs(lit) for lit in lits), default=0):
		raise ValueError("first_new_variable must exceed every input variable ID")
	if k <= 0:
		return first_new_variable
	if k > len(lits):
		clauses.append([])
		return first_new_variable
	last_used_variable = encoder.encode_at_least_k(lits, k, clauses, first_new_variable)
	return max(first_new_variable, last_used_variable + 1)


def _encode_demand(
	shift_variables: list[list[list[int]]],
	demand: list[dict[str, int]],
	first_new_variable: int,
	encoder: pblib.Pb2cnf,
	clauses: list[list[int]],
) -> int:
	"""Append each supplied D/E/N minimum using the same BDD encoder as windows."""
	if not shift_variables or not demand:
		raise ValueError("shift_variables and demand must be non-empty")
	horizon = len(demand)
	if any(len(nurse) != horizon or any(len(day) != 4 for day in nurse) for nurse in shift_variables):
		raise ValueError("shift_variables must have shape N x H x 4")
	variables = [variable for nurse in shift_variables for day in nurse for variable in day]
	if any(type(variable) is not int or variable <= 0 for variable in variables) or len(set(variables)) != len(variables):
		raise ValueError("shift variables must have distinct positive integer IDs")
	if type(first_new_variable) is not int or first_new_variable <= max(variables):
		raise ValueError("first_new_variable must exceed every shift variable ID")
	# Check every row before appending, leaving clauses intact on malformed data.
	for requested in demand:
		if not isinstance(requested, dict) or set(requested) != {"D", "E", "N"}:
			raise ValueError("demand requires D/E/N only for each day")
		if any(type(bound) is not int or bound < 0 for bound in requested.values()):
			raise ValueError("demand bounds must be non-negative integers")
	for day, requested in enumerate(demand):
		for shift, name in enumerate(("D", "E", "N")):
			lits = [nurse[day][shift] for nurse in shift_variables]
			first_new_variable = _encode_at_least_k(
				lits, requested[name], first_new_variable, encoder, clauses
			)
	return first_new_variable


def _build_sequence_nurse_n_pblib_base(nurses, horizon, encoder):
	validate_sequence_nurse_n_dimensions(nurses, horizon)
	shift_variables, en_variables, clauses, first_new_variable = _nurse_n._build_base_cnf(
		nurses, horizon
	)
	for nurse_shifts, nurse_en in zip(shift_variables, en_variables):
		first_new_variable = _encode_nurse_sequences(
			nurse_shifts, nurse_en, first_new_variable, encoder, clauses
		)
	return shift_variables, en_variables, clauses, first_new_variable


def build_sequence_nurse_n_pblib_base(nurses: int, horizon: int):
	"""Build the seven Sequence rules using AMK_BDD, without coverage."""
	validate_sequence_nurse_n_dimensions(nurses, horizon)
	config = pblib.PBConfig()
	config.set_AMK_Encoder(pblib.AMK_BDD)
	encoder = pblib.Pb2cnf(config)
	return _build_sequence_nurse_n_pblib_base(nurses, horizon, encoder)


def build_sequence_nurse_n_pblib(
	instance: dict,
) -> tuple[list[list[list[int]]], list[list[int]], list[list[int]], int]:
	"""Build one shared CNF from the loaded instance, without IO or solving.

	Return (shift_variables, en_variables, clauses, first_new_variable).
	Allocate all D/E/N/O/EN IDs before any auxiliaries. Append the seven rules
	per nurse, supplied hard day-off, and daily D/E/N demand to one clauses list.
	Use one AMK_BDD encoder for Sequence and demand, matching the PBLib-1
	window configuration; ranges use encode_both. Do not filter feasibility.
	"""
	validate_sequence_nurse_n_instance(instance)
	config = pblib.PBConfig()
	config.set_AMK_Encoder(pblib.AMK_BDD)
	encoder = pblib.Pb2cnf(config)
	shift_variables, en_variables, clauses, first_new_variable = _build_sequence_nurse_n_pblib_base(
		instance["nurses"], instance["days"], encoder
	)
	_nurse_n._encode_hard_day_off(shift_variables, instance["hard_day_off"], clauses)
	first_new_variable = _encode_demand(
		shift_variables, instance["demand"], first_new_variable, encoder, clauses
	)
	return shift_variables, en_variables, clauses, first_new_variable


def build_sequence_nurse_n_pblib_shift_off(instance: dict):
	"""Append enabled shift-off and BDD demand to one PBLib base CNF.

	Use the same AMK_BDD encoder for Sequence windows and demand. Shift-off
	adds negative shift units without auxiliaries; disabled constraints are skipped.
	Return (shift_variables, en_variables, clauses, first_new_variable).
	"""
	validate_sequence_nurse_n_shift_off_instance(instance)
	config = pblib.PBConfig()
	config.set_AMK_Encoder(pblib.AMK_BDD)
	encoder = pblib.Pb2cnf(config)
	shifts, en, clauses, next_id = _build_sequence_nurse_n_pblib_base(
		instance["nurses"], instance["days"], encoder
	)
	if instance["shift_off_enabled"]:
		_nurse_n._encode_hard_shift_off(shifts, instance["hard_shift_off"], clauses)
	if instance["demand_enabled"]:
		next_id = _encode_demand(shifts, instance["demand"], next_id, encoder, clauses)
	return shifts, en, clauses, next_id


def _build_pblib_instance(instance: dict):
	if instance.get("schema") == SHIFT_OFF_SCHEMA:
		return build_sequence_nurse_n_pblib_shift_off(instance)
	return build_sequence_nurse_n_pblib(instance)


def solve_sequence_nurse_n_pblib(
	clauses: list[list[int]],
	shift_variables: list[list[list[int]]],
	solver_name: str = "g421",
	api: str = "public",
	*,
	measurements: dict | None = None,
) -> list[list[int]] | None:
	"""Solve once with the shared SAT decoder; return N x H D/E/N/O, or None."""
	if measurements is None:
		return _nurse_n.solve_sequence_nurse_n_ladder(clauses, shift_variables, solver_name, api)
	return _nurse_n.solve_sequence_nurse_n_ladder(clauses, shift_variables, solver_name, api, measurements=measurements)


def main(argv: list[str] | None = None) -> int:
	from .shift_off_instance import load_sequence_nurse_n_instance_auto
	return _nurse_n._main(argv, _build_pblib_instance, build_sequence_nurse_n_pblib_base,
		solve_sequence_nurse_n_pblib, __doc__, instance_loader=load_sequence_nurse_n_instance_auto, supports_stats=True)


if __name__ == "__main__":
	raise SystemExit(main())
