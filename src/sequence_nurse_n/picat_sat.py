"""Run the existing Sequence-N formulation with Picat's SAT module.

Reuse the validated CP transport; the separate .pi entry point imports sat.
"""

from pathlib import Path

from .picat import (
	_main, _run_sequence_nurse_n_picat, _run_sequence_nurse_n_picat_base,
	_run_sequence_nurse_n_picat_shift_off,
)
from ..validate_sequence_nurse_n_shift_off import SCHEMA as SHIFT_OFF_SCHEMA


def run_sequence_nurse_n_picat_sat(instance: dict, picat_bin: Path | None = None) -> int:
	return _run_sequence_nurse_n_picat(instance, "picat_sat", picat_bin)


def run_sequence_nurse_n_picat_sat_shift_off(instance: dict, picat_bin: Path | None = None) -> int:
	return _run_sequence_nurse_n_picat_shift_off(instance, "picat_sat", picat_bin)


def run_sequence_nurse_n_picat_sat_base(nurses: int, horizon: int, picat_bin: Path | None = None) -> int:
	return _run_sequence_nurse_n_picat_base(nurses, horizon, "picat_sat", picat_bin)


def _run_instance(instance: dict, picat_bin: Path | None = None) -> int:
	if instance.get("schema") == SHIFT_OFF_SCHEMA:
		return run_sequence_nurse_n_picat_sat_shift_off(instance, picat_bin)
	return run_sequence_nurse_n_picat_sat(instance, picat_bin)


def main(argv: list[str] | None = None) -> int:
	from .shift_off_instance import load_sequence_nurse_n_instance_auto
	return _main(argv, _run_instance, __doc__, base_run_method=run_sequence_nurse_n_picat_sat_base,
		instance_loader=load_sequence_nurse_n_instance_auto)


if __name__ == "__main__":
	raise SystemExit(main())
