"""Validate SequenceNurse-N instances with hard shift-off restrictions.

Instance validation checks stored data even when enable flags are false.
Schedule validation always checks the seven original Sequence rules, applying
shift-off exclusions and minimum coverage only when their flags are true.
It does not certify that an instance is feasible.
"""

import hashlib

from .validate_sequence_nurse_n import (
	EXPECTED_RULES,
	validate_sequence_nurse_n_base_schedule,
	validate_sequence_nurse_n_dimensions,
)


SCHEMA = "sequence-nurse-n-shift-off-instance-v1"
GENERATOR_VERSION = "shift_off_demand_range_v1"
WORKING_SHIFTS = ("D", "E", "N")
SHIFT_CODES = {"D": 0, "E": 1, "N": 2}


def validate_enabled_flags(shift_off_enabled, demand_enabled):
	"""Require explicit Booleans instead of inferring state from a zero quota."""
	for name, enabled in (("shift_off_enabled", shift_off_enabled), ("demand_enabled", demand_enabled)):
		if type(enabled) is not bool:
			raise ValueError(f"{name} must be a boolean")


def _percent_bounds(generation, field):
	bounds = generation.get(field)
	if (
		not isinstance(bounds, dict)
		or set(bounds) != {"minimum", "maximum"}
		or any(type(value) is not int for value in bounds.values())
		or not 0 <= bounds["minimum"] <= bounds["maximum"] <= 100
	):
		raise ValueError(f"generation {field} requires integer bounds in 0..100")
	return bounds["minimum"], bounds["maximum"]


def validate_sequence_nurse_n_shift_off_instance(instance):
	if not isinstance(instance, dict) or instance.get("schema") != SCHEMA:
		raise ValueError("unknown sequenceNurse-N shift-off instance schema")
	nurses, horizon = instance.get("nurses"), instance.get("days")
	validate_sequence_nurse_n_dimensions(nurses, horizon)
	validate_enabled_flags(instance.get("shift_off_enabled"), instance.get("demand_enabled"))
	if not isinstance(instance.get("instance_id"), str) or not instance["instance_id"]:
		raise ValueError("instance_id must be a non-empty string")
	semantics = {
		"shifts": ["D", "E", "N", "O"],
		"index_base": 1,
		"assignment_semantics": "exactly_one_shift_per_nurse_per_day",
		"window_semantics": "all_full_windows_no_wrap",
		"coverage_semantics": "minimum_per_day_per_working_shift",
		"shift_off_semantics": "forbid_one_working_shift_per_selected_nurse_day",
		"sequence_constraints": EXPECTED_RULES,
	}
	for field, expected in semantics.items():
		if instance.get(field) != expected:
			raise ValueError(f"unexpected instance {field}")

	generation = instance.get("generation")
	if not isinstance(generation, dict):
		raise ValueError("generation must be an object")
	if generation.get("version") != GENERATOR_VERSION:
		raise ValueError("unknown generation version")
	seed = generation.get("seed")
	if type(seed) is not int:
		raise ValueError("generation seed must be an integer")
	instance_seed = generation.get("instance_seed")
	if type(instance_seed) is not int or not 0 <= instance_seed < 2**64:
		raise ValueError("generation instance_seed must be an unsigned 64-bit integer")
	shift_min, shift_max = _percent_bounds(generation, "shift_off_percent_bounds")
	demand_min, demand_max = _percent_bounds(generation, "demand_percent_bounds")
	# Check the recorded derivation without invoking the generator or its RNG.
	label = (
		f"{GENERATOR_VERSION}|{nurses}|{horizon}|{seed}|"
		f"so={shift_min}:{shift_max}|demand={demand_min}:{demand_max}"
	)
	expected_seed = int(hashlib.sha256(label.encode("ascii")).hexdigest()[:16], 16)
	if instance_seed != expected_seed:
		raise ValueError("generation instance_seed does not match seed/version/N/H/percentage bounds")
	shift_percent = generation.get("shift_off_percent")
	demand_percent = generation.get("demand_percent")
	if type(shift_percent) is not int or not shift_min <= shift_percent <= shift_max:
		raise ValueError("generation shift_off_percent is outside its bounds")
	if type(demand_percent) is not int or not demand_min <= demand_percent <= demand_max:
		raise ValueError("generation demand_percent is outside its bounds")
	expected_shift_count = (horizon * shift_percent + 99) // 100
	expected_demand = nurses * demand_percent // 100
	if generation.get("shift_off_count_per_nurse") != expected_shift_count:
		raise ValueError("generation shift_off_count_per_nurse is inconsistent")
	if generation.get("demand_per_working_shift") != expected_demand:
		raise ValueError("generation demand_per_working_shift is inconsistent")

	restrictions = instance.get("hard_shift_off")
	if not isinstance(restrictions, list) or len(restrictions) != nurses:
		raise ValueError("hard_shift_off must contain one list per nurse")
	for nurse, row in enumerate(restrictions, 1):
		if not isinstance(row, list) or len(row) != expected_shift_count:
			raise ValueError(
				f"nurse {nurse}: requires {expected_shift_count} hard shift-off restrictions"
			)
		days = []
		for item in row:
			if not isinstance(item, dict) or set(item) != {"day", "shift"}:
				raise ValueError(f"nurse {nurse}: shift-off entries require day and shift")
			if type(item["day"]) is not int or not 1 <= item["day"] <= horizon:
				raise ValueError(f"nurse {nurse}: shift-off day must be in 1..H")
			if item["shift"] not in WORKING_SHIFTS:
				raise ValueError(f"nurse {nurse}: shift-off must forbid D, E or N")
			days.append(item["day"])
		if days != sorted(days) or len(set(days)) != len(days):
			raise ValueError(f"nurse {nurse}: shift-off days must be unique and sorted")

	demand = instance.get("demand")
	if not isinstance(demand, list) or len(demand) != horizon:
		raise ValueError("demand must contain one row per day")
	for day, row in enumerate(demand, 1):
		if not isinstance(row, dict) or set(row) != set(WORKING_SHIFTS):
			raise ValueError(f"day {day}: demand requires D/E/N only")
		if any(type(value) is not int or value != expected_demand for value in row.values()):
			raise ValueError(f"day {day}: demand does not match the sampled percentage")


def validate_sequence_nurse_n_shift_off_schedule(instance, schedule):
	validate_sequence_nurse_n_shift_off_instance(instance)
	nurses, horizon = instance["nurses"], instance["days"]
	validate_sequence_nurse_n_base_schedule(nurses, horizon, schedule)
	if instance["shift_off_enabled"]:
		for nurse, restrictions in enumerate(instance["hard_shift_off"], 1):
			for item in restrictions:
				if schedule[nurse - 1][item["day"] - 1] == SHIFT_CODES[item["shift"]]:
					raise ValueError(
						f"nurse {nurse}, day {item['day']}: hard shift-off forbids {item['shift']}"
					)
	if instance["demand_enabled"]:
		for day, requested in enumerate(instance["demand"]):
			for shift, code in SHIFT_CODES.items():
				actual = sum(row[day] == code for row in schedule)
				if actual < requested[shift]:
					raise ValueError(
						f"day {day + 1}, shift {shift}: coverage {actual} < demand {requested[shift]}"
				)
