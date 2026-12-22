"""Build and solve sequenceNurse-N with Ladder windows and CardEnc demand.

Reading instances and result IO stay separate from CNF construction/solving.
"""

from ..sequence_nurse import ladder as _single_nurse
from ..validate_sequence_nurse_n import validate_sequence_nurse_n_instance, validate_sequence_nurse_n_dimensions
from ..validate_sequence_nurse_n_shift_off import SCHEMA as SHIFT_OFF_SCHEMA, validate_sequence_nurse_n_shift_off_instance
from .cardinality import _CARD_ENCODINGS, encode_at_least_k


__all__ = ["build_sequence_nurse_n_ladder_base", "build_sequence_nurse_n_ladder",
	"build_sequence_nurse_n_ladder_shift_off", "solve_sequence_nurse_n_ladder"]


def _build_base_cnf(
	nurses: int,
	horizon: int,
) -> tuple[list[list[list[int]]], list[list[int]], list[list[int]], int]:
	"""Allocate all D/E/N/O/EN IDs, appending daily clauses to one shared CNF."""
	if type(nurses) is not int or nurses <= 0 or type(horizon) is not int or horizon <= 0:
		raise ValueError("nurses and horizon must be positive integers")
	shift_variables, en_variables, clauses = [], [], []
	first_new_variable = 1
	for _ in range(nurses):
		nurse_shifts, nurse_en = [], []
		for _ in range(horizon):
			nurse_shifts.append(list(range(first_new_variable, first_new_variable + 4)))
			nurse_en.append(first_new_variable + 4)
			first_new_variable += 5
		shift_variables.append(nurse_shifts)
		en_variables.append(nurse_en)
		_single_nurse._encode_en_links(nurse_shifts, nurse_en, clauses)
		_single_nurse._encode_exactly_one(nurse_shifts, clauses)
	return shift_variables, en_variables, clauses, first_new_variable


def solve_sequence_nurse_n_ladder(
	clauses: list[list[int]],
	shift_variables: list[list[list[int]]],
	solver_name: str = "g421",
	api: str = "public",
	*,
	measurements: dict | None = None,
) -> list[list[int]] | None:
	"""Solve the shared CNF once and return N rows of H shift codes, or None.

	Codes are D=0, E=1, N=2, O=3 in the instance's nurse/day order.
	Reuse the single-nurse solver's API selection, empty-clause handling and
	one-hot decoding. Flatten only day references, without copying clauses or
	solving separately for each nurse. No file IO or schedule validation here.
	"""
	if not shift_variables or not shift_variables[0]:
		raise ValueError("shift_variables must have non-empty shape N x H x 4")
	horizon = len(shift_variables[0])
	if any(len(nurse) != horizon or any(len(day) != 4 for day in nurse) for nurse in shift_variables):
		raise ValueError("shift_variables must have shape N x H x 4")
	days = [day for nurse in shift_variables for day in nurse]
	if measurements is None:
		schedule = _single_nurse.solve_sequence_nurse_ladder(clauses, days, solver_name, api)
	else:
		schedule = _single_nurse.solve_sequence_nurse_ladder(
			clauses, days, solver_name, api, measurements=measurements)
	if schedule is None:
		return None
	return [schedule[start:start + horizon] for start in range(0, len(schedule), horizon)]


def _encode_nurse_sequences(
	shift_variables: list[list[int]],
	en_variables: list[int],
	first_new_variable: int,
	clauses: list[list[int]],
) -> int:
	"""Reuse the seven single-nurse rules without building/remapping a CNF."""
	off = [day[3] for day in shift_variables]
	night = [day[2] for day in shift_variables]
	evening = [day[1] for day in shift_variables]
	_single_nurse._encode_work_at_most_six_per_seven_days(off, clauses)
	_single_nurse._encode_night_at_most_one_per_two_days(night, clauses)
	first_new_variable = _single_nurse._encode_off_at_least_four_per_fourteen_days(
		off, first_new_variable, clauses
	)
	first_new_variable = _single_nurse._encode_evening_between_four_and_eight_per_fourteen_days(
		evening, first_new_variable, clauses
	)
	first_new_variable = _single_nurse._encode_night_between_one_and_four_per_fourteen_days(
		night, first_new_variable, clauses
	)
	first_new_variable = _single_nurse._encode_en_between_two_and_four_per_seven_days(
		en_variables, first_new_variable, clauses
	)
	return _single_nurse._encode_work_at_least_twenty_per_twenty_eight_days(
		off, first_new_variable, clauses
	)


