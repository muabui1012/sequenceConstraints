"""PBLib BDD CNF and one-solution solving for sequenceNurse-1.

Includes the daily base and all seven full sliding-window constraints.
Uses AMK_BDD and encode_both for ranges, matching the legacy PBLib path.
"""

from itertools import combinations

from pypblib import pblib

from ..sat_solver import solve_one as _solve_one


__all__ = ["build_sequence_nurse_pblib", "solve_sequence_nurse_pblib"]


def _encode_en_links(
	shift_variables: list[list[int]],
	en_variables: list[int],
	clauses: list[list[int]],
) -> None:
	"""Append EN <=> (E or N) for each day."""
	for day_variables, en in zip(shift_variables, en_variables):
		e, n = day_variables[1:3]
		clauses.append([-e, en])
		clauses.append([-n, en])
		clauses.append([e, n, -en])


def _encode_exactly_one(
	shift_variables: list[list[int]],
	clauses: list[list[int]],
) -> None:
	"""Append Binomial exactly-one D/E/N/O clauses for each day."""
	for day_variables in shift_variables:
		# At-least-one, then pairwise at-most-one, as in legacy.
		clauses.append(list(day_variables))
		for first, second in combinations(day_variables, 2):
			clauses.append([-first, -second])


def _encode_work_at_most_six_per_seven_days(
	off_variables: list[int],
	clauses: list[list[int]],
) -> None:
	"""Append one clause requiring an O in every full 7-day window."""
	# The last window ends at the horizon; there is no wraparound.
	for start in range(len(off_variables) - 6):
		clauses.append(off_variables[start:start + 7])


def _encode_night_at_most_one_per_two_days(
	night_variables: list[int],
	clauses: list[list[int]],
) -> None:
	"""Append one Binomial clause forbidding two consecutive night shifts."""
	for start in range(len(night_variables) - 1):
		clauses.append([-night_variables[start], -night_variables[start + 1]])


def _encode_pblib_windows(
	variables: list[int],
	window_size: int,
	lower_bound: int | None,
	upper_bound: int | None,
	first_new_variable: int,
	encoder: pblib.Pb2cnf,
	clauses: list[list[int]],
) -> int:
	"""Append library encodings directly to clauses for each full window."""
	weights = [1] * window_size
	for start in range(len(variables) - window_size + 1):
		window = variables[start:start + window_size]
		if lower_bound is not None and upper_bound is not None:
			# PBLib takes the upper bound before the lower bound.
			last_used_variable = encoder.encode_both(
				weights, window, upper_bound, lower_bound,
				clauses, first_new_variable,
			)
		elif lower_bound is not None:
			last_used_variable = encoder.encode_at_least_k(
				window, lower_bound, clauses, first_new_variable
			)
		else:
			last_used_variable = encoder.encode_at_most_k(
				window, upper_bound, clauses, first_new_variable
			)
		first_new_variable = last_used_variable + 1
	return first_new_variable


def _encode_off_at_least_four_per_fourteen_days(
	off_variables: list[int],
	first_new_variable: int,
	encoder: pblib.Pb2cnf,
	clauses: list[list[int]],
) -> int:
	"""Append O >= 4/14 and return the next free auxiliary ID."""
	return _encode_pblib_windows(
		off_variables, 14, 4, None, first_new_variable, encoder, clauses
	)


def _encode_evening_between_four_and_eight_per_fourteen_days(
	evening_variables: list[int],
	first_new_variable: int,
	encoder: pblib.Pb2cnf,
	clauses: list[list[int]],
) -> int:
	"""Append E in [4, 8]/14 and return the next free auxiliary ID."""
	return _encode_pblib_windows(
		evening_variables, 14, 4, 8, first_new_variable, encoder, clauses
	)


def _encode_night_between_one_and_four_per_fourteen_days(
	night_variables: list[int],
	first_new_variable: int,
	encoder: pblib.Pb2cnf,
	clauses: list[list[int]],
) -> int:
	"""Append N in [1, 4]/14 and return the next free auxiliary ID."""
	return _encode_pblib_windows(
		night_variables, 14, 1, 4, first_new_variable, encoder, clauses
	)


def _encode_en_between_two_and_four_per_seven_days(
	en_variables: list[int],
	first_new_variable: int,
	encoder: pblib.Pb2cnf,
	clauses: list[list[int]],
) -> int:
	"""Append (E or N) in [2, 4]/7 and return the next free auxiliary ID."""
	return _encode_pblib_windows(
		en_variables, 7, 2, 4, first_new_variable, encoder, clauses
	)


