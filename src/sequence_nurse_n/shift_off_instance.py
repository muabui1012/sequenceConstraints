"""Read hard shift-off instance JSON for sequenceNurse-N, independently of solvers."""

from pathlib import Path

from ..validate_sequence_nurse_n import validate_sequence_nurse_n_instance
from ..validate_sequence_nurse_n_shift_off import SCHEMA, validate_sequence_nurse_n_shift_off_instance
from .instance import _read_instance_json


__all__ = ["load_sequence_nurse_n_shift_off_instance", "load_sequence_nurse_n_instance_auto"]


def load_sequence_nurse_n_shift_off_instance(path: str | Path) -> dict:
	"""Read UTF-8 JSON, validate the shift-off schema and return its data unchanged.

	Keep 1-based day indices, shift names, demand, enable flags and metadata.
	Reject duplicate keys and non-finite JSON numbers using the existing reader's
	parsing helpers. This function does not generate data, build a model or solve.
	JSON/data errors include the input path; file errors retain their OSError type.
	"""
	instance_path = Path(path).expanduser()
	instance = _read_instance_json(instance_path)
	try:
		validate_sequence_nurse_n_shift_off_instance(instance)
	except ValueError as error:
		raise ValueError(f"{instance_path}: invalid instance data: {error}") from error
	return instance


def load_sequence_nurse_n_instance_auto(path: str | Path) -> dict:
	"""Read once, then validate the day-off or shift-off schema for dispatch."""
	instance_path = Path(path).expanduser()
	instance = _read_instance_json(instance_path)
	try:
		if isinstance(instance, dict) and instance.get("schema") == SCHEMA:
			validate_sequence_nurse_n_shift_off_instance(instance)
		else:
			validate_sequence_nurse_n_instance(instance)
	except ValueError as error:
		raise ValueError(f"{instance_path}: invalid instance data: {error}") from error
	return instance
