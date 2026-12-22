"""Read Sequence-N JSON and stream validated integers to Classic/HADDOCK C++.

The native frontend builds and solves the model. Reading, transport and solving
are included in the outer runner's wall time; validation stays outside it.
"""

import os
from pathlib import Path
import subprocess
from types import SimpleNamespace

from ..validate_sequence_nurse_n import validate_sequence_nurse_n_instance
from ..validate_sequence_nurse_n_shift_off import SCHEMA as SHIFT_OFF_SCHEMA, validate_sequence_nurse_n_shift_off_instance


INSTANCE_PROTOCOL = "sequence-nurse-n-stdin-v1"
SHIFT_OFF_INSTANCE_PROTOCOL = "sequence-nurse-n-shift-off-stdin-v1"


def _instance_text(instance: dict) -> str:
	"""Fixed-size integer transport; hard-off dates retain their 1-based index."""
	validate_sequence_nurse_n_instance(instance)
	lines = [f'{INSTANCE_PROTOCOL} {instance["nurses"]} {instance["days"]}']
	lines.extend(" ".join(map(str, row)) for row in instance["hard_day_off"])
	lines.extend(" ".join(str(row[shift]) for shift in ("D", "E", "N")) for row in instance["demand"])
	return "\n".join(lines) + "\n"


def run_sequence_nurse_n_minicpp(instance: dict, profile: str, sequence_nurse_bin: Path | None = None) -> int:
	data = _instance_text(instance)
	from ..native import MINICPP_METHODS, _sequence_nurse_binary
	if profile not in MINICPP_METHODS:
		raise ValueError(f"unknown Sequence MiniCPP profile: {profile}")
	binary = _sequence_nurse_binary(SimpleNamespace(sequence_nurse_bin=sequence_nurse_bin), Path(__file__).resolve().parents[2])
	if not binary.is_file() or not os.access(binary, os.X_OK):
		raise ValueError(f"MiniCPP Sequence executable not found or not executable: {binary}")
	completed = subprocess.run([str(binary), "--instance-stdin", "--profile", profile], input=data, text=True, check=False)
	if completed.returncode < 0:
		raise RuntimeError(f"MiniCPP terminated by signal {-completed.returncode}")
	return completed.returncode


def _shift_off_instance_text(instance: dict) -> str:
	"""Separate integer transport; C++ uses O=0 and D/E/N=1/2/3."""
	validate_sequence_nurse_n_shift_off_instance(instance)
	lines = [f'{SHIFT_OFF_INSTANCE_PROTOCOL} {instance["nurses"]} {instance["days"]} '
		f'{int(instance["shift_off_enabled"])} {int(instance["demand_enabled"])}']
	for entries in instance["hard_shift_off"]:
		values = [len(entries)]
		for entry in entries:
			values.extend((entry["day"], "DEN".index(entry["shift"]) + 1))
		lines.append(" ".join(map(str, values)))
	lines.extend(" ".join(str(row[shift]) for shift in ("D", "E", "N")) for row in instance["demand"])
	return "\n".join(lines) + "\n"


def run_sequence_nurse_n_minicpp_shift_off(instance: dict, profile: str, sequence_nurse_bin: Path | None = None) -> int:
	data = _shift_off_instance_text(instance)
	from ..native import MINICPP_METHODS, _sequence_nurse_binary
	if profile not in MINICPP_METHODS:
		raise ValueError(f"unknown Sequence MiniCPP profile: {profile}")
	binary = _sequence_nurse_binary(SimpleNamespace(sequence_nurse_bin=sequence_nurse_bin), Path(__file__).resolve().parents[2])
	if not binary.is_file() or not os.access(binary, os.X_OK):
		raise ValueError(f"MiniCPP Sequence executable not found or not executable: {binary}")
	completed = subprocess.run([str(binary), "--shift-off-instance-stdin", "--profile", profile], input=data, text=True, check=False)
	if completed.returncode < 0:
		raise RuntimeError(f"MiniCPP terminated by signal {-completed.returncode}")
	return completed.returncode


def main(argv: list[str] | None = None) -> int:
	import argparse
	from ..native import MINICPP_METHODS
	from .shift_off_instance import load_sequence_nurse_n_instance_auto
	parser = argparse.ArgumentParser(description=__doc__)
	parser.add_argument("--instance", required=True, metavar="PATH")
	parser.add_argument("--profile", required=True, choices=MINICPP_METHODS)
	parser.add_argument("--sequence-nurse-bin", type=Path)
	args = parser.parse_args(argv)
	try:
		instance = load_sequence_nurse_n_instance_auto(args.instance)
		run_method = run_sequence_nurse_n_minicpp_shift_off if instance["schema"] == SHIFT_OFF_SCHEMA else run_sequence_nurse_n_minicpp
		return run_method(instance, args.profile, args.sequence_nurse_bin)
	except (OSError, ValueError, RuntimeError) as error:
		parser.error(str(error))


if __name__ == "__main__":
	raise SystemExit(main())