def _encode_work_at_least_twenty_per_twenty_eight_days(
	off_variables: list[int],
	first_new_variable: int,
	encoder: pblib.Pb2cnf,
	clauses: list[list[int]],
) -> int:
	"""Append work >= 20/28 as O <= 8/28, as in the legacy PBLib path."""
	return _encode_pblib_windows(
		off_variables, 28, None, 8, first_new_variable, encoder, clauses
	)


def _build_base_cnf(
	horizon: int,
) -> tuple[list[list[int]], list[int], list[list[int]], int]:
	"""Allocate variables and encode daily constraints for one nurse.

	Returns ``(shift_variables, en_variables, clauses, first_new_variable)``.
	``shift_variables[day]`` contains the SAT variables ``[D, E, N, O]``;
	``en_variables[day]`` is equivalent to ``E or N`` on that day.
	The EN variables are derived variables, not additional shift choices.
	No Sequence window constraints are included in this base CNF.
	"""
	if horizon <= 0:
		raise ValueError("horizon must be positive")

	shift_variables: list[list[int]] = []
	en_variables: list[int] = []
	clauses: list[list[int]] = []
	first_new_variable = 1

	# Preserve the legacy allocation: D, E, N, O, EN for each day.
	for _ in range(horizon):
		shift_variables.append(
			list(range(first_new_variable, first_new_variable + 4))
		)
		en_variables.append(first_new_variable + 4)
		first_new_variable += 5

	# Preserve the legacy clause order: EN links before exactly-one.
	_encode_en_links(shift_variables, en_variables, clauses)
	_encode_exactly_one(shift_variables, clauses)

	return shift_variables, en_variables, clauses, first_new_variable


def build_sequence_nurse_pblib(
	horizon: int,
) -> tuple[list[list[int]], list[int], list[list[int]], int]:
	"""Build the complete sequenceNurse-1 CNF using native PBLib.

	Returns (shift_variables, en_variables, clauses, first_new_variable).
	All bounds use the legacy AMK_BDD configuration; ranges use encode_both.
	"""
	shift_variables, en_variables, clauses, first_new_variable = _build_base_cnf(
		horizon
	)
	off_variables = [day[3] for day in shift_variables]
	_encode_work_at_most_six_per_seven_days(off_variables, clauses)
	night_variables = [day[2] for day in shift_variables]
	_encode_night_at_most_one_per_two_days(night_variables, clauses)

	config = pblib.PBConfig()
	config.set_AMK_Encoder(pblib.AMK_BDD)
	encoder = pblib.Pb2cnf(config)
	first_new_variable = _encode_off_at_least_four_per_fourteen_days(
		off_variables, first_new_variable, encoder, clauses
	)
	evening_variables = [day[1] for day in shift_variables]
	first_new_variable = _encode_evening_between_four_and_eight_per_fourteen_days(
		evening_variables, first_new_variable, encoder, clauses
	)
	first_new_variable = _encode_night_between_one_and_four_per_fourteen_days(
		night_variables, first_new_variable, encoder, clauses
	)
	first_new_variable = _encode_en_between_two_and_four_per_seven_days(
		en_variables, first_new_variable, encoder, clauses
	)
	first_new_variable = _encode_work_at_least_twenty_per_twenty_eight_days(
		off_variables, first_new_variable, encoder, clauses
	)
	return shift_variables, en_variables, clauses, first_new_variable


def solve_sequence_nurse_pblib(
	clauses: list[list[int]],
	shift_variables: list[list[int]],
	solver_name: str = "g421",
	api: str = "public",
	*,
	measurements: dict | None = None,
) -> list[int] | None:
	"""Solve a built CNF; return D=0/E=1/N=2/O=3 per day, or None for UNSAT."""
	if solver_name not in ("g421", "cadical195", "cadical300"):
		raise ValueError("solver_name must be 'g421', 'cadical195', or 'cadical300'")
	if api not in ("public", "direct"):
		raise ValueError("api must be 'public' or 'direct'")
	if measurements is not None and (solver_name != "cadical195" or api != "direct"):
		raise ValueError("OneSAT measurements require CaDiCaL195/direct")
	# An empty clause is UNSAT; some PySAT CaDiCaL bootstrappers reject it.
	if any(not clause for clause in clauses):
		if measurements is not None:
			measurements.update(solving_time_s=0.0, solver_accum_stats=None,
				accum_stats_status="not_started_empty_clause")
		return None
	projection = [variable for day in shift_variables for variable in day]
	if measurements is None:
		assignment = _solve_one(clauses, projection, solver_name, api)
	else:
		assignment = _solve_one(clauses, projection, solver_name, api, measurements=measurements)
	if assignment is None:
		return None
	schedule = []
	for start in range(0, len(assignment), 4):
		day_assignment = assignment[start:start + 4]
		if sum(day_assignment) != 1:
			raise RuntimeError("solver model must choose exactly one D/E/N/O per day")
		schedule.append(day_assignment.index(1))
	return schedule


