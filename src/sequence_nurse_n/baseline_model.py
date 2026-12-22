"""Common N-model assembly for new baselines; original Ladder is untouched.

Only the explicit per-nurse Sequence callback varies. Daily assignment, EN
links, dimensions/schema checks, fixed off masks and seqcounter demand use
the existing helpers, with the same input values, order and variable layout.
"""

from ..validate_sequence_nurse_n import (
	validate_sequence_nurse_n_dimensions,
	validate_sequence_nurse_n_instance,
)
from ..validate_sequence_nurse_n_shift_off import (
	SCHEMA as SHIFT_OFF_SCHEMA,
	validate_sequence_nurse_n_shift_off_instance,
)
from . import ladder as _ladder


def build_base(nurses, horizon, *, append_sequences, statistics=None):
	"""Allocate all original IDs first; each nurse gets independent counters."""
	validate_sequence_nurse_n_dimensions(nurses, horizon)
	shifts, en, clauses, next_id = _ladder._build_base_cnf(nurses, horizon)
	if statistics is not None:
		statistics.record_daily(clauses, nurses, horizon, next_id)
	for nurse, (nurse_shifts, nurse_en) in enumerate(zip(shifts, en), 1):
		next_id = append_sequences(
			nurse_shifts, nurse_en, next_id, clauses, statistics=statistics, nurse=nurse
		)
	return shifts, en, clauses, next_id


def build_instance(instance, *, append_sequences, statistics=None):
	"""Read no files, generate no data and never mutate the supplied instance."""
	shift_off = isinstance(instance, dict) and instance.get("schema") == SHIFT_OFF_SCHEMA
	if shift_off:
		validate_sequence_nurse_n_shift_off_instance(instance)
	else:
		validate_sequence_nurse_n_instance(instance)
	shifts, en, clauses, next_id = build_base(
		instance["nurses"], instance["days"],
		append_sequences=append_sequences, statistics=statistics,
	)
	if shift_off:
		if instance["shift_off_enabled"]:
			start = len(clauses)
			_ladder._encode_hard_shift_off(shifts, instance["hard_shift_off"], clauses)
			if statistics is not None:
				statistics.record("hard_shift_off", clauses, start, next_id, next_id)
		if not instance["demand_enabled"]:
			return shifts, en, clauses, next_id
	else:
		start = len(clauses)
		_ladder._encode_hard_day_off(shifts, instance["hard_day_off"], clauses)
		if statistics is not None:
			statistics.record("hard_day_off", clauses, start, next_id, next_id)
	start, previous_id = len(clauses), next_id
	next_id = _ladder._encode_demand(
		shifts, instance["demand"], next_id, clauses, demand_encoding="seqcounter"
	)
	if statistics is not None:
		statistics.record("demand.seqcounter", clauses, start, previous_id, next_id)
	return shifts, en, clauses, next_id
