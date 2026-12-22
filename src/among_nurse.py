"""Standalone SAT model for the amongNurse benchmark."""

from itertools import combinations

from .encoding.ladder_among import (
	encode_sequence_at_least,
	encode_sequence_at_most,
)
from .sat_solver import solve_all, solve_one


__all__ = ["build_among_nurse_ladder", "solve_one", "solve_all"]


# class_id: ((upper bound, window size), (lower bound, window size))
_CLASS_CONSTRAINTS = {
	1: ((6, 8), (22, 30)),
	2: ((6, 9), (20, 30)),
	3: ((7, 9), (22, 30)),
}


def _encode_binomial_range(
	variables: list[int],
	lower_bound: int,
	upper_bound: int,
	clauses: list[list[int]],
) -> None:
	"""Encode a small cardinality range directly with Binomial clauses."""
	# Keep the legacy order: at-least clauses before at-most clauses.
	for selected in combinations(
		variables,
		len(variables) - lower_bound + 1,
	):
		clauses.append(list(selected))

	for selected in combinations(variables, upper_bound + 1):
		clauses.append([-variable for variable in selected])


def build_among_nurse_ladder(
	horizon: int,
	class_id: int,
) -> tuple[list[int], list[list[int]], int]:
	"""
	Build the Ladder-Binomial CNF for one amongNurse instance.

	Returns ``(schedule_variables, clauses, first_new_variable)``.
	"""
	if horizon <= 0:
		raise ValueError("horizon must be positive")
	if class_id not in _CLASS_CONSTRAINTS:
		raise ValueError("class_id must be 1, 2, or 3")

	schedule_variables = list(range(1, horizon + 1))
	clauses: list[list[int]] = []

	# Calendar weeks are disjoint blocks 1--7, 8--14, ... .  A final
	# incomplete week receives no weekly lower or upper bound.
	for start in range(0, horizon - 6, 7):
		week = schedule_variables[start:start + 7]
		_encode_binomial_range(week, 4, 5, clauses)

	(upper_bound, upper_window), (lower_bound, lower_window) = (
		_CLASS_CONSTRAINTS[class_id]
	)
	first_new_variable = horizon + 1
	first_new_variable = encode_sequence_at_most(
		schedule_variables,
		upper_window,
		upper_bound,
		first_new_variable,
		clauses,
	)
	first_new_variable = encode_sequence_at_least(
		schedule_variables,
		lower_window,
		lower_bound,
		first_new_variable,
		clauses,
	)

	return schedule_variables, clauses, first_new_variable


def main(argv: list[str] | None = None, *, models=None) -> int:
	"""Run one amongNurse instance from the command line."""
	import sys
	import time

	if argv is None:
		argv = sys.argv[1:]
	accum_stats = "--accum-stats" in argv
	shared_widths = "--shared-widths" in argv
	if accum_stats or shared_widths:
		argv = [value for value in argv if value not in ("--accum-stats", "--shared-widths")]
	if len(argv) not in (5, 6):
		raise SystemExit(
			"Usage: python -m src.among_nurse "
			"H CLASS {one|all} SOLVER {public|direct} [SCHEDULE_PATH] [--accum-stats] [--shared-widths]"
		)

	horizon = int(argv[0])
	class_id = int(argv[1])
	mode = argv[2]
	solver_name = argv[3]
	api = argv[4]
	schedule_path = argv[5] if len(argv) == 6 else None

	if mode not in ("one", "all"):
		raise SystemExit("MODE must be 'one' or 'all'")
	if solver_name not in ("g421", "cadical195", "cadical300", "kissat", "kissat404"):
		raise SystemExit(
			"SOLVER must be g421, cadical195, cadical300, kissat, or kissat404"
		)
	if solver_name in ("kissat", "kissat404") and (mode != "one" or api != "direct"):
		raise SystemExit("Kissat requires one/direct; incremental AllSAT is unsupported")
	if api not in ("public", "direct"):
		raise SystemExit("API must be 'public' or 'direct'")
	if mode != "all" and schedule_path is not None:
		raise SystemExit("SCHEDULE_PATH is only valid in all mode")
	if accum_stats and (solver_name != "cadical195" or api != "direct"):
		raise SystemExit("--accum-stats requires cadical195/direct")
	if shared_widths and (solver_name not in ("cadical195", "cadical300", "g421", "kissat", "kissat404") or api != "direct"):
		raise SystemExit("--shared-widths requires a supported solver and the direct API")
	builder = models.build_among if models is not None else build_among_nurse_ladder
	if shared_widths:
		from .among_nurse_shared_widths import build_among_nurse_shared_widths

		builder = build_among_nurse_shared_widths

	started = time.perf_counter()
	variables, clauses, first_new_variable = builder(
		horizon,
		class_id,
	)
	if accum_stats:
		encoding_time_s = time.perf_counter() - started
		print(f'"encoding_time_s" : {encoding_time_s!r}', flush=True)
		print(f'"nvars" : {first_new_variable - 1}', flush=True)
		print(f'"nclauses" : {len(clauses)}', flush=True)
	if mode == "one":
		if accum_stats:
			measurements = {}
			schedule = solve_one(clauses, variables, solver_name, api, measurements=measurements)
		else:
			schedule = solve_one(clauses, variables, solver_name, api)
		solution_count = int(schedule is not None)
	else:
		schedule = None
		measurements = {} if accum_stats else None
		solution_count = solve_all(
			clauses,
			variables,
			solver_name,
			api,
			schedule_path,
			**({"measurements": measurements} if accum_stats else {}),
		)
	elapsed_ms = (time.perf_counter() - started) * 1000

	print(f'"time_ms" : {elapsed_ms:.3f}')
	print(f'"solns" : {solution_count}')
	print(
		'"schedule" : '
		+ (str(schedule).replace(" ", "") if schedule is not None else "null")
	)
	if not accum_stats:
		print(f'"nvars" : {first_new_variable - 1}')
		print(f'"nclauses" : {len(clauses)}')
	if accum_stats:
		from .sat_solver import print_one_measurements

		print_one_measurements(measurements)
	if mode == "all":
		print('"enumeration_complete" : true', flush=True)
	return 0


if __name__ == "__main__":
	raise SystemExit(main())
