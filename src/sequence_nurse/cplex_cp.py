"""CP Optimizer build, one-solution solve and CLI for sequenceNurse-1 with D/E/N/O.

Includes daily exactly-one and the seven full sliding-window constraints.
Use --instance PATH to run the separate Sequence-N implementation.
"""

from docplex.cp.expression import CpoIntVar
from docplex.cp.model import CpoModel


__all__ = ["build_sequence_nurse_cplex_cp", "solve_sequence_nurse_cplex_cp", "run_sequence_nurse_cplex_cp"]


def _add_exactly_one(model: CpoModel, shift_variables: list[list[CpoIntVar]]) -> None:
	for variables in shift_variables:
		model.add(model.sum(variables) == 1)


def _add_window_bounds(
	model: CpoModel,
	day_values: list,
	window_size: int,
	lower_bound: int | None,
	upper_bound: int | None,
) -> None:
	"""Add bounds to every complete window, without wraparound."""
	for start in range(len(day_values) - window_size + 1):
		total = model.sum(day_values[start:start + window_size])
		if lower_bound is not None:
			model.add(total >= lower_bound)
		if upper_bound is not None:
			model.add(total <= upper_bound)


def build_sequence_nurse_cplex_cp(model: CpoModel, horizon: int) -> list[list[CpoIntVar]]:
	"""Add one nurse's variables and constraints to the supplied CPO model.

	Returns ``shift_variables[day] = [D, E, N, O]`` with 4H binary variables.
	Work and E/N are expressions over these variables, not additional variables.
	Does not solve, configure the engine/search, or write results.
	Only full windows are constrained; benchmark horizons are 40/60/80/100.
	"""
	if type(horizon) is not int or horizon <= 0:
		raise ValueError("horizon must be a positive integer")

	shift_variables = [
		[model.binary_var(name=f"x_{day}_{shift}") for shift in range(4)]
		for day in range(horizon)
	]
	_add_exactly_one(model, shift_variables)

	work = [model.sum(day[:3]) for day in shift_variables]
	off = [day[3] for day in shift_variables]
	evening = [day[1] for day in shift_variables]
	night = [day[2] for day in shift_variables]
	en = [model.sum(day[1:3]) for day in shift_variables]

	_add_window_bounds(model, work, 7, None, 6)
	_add_window_bounds(model, night, 2, None, 1)
	_add_window_bounds(model, off, 14, 4, None)
	_add_window_bounds(model, evening, 14, 4, 8)
	_add_window_bounds(model, night, 14, 1, 4)
	# Only E/N in [2, 4]/7; no additional E >= 2/7 from legacy.
	_add_window_bounds(model, en, 7, 2, 4)
	_add_window_bounds(model, work, 28, 20, None)

	return shift_variables


def _solver_arguments() -> dict:
	import os
	from pathlib import Path
	import shutil
	import sys

	executable = os.environ.get("CPO_EXECUTABLE") or shutil.which("cpoptimizer")
	if not executable:
		# DOcplex config --upgrade also installs CP Optimizer beside Python.
		venv_binary = Path(sys.executable).parent / "cpoptimizer"
		executable = str(venv_binary) if venv_binary.is_file() else "cpoptimizer"
	return {"execfile": executable, "LogVerbosity": "Quiet"}


def solve_sequence_nurse_cplex_cp(model: CpoModel, shift_variables: list[list[CpoIntVar]]) -> dict:
	"""Solve an existing CPO model and distinguish infeasibility from early stops."""
	result = model.solve(**_solver_arguments())
	metadata = {
		"cpo_solve_status": str(result.get_solve_status()),
		"cpo_search_status": str(result.get_search_status()),
		"cpo_stop_cause": str(result.get_stop_cause()),
		"cpo_version": result.get_process_infos().get("SolverVersion"),
		"effective_workers": result.get_solver_infos().get("EffectiveWorkers"),
	}
	if not result.is_solution():
		if metadata["cpo_solve_status"] == "Infeasible" and metadata["cpo_search_status"] == "SearchCompleted":
			return {"solutions": 0, "schedule": None, **metadata}
		raise RuntimeError(
			"CP Optimizer stopped without proving feasibility or infeasibility: "
			f"solve={metadata['cpo_solve_status']}, search={metadata['cpo_search_status']}, cause={metadata['cpo_stop_cause']}"
		)
	schedule = []
	for day in shift_variables:
		bits = [int(result.get_value(variable)) for variable in day]
		if len(bits) not in (3, 4) or any(bit not in (0, 1) for bit in bits) or sum(bits) > 1 or (len(bits) == 4 and sum(bits) != 1):
			raise RuntimeError("CP Optimizer model must choose one D/E/N/O value per day")
		schedule.append(bits.index(1) if any(bits) else 3)
	return {"solutions": 1, "schedule": schedule, **metadata}


def _run_sequence_nurse_cplex_cp(horizon, builder, solve_method, emit_statistics) -> dict:
	if type(horizon) is not int or horizon <= 0:
		raise ValueError("horizon must be a positive integer")
	model = CpoModel(name="sequenceNurse-1")
	variables = builder(model, horizon)
	statistics = {"cp_variables": len(model.get_all_variables()), "cp_constraints": len(model.get_all_expressions())}
	if emit_statistics:
		print('"nvars" : null', flush=True)
		print('"nclauses" : null', flush=True)
		for key, value in statistics.items():
			print(f'"{key}" : {value}', flush=True)
	return {**solve_method(model, variables), **statistics}


def run_sequence_nurse_cplex_cp(horizon: int, emit_statistics: bool = False) -> dict:
	"""Build and solve the four-variable formulation once."""
	return _run_sequence_nurse_cplex_cp(
		horizon, build_sequence_nurse_cplex_cp, solve_sequence_nurse_cplex_cp, emit_statistics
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
		from ..sequence_nurse_n.cplex_cp import main as main_n
		return main_n(arguments)
	return _main(argv, run_sequence_nurse_cplex_cp)


if __name__ == "__main__":
	raise SystemExit(main())