def _encode_hard_day_off(
	shift_variables: list[list[list[int]]],
	hard_day_off: list[list[int]],
	clauses: list[list[int]],
) -> None:
	"""Append one positive O unit clause for each supplied hard day-off date.

	shift_variables[nurse][day] is [D,E,N,O] with zero-based list indices;
	hard_day_off[nurse] contains sorted, distinct dates in 1..H from the
	instance. Exactly-one is added separately and excludes D/E/N on these dates.
	No auxiliary variables are allocated. Empty off lists are supported for
	boundary/ablation checks; quota validation belongs to the instance reader.
	No modulo-14 restriction or feasibility filtering is applied.
	"""
	if not shift_variables or not shift_variables[0]:
		raise ValueError("shift_variables must have non-empty shape N x H x 4")
	horizon = len(shift_variables[0])
	if any(len(nurse) != horizon or any(len(day) != 4 for day in nurse) for nurse in shift_variables):
		raise ValueError("shift_variables must have shape N x H x 4")
	variables = [variable for nurse in shift_variables for day in nurse for variable in day]
	if any(type(variable) is not int or variable <= 0 for variable in variables) or len(set(variables)) != len(variables):
		raise ValueError("shift variables must have distinct positive integer IDs")
	if not isinstance(hard_day_off, list) or len(hard_day_off) != len(shift_variables):
		raise ValueError("hard_day_off must contain one list per nurse")
	# Check all dates before appending, so malformed input leaves clauses intact.
	for days in hard_day_off:
		if not isinstance(days, list) or any(type(day) is not int or not 1 <= day <= horizon for day in days):
			raise ValueError("hard day-off dates must be integers in 1..H")
		if days != sorted(set(days)):
			raise ValueError("hard day-off dates must be sorted and distinct")
	for nurse, days in enumerate(hard_day_off):
		for day in days:
			clauses.append([shift_variables[nurse][day - 1][3]])


def _encode_hard_shift_off(shift_variables, hard_shift_off, clauses) -> None:
	"""Append one negative unit per supplied D/E/N exclusion; no auxiliaries."""
	if not shift_variables or not shift_variables[0]:
		raise ValueError("shift_variables must have non-empty shape N x H x 4")
	horizon = len(shift_variables[0])
	if any(len(nurse) != horizon or any(len(day) != 4 for day in nurse) for nurse in shift_variables):
		raise ValueError("shift_variables must have shape N x H x 4")
	variables = [var for nurse in shift_variables for day in nurse for var in day]
	if any(type(var) is not int or var <= 0 for var in variables) or len(set(variables)) != len(variables):
		raise ValueError("shift variables must have distinct positive integer IDs")
	if not isinstance(hard_shift_off, list) or len(hard_shift_off) != len(shift_variables):
		raise ValueError("hard_shift_off must contain one list per nurse")
	shifts = {"D": 0, "E": 1, "N": 2}
	for row in hard_shift_off:
		if not isinstance(row, list):
			raise ValueError("hard_shift_off requires a list per nurse")
		days = []
		for item in row:
			if not isinstance(item, dict) or set(item) != {"day", "shift"}:
				raise ValueError("hard_shift_off entries require day and shift")
			if type(item["day"]) is not int or not 1 <= item["day"] <= horizon or item["shift"] not in ("D", "E", "N"):
				raise ValueError("hard_shift_off requires a date in 1..H and D/E/N")
			days.append(item["day"])
		if days != sorted(set(days)):
			raise ValueError("hard_shift_off dates must be sorted and distinct")
	for nurse, row in enumerate(hard_shift_off):
		for item in row:
			clauses.append([-shift_variables[nurse][item["day"] - 1][shifts[item["shift"]]]])


