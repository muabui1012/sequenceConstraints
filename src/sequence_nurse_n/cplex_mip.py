"""Sparse CPLEX MIP Sequence-N with explicit D/E/N/O binaries."""

from docplex.mp.dvar import Var
from docplex.mp.model import Model

from ..sequence_nurse.cplex_mip import _add_window_bounds, solve_sequence_nurse_cplex_mip
from ..validate_sequence_nurse_n import validate_sequence_nurse_n_instance, validate_sequence_nurse_n_dimensions
from ..validate_sequence_nurse_n_shift_off import SCHEMA as SHIFT_OFF_SCHEMA, validate_sequence_nurse_n_shift_off_instance


__all__ = [
	"build_sequence_nurse_n_cplex_mip_base", "run_sequence_nurse_n_cplex_mip_base",
	"build_sequence_nurse_n_cplex_mip", "solve_sequence_nurse_n_cplex_mip",
	"run_sequence_nurse_n_cplex_mip",
	"build_sequence_nurse_n_cplex_mip_shift_off", "run_sequence_nurse_n_cplex_mip_shift_off",
]


def _add_nurse_sequences(model: Model, shifts: list[list[Var]], nurse: int) -> None:
	off = [day[3] for day in shifts]
	evening = [day[1] for day in shifts]
	night = [day[2] for day in shifts]
	en = [model.sum(day[1:3]) for day in shifts]
	prefix = f"nurse[{nurse}]"
	# Exactly-one gives work = 1 - O. The complementary form has one rather
	# than three coefficients per day, without changing the LP relaxation.
	_add_window_bounds(model, off, 7, 1, None, f"{prefix}.work7_off")
	_add_window_bounds(model, night, 2, None, 1, f"{prefix}.night2")
	_add_window_bounds(model, off, 14, 4, None, f"{prefix}.off14")
	_add_window_bounds(model, evening, 14, 4, 8, f"{prefix}.evening14")
	_add_window_bounds(model, night, 14, 1, 4, f"{prefix}.night14")
	_add_window_bounds(model, en, 7, 2, 4, f"{prefix}.en7")
	_add_window_bounds(model, off, 28, None, 8, f"{prefix}.work28_off")


def _add_hard_day_off(model: Model, shifts: list[list[list[Var]]], hard_day_off: list[list[int]]) -> None:
	for nurse, dates in enumerate(hard_day_off):
		for date in dates:
			model.add_constraint(shifts[nurse][date - 1][3] == 1, ctname=f"hard_off[{nurse},{date - 1}]")


def _add_demand(
	model: Model, shifts: list[list[list[Var]]], demand: list[dict[str, int]], *, skip_zero: bool = False,
) -> None:
	"""Minimum coverage for D/E/N only; shared by both formulations."""
	for day, requested in enumerate(demand):
		for shift, name in enumerate(("D", "E", "N")):
			if skip_zero and requested[name] == 0:
				continue
			model.add_constraint(
				model.sum(nurse[day][shift] for nurse in shifts) >= requested[name],
				ctname=f"demand[{day},{name}]",
			)


def build_sequence_nurse_n_cplex_mip_base(model: Model, nurses: int, horizon: int) -> list[list[list[Var]]]:
	"""Add daily assignment and seven Sequence rules for every nurse."""
	validate_sequence_nurse_n_dimensions(nurses, horizon)
	variables = model.binary_var_dict(
		((nurse, day, shift) for nurse in range(nurses) for day in range(horizon) for shift in range(4)),
		name="x",
	)
	shifts = [
		[[variables[nurse, day, shift] for shift in range(4)] for day in range(horizon)]
		for nurse in range(nurses)
	]
	for nurse, row in enumerate(shifts):
		for day, day_variables in enumerate(row):
			model.add_constraint(model.sum(day_variables) == 1, ctname=f"exactly_one[{nurse},{day}]")
		_add_nurse_sequences(model, row, nurse)
	return shifts


def build_sequence_nurse_n_cplex_mip(model: Model, instance: dict) -> list[list[list[Var]]]:
	"""Add 4NH binaries, daily exactly-one, seven rules, hard-off and demand.

	Validate before mutating the supplied model. Return shape N x H x 4.
	Work/EN are linear expressions; no auxiliary variables, objective or IO.
	Does not solve or change solver parameters.
	"""
	validate_sequence_nurse_n_instance(instance)
	nurses, horizon = instance["nurses"], instance["days"]
	shifts = build_sequence_nurse_n_cplex_mip_base(model, nurses, horizon)
	_add_hard_day_off(model, shifts, instance["hard_day_off"])
	_add_demand(model, shifts, instance["demand"])
	return shifts


