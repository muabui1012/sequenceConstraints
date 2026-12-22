"""Standalone Gurobi model for the amongNurse benchmark."""

import sys
import time

import gurobipy as gp


_CLASS_CONSTRAINTS = {
	1: ((6, 8), (22, 30)),
	2: ((6, 9), (20, 30)),
	3: ((7, 9), (22, 30)),
}
_MAX_POOL_SOLUTIONS = 2_000_000_000


def build_among_nurse_gurobi(
	model: gp.Model,
	horizon: int,
	class_id: int,
) -> list[gp.Var]:
	"""Add the amongNurse variables and constraints to ``model``."""
	if horizon <= 0:
		raise ValueError("horizon must be positive")
	if class_id not in _CLASS_CONSTRAINTS:
		raise ValueError("class_id must be 1, 2, or 3")

	variables = model.addVars(horizon, vtype=gp.GRB.BINARY, name="x")

	# Calendar weeks are disjoint blocks 1--7, 8--14, ... .  A final
	# incomplete week receives no weekly lower or upper bound.
	for start in range(0, horizon - 6, 7):
		week = gp.quicksum(variables[day] for day in range(start, start + 7))
		model.addConstr(week >= 4)
		model.addConstr(week <= 5)

	(upper_bound, upper_window), (lower_bound, lower_window) = (
		_CLASS_CONSTRAINTS[class_id]
	)
	for start in range(horizon - upper_window + 1):
		model.addConstr(
			gp.quicksum(
				variables[day]
				for day in range(start, start + upper_window)
			)
			<= upper_bound
		)

	for start in range(horizon - lower_window + 1):
		model.addConstr(
			gp.quicksum(
				variables[day]
				for day in range(start, start + lower_window)
			)
			>= lower_bound
		)

	model.update()
	return [variables[day] for day in range(horizon)]


def solve_one(model: gp.Model) -> tuple[int, int]:
	"""Return ``(number_of_solutions, gurobi_status)`` for feasibility."""
	model.optimize()
	if model.Status == gp.GRB.OPTIMAL:
		return 1, model.Status
	if model.Status == gp.GRB.INFEASIBLE:
		return 0, model.Status
	raise RuntimeError(f"Gurobi stopped with status {model.Status}")


def solve_all(
	model: gp.Model,
	pool_limit: int = _MAX_POOL_SOLUTIONS,
) -> tuple[int, int, bool]:
	"""Enumerate schedules with Gurobi's systematic solution pool."""
	if pool_limit <= 0:
		raise ValueError("pool_limit must be positive")
	if pool_limit > _MAX_POOL_SOLUTIONS:
		raise ValueError(
			f"pool_limit must not exceed {_MAX_POOL_SOLUTIONS}"
		)

	model.Params.PoolSearchMode = 2
	# The total number of schedules is not assumed known in advance, so use
	# the maximum PoolSolutions value supported by Gurobi.
	model.Params.PoolSolutions = pool_limit
	model.optimize()

	if model.Status == gp.GRB.INFEASIBLE:
		return 0, model.Status, True
	if model.Status != gp.GRB.OPTIMAL:
		return model.SolCount, model.Status, False

	# Reaching the capacity does not prove complete enumeration, even if
	# the optimization status is optimal.  Known amongNurse counts are all
	# below the default limit, so treat equality conservatively as incomplete.
	return model.SolCount, model.Status, model.SolCount < pool_limit


def _write_pool_schedules(
	model: gp.Model,
	variables: list[gp.Var],
	schedule_path: str,
) -> None:
	with open(schedule_path, "w", encoding="utf-8", newline="\n") as output:
		for solution_number in range(model.SolCount):
			model.Params.SolutionNumber = solution_number
			output.write(
				"["
				+ ",".join(
					"1" if variable.Xn > 0.5 else "0"
					for variable in variables
				)
				+ "]\n"
			)


def run_among_nurse_gurobi(
	horizon: int,
	class_id: int,
	mode: str,
	pool_limit: int = _MAX_POOL_SOLUTIONS,
	schedule_path: str | None = None,
) -> dict:
	"""Build and solve one Gurobi amongNurse instance."""
	if mode not in ("one", "all"):
		raise ValueError("mode must be 'one' or 'all'")
	if mode != "all" and schedule_path is not None:
		raise ValueError("schedule_path is only valid in all mode")

	with gp.Env(empty=True) as environment:
		environment.setParam("OutputFlag", 0)
		environment.start()
		with gp.Model("amongNurse", env=environment) as model:
			variables = build_among_nurse_gurobi(
				model, horizon, class_id
			)
			if mode == "one":
				solutions, status = solve_one(model)
				enumeration_complete = None
			else:
				solutions, status, enumeration_complete = solve_all(
					model, pool_limit
				)
				if schedule_path is not None:
					_write_pool_schedules(
						model, variables, schedule_path
					)

			return {
				"solutions": solutions,
				"schedule": (
					[int(variable.X > 0.5) for variable in variables]
					if mode == "one" and solutions == 1
					else None
				),
				"mip_variables": model.NumVars,
				"mip_constraints": model.NumConstrs,
				"gurobi_status": status,
				"enumeration_complete": enumeration_complete,
			}


def main(argv: list[str] | None = None) -> int:
	if argv is None:
		argv = sys.argv[1:]
	if len(argv) not in (3, 4, 5):
		raise SystemExit(
			"Usage: python -m src.among_nurse_gurobi "
			"H CLASS {one|all} [POOL_LIMIT [SCHEDULE_PATH]]"
		)

	horizon = int(argv[0])
	class_id = int(argv[1])
	mode = argv[2]
	pool_limit = (
		int(argv[3]) if len(argv) == 4 else _MAX_POOL_SOLUTIONS
	)
	if len(argv) == 5:
		pool_limit = int(argv[3])
	schedule_path = argv[4] if len(argv) == 5 else None

	started = time.perf_counter()
	result = run_among_nurse_gurobi(
		horizon, class_id, mode, pool_limit, schedule_path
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
	# SAT encoding-size fields do not apply to this MIP model.
	print('"nvars" : null')
	print('"nclauses" : null')
	print(f'"mip_variables" : {result["mip_variables"]}')
	print(f'"mip_constraints" : {result["mip_constraints"]}')
	print(f'"gurobi_status" : {result["gurobi_status"]}')
	print(f'"gurobi_version" : {".".join(map(str, gp.gurobi.version()))}')
	print(f'"pool_limit" : {pool_limit if mode == "all" else 0}')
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
