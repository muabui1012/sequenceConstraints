"""Independent checks for sequenceNurse-N instances and schedules (D/E/N/O).

Instance validation checks the data contract, not feasibility. Schedule validation
adds the original seven window rules, hard day-off and minimum coverage.
"""

from .validate_sequence_nurse import validate_sequence_nurse_schedule


EXPECTED_RULES = [
	{"shifts": list(shifts), "window": window, "lower": lower, "upper": upper}
	for shifts, window, lower, upper in (
		(("D", "E", "N"), 28, 20, 28), (("O",), 14, 4, 14),
		(("N",), 14, 1, 4), (("E",), 14, 4, 8), (("N",), 2, 0, 1),
		(("E", "N"), 7, 2, 4), (("D", "E", "N"), 7, 0, 6),
	)
]


def validate_sequence_nurse_n_dimensions(nurses, horizon):
	"""Check the N/H contract for a multi-nurse model before allocating variables."""
	if type(nurses) is not int or nurses < 2 or type(horizon) is not int or horizon < 28:
		raise ValueError("sequenceNurse-N requires integer N>=2 and H>=28")


def validate_sequence_nurse_n_base_schedule(nurses, horizon, schedule):
	"""Check N independent rows using only daily assignment and seven Sequence rules."""
	validate_sequence_nurse_n_dimensions(nurses, horizon)
	if not isinstance(schedule, list) or len(schedule) != nurses:
		raise ValueError("schedule must contain exactly N nurse rows")
	for nurse, row in enumerate(schedule, 1):
		try:
			validate_sequence_nurse_schedule(row, horizon)
		except ValueError as error:
			raise ValueError(f"nurse {nurse}: {error}") from error


def validate_sequence_nurse_n_instance(instance):
	if not isinstance(instance, dict) or instance.get("schema") != "sequence-nurse-n-instance-v2":
		raise ValueError("unknown sequenceNurse-N instance schema")
	nurses, horizon = instance.get("nurses"), instance.get("days")
	if type(nurses) is not int or nurses < 2 or type(horizon) is not int or horizon < 28:
		raise ValueError("instance requires integer N>=2 and H>=28")
	if not isinstance(instance.get("instance_id"), str) or not instance["instance_id"]:
		raise ValueError("instance_id must be a non-empty string")
	semantics = {
		"shifts": ["D", "E", "N", "O"], "index_base": 1,
		"assignment_semantics": "exactly_one_shift_per_nurse_per_day",
		"window_semantics": "all_full_windows_no_wrap",
		"coverage_semantics": "minimum_per_day_per_working_shift",
		"sequence_constraints": EXPECTED_RULES,
	}
	for field, expected in semantics.items():
		if instance.get(field) != expected:
			raise ValueError(f"unexpected instance {field}")
	demand = instance.get("demand")
	if not isinstance(demand, list) or len(demand) != horizon:
		raise ValueError("demand must contain one row per day")
	for day, row in enumerate(demand, 1):
		if not isinstance(row, dict) or set(row) != {"D", "E", "N"}:
			raise ValueError(f"day {day}: demand requires D/E/N only")
		if any(type(value) is not int or value != nurses // 5 for value in row.values()):
			raise ValueError(f"day {day}: each shift demand must be floor(0.20*N)")
	off = instance.get("hard_day_off")
	if not isinstance(off, list) or len(off) != nurses:
		raise ValueError("hard_day_off must contain one list per nurse")
	for nurse, days in enumerate(off, 1):
		if not isinstance(days, list) or len(days) != (horizon + 9) // 10:
			raise ValueError(f"nurse {nurse}: requires ceil(0.10*H) hard day-off positions")
		if any(type(day) is not int or not 1 <= day <= horizon for day in days) or days != sorted(set(days)):
			raise ValueError(f"nurse {nurse}: hard day-off must be unique, sorted and in 1..H")
	# Do not reject an instance just because its off mask may make it UNSAT.
	# The generator's no-witness/UNKNOWN policy is not a feasibility certificate.


def validate_sequence_nurse_n_schedule(instance, schedule):
	validate_sequence_nurse_n_instance(instance)
	nurses, horizon = instance["nurses"], instance["days"]
	if not isinstance(schedule, list) or len(schedule) != nurses:
		raise ValueError("schedule must contain exactly N nurse rows")
	for nurse, row in enumerate(schedule, 1):
		try:
			validate_sequence_nurse_schedule(row, horizon)
		except ValueError as error:
			raise ValueError(f"nurse {nurse}: {error}") from error
		for day in instance["hard_day_off"][nurse - 1]:
			if row[day - 1] != 3:
				raise ValueError(f"nurse {nurse}, day {day}: hard day-off requires O")
	for day, requested in enumerate(instance["demand"]):
		for shift, code in (("D", 0), ("E", 1), ("N", 2)):
			actual = sum(row[day] == code for row in schedule)
			if actual < requested[shift]:
				raise ValueError(f"day {day + 1}, shift {shift}: coverage {actual} < demand {requested[shift]}")
