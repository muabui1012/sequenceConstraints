"""CPLEX-MIP build, one-solution solve and CLI for sequenceNurse-1 with D/E/N/O.

Includes daily exactly-one and the seven full sliding-window constraints.
Use --instance PATH to run the separate Sequence-N implementation.
"""

from docplex.mp.dvar import Var
from docplex.mp.model import Model


__all__ = ["build_sequence_nurse_cplex_mip", "solve_sequence_nurse_cplex_mip", "run_sequence_nurse_cplex_mip"]


def _add_exactly_one(model: Model, shift_variables: list[list[Var]]) -> None:
	for day, variables in enumerate(shift_variables):
		model.add_constraint(model.sum(variables) == 1, ctname=f"exactly_one[{day}]")


def _add_window_bounds(
	model: Model,
	day_values: list,
	window_size: int,
	lower_bound: int | None,
	upper_bound: int | None,
	name: str,
) -> None:
	"""Add bounds to every complete window, without wraparound."""
	for start in range(len(day_values) - window_size + 1):
		total = model.sum(day_values[start:start + window_size])
		if lower_bound is not None:
			model.add_constraint(total >= lower_bound, ctname=f"{name}_min[{start}]")
		if upper_bound is not None:
			model.add_constraint(total <= upper_bound, ctname=f"{name}_max[{start}]")


def build_sequence_nurse_cplex_mip(model: Model, horizon: int) -> list[list[Var]]:
	"""Add one nurse's variables and constraints to the supplied DOcplex model.

	Returns ``shift_variables[day] = [D, E, N, O]``. There are exactly 4H binary
	variables; work and E/N are linear expressions, not additional variables.
	Does not solve, set solver parameters, or write results.
	Only full windows are constrained; benchmark horizons are 40/60/80/100.
	"""
	if type(horizon) is not int or horizon <= 0:
		raise ValueError("horizon must be a positive integer")

	variables = model.binary_var_dict(
		((day, shift) for day in range(horizon) for shift in range(4)), name="x"
	)
	shift_variables = [
		[variables[day, shift] for shift in range(4)]
		for day in range(horizon)
	]
	_add_exactly_one(model, shift_variables)

	work = [model.sum(day[:3]) for day in shift_variables]
	off = [day[3] for day in shift_variables]
	evening = [day[1] for day in shift_variables]
	night = [day[2] for day in shift_variables]
	en = [model.sum(day[1:3]) for day in shift_variables]

	_add_window_bounds(model, work, 7, None, 6, "work7")
	_add_window_bounds(model, night, 2, None, 1, "night2")
	_add_window_bounds(model, off, 14, 4, None, "off14")
	_add_window_bounds(model, evening, 14, 4, 8, "evening14")
	_add_window_bounds(model, night, 14, 1, 4, "night14")
	# Count E + N directly. Do not copy the legacy's additional E >= 2/7.
	_add_window_bounds(model, en, 7, 2, 4, "en7")
	_add_window_bounds(model, work, 28, 20, None, "work28")

	return shift_variables


def solve_sequence_nurse_cplex_mip(model: Model, shift_variables: list[list[Var]]) -> dict:
	"""Solve an existing feasibility model, decoding either 3 or 4 binaries/day."""
	solution = model.solve(log_output=False)
	cpx = model.get_cplex()
	status = cpx.solution.get_status()
	if solution is None:
		if status == cpx.solution.status.MIP_infeasible:
			return {"solutions": 0, "schedule": None, "cplex_status": status}
		raise RuntimeError("CPLEX stopped without a solution: " + cpx.solution.get_status_string(status))
	schedule = []
	for day in shift_variables:
		bits = [int(solution.get_value(variable) > 0.5) for variable in day]
		if len(bits) not in (3, 4) or sum(bits) > 1 or (len(bits) == 4 and sum(bits) != 1):
			raise RuntimeError("CPLEX-MIP model must choose one D/E/N/O value per day")
		schedule.append(bits.index(1) if any(bits) else 3)
	return {"solutions": 1, "schedule": schedule, "cplex_status": status}


def _run_sequence_nurse_cplex_mip(horizon, builder, solve_method, emit_statistics) -> dict:
	if type(horizon) is not int or horizon <= 0:
		raise ValueError("horizon must be a positive integer")
	with Model(name="sequenceNurse-1") as model:
		variables = builder(model, horizon)
		cpx = model.get_cplex()
		statistics = {"mip_variables": cpx.variables.get_num(), "mip_constraints": cpx.linear_constraints.get_num()}
		if emit_statistics:
			print('"nvars" : null', flush=True)
			print('"nclauses" : null', flush=True)
			for key, value in statistics.items():
				print(f'"{key}" : {value}', flush=True)
		return {**solve_method(model, variables), **statistics, "cplex_version": cpx.get_version()}


def run_sequence_nurse_cplex_mip(horizon: int, emit_statistics: bool = False) -> dict:
	"""Build and solve the four-variable formulation once."""
	return _run_sequence_nurse_cplex_mip(
		horizon, build_sequence_nurse_cplex_mip, solve_sequence_nurse_cplex_mip, emit_statistics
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
		from ..sequence_nurse_n.cplex_mip import main as main_n
		return main_n(arguments)
	return _main(argv, run_sequence_nurse_cplex_mip)


if __name__ == "__main__":
	raise SystemExit(main())
