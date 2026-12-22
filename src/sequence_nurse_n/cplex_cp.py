"""Sparse CP Optimizer Sequence-N with explicit D/E/N/O binaries."""

from docplex.cp.expression import CpoIntVar
from docplex.cp.model import CpoModel

from ..sequence_nurse.cplex_cp import _add_window_bounds, solve_sequence_nurse_cplex_cp
from ..validate_sequence_nurse_n import validate_sequence_nurse_n_instance, validate_sequence_nurse_n_dimensions
from ..validate_sequence_nurse_n_shift_off import SCHEMA as SHIFT_OFF_SCHEMA, validate_sequence_nurse_n_shift_off_instance


__all__ = [
	"build_sequence_nurse_n_cplex_cp_base", "run_sequence_nurse_n_cplex_cp_base",
	"build_sequence_nurse_n_cplex_cp", "solve_sequence_nurse_n_cplex_cp",
	"run_sequence_nurse_n_cplex_cp",
	"build_sequence_nurse_n_cplex_cp_shift_off", "run_sequence_nurse_n_cplex_cp_shift_off",
]


def _add_nurse_sequences(model: CpoModel, shifts: list[list[CpoIntVar]]) -> None:
	off = [day[3] for day in shifts]
	evening = [day[1] for day in shifts]
	night = [day[2] for day in shifts]
	en = [model.sum(day[1:3]) for day in shifts]
	# Exactly-one makes these equivalent to work <= 6/7 and work >= 20/28.
	_add_window_bounds(model, off, 7, 1, None)
	_add_window_bounds(model, night, 2, None, 1)
	_add_window_bounds(model, off, 14, 4, None)
	_add_window_bounds(model, evening, 14, 4, 8)
	_add_window_bounds(model, night, 14, 1, 4)
	_add_window_bounds(model, en, 7, 2, 4)
	_add_window_bounds(model, off, 28, None, 8)


def _add_hard_day_off(model: CpoModel, shifts: list[list[list[CpoIntVar]]], hard_day_off: list[list[int]]) -> None:
	for nurse, dates in enumerate(hard_day_off):
		for date in dates:
			model.add(shifts[nurse][date - 1][3] == 1)


def _add_demand(
	model: CpoModel, shifts: list[list[list[CpoIntVar]]], demand: list[dict[str, int]], *, skip_zero: bool = False,
) -> None:
	"""Minimum coverage for D/E/N only; shared by both formulations."""
	for day, requested in enumerate(demand):
		for shift, name in enumerate(("D", "E", "N")):
			if skip_zero and requested[name] == 0:
				continue
			model.add(model.sum(nurse[day][shift] for nurse in shifts) >= requested[name])


def build_sequence_nurse_n_cplex_cp_base(model: CpoModel, nurses: int, horizon: int) -> list[list[list[CpoIntVar]]]:
	"""Add daily assignment and seven Sequence rules for every nurse."""
	validate_sequence_nurse_n_dimensions(nurses, horizon)
	shifts = [
		[[model.binary_var(name=f"x_{nurse}_{day}_{shift}") for shift in range(4)] for day in range(horizon)]
		for nurse in range(nurses)
	]
	for row in shifts:
		for day_variables in row:
			model.add(model.sum(day_variables) == 1)
		_add_nurse_sequences(model, row)
	return shifts


def build_sequence_nurse_n_cplex_cp(model: CpoModel, instance: dict) -> list[list[list[CpoIntVar]]]:
	"""Add 4NH binaries, daily exactly-one, seven rules, hard-off and demand.

	Validate before mutating the supplied model. Return shape N x H x 4.
	Work/EN are expressions; no auxiliary variables, objective, IO or solve.
	Does not configure the engine/search. Every variable name includes its nurse.
	"""
	validate_sequence_nurse_n_instance(instance)
	nurses, horizon = instance["nurses"], instance["days"]
	shifts = build_sequence_nurse_n_cplex_cp_base(model, nurses, horizon)
	_add_hard_day_off(model, shifts, instance["hard_day_off"])
	_add_demand(model, shifts, instance["demand"])
	return shifts


def _add_hard_shift_off(model: CpoModel, shifts: list[list[list[CpoIntVar]]], hard_shift_off: list[list[dict]]) -> None:
	"""Set each supplied D/E/N binary to zero; instance dates are 1-based."""
	shift_indices = {"D": 0, "E": 1, "N": 2}
	for nurse, entries in enumerate(hard_shift_off):
		for entry in entries:
			model.add(shifts[nurse][entry["day"] - 1][shift_indices[entry["shift"]]] == 0)


def build_sequence_nurse_n_cplex_cp_shift_off(model: CpoModel, instance: dict) -> list[list[list[CpoIntVar]]]:
	"""Build one DENO base model and append enabled shift-off/demand constraints."""
	validate_sequence_nurse_n_shift_off_instance(instance)
	shifts = build_sequence_nurse_n_cplex_cp_base(model, instance["nurses"], instance["days"])
	if instance["shift_off_enabled"]:
		_add_hard_shift_off(model, shifts, instance["hard_shift_off"])
	if instance["demand_enabled"]:
		_add_demand(model, shifts, instance["demand"], skip_zero=True)
	return shifts


