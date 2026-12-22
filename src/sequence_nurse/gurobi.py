"""Gurobi build, one-solution solve and CLI for sequenceNurse-1 with D/E/N/O.

Includes daily exactly-one and the seven full sliding-window constraints.
Use --instance PATH to run the separate Sequence-N implementation.
"""

import gurobipy as gp


__all__ = ["build_sequence_nurse_gurobi", "solve_sequence_nurse_gurobi", "run_sequence_nurse_gurobi"]


def _add_exactly_one(
	model: gp.Model,
	shift_variables: list[list[gp.Var]],
) -> None:
	for day, variables in enumerate(shift_variables):
		model.addConstr(gp.quicksum(variables) == 1, name=f"exactly_one[{day}]")


def _add_window_bounds(
	model: gp.Model,
	day_values: list[gp.Var] | list[gp.LinExpr],
	window_size: int,
	lower_bound: int | None,
	upper_bound: int | None,
	name: str,
) -> None:
	"""Add bounds to every complete window, without wraparound."""
	for start in range(len(day_values) - window_size + 1):
		total = gp.quicksum(day_values[start:start + window_size])
		if lower_bound is not None:
			model.addConstr(total >= lower_bound, name=f"{name}_min[{start}]")
		if upper_bound is not None:
			model.addConstr(total <= upper_bound, name=f"{name}_max[{start}]")


def build_sequence_nurse_gurobi(
	model: gp.Model,
	horizon: int,
) -> list[list[gp.Var]]:
	"""Add one nurse's variables and constraints to the supplied Gurobi model.

	Returns ``shift_variables[day] = [D, E, N, O]``. Work and E/N are linear
	expressions over these binaries; no additional work or EN variables exist.
	Does not optimize, set solver parameters, or write results.
	Positive horizons below 28 are supported for boundary checks; only full
	windows are constrained. The benchmark horizons are 40/60/80/100.
	"""
	if type(horizon) is not int or horizon <= 0:
		raise ValueError("horizon must be a positive integer")

	variables = model.addVars(horizon, 4, vtype=gp.GRB.BINARY, name="x")
	shift_variables = [
		[variables[day, shift] for shift in range(4)]
		for day in range(horizon)
	]
	_add_exactly_one(model, shift_variables)

	work = [gp.quicksum(day[:3]) for day in shift_variables]
	off = [day[3] for day in shift_variables]
	evening = [day[1] for day in shift_variables]
	night = [day[2] for day in shift_variables]
	# Exactly-one makes E + N equal to the E/N membership indicator.
	en = [gp.quicksum(day[1:3]) for day in shift_variables]

	# Preserve the rule order used by the new SAT builders.
	_add_window_bounds(model, work, 7, None, 6, "work7")
	_add_window_bounds(model, night, 2, None, 1, "night2")
	_add_window_bounds(model, off, 14, 4, None, "off14")
	_add_window_bounds(model, evening, 14, 4, 8, "evening14")
	_add_window_bounds(model, night, 14, 1, 4, "night14")
	_add_window_bounds(model, en, 7, 2, 4, "en7")
	_add_window_bounds(model, work, 28, 20, None, "work28")

	model.update()
	return shift_variables


def solve_sequence_nurse_gurobi(model: gp.Model, shift_variables: list[list[gp.Var]]) -> dict:
	"""Solve an existing feasibility model, decoding either 3 or 4 binaries/day."""
	model.optimize()
	if model.Status == gp.GRB.INFEASIBLE:
		return {"solutions": 0, "schedule": None, "gurobi_status": model.Status}
	if model.Status != gp.GRB.OPTIMAL:
		raise RuntimeError(f"Gurobi stopped with status {model.Status}")
	schedule = []
	for day in shift_variables:
		bits = [int(variable.X > 0.5) for variable in day]
		if len(bits) not in (3, 4) or sum(bits) > 1 or (len(bits) == 4 and sum(bits) != 1):
			raise RuntimeError("Gurobi model must choose one D/E/N/O value per day")
		schedule.append(bits.index(1) if any(bits) else 3)
	return {"solutions": 1, "schedule": schedule, "gurobi_status": model.Status}


def _run_sequence_nurse_gurobi(horizon, builder, solve_method, emit_statistics) -> dict:
	if type(horizon) is not int or horizon <= 0:
		raise ValueError("horizon must be a positive integer")
	with gp.Env(empty=True) as environment:
		environment.setParam("OutputFlag", 0)
		environment.start()
		with gp.Model("sequenceNurse-1", env=environment) as model:
			variables = builder(model, horizon)
			statistics = {"mip_variables": model.NumVars, "mip_constraints": model.NumConstrs}
			if emit_statistics:
				print('"nvars" : null', flush=True)
				print('"nclauses" : null', flush=True)
				for key, value in statistics.items():
					print(f'"{key}" : {value}', flush=True)
			return {
				**solve_method(model, variables), **statistics,
				"gurobi_version": ".".join(map(str, gp.gurobi.version())),
			}


def run_sequence_nurse_gurobi(horizon: int, emit_statistics: bool = False) -> dict:
	"""Build and solve the four-variable formulation once."""
	return _run_sequence_nurse_gurobi(
		horizon, build_sequence_nurse_gurobi, solve_sequence_nurse_gurobi, emit_statistics
	)

def _main(argv, run_method) -> int:
	"""CLI timing includes environment startup, building, solving and decoding."""
	import json
	import sys
	import time

	if argv is None:
		argv = sys.argv[1:]
	if len(argv) != 1:
		module_name = "src.sequence_nurse." + run_method.__name__.removeprefix("run_sequence_nurse_")
		raise SystemExit(f"Usage: python -m {module_name} H")
	try:
		horizon = int(argv[0])
	except ValueError:
		raise SystemExit("H must be a positive integer") from None
	if horizon <= 0:
		raise SystemExit("H must be a positive integer")

	started = time.perf_counter()
	result = run_method(horizon, emit_statistics=True)
	elapsed_ms = (time.perf_counter() - started) * 1000
	print(f'"time_ms" : {elapsed_ms:.3f}')
	print(f'"solns" : {result["solutions"]}')
	print('"schedule" : ' + json.dumps(result["schedule"], separators=(",", ":")))
	for key, value in result.items():
		if key not in ("solutions", "schedule", "mip_variables", "mip_constraints", "cp_variables", "cp_constraints"):
			print(f'"{key}" : {value if value is not None else "null"}')
	return 0

def main(argv=None) -> int:
	import sys
	arguments = sys.argv[1:] if argv is None else argv
	if any(arg == "--instance" or arg.startswith("--instance=") for arg in arguments):
		from ..sequence_nurse_n.gurobi import main as main_n
		return main_n(arguments)
	return _main(argv, run_sequence_nurse_gurobi)


if __name__ == "__main__":
	raise SystemExit(main())