def _add_hard_shift_off(model: Model, shifts: list[list[list[Var]]], hard_shift_off: list[list[dict]]) -> None:
	"""Set each supplied D/E/N binary to zero; dates in the instance are 1-based."""
	shift_indices = {"D": 0, "E": 1, "N": 2}
	for nurse, entries in enumerate(hard_shift_off):
		for entry in entries:
			day, name = entry["day"] - 1, entry["shift"]
			model.add_constraint(
				shifts[nurse][day][shift_indices[name]] == 0,
				ctname=f"hard_shift_off[{nurse},{day},{name}]",
			)


def build_sequence_nurse_n_cplex_mip_shift_off(model: Model, instance: dict) -> list[list[list[Var]]]:
	"""Build one DENO base model and append enabled shift-off/demand constraints."""
	validate_sequence_nurse_n_shift_off_instance(instance)
	shifts = build_sequence_nurse_n_cplex_mip_base(model, instance["nurses"], instance["days"])
	if instance["shift_off_enabled"]:
		_add_hard_shift_off(model, shifts, instance["hard_shift_off"])
	if instance["demand_enabled"]:
		_add_demand(model, shifts, instance["demand"], skip_zero=True)
	return shifts


def _solve_sequence_nurse_n_cplex_mip(model, shifts, variables_per_day) -> dict:
	"""Check shape, solve once with the existing status/decoder, then reshape."""
	if not shifts or not shifts[0]:
		raise ValueError(f"shift_variables must have non-empty shape N x H x {variables_per_day}")
	horizon = len(shifts[0])
	if any(len(row) != horizon or any(len(day) != variables_per_day for day in row) for row in shifts):
		raise ValueError(f"shift_variables must have shape N x H x {variables_per_day}")
	result = solve_sequence_nurse_cplex_mip(model, [day for row in shifts for day in row])
	if result["schedule"] is not None:
		flat_schedule = result["schedule"]
		result["schedule"] = [flat_schedule[start:start + horizon] for start in range(0, len(flat_schedule), horizon)]
	return result


def solve_sequence_nurse_n_cplex_mip(model: Model, shifts: list[list[list[Var]]]) -> dict:
	return _solve_sequence_nurse_n_cplex_mip(model, shifts, 4)


def _run_sequence_nurse_n_cplex_mip(instance, builder, solve_method, emit_statistics, *, nurses=None, horizon=None,
	instance_validator=validate_sequence_nurse_n_instance) -> dict:
	"""One model per run; retain the original CPLEX defaults and native counts."""
	if instance is None:
		validate_sequence_nurse_n_dimensions(nurses, horizon)
	else:
		instance_validator(instance)
	with Model(name="sequenceNurse-N") as model:
		shifts = builder(model, nurses, horizon) if instance is None else builder(model, instance)
		cpx = model.get_cplex()
		statistics = {"mip_variables": cpx.variables.get_num(), "mip_constraints": cpx.linear_constraints.get_num()}
		if emit_statistics:
			print('"nvars" : null', flush=True)
			print('"nclauses" : null', flush=True)
			for key, value in statistics.items():
				print(f'"{key}" : {value}', flush=True)
		return {**solve_method(model, shifts), **statistics, "cplex_version": cpx.get_version()}


def run_sequence_nurse_n_cplex_mip(instance: dict, emit_statistics: bool = False) -> dict:
	return _run_sequence_nurse_n_cplex_mip(
		instance, build_sequence_nurse_n_cplex_mip, solve_sequence_nurse_n_cplex_mip, emit_statistics
	)


def run_sequence_nurse_n_cplex_mip_shift_off(instance: dict, emit_statistics: bool = False) -> dict:
	return _run_sequence_nurse_n_cplex_mip(
		instance, build_sequence_nurse_n_cplex_mip_shift_off, solve_sequence_nurse_n_cplex_mip,
		emit_statistics, instance_validator=validate_sequence_nurse_n_shift_off_instance
	)


def _run_cplex_mip_instance(instance: dict, emit_statistics: bool = False) -> dict:
	if instance.get("schema") == SHIFT_OFF_SCHEMA:
		return run_sequence_nurse_n_cplex_mip_shift_off(instance, emit_statistics)
	return run_sequence_nurse_n_cplex_mip(instance, emit_statistics)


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
	print(f'"cplex_status" : {result["cplex_status"]}')
	print(f'"cplex_version" : {result["cplex_version"]}')
	return 0


def run_sequence_nurse_n_cplex_mip_base(nurses: int, horizon: int, emit_statistics: bool = False) -> dict:
	return _run_sequence_nurse_n_cplex_mip(
		None, build_sequence_nurse_n_cplex_mip_base, solve_sequence_nurse_n_cplex_mip, emit_statistics,
		nurses=nurses, horizon=horizon
	)


def main(argv: list[str] | None = None) -> int:
	from .shift_off_instance import load_sequence_nurse_n_instance_auto
	return _main(argv, _run_cplex_mip_instance, __doc__, base_run_method=run_sequence_nurse_n_cplex_mip_base,
		instance_loader=load_sequence_nurse_n_instance_auto)


if __name__ == "__main__":
	raise SystemExit(main())
