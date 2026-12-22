"""Independent validator for canonical amongNurse schedules."""

import json
from pathlib import Path
import sys


_CLASS_CONSTRAINTS = {
	1: ((6, 8), (22, 30)),
	2: ((6, 9), (20, 30)),
	3: ((7, 9), (22, 30)),
}


class _NotVerifiable(Exception):
	pass


def validate_among_nurse_schedule(
	schedule: list[int],
	horizon: int,
	class_id: int,
) -> None:
	if horizon <= 0:
		raise ValueError("horizon must be positive")
	if class_id not in _CLASS_CONSTRAINTS:
		raise ValueError("class_id must be 1, 2, or 3")
	if not isinstance(schedule, list):
		raise ValueError("schedule must be a list")
	if len(schedule) != horizon:
		raise ValueError(
			f"schedule length is {len(schedule)}, expected {horizon}"
		)
	for day, value in enumerate(schedule, start=1):
		if type(value) is not int or value not in (0, 1):
			raise ValueError(
				f"schedule value on day {day} must be 0 or 1"
			)

	for start in range(0, horizon - 6, 7):
		working_days = sum(schedule[start:start + 7])
		if not 4 <= working_days <= 5:
			raise ValueError(
				f"calendar week {start // 7 + 1} has "
				f"{working_days} working days"
			)

	(upper_bound, upper_window), (lower_bound, lower_window) = (
		_CLASS_CONSTRAINTS[class_id]
	)
	for start in range(horizon - upper_window + 1):
		working_days = sum(schedule[start:start + upper_window])
		if working_days > upper_bound:
			raise ValueError(
				f"days {start + 1}--{start + upper_window} contain "
				f"{working_days} working days, above {upper_bound}"
			)

	for start in range(horizon - lower_window + 1):
		working_days = sum(schedule[start:start + lower_window])
		if working_days < lower_bound:
			raise ValueError(
				f"days {start + 1}--{start + lower_window} contain "
				f"{working_days} working days, below {lower_bound}"
			)


def validate_among_nurse_file(
	schedule_path: str | Path,
	horizon: int,
	class_id: int,
	expected_count: int | None = None,
) -> int:
	if expected_count is not None and expected_count < 0:
		raise ValueError("expected_count must not be negative")

	seen = set()
	count = 0
	with Path(schedule_path).open("r", encoding="utf-8") as stream:
		for line_number, raw_line in enumerate(stream, start=1):
			line = raw_line.strip()
			if not line:
				raise ValueError(f"line {line_number} is empty")
			try:
				schedule = json.loads(line)
			except json.JSONDecodeError as error:
				raise ValueError(
					f"line {line_number} is not valid JSON"
				) from error

			try:
				validate_among_nurse_schedule(
					schedule, horizon, class_id
				)
			except ValueError as error:
				raise ValueError(
					f"invalid schedule on line {line_number}: {error}"
				) from error

			signature = sum(
				value << position
				for position, value in enumerate(schedule)
			)
			if signature in seen:
				raise ValueError(
					f"duplicate schedule on line {line_number}"
				)
			seen.add(signature)
			count += 1

	if expected_count is not None and count != expected_count:
		raise ValueError(
			f"schedule file contains {count} schedules, "
			f"expected {expected_count}"
		)
	return count


def _find_result_files(run_path: Path) -> list[Path]:
	if run_path.is_file():
		if run_path.name != "result.json":
			raise ValueError("input file must be named result.json")
		return [run_path]
	if not run_path.is_dir():
		raise ValueError(f"result path does not exist: {run_path}")

	direct_result = run_path / "result.json"
	if direct_result.is_file():
		return [direct_result]
	result_files = sorted(run_path.rglob("result.json"))
	if not result_files:
		raise ValueError(f"no result.json found under: {run_path}")
	return result_files