def _encode_demand(
	shift_variables: list[list[list[int]]],
	demand: list[dict[str, int]],
	first_new_variable: int,
	clauses: list[list[int]],
	*,
	demand_encoding: str = "seqcounter",
) -> int:
	"""Append every day/shift minimum and return the next free auxiliary ID.

	shift_variables[nurse][day] is [D,E,N,O]; demand[day] has D/E/N keys.
	Both list indices are zero-based, as supplied by the future N builder.
	Bound values come from demand without recomputing rates or changing data.
	Demand uses CardEnc.seqcounter by default, independently of Ladder's
	Sequence encoding. The explicit override supports later approved ablation.
	This helper only appends clauses: no exactly-one/Sequence/off or solve.
	"""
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
	for requested in demand:
		if not isinstance(requested, dict) or set(requested) != {"D", "E", "N"}:
			raise ValueError("demand requires D/E/N only for each day")
		if any(type(bound) is not int or bound < 0 for bound in requested.values()):
			raise ValueError("demand bounds must be non-negative integers")

	for day, requested in enumerate(demand):
		for shift, name in enumerate(("D", "E", "N")):
			lits = [nurse[day][shift] for nurse in shift_variables]
			first_new_variable = encode_at_least_k(
				lits, requested[name], first_new_variable, clauses,
				card_encoding=demand_encoding,
			)
	return first_new_variable


def build_sequence_nurse_n_ladder_base(nurses: int, horizon: int):
	"""Build daily assignment and seven Sequence rules in one N-nurse CNF."""
	validate_sequence_nurse_n_dimensions(nurses, horizon)
	shift_variables, en_variables, clauses, first_new_variable = _build_base_cnf(
		nurses, horizon
	)
	for nurse_shifts, nurse_en in zip(shift_variables, en_variables):
		first_new_variable = _encode_nurse_sequences(
			nurse_shifts, nurse_en, first_new_variable, clauses
		)
	return shift_variables, en_variables, clauses, first_new_variable


def build_sequence_nurse_n_ladder(
	instance: dict,
	*,
	demand_encoding: str = "seqcounter",
) -> tuple[list[list[list[int]]], list[list[int]], list[list[int]], int]:
	"""Build the complete N-nurse CNF once from an already loaded instance.

	Return (shift_variables, en_variables, clauses, first_new_variable).
	shift_variables[nurse][day] contains [D,E,N,O]; en_variables[nurse][day]
	is equivalent to E or N. List indices are zero-based; instance off dates
	remain 1-based and are converted only when their clauses are appended.

	All original variable IDs are allocated before any counter auxiliaries.
	Each nurse's seven full-window rules, supplied hard day-off and daily
	D/E/N minimum demand are appended to the same clauses list.
	Demand defaults to CardEnc.seqcounter independently of Ladder windows.
	The complete SAT size is first_new_variable-1 variables and len(clauses)
	clauses. No solver, file IO or feasibility filtering is performed.
	"""
	validate_sequence_nurse_n_instance(instance)
	if demand_encoding not in _CARD_ENCODINGS:
		raise ValueError(f"demand_encoding must be one of {tuple(_CARD_ENCODINGS)}")
	shift_variables, en_variables, clauses, first_new_variable = build_sequence_nurse_n_ladder_base(
		instance["nurses"], instance["days"]
	)
	_encode_hard_day_off(shift_variables, instance["hard_day_off"], clauses)
	first_new_variable = _encode_demand(
		shift_variables, instance["demand"], first_new_variable, clauses,
		demand_encoding=demand_encoding,
	)
	return shift_variables, en_variables, clauses, first_new_variable


