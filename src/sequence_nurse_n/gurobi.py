"""Sparse Gurobi D/E/N/O formulation for Sequence-N."""

import gurobipy as gp

from ..sequence_nurse.gurobi import _add_window_bounds, solve_sequence_nurse_gurobi
from ..validate_sequence_nurse_n import validate_sequence_nurse_n_instance, validate_sequence_nurse_n_dimensions
from ..validate_sequence_nurse_n_shift_off import SCHEMA as SHIFT_OFF_SCHEMA, validate_sequence_nurse_n_shift_off_instance


__all__ = [
	"build_sequence_nurse_n_gurobi_base", "run_sequence_nurse_n_gurobi_base",
	"build_sequence_nurse_n_gurobi", "solve_sequence_nurse_n_gurobi",
	"run_sequence_nurse_n_gurobi",
	"build_sequence_nurse_n_gurobi_shift_off", "run_sequence_nurse_n_gurobi_shift_off",
]


def _add_nurse_sequences(model: gp.Model, shifts: list[list[gp.Var]], nurse: int) -> None:
	"""Add seven rules; express work bounds through the complementary O binary."""
	off = [day[3] for day in shifts]
	evening = [day[1] for day in shifts]
	night = [day[2] for day in shifts]
	en = [gp.quicksum(day[1:3]) for day in shifts]
	prefix = f"nurse[{nurse}]"
	# Exactly-one gives work = 1 - O. These two forms are equivalent to
	# work <= 6/7 and work >= 20/28, but use one instead of three nonzeros/day.
	_add_window_bounds(model, off, 7, 1, None, f"{prefix}.work7_off")
	_add_window_bounds(model, night, 2, None, 1, f"{prefix}.night2")
	_add_window_bounds(model, off, 14, 4, None, f"{prefix}.off14")
	_add_window_bounds(model, evening, 14, 4, 8, f"{prefix}.evening14")
	_add_window_bounds(model, night, 14, 1, 4, f"{prefix}.night14")
	_add_window_bounds(model, en, 7, 2, 4, f"{prefix}.en7")
	_add_window_bounds(model, off, 28, None, 8, f"{prefix}.work28_off")


def _add_hard_day_off(
	model: gp.Model, shifts: list[list[list[gp.Var]]], hard_day_off: list[list[int]],
) -> None:
	"""Instance dates are 1-based; force the O binary for each supplied date."""
	for nurse, dates in enumerate(hard_day_off):
		for date in dates:
			model.addConstr(shifts[nurse][date - 1][3] == 1, name=f"hard_off[{nurse},{date - 1}]")


def _add_demand(
	model: gp.Model, shifts: list[list[list[gp.Var]]], demand: list[dict[str, int]],
	*, skip_zero: bool = False,
) -> None:
	"""Add a minimum for each working shift/day; no O demand or equality."""
	for day, requested in enumerate(demand):
		for shift, name in enumerate(("D", "E", "N")):
			if skip_zero and requested[name] == 0:
				continue
			model.addConstr(
				gp.quicksum(nurse[day][shift] for nurse in shifts) >= requested[name],
				name=f"demand[{day},{name}]",
			)


def _build_sequence_nurse_n_gurobi_base(model: gp.Model, nurses: int, horizon: int) -> list[list[list[gp.Var]]]:
	"""Add daily assignment and seven Sequence rules for every nurse."""
	validate_sequence_nurse_n_dimensions(nurses, horizon)
	variables = model.addVars(nurses, horizon, 4, vtype=gp.GRB.BINARY, name="x")
	shifts = [
		[[variables[nurse, day, shift] for shift in range(4)] for day in range(horizon)]
		for nurse in range(nurses)
	]
	for nurse, row in enumerate(shifts):
		for day, day_variables in enumerate(row):
			model.addConstr(gp.quicksum(day_variables) == 1, name=f"exactly_one[{nurse},{day}]")
		_add_nurse_sequences(model, row, nurse)
	return shifts


def build_sequence_nurse_n_gurobi_base(model: gp.Model, nurses: int, horizon: int) -> list[list[list[gp.Var]]]:
	shifts = _build_sequence_nurse_n_gurobi_base(model, nurses, horizon)
	model.update()
	return shifts


def build_sequence_nurse_n_gurobi(model: gp.Model, instance: dict) -> list[list[list[gp.Var]]]:
	"""Add the full N model and return variables with shape N x H x 4.

	Validate the instance before mutating the model. Add 4NH binaries, daily
	exactly-one, all seven complete-window rules, hard day-off and minimum
	demand. Work/EN are linear expressions; there are no auxiliary binaries.
	Does not optimize, set solver parameters, read/write files or filter SAT.
	"""
	validate_sequence_nurse_n_instance(instance)
	nurses, horizon = instance["nurses"], instance["days"]
	shifts = _build_sequence_nurse_n_gurobi_base(model, nurses, horizon)
	_add_hard_day_off(model, shifts, instance["hard_day_off"])
	_add_demand(model, shifts, instance["demand"])
	model.update()
	return shifts