def main(argv: list[str] | None = None) -> int:
	"""Run sequenceNurse-1 by H, or sequenceNurse-N with --instance PATH.

	time_ms includes instance reading (N), CNF construction and solving.
	Independent schedule validation belongs to the caller/runner.
	"""
	import argparse
	import time

	parser = argparse.ArgumentParser(
		usage="python -m src.sequence_nurse.pblib "
		"(H | --instance PATH) [SOLVER [public|direct]]",
		description="Find one nurse schedule (defaults: g421 public).",
	)
	parser.add_argument("--instance", metavar="PATH", help="sequenceNurse-N JSON instance")
	parser.add_argument("--accum-stats", action="store_true", help="Sequence-N: final counters and CNF/solve wall times")
	parser.add_argument("arguments", nargs="*", metavar="H/SOLVER/API")
	args = parser.parse_args(argv)
	arguments = args.arguments
	if args.instance is None:
		if len(arguments) not in (1, 2, 3):
			parser.error("provide H [SOLVER [API]], or --instance PATH [SOLVER [API]]")
		try:
			horizon = int(arguments[0])
		except ValueError:
			parser.error("H must be a positive integer")
		if horizon <= 0:
			parser.error("H must be a positive integer")
		arguments = arguments[1:]
	elif len(arguments) > 2:
		parser.error("--instance takes [SOLVER [API]]; H is read from the file")
	solver_name = arguments[0] if arguments else "g421"
	api = arguments[1] if len(arguments) == 2 else "public"
	if solver_name not in ("g421", "cadical195", "cadical300", "kissat", "kissat404"):
		parser.error("SOLVER must be g421, cadical195, cadical300, kissat, or kissat404")
	if solver_name in ("kissat", "kissat404") and (args.instance is None or api != "direct"):
		parser.error("PBLib Kissat requires a Sequence-N --instance and the direct API")
	if api not in ("public", "direct"):
		parser.error("API must be 'public' or 'direct'")
	if args.accum_stats and (solver_name != "cadical195" or api != "direct"):
		parser.error("--accum-stats requires cadical195/direct")

	started = time.perf_counter()
	if args.instance is None:
		shift_variables, _, clauses, first_new_variable = build_sequence_nurse_pblib(horizon)
		if args.accum_stats:
			encoding_time_s = time.perf_counter() - started
		solve = solve_sequence_nurse_pblib
	else:
		from ..sequence_nurse_n.shift_off_instance import load_sequence_nurse_n_instance_auto
		from ..sequence_nurse_n.pblib import (
			_build_pblib_instance,
			solve_sequence_nurse_n_pblib,
		)

		try:
			instance = load_sequence_nurse_n_instance_auto(args.instance)
		except (OSError, ValueError) as error:
			parser.error(str(error))
		if args.accum_stats:
			encoding_started = time.perf_counter()
		shift_variables, _, clauses, first_new_variable = _build_pblib_instance(instance)
		if args.accum_stats:
			encoding_time_s = time.perf_counter() - encoding_started
		solve = solve_sequence_nurse_n_pblib
	# Flush build statistics before solving so a timeout retains CNF counts.
	print(f'"nvars" : {first_new_variable - 1}', flush=True)
	print(f'"nclauses" : {len(clauses)}', flush=True)
	if args.accum_stats:
		print(f'"encoding_time_s" : {encoding_time_s!r}', flush=True)
		measurements = {}
		schedule = solve(clauses, shift_variables, solver_name, api, measurements=measurements)
	else:
		schedule = solve(clauses, shift_variables, solver_name, api)
	elapsed_ms = (time.perf_counter() - started) * 1000
	print(f'"time_ms" : {elapsed_ms:.3f}')
	print(f'"solns" : {int(schedule is not None)}')
	print(
		'"schedule" : '
		+ (str(schedule).replace(" ", "") if schedule is not None else "null")
	)
	if args.accum_stats:
		from ..sat_solver import print_one_measurements

		print_one_measurements(measurements)
	return 0


if __name__ == "__main__":
	raise SystemExit(main())
