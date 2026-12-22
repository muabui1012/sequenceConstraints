"""Standalone CPLEX-CP model for the amongNurse benchmark."""

import os
import sys
import time

from docplex.cp.model import CpoModel


_CLASS_CONSTRAINTS = {
	1: ((6, 8), (22, 30)),
	2: ((6, 9), (20, 30)),
	3: ((7, 9), (22, 30)),
}


def build_among_nurse_cplex_cp(
	model: CpoModel,
	horizon: int,
	class_id: int,
) -> list:
	"""Add the amongNurse variables and constraints to ``model``."""
	if horizon <= 0:
		raise ValueError("horizon must be positive")
	if class_id not in _CLASS_CONSTRAINTS:
		raise ValueError("class_id must be 1, 2, or 3")

	variables = [model.binary_var(name=f"x_{day}") for day in range(horizon)]

	# Calendar weeks are disjoint blocks 1--7, 8--14, ... .  A final
	# incomplete week receives no weekly lower or upper bound.
	for start in range(0, horizon - 6, 7):
		week = model.sum(variables[start:start + 7])
		model.add(week >= 4)
		model.add(week <= 5)

	(upper_bound, upper_window), (lower_bound, lower_window) = (
		_CLASS_CONSTRAINTS[class_id]
	)
	for start in range(horizon - upper_window + 1):
		model.add(
			model.sum(variables[start:start + upper_window])
			<= upper_bound
		)

	for start in range(horizon - lower_window + 1):
		model.add(
			model.sum(variables[start:start + lower_window])
			>= lower_bound
		)

	return variables


def _solver_arguments() -> dict:
	return {
		"execfile": os.environ.get("CPO_EXECUTABLE", "cpoptimizer"),
		"LogVerbosity": "Quiet",
	}


def _schedule(solution, variables: list) -> list[int]:
	return [int(solution.get_value(variable)) for variable in variables]


def _result_metadata(result) -> dict:
	infos = result.get_solver_infos()
	process_infos = result.get_process_infos()
	return {
		"cpo_solve_status": str(result.get_solve_status()),
		"cpo_search_status": str(result.get_search_status()),
		"cpo_stop_cause": str(result.get_stop_cause()),
		"cpo_version": process_infos.get("SolverVersion"),
		"effective_workers": infos.get("EffectiveWorkers"),
	}


def solve_one(model: CpoModel, variables: list) -> dict:
	"""Return one feasible schedule and the CP Optimizer status metadata."""
	result = model.solve(**_solver_arguments())
	metadata = _result_metadata(result)
	if result.is_solution():
		return {
			"solutions": 1,
			"schedule": _schedule(result, variables),
			**metadata,
		}
	if (
		metadata["cpo_solve_status"] == "Infeasible"
		and metadata["cpo_search_status"] == "SearchCompleted"
	):
		return {"solutions": 0, "schedule": None, **metadata}
	raise RuntimeError(
		"CP Optimizer stopped without proving feasibility or infeasibility: "
		f"solve={metadata['cpo_solve_status']}, "
		f"search={metadata['cpo_search_status']}, "
		f"cause={metadata['cpo_stop_cause']}"
	)


def solve_all(
	model: CpoModel,
	variables: list,
	schedule_path: str | None = None,
) -> dict:
	"""Enumerate all schedules with CP Optimizer's search iterator."""
	search = model.start_search(
		SearchType="Auto",
		**_solver_arguments(),
	)
	solutions = 0
	output = None
	try:
		if schedule_path is not None:
			output = open(
				schedule_path, "w", encoding="utf-8", newline="\n"
			)
		for solution in search:
			solutions += 1
			if output is not None:
				output.write(
					"["
					+ ",".join(
						str(value) for value in _schedule(solution, variables)
					)
					+ "]\n"
				)
		result = search.get_last_result()
		metadata = _result_metadata(result)
		metadata["cpo_version"] = search.get_solver_version()
	finally:
		if output is not None:
			output.close()
		search.end()

	complete = (
		metadata["cpo_search_status"] == "SearchCompleted"
		and metadata["cpo_stop_cause"] == "SearchHasNotBeenStopped"
	)
	return {
		"solutions": solutions,
		"schedule": None,
		"enumeration_complete": complete,
		**metadata,
	}


def run_among_nurse_cplex_cp(
	horizon: int,
	class_id: int,
	mode: str,
	schedule_path: str | None = None,
) -> dict:
	"""Build and solve one CPLEX-CP amongNurse instance."""
	if mode not in ("one", "all"):
		raise ValueError("mode must be 'one' or 'all'")
	if mode != "all" and schedule_path is not None:
		raise ValueError("schedule_path is only valid in all mode")

	model = CpoModel(name="amongNurse")
	variables = build_among_nurse_cplex_cp(model, horizon, class_id)
	if mode == "one":
		result = solve_one(model, variables)
		result["enumeration_complete"] = None
	else:
		result = solve_all(model, variables, schedule_path)

	(_, upper_window), (_, lower_window) = _CLASS_CONSTRAINTS[class_id]
	result["cp_variables"] = horizon
	result["cp_constraints"] = (
		2 * (horizon // 7)
		+ max(0, horizon - upper_window + 1)
		+ max(0, horizon - lower_window + 1)
	)
	return result


def main(argv: list[str] | None = None) -> int:
	if argv is None:
		argv = sys.argv[1:]
	if len(argv) not in (3, 4):
		raise SystemExit(
			"Usage: python -m src.among_nurse_cplex_cp "
			"H CLASS {one|all} [SCHEDULE_PATH]"
		)

	horizon = int(argv[0])
	class_id = int(argv[1])
	mode = argv[2]
	schedule_path = argv[3] if len(argv) == 4 else None

	started = time.perf_counter()
	result = run_among_nurse_cplex_cp(
		horizon, class_id, mode, schedule_path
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
	print(f'"cp_variables" : {result["cp_variables"]}')
	print(f'"cp_constraints" : {result["cp_constraints"]}')
	print(f'"cpo_solve_status" : {result["cpo_solve_status"]}')
	print(f'"cpo_search_status" : {result["cpo_search_status"]}')
	print(f'"cpo_stop_cause" : {result["cpo_stop_cause"]}')
	print(f'"cpo_version" : {result["cpo_version"]}')
	print(f'"effective_workers" : {result["effective_workers"]}')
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
