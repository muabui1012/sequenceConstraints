"""Read Sequence-N JSON and stream validated data to Picat's D/E/N/O model.

The Picat child builds/solves and streams the existing output protocol.
No intermediate file; the outer runner measures reading, transport and solving.
"""

import json
import os
from pathlib import Path
import subprocess
from types import SimpleNamespace

from ..native import _picat_binary
from ..validate_sequence_nurse_n import validate_sequence_nurse_n_instance, validate_sequence_nurse_n_dimensions
from ..validate_sequence_nurse_n_shift_off import SCHEMA as SHIFT_OFF_SCHEMA, validate_sequence_nurse_n_shift_off_instance


__all__ = ["run_sequence_nurse_n_picat", "run_sequence_nurse_n_picat_base", "run_sequence_nurse_n_picat_shift_off"]


def _instance_term(instance: dict) -> str:
	"""Transport only validated integers/lists, retaining 1-based off dates."""
	validate_sequence_nurse_n_instance(instance)
	data = [instance["nurses"], instance["days"], instance["hard_day_off"],
		[[row[shift] for shift in ("D", "E", "N")] for row in instance["demand"]]]
	return json.dumps(data, separators=(",", ":")) + ".\n"


def _run_sequence_nurse_n_picat(instance, method, picat_bin) -> int:
	"""Return the child exit code; stdout/stderr stay streamed for timeout logs."""
	data = _instance_term(instance)
	return _launch_picat(data, method, picat_bin, "stdin_instance")


def _shift_off_instance_term(instance: dict) -> str:
	"""Transport validated shift-off as [day, D=1/E=2/N=3] and integer flags."""
	validate_sequence_nurse_n_shift_off_instance(instance)
	shift_indices = {"D": 1, "E": 2, "N": 3}
	data = [instance["nurses"], instance["days"],
		[[[entry["day"], shift_indices[entry["shift"]]] for entry in entries] for entries in instance["hard_shift_off"]],
		[[row[shift] for shift in ("D", "E", "N")] for row in instance["demand"]],
		int(instance["shift_off_enabled"]), int(instance["demand_enabled"])]
	return json.dumps(data, separators=(",", ":")) + ".\n"


def _run_sequence_nurse_n_picat_shift_off(instance, method, picat_bin) -> int:
	return _launch_picat(_shift_off_instance_term(instance), method, picat_bin, "stdin_shift_off_instance")


def _run_sequence_nurse_n_picat_base(nurses, horizon, method, picat_bin) -> int:
	validate_sequence_nurse_n_dimensions(nurses, horizon)
	data = json.dumps([nurses, horizon], separators=(",", ":")) + ".\n"
	return _launch_picat(data, method, picat_bin, "stdin_base")


def _launch_picat(data, method, picat_bin, input_mode) -> int:
	binary = _picat_binary(SimpleNamespace(picat_bin=picat_bin))
	if not binary.is_file() or not os.access(binary, os.X_OK):
		raise ValueError(f"Picat executable not found or not executable: {binary}")
	script = Path(__file__).with_name(f"{method}.pi")
	# Use a plain argument: a leading dash is handled by Picat's executable parser.
	completed = subprocess.run([str(binary), str(script), input_mode], input=data, text=True, check=False)
	if completed.returncode < 0:
		raise RuntimeError(f"Picat terminated by signal {-completed.returncode}")
	return completed.returncode


def run_sequence_nurse_n_picat(instance: dict, picat_bin: Path | None = None) -> int:
	return _run_sequence_nurse_n_picat(instance, "picat", picat_bin)


def run_sequence_nurse_n_picat_base(nurses: int, horizon: int, picat_bin: Path | None = None) -> int:
	return _run_sequence_nurse_n_picat_base(nurses, horizon, "picat", picat_bin)


def run_sequence_nurse_n_picat_shift_off(instance: dict, picat_bin: Path | None = None) -> int:
	return _run_sequence_nurse_n_picat_shift_off(instance, "picat", picat_bin)


def _run_picat_instance(instance: dict, picat_bin: Path | None = None) -> int:
	if instance.get("schema") == SHIFT_OFF_SCHEMA:
		return run_sequence_nurse_n_picat_shift_off(instance, picat_bin)
	return run_sequence_nurse_n_picat(instance, picat_bin)


def _main(argv, run_method, description, *, base_run_method, instance_loader=None) -> int:
	import argparse
	from .instance import add_input_arguments, read_cli_input

	parser = argparse.ArgumentParser(description=description)
	add_input_arguments(parser)
	parser.add_argument("--picat-bin", type=Path, help="Picat executable; otherwise use PICAT_RUN_PATH/PATH/native home")
	args = parser.parse_args(argv)
	try:
		instance, nurses, horizon = read_cli_input(args, instance_loader=instance_loader)
		if instance is None:
			return base_run_method(nurses, horizon, picat_bin=args.picat_bin)
		return run_method(instance, picat_bin=args.picat_bin)
	except (OSError, ValueError, RuntimeError) as error:
		parser.error(str(error))


def main(argv: list[str] | None = None) -> int:
	from .shift_off_instance import load_sequence_nurse_n_instance_auto
	return _main(argv, _run_picat_instance, __doc__, base_run_method=run_sequence_nurse_n_picat_base,
		instance_loader=load_sequence_nurse_n_instance_auto)


if __name__ == "__main__":
	raise SystemExit(main())