def build_sequence_nurse_n_ladder_shift_off(instance: dict):
	"""Append enabled shift-off and seqcounter demand to one Ladder base CNF."""
	validate_sequence_nurse_n_shift_off_instance(instance)
	shifts, en, clauses, next_id = build_sequence_nurse_n_ladder_base(instance["nurses"], instance["days"])
	if instance["shift_off_enabled"]:
		_encode_hard_shift_off(shifts, instance["hard_shift_off"], clauses)
	if instance["demand_enabled"]:
		next_id = _encode_demand(shifts, instance["demand"], next_id, clauses, demand_encoding="seqcounter")
	return shifts, en, clauses, next_id


def _build_ladder_instance(instance: dict):
	if instance.get("schema") == SHIFT_OFF_SCHEMA:
		return build_sequence_nurse_n_ladder_shift_off(instance)
	return build_sequence_nurse_n_ladder(instance)


def _main(argv, instance_builder, base_builder, solve_method, description, *, card_encoding=False, instance_loader=None, supports_stats=False):
	"""Shared SAT CLI; construction and one solve stay inside the method timer."""
	import argparse
	import time
	from .instance import add_input_arguments, read_cli_input

	parser = argparse.ArgumentParser(description=description)
	add_input_arguments(parser)
	parser.add_argument("solver", nargs="?", choices=("g421", "cadical195", "cadical300", "kissat", "kissat404"), default="g421")
	parser.add_argument("api", nargs="?", choices=("public", "direct"), default="public")
	parser.add_argument("--accum-stats", action="store_true", help="final counters and CNF/solve wall times")
	if card_encoding:
		parser.add_argument("card_encoding", nargs="?", choices=tuple(_CARD_ENCODINGS), default="seqcounter")
	args = parser.parse_args(argv)
	if args.solver in ("kissat", "kissat404") and args.api != "direct":
		parser.error("Sequence-N Kissat requires the direct API")
	if args.accum_stats and (not supports_stats or args.solver != "cadical195" or args.api != "direct"):
		parser.error("--accum-stats requires a supported Sequence-N encoding with cadical195/direct")
	started = time.perf_counter()
	try:
		instance, nurses, horizon = read_cli_input(args, instance_loader=instance_loader)
		encoding = (args.card_encoding,) if card_encoding else ()
		if args.accum_stats:
			encoding_started = time.perf_counter()
		if instance is None:
			shifts, _, clauses, next_id = base_builder(nurses, horizon, *encoding)
		else:
			shifts, _, clauses, next_id = instance_builder(instance, *encoding)
		if args.accum_stats:
			encoding_time_s = time.perf_counter() - encoding_started
	except (OSError, ValueError) as error:
		parser.error(str(error))
	print(f'"nvars" : {next_id - 1}', flush=True)
	print(f'"nclauses" : {len(clauses)}', flush=True)
	if args.accum_stats:
		print(f'"encoding_time_s" : {encoding_time_s!r}', flush=True)
		measurements = {}
		schedule = solve_method(clauses, shifts, args.solver, args.api, measurements=measurements)
	else:
		schedule = solve_method(clauses, shifts, args.solver, args.api)
	print(f'"time_ms" : {(time.perf_counter() - started) * 1000:.3f}')
	print(f'"solns" : {int(schedule is not None)}')
	print('"schedule" : ' + (str(schedule).replace(" ", "") if schedule is not None else "null"))
	if args.accum_stats:
		from ..sat_solver import print_one_measurements

		print_one_measurements(measurements)
	return 0


def main(argv: list[str] | None = None) -> int:
	from .shift_off_instance import load_sequence_nurse_n_instance_auto
	return _main(argv, _build_ladder_instance, build_sequence_nurse_n_ladder_base,
		solve_sequence_nurse_n_ladder, __doc__, instance_loader=load_sequence_nurse_n_instance_auto, supports_stats=True)


if __name__ == "__main__":
	raise SystemExit(main())