def _solve_sequence_nurse_n_cplex_cp(model, shifts, variables_per_day) -> dict:
	"""Check shape, solve once with the existing status/decoder, then reshape."""
	if not shifts or not shifts[0]:
		raise ValueError(f"shift_variables must have non-empty shape N x H x {variables_per_day}")
	horizon = len(shifts[0])
	if any(len(row) != horizon or any(len(day) != variables_per_day for day in row) for row in shifts):
		raise ValueError(f"shift_variables must have shape N x H x {variables_per_day}")
	result = solve_sequence_nurse_cplex_cp(model, [day for row in shifts for day in row])
	if result["schedule"] is not None:
		flat_schedule = result["schedule"]
		result["schedule"] = [flat_schedule[start:start + horizon] for start in range(0, len(flat_schedule), horizon)]
	return result


def solve_sequence_nurse_n_cplex_cp(model: CpoModel, shifts: list[list[list[CpoIntVar]]]) -> dict:
	return _solve_sequence_nurse_n_cplex_cp(model, shifts, 4)


def _run_sequence_nurse_n_cplex_cp(instance, builder, solve_method, emit_statistics, *, nurses=None, horizon=None,
	instance_validator=validate_sequence_nurse_n_instance) -> dict:
	"""Build once; log source-model counts before solving with original defaults."""
	if instance is None:
		validate_sequence_nurse_n_dimensions(nurses, horizon)
	else:
		instance_validator(instance)
	model = CpoModel(name="sequenceNurse-N")
	shifts = builder(model, nurses, horizon) if instance is None else builder(model, instance)
	statistics = {"cp_variables": len(model.get_all_variables()), "cp_constraints": len(model.get_all_expressions())}
	if emit_statistics:
		print('"nvars" : null', flush=True)
		print('"nclauses" : null', flush=True)
		for key, value in statistics.items():
			print(f'"{key}" : {value}', flush=True)
	return {**solve_method(model, shifts), **statistics}


def run_sequence_nurse_n_cplex_cp(instance: dict, emit_statistics: bool = False) -> dict:
	return _run_sequence_nurse_n_cplex_cp(
		instance, build_sequence_nurse_n_cplex_cp, solve_sequence_nurse_n_cplex_cp, emit_statistics
	)


def run_sequence_nurse_n_cplex_cp_shift_off(instance: dict, emit_statistics: bool = False) -> dict:
	return _run_sequence_nurse_n_cplex_cp(
		instance, build_sequence_nurse_n_cplex_cp_shift_off, solve_sequence_nurse_n_cplex_cp,
		emit_statistics, instance_validator=validate_sequence_nurse_n_shift_off_instance
	)


def _run_cplex_cp_instance(instance: dict, emit_statistics: bool = False) -> dict:
	if instance.get("schema") == SHIFT_OFF_SCHEMA:
		return run_sequence_nurse_n_cplex_cp_shift_off(instance, emit_statistics)
	return run_sequence_nurse_n_cplex_cp(instance, emit_statistics)


def _main(argv, run_method, description, *, base_run_method, instance_loader=None) -> int:
	"""time_ms includes reading/build/solve; schedule validation is external."""
	import argparse
	import json
	import time
	from .instance import add_input_arguments, read_cli_input

	parser = argparse.ArgumentParser(description=description)
	add_input_arguments(parser)
	args = parser.parse_args(argv)
	started = time.perf_counter()
	try:
		instance, nurses, horizon = read_cli_input(args, instance_loader=instance_loader)
	except (OSError, ValueError) as error:
		parser.error(str(error))
	result = base_run_method(nurses, horizon, emit_statistics=True) if instance is None else run_method(instance, emit_statistics=True)
	elapsed_ms = (time.perf_counter() - started) * 1000
	print(f'"time_ms" : {elapsed_ms:.3f}')
	print(f'"solns" : {result["solutions"]}')
	print('"schedule" : ' + json.dumps(result["schedule"], separators=(",", ":")))
	for key in ("cpo_solve_status", "cpo_search_status", "cpo_stop_cause", "cpo_version", "effective_workers"):
		value = result[key]
		print(f'"{key}" : {value if value is not None else "null"}')
	return 0


def run_sequence_nurse_n_cplex_cp_base(nurses: int, horizon: int, emit_statistics: bool = False) -> dict:
	return _run_sequence_nurse_n_cplex_cp(
		None, build_sequence_nurse_n_cplex_cp_base, solve_sequence_nurse_n_cplex_cp, emit_statistics,
		nurses=nurses, horizon=horizon
	)


def main(argv: list[str] | None = None) -> int:
	from .shift_off_instance import load_sequence_nurse_n_instance_auto
	return _main(argv, _run_cplex_cp_instance, __doc__, base_run_method=run_sequence_nurse_n_cplex_cp_base,
		instance_loader=load_sequence_nurse_n_instance_auto)


if __name__ == "__main__":
	raise SystemExit(main())
