"""Independent schedule validator for sequenceNurse-1 (D=0, E=1, N=2, O=3).

Checks the seven full sliding-window rules directly, without SAT encoders.
"""


def validate_sequence_nurse_schedule(schedule: list[int], horizon: int) -> None:
	if type(horizon) is not int or horizon <= 0:
		raise ValueError("horizon must be a positive integer")
	if not isinstance(schedule, list) or len(schedule) != horizon:
		raise ValueError(f"schedule must be a list of {horizon} shifts")
	for day, shift in enumerate(schedule, start=1):
		if type(shift) is not int or shift not in (0, 1, 2, 3):
			raise ValueError(f"day {day}: shift must be D=0, E=1, N=2, or O=3")

	# Each rule is checked on all complete windows, without wraparound.
	rules = (
		("work >= 20/28", (0, 1, 2), 28, 20, 28),
		("O >= 4/14", (3,), 14, 4, 14),
		("N in [1,4]/14", (2,), 14, 1, 4),
		("E in [4,8]/14", (1,), 14, 4, 8),
		("N <= 1/2", (2,), 2, 0, 1),
		("E/N in [2,4]/7", (1, 2), 7, 2, 4),
		("work <= 6/7", (0, 1, 2), 7, 0, 6),
	)
	for label, shifts, window_size, lower, upper in rules:
		for start in range(horizon - window_size + 1):
			count = sum(shift in shifts for shift in schedule[start:start + window_size])
			if not lower <= count <= upper:
				raise ValueError(
					f"{label}: days {start + 1}--{start + window_size} contain {count}"
				)
