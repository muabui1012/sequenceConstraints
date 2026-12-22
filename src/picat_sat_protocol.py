"""Validate Picat SAT metadata without treating unavailable counts as zeros."""

import math


def checked_picat_sat_metadata(output: dict, expected_variables: int) -> dict:
	if output.get("picat_module") != "sat" or output.get("time_kind") != "cpu":
		raise ValueError("Picat SAT must report module=sat and CPU timing")
	if output.get("picat_backtracks") != "null":
		raise ValueError("Picat SAT must not report CP backtracks as SAT statistics")
	if (output.get("nvars") != "null" or output.get("nclauses") != "null"
		or output.get("cnf_counts_scope") != "not_collected"):
		raise ValueError("Picat SAT CNF counts are not collected by solve/1")
	try:
		variables = int(output["model_variables"])
		constraints = int(output["model_constraints"])
		elapsed = float(output["time_ms"])
	except (KeyError, TypeError, ValueError) as error:
		raise ValueError("missing or malformed Picat SAT model/timing metadata") from error
	if variables != expected_variables or constraints < 0 or not math.isfinite(elapsed) or elapsed < 0:
		raise ValueError("invalid Picat SAT model/timing metadata")
	return {"model_variables": variables, "model_constraints": constraints,
		"picat_module": "sat", "cnf_counts_scope": "not_collected"}
