"""Standalone CPLEX-MIP model for the amongNurse benchmark."""

import sys
import time

import cplex
from docplex.mp.model import Model


_CLASS_CONSTRAINTS = {
	1: ((6, 8), (22, 30)),
	2: ((6, 9), (20, 30)),
	3: ((7, 9), (22, 30)),
}
_MAX_POPULATE_SOLUTIONS = 2_100_000_000


def build_among_nurse_cplex_mip(
	model: Model,
	horizon: int,
	class_id: int,
) -> list:
	"""Add the amongNurse variables and constraints to ``model``."""
	if horizon <= 0:
		raise ValueError("horizon must be positive")
	if class_id not in _CLASS_CONSTRAINTS:
		raise ValueError("class_id must be 1, 2, or 3")

	variables = model.binary_var_list(horizon, name="x")

	for start in range(0, horizon - 6, 7):
		week = model.sum(variables[start:start + 7])
		model.add_constraint(week >= 4)
		model.add_constraint(week <= 5)

	(upper_bound, upper_window), (lower_bound, lower_window) = (
		_CLASS_CONSTRAINTS[class_id]
	)
	for start in range(horizon - upper_window + 1):
		model.add_constraint(
			model.sum(variables[start:start + upper_window]) <= upper_bound
		)

	for start in range(horizon - lower_window + 1):
		model.add_constraint(
			model.sum(variables[start:start + lower_window]) >= lower_bound
		)

	return variables


def solve_one(model: Model, variables: list) -> tuple[int, int, list | None]:
	"""Return one feasible schedule and the CPLEX status code."""
	solution = model.solve(log_output=False)
	cpx = model.get_cplex()
	status = cpx.solution.get_status()
	if solution is None:
		if status == cpx.solution.status.MIP_infeasible:
			return 0, status, None
		raise RuntimeError(
			"CPLEX stopped without a solution: "
			+ cpx.solution.get_status_string(status)
		)
	return (
		1,
		status,
		[int(solution.get_value(variable) > 0.5) for variable in variables],
	)


def solve_all(
	model: Model,
	populate_limit: int = _MAX_POPULATE_SOLUTIONS,
) -> tuple[int, int, bool]:
	"""Enumerate schedules with the exhaustive CPLEX solution pool."""
	if populate_limit <= 0:
		raise ValueError("populate_limit must be positive")
	if populate_limit > _MAX_POPULATE_SOLUTIONS:
		raise ValueError(
			"populate_limit must not exceed "
			f"{_MAX_POPULATE_SOLUTIONS}"
		)

	cpx = model.get_cplex()
	# IBM exhaustive-pool recipe; every schedule has objective value zero.
	# https://www.ibm.com/docs/en/icos/22.1.2?topic=solutions-how-enumerate-all
	cpx.parameters.mip.pool.intensity.set(4)
	cpx.parameters.mip.pool.absgap.set(0.0)
	cpx.parameters.mip.limits.populate.set(populate_limit)
	cpx.populate_solution_pool()

	status = cpx.solution.get_status()
	solutions = cpx.solution.pool.get_num()
	# CPLEX 22.2 returns 101 for this feasibility model; 128/130 are rejected.
	complete = status in {
		cpx.solution.status.MIP_optimal,
		cpx.solution.status.optimal_populated,
		cpx.solution.status.MIP_infeasible,
	}
	return solutions, status, complete


def _write_pool_schedules(
	model: Model,
	variables: list,
	schedule_path: str,
) -> None:
	cpx = model.get_cplex()
	with open(schedule_path, "w", encoding="utf-8", newline="\n") as output:
		for solution_number in range(cpx.solution.pool.get_num()):
			values = cpx.solution.pool.get_values(solution_number)
			output.write(
				"["
				+ ",".join(
					"1" if values[variable.index] > 0.5 else "0"
					for variable in variables
				)
				+ "]\n"
			)


def run_among_nurse_cplex_mip(
	horizon: int,
	class_id: int,
	mode: str,
	populate_limit: int = _MAX_POPULATE_SOLUTIONS,
	schedule_path: str | None = None,
) -> dict:
	"""Build and solve one CPLEX-MIP amongNurse instance."""
	if mode not in ("one", "all"):
		raise ValueError("mode must be 'one' or 'all'")
	if mode != "all" and schedule_path is not None:
		raise ValueError("schedule_path is only valid in all mode")

	with Model(name="amongNurse") as model:
		variables = build_among_nurse_cplex_mip(
			model, horizon, class_id
		)
		if mode == "one":
			solutions, status, schedule = solve_one(model, variables)
			enumeration_complete = None
		else:
			solutions, status, enumeration_complete = solve_all(
				model, populate_limit
			)
			schedule = None
			if schedule_path is not None:
				_write_pool_schedules(
					model, variables, schedule_path
				)

		cpx = model.get_cplex()
		return {
			"solutions": solutions,
			"schedule": schedule,
			"mip_variables": cpx.variables.get_num(),
			"mip_constraints": cpx.linear_constraints.get_num(),
			"cplex_status": status,
			"cplex_version": cpx.get_version(),
			"enumeration_complete": enumeration_complete,
		}


def main(argv: list[str] | None = None) -> int:
	if argv is None:
		argv = sys.argv[1:]
	if len(argv) not in (3, 4, 5):
		raise SystemExit(
			"Usage: python -m src.among_nurse_cplex_mip "
			"H CLASS {one|all} [POPULATE_LIMIT [SCHEDULE_PATH]]"
		)

	horizon = int(argv[0])
	class_id = int(argv[1])
	mode = argv[2]
	populate_limit = (
		int(argv[3]) if len(argv) == 4 else _MAX_POPULATE_SOLUTIONS
	)
	if len(argv) == 5:
		populate_limit = int(argv[3])
	schedule_path = argv[4] if len(argv) == 5 else None

	started = time.perf_counter()
	result = run_among_nurse_cplex_mip(
		horizon, class_id, mode, populate_limit, schedule_path
	)
	elapsed_ms = (time.perf_counter() - started) * 1000

	print(f'"time_ms" : {elapsed_ms:.3f}')
	print(f'"solns" : {result["solutions"]}')
	print(
		'"schedule" : '
		+ (
			str(result["schedule"]).replace(" ", "")
			if result["schedule"] is not None
			else "null"
		)
	)
	print('"nvars" : null')
	print('"nclauses" : null')
	print(f'"mip_variables" : {result["mip_variables"]}')
	print(f'"mip_constraints" : {result["mip_constraints"]}')
	print(f'"cplex_status" : {result["cplex_status"]}')
	print(f'"cplex_version" : {result["cplex_version"]}')
	print(
		f'"populate_limit" : '
		f'{populate_limit if mode == "all" else 0}'
	)
	if mode == "all":
		print(
			'"enumeration_complete" : '
			+ str(result["enumeration_complete"]).lower()
		)
		return 0 if result["enumeration_complete"] else 2
	print('"enumeration_complete" : null')
	return 0


if __name__ == "__main__":
	raise SystemExit(main())