def _read_result(result_path: Path) -> dict:
	try:
		result = json.loads(result_path.read_text(encoding="utf-8"))
	except json.JSONDecodeError as error:
		raise ValueError("result.json is not valid JSON") from error
	if not isinstance(result, dict):
		raise ValueError("result.json must contain a JSON object")
	return result


def _integer_field(result: dict, name: str) -> int:
	value = result.get(name)
	if type(value) is not int:
		raise ValueError(f"{name} must be an integer")
	return value


def _schedule_file(result_path: Path, result: dict) -> Path | None:
	local_path = result_path.parent / "schedules.jsonl"
	if local_path.is_file():
		return local_path

	stored_path = result.get("schedule_file")
	if not isinstance(stored_path, str) or not stored_path:
		return None
	path = Path(stored_path)
	if not path.is_absolute():
		path = result_path.parent / path
	return path if path.is_file() else None


def validate_among_nurse_result(result_path: str | Path) -> int:
	result_path = Path(result_path)
	result = _read_result(result_path)

	if result.get("benchmark") != "amongNurse":
		raise ValueError("benchmark must be amongNurse")
	method = result.get("method")
	if not isinstance(method, str) or not method:
		raise ValueError("method must be a non-empty string")
	if result.get("status") != "complete":
		raise _NotVerifiable(
			f"run status is {result.get('status')!r}, not 'complete'"
		)

	mode = result.get("mode")
	horizon = _integer_field(result, "horizon")
	class_id = _integer_field(result, "class_id")
	solutions = _integer_field(result, "solutions")
	if solutions < 0:
		raise ValueError("solutions must not be negative")

	if mode == "one":
		if solutions == 0:
			raise _NotVerifiable(
				"an UNSAT result cannot be checked from a schedule"
			)
		if solutions != 1:
			raise ValueError("one-solution mode must report one solution")
		validate_among_nurse_schedule(
			result.get("schedule"), horizon, class_id
		)
		return 1

	if mode != "all":
		raise ValueError("mode must be 'one' or 'all'")
	if result.get("enumeration_complete") is not True:
		raise _NotVerifiable("all-solution enumeration is not complete")
	schedule_path = _schedule_file(result_path, result)
	if schedule_path is None:
		raise _NotVerifiable("schedules.jsonl is missing")
	return validate_among_nurse_file(
		schedule_path, horizon, class_id, solutions
	)


def _result_label(result_path: Path) -> str:
	try:
		result = _read_result(result_path)
	except ValueError:
		return result_path.parent.name
	return (
		f"{result.get('method', '?')} {result.get('mode', '?')} "
		f"C={result.get('class_id', '?')} H={result.get('horizon', '?')}"
	)


def main(argv: list[str] | None = None) -> int:
	if argv is None:
		argv = sys.argv[1:]
	if len(argv) != 1:
		raise SystemExit(
			"Usage: python -m src.validate_among_nurse "
			"RUN_DIRECTORY_OR_RESULT_JSON"
		)

	try:
		result_files = _find_result_files(Path(argv[0]))
	except ValueError as error:
		print(f"FAIL | {error}")
		return 1

	counts = {"PASS": 0, "FAIL": 0, "NOT_VERIFIABLE": 0}
	for result_path in result_files:
		label = _result_label(result_path)
		try:
			validated = validate_among_nurse_result(result_path)
		except _NotVerifiable as error:
			status = "NOT_VERIFIABLE"
			message = str(error)
		except (OSError, ValueError) as error:
			status = "FAIL"
			message = str(error)
		else:
			status = "PASS"
			message = f"validated_schedules={validated}"
		counts[status] += 1
		print(f"{status} | {label} | {message}")

	print(
		"SUMMARY | "
		+ " | ".join(f"{key}={value}" for key, value in counts.items())
	)
	return 0 if counts["FAIL"] == counts["NOT_VERIFIABLE"] == 0 else 1


if __name__ == "__main__":
	raise SystemExit(main())
