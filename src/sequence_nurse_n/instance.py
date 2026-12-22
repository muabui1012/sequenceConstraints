"""Read and validate sequenceNurse-N instance JSON, independently of solvers."""

import json
from pathlib import Path

from ..validate_sequence_nurse_n import validate_sequence_nurse_n_instance, validate_sequence_nurse_n_dimensions


__all__ = ["load_sequence_nurse_n_instance"]


def _unique_object(pairs: list[tuple[str, object]]) -> dict:
	result = {}
	for key, value in pairs:
		if key in result:
			raise ValueError(f"duplicate JSON key: {key!r}")
		result[key] = value
	return result


def _reject_constant(value: str) -> None:
	raise ValueError(f"non-finite JSON number: {value}")


def _read_instance_json(path: str | Path) -> dict:
	"""Read JSON once with strict parsing, without choosing its data contract."""
	instance_path = Path(path).expanduser()
	try:
		with instance_path.open("r", encoding="utf-8") as stream:
			return json.load(stream, object_pairs_hook=_unique_object, parse_constant=_reject_constant)
	except (UnicodeError, ValueError) as error:
		raise ValueError(f"{instance_path}: invalid instance JSON: {error}") from error


def load_sequence_nurse_n_instance(path: str | Path) -> dict:
	"""Read one UTF-8 instance and check the fixed 10/20 data contract.

	Return the decoded dictionary unchanged, including 1-based hard day-off
	dates and generation metadata. Duplicate keys and NaN/Infinity constants are
	rejected rather than silently accepting an ambiguous JSON input.

	Data validation is not a feasibility check: masks touching more than four
	modulo-14 classes are retained. No generator, encoder or solver is invoked.
	Malformed JSON/data raises ValueError with the input path; file access
	errors retain their native OSError type.
	"""
	instance_path = Path(path).expanduser()
	instance = _read_instance_json(instance_path)
	try:
		validate_sequence_nurse_n_instance(instance)
	except ValueError as error:
		raise ValueError(f"{instance_path}: invalid instance data: {error}") from error
	return instance


def add_input_arguments(parser):
	"""Declare the two N input modes; N/H does not construct a dataset instance."""
	group = parser.add_mutually_exclusive_group(required=True)
	group.add_argument("--instance", metavar="PATH", help="fixed 10/20 JSON instance")
	group.add_argument("--nurses", type=int, metavar="N", help="N/H model without hard day-off or demand")
	parser.add_argument("--horizon", type=int, metavar="H", help="required with --nurses, H>=28")


def read_cli_input(args, *, instance_loader=None):
	"""Return (instance or None, N, H), retaining strict validation for JSON files."""
	if args.instance is not None:
		if args.horizon is not None:
			raise ValueError("--instance cannot be combined with --horizon")
		load = load_sequence_nurse_n_instance if instance_loader is None else instance_loader
		instance = load(args.instance)
		return instance, instance["nurses"], instance["days"]
	validate_sequence_nurse_n_dimensions(args.nurses, args.horizon)
	return None, args.nurses, args.horizon