def _add_hard_shift_off(model: gp.Model, shifts, hard_shift_off) -> None:
	"""Set the supplied working-shift binary to zero on each 1-based date."""
	shift_indices = {"D": 0, "E": 1, "N": 2}
	for nurse, entries in enumerate(hard_shift_off):
		for entry in entries:
			day, name = entry["day"] - 1, entry["shift"]
			model.addConstr(
				shifts[nurse][day][shift_indices[name]] == 0,
				name=f"hard_shift_off[{nurse},{day},{name}]",
			)


def build_sequence_nurse_n_gurobi_shift_off(model: gp.Model, instance: dict):
	"""Build 4NH binaries and append enabled shift-off/demand to one base model."""
	validate_sequence_nurse_n_shift_off_instance(instance)
	shifts = _build_sequence_nurse_n_gurobi_base(model, instance["nurses"], instance["days"])
	if instance["shift_off_enabled"]:
		_add_hard_shift_off(model, shifts, instance["hard_shift_off"])
	if instance["demand_enabled"]:
		_add_demand(model, shifts, instance["demand"], skip_zero=True)
	model.update()
	return shifts


def solve_sequence_nurse_n_gurobi(model: gp.Model, shifts: list[list[list[gp.Var]]]) -> dict:
	"""Optimize once with the original status/decoder logic, returning N x H."""
	if not shifts or not shifts[0]:
		raise ValueError("shift_variables must have non-empty shape N x H x 4")
	horizon = len(shifts[0])
	if any(len(row) != horizon or any(len(day) != 4 for day in row) for row in shifts):
		raise ValueError("shift_variables must have shape N x H x 4")
	result = solve_sequence_nurse_gurobi(model, [day for row in shifts for day in row])
	if result["schedule"] is not None:
		flat_schedule = result["schedule"]
		result["schedule"] = [flat_schedule[start:start + horizon] for start in range(0, len(flat_schedule), horizon)]
	return result


def _run_sequence_nurse_n_gurobi(instance, builder, solve_method, emit_statistics, *, nurses=None, horizon=None,
	instance_validator=validate_sequence_nurse_n_instance) -> dict:
	"""Shared environment/statistics path; each formulation supplies its model."""
	if instance is None:
		validate_sequence_nurse_n_dimensions(nurses, horizon)
	else:
		instance_validator(instance)
	with gp.Env(empty=True) as environment:
		environment.setParam("OutputFlag", 0)
		environment.start()
		with gp.Model("sequenceNurse-N", env=environment) as model:
			shifts = builder(model, nurses, horizon) if instance is None else builder(model, instance)
			statistics = {"mip_variables": model.NumVars, "mip_constraints": model.NumConstrs}
			if emit_statistics:
				print('"nvars" : null', flush=True)
				print('"nclauses" : null', flush=True)
				for key, value in statistics.items():
					print(f'"{key}" : {value}', flush=True)
			return {
				**solve_method(model, shifts), **statistics,
				"gurobi_version": ".".join(map(str, gp.gurobi.version())),
			}


def run_sequence_nurse_n_gurobi(instance: dict, emit_statistics: bool = False) -> dict:
	"""Build and solve the four-variable formulation using the original defaults."""
	return _run_sequence_nurse_n_gurobi(
		instance, build_sequence_nurse_n_gurobi, solve_sequence_nurse_n_gurobi, emit_statistics
	)


def run_sequence_nurse_n_gurobi_shift_off(instance: dict, emit_statistics: bool = False) -> dict:
	"""Build and solve shift-off DENO with the existing Gurobi settings/decoder."""
	return _run_sequence_nurse_n_gurobi(
		instance, build_sequence_nurse_n_gurobi_shift_off, solve_sequence_nurse_n_gurobi,
		emit_statistics, instance_validator=validate_sequence_nurse_n_shift_off_instance
	)


def _run_gurobi_instance(instance: dict, emit_statistics: bool = False) -> dict:
	if instance.get("schema") == SHIFT_OFF_SCHEMA:
		return run_sequence_nurse_n_gurobi_shift_off(instance, emit_statistics)
	return run_sequence_nurse_n_gurobi(instance, emit_statistics)


def _main(argv, run_method, description, *, base_run_method, instance_loader=None) -> int:
	"""time_ms includes reading/build/solve; validation belongs to the runner."""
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
	print(f'"gurobi_status" : {result["gurobi_status"]}')
	print(f'"gurobi_version" : {result["gurobi_version"]}')
	return 0


def run_sequence_nurse_n_gurobi_base(nurses: int, horizon: int, emit_statistics: bool = False) -> dict:
	return _run_sequence_nurse_n_gurobi(
		None, build_sequence_nurse_n_gurobi_base, solve_sequence_nurse_n_gurobi, emit_statistics,
		nurses=nurses, horizon=horizon
	)


def main(argv: list[str] | None = None) -> int:
	from .shift_off_instance import load_sequence_nurse_n_instance_auto
	return _main(argv, _run_gurobi_instance, __doc__, base_run_method=run_sequence_nurse_n_gurobi_base,
		instance_loader=load_sequence_nurse_n_instance_auto)


if __name__ == "__main__":
	raise SystemExit(main())
