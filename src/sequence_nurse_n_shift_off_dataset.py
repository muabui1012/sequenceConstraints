"""Generate SequenceNurse-N data with hard shift-off and ranged demand.

Each instance samples one integer shift-off percentage and one integer demand
percentage from inclusive user-supplied ranges.  Defaults fix both ranges at
10% and 20%, respectively. Enable flags control application of constraints,
while sampled masks/demand are retained. No solver, witness, SAT filtering or runtime-based
selection is used.
"""

import argparse
from collections import Counter
from copy import deepcopy
import csv
import hashlib
import json
from pathlib import Path
import platform
import random

from .validate_sequence_nurse_n import EXPECTED_RULES, validate_sequence_nurse_n_dimensions
from .validate_sequence_nurse_n_shift_off import (
	GENERATOR_VERSION as VERSION,
	SCHEMA,
	WORKING_SHIFTS,
	validate_enabled_flags,
	validate_sequence_nurse_n_shift_off_instance,
)


HORIZONS = (40, 60, 80, 84, 100, 112, 140, 168)
DEFAULT_SHIFT_OFF_PERCENT = 10
DEFAULT_DEMAND_PERCENT = 20


def validate_percent_bounds(name, minimum, maximum):
	if (
		type(minimum) is not int
		or type(maximum) is not int
		or not 0 <= minimum <= maximum <= 100
	):
		raise ValueError(f"{name} percentages require integer 0 <= min <= max <= 100")


def shift_off_count(horizon, percent):
	validate_sequence_nurse_n_dimensions(2, horizon)
	validate_percent_bounds("shift-off", percent, percent)
	return (horizon * percent + 99) // 100


def demand_count(nurses, percent):
	validate_sequence_nurse_n_dimensions(nurses, 28)
	validate_percent_bounds("demand", percent, percent)
	return nurses * percent // 100


def build_instance(
	nurses,
	horizon,
	seed,
	*,
	shift_off_enabled=True,
	demand_enabled=True,
	shift_off_percent_min=DEFAULT_SHIFT_OFF_PERCENT,
	shift_off_percent_max=DEFAULT_SHIFT_OFF_PERCENT,
	demand_percent_min=DEFAULT_DEMAND_PERCENT,
	demand_percent_max=DEFAULT_DEMAND_PERCENT,
):
	validate_sequence_nurse_n_dimensions(nurses, horizon)
	validate_enabled_flags(shift_off_enabled, demand_enabled)
	if type(seed) is not int:
		raise ValueError("seed must be an integer")
	validate_percent_bounds("shift-off", shift_off_percent_min, shift_off_percent_max)
	validate_percent_bounds("demand", demand_percent_min, demand_percent_max)
	label = (
		f"{VERSION}|{nurses}|{horizon}|{seed}|"
		f"so={shift_off_percent_min}:{shift_off_percent_max}|"
		f"demand={demand_percent_min}:{demand_percent_max}"
	)
	instance_seed = int.from_bytes(hashlib.sha256(label.encode("ascii")).digest()[:8], "big")
	rng = random.Random(instance_seed)
	shift_percent = rng.randint(shift_off_percent_min, shift_off_percent_max)
	demand_percent = rng.randint(demand_percent_min, demand_percent_max)
	restriction_count = shift_off_count(horizon, shift_percent)
	coverage = demand_count(nurses, demand_percent)
	hard_shift_off = []
	for _ in range(nurses):
		days = sorted(rng.sample(range(1, horizon + 1), restriction_count))
		hard_shift_off.append([
			{"day": day, "shift": rng.choice(WORKING_SHIFTS)} for day in days
		])
	instance_id = (
		f"sequence_nurse_n_{VERSION}_so{shift_off_percent_min}-{shift_off_percent_max}_"
		f"d{demand_percent_min}-{demand_percent_max}_N{nurses}_H{horizon}_seed{seed}"
	)
	if not shift_off_enabled or not demand_enabled:
		instance_id += f"_enabled_so{int(shift_off_enabled)}d{int(demand_enabled)}"
	instance = {
		"schema": SCHEMA,
		"instance_id": instance_id,
		"nurses": nurses,
		"days": horizon,
		"shifts": ["D", "E", "N", "O"],
		"assignment_semantics": "exactly_one_shift_per_nurse_per_day",
		"index_base": 1,
		"window_semantics": "all_full_windows_no_wrap",
		"sequence_constraints": deepcopy(EXPECTED_RULES),
		"shift_off_semantics": "forbid_one_working_shift_per_selected_nurse_day",
		"shift_off_enabled": shift_off_enabled,
		"hard_shift_off": hard_shift_off,
		"coverage_semantics": "minimum_per_day_per_working_shift",
		"demand_enabled": demand_enabled,
		"demand": [dict.fromkeys(WORKING_SHIFTS, coverage) for _ in range(horizon)],
		"generation": {
			"version": VERSION,
			"seed": seed,
			"instance_seed": instance_seed,
			"shift_off_percent_bounds": {
				"minimum": shift_off_percent_min,
				"maximum": shift_off_percent_max,
			},
			"shift_off_percent": shift_percent,
			"shift_off_count_per_nurse": restriction_count,
			"shift_off_count_rounding": "ceil(H*percent/100)",
			"shift_off_sampling": "distinct_days_per_nurse_then_uniform_D_E_N",
			"demand_percent_bounds": {
				"minimum": demand_percent_min,
				"maximum": demand_percent_max,
			},
			"demand_percent": demand_percent,
			"demand_per_working_shift": coverage,
			"demand_rounding": "floor(N*percent/100)",
			"rate_sampling_scope": "one_integer_percentage_per_instance",
			"feasibility": "UNKNOWN",
			"uses_witness": False,
			"selection_by_solver_status": False,
			"selection_by_solver_runtime": False,
		},
	}
	validate_sequence_nurse_n_shift_off_instance(instance)
	return instance


def _json_text(value):
	return json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n"


def _write_json(path, value):
	text = _json_text(value)
	with path.open("x", encoding="utf-8", newline="\n") as stream:
		stream.write(text)
	return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _configuration(nurses, horizons, seeds, shift_min, shift_max, demand_min, demand_max,
	shift_off_enabled, demand_enabled):
	return {
		"nurses": sorted(set(nurses)),
		"days": sorted(set(horizons)),
		"seeds": sorted(set(seeds)),
		"shift_off_enabled": shift_off_enabled,
		"demand_enabled": demand_enabled,
		"shift_off_percent_bounds": {"minimum": shift_min, "maximum": shift_max},
		"demand_percent_bounds": {"minimum": demand_min, "maximum": demand_max},
	}


def validate_dataset(root):
	root = Path(root).resolve()
	manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
	if manifest.get("schema") != "sequence-nurse-n-shift-off-manifest-v1":
		raise ValueError("unknown shift-off dataset manifest schema")
	if manifest.get("generator_version") != VERSION:
		raise ValueError("unknown manifest generator_version")
	config, entries = manifest["configuration"], manifest["instances"]
	seeds = config.get("seeds")
	if not isinstance(seeds, list) or not seeds or any(type(seed) is not int for seed in seeds):
		raise ValueError("manifest seeds must be a non-empty list of integers")
	if len(set(seeds)) != len(seeds):
		raise ValueError("manifest seeds must be distinct")
	for entry in entries:
		if type(entry.get("seed")) is not int:
			raise ValueError("manifest entry seed must be an integer")
	validate_enabled_flags(config.get("shift_off_enabled"), config.get("demand_enabled"))
	shift_bounds = config.get("shift_off_percent_bounds")
	demand_bounds = config.get("demand_percent_bounds")
	if not isinstance(shift_bounds, dict) or not isinstance(demand_bounds, dict):
		raise ValueError("manifest percentage bounds are missing")
	validate_percent_bounds(
		"shift-off", shift_bounds.get("minimum"), shift_bounds.get("maximum")
	)
	validate_percent_bounds(
		"demand", demand_bounds.get("minimum"), demand_bounds.get("maximum")
	)
	expected = Counter(
		(n, h, seed)
		for n in config["nurses"]
		for h in config["days"]
		for seed in config["seeds"]
	)
	observed = Counter((entry["nurses"], entry["days"], entry["seed"]) for entry in entries)
	if not entries or manifest["instance_count"] != len(entries) or observed != expected:
		raise ValueError("manifest instance grid/count mismatch")
	listed = set()
	for entry in entries:
		validate_enabled_flags(entry.get("shift_off_enabled"), entry.get("demand_enabled"))
		path = (root / entry["instance_path"]).resolve()
		if (
			not path.is_relative_to(root / "instances")
			or path.suffix != ".json"
			or not path.is_file()
			or path in listed
		):
			raise ValueError("invalid/duplicate instance path")
		listed.add(path)
		content = path.read_bytes()
		if hashlib.sha256(content).hexdigest() != entry["instance_sha256"]:
			raise ValueError(f"instance checksum mismatch: {entry['instance_id']}")
		instance = json.loads(content)
		validate_sequence_nurse_n_shift_off_instance(instance)
		for field in ("shift_off_enabled", "demand_enabled"):
			if instance[field] != config[field] or entry[field] != config[field]:
				raise ValueError(f"manifest/instance {field} mismatch")
		generation = instance["generation"]
		if (
			generation["shift_off_percent_bounds"] != shift_bounds
			or generation["demand_percent_bounds"] != demand_bounds
		):
			raise ValueError("manifest/instance percentage bounds mismatch")
		if (
			instance["instance_id"],
			instance["nurses"],
			instance["days"],
			instance["generation"]["seed"],
		) != (entry["instance_id"], entry["nurses"], entry["days"], entry["seed"]):
			raise ValueError("manifest/instance identity mismatch")
	if listed != {path.resolve() for path in (root / "instances").glob("*.json")}:
		raise ValueError("instance inventory mismatch")
	return {
		"schema": "sequence-nurse-n-shift-off-validation-v1",
		"data_valid": True,
		"instances_checked": len(entries),
		"shift_off_enabled": config["shift_off_enabled"],
		"demand_enabled": config["demand_enabled"],
		"feasibility": "not_checked",
		"schedules_checked": 0,
	}


def generate_dataset(
	output,
	nurses,
	horizons,
	seeds,
	*,
	shift_off_enabled=True,
	demand_enabled=True,
	shift_off_percent_min=DEFAULT_SHIFT_OFF_PERCENT,
	shift_off_percent_max=DEFAULT_SHIFT_OFF_PERCENT,
	demand_percent_min=DEFAULT_DEMAND_PERCENT,
	demand_percent_max=DEFAULT_DEMAND_PERCENT,
):
	validate_enabled_flags(shift_off_enabled, demand_enabled)
	validate_percent_bounds("shift-off", shift_off_percent_min, shift_off_percent_max)
	validate_percent_bounds("demand", demand_percent_min, demand_percent_max)
	grid = [
		(n, h, seed)
		for n in sorted(set(nurses))
		for h in sorted(set(horizons))
		for seed in sorted(set(seeds))
	]
	if not grid:
		raise ValueError("N/H/seed grids must be non-empty")
	for n, h, seed in grid:
		validate_sequence_nurse_n_dimensions(n, h)
		if type(seed) is not int:
			raise ValueError("seeds must be integers")
	root = Path(output).expanduser().resolve()
	root.mkdir()
	(root / "instances").mkdir()
	entries, summaries = [], []
	for n, h, seed in grid:
		instance = build_instance(
			n,
			h,
			seed,
			shift_off_enabled=shift_off_enabled,
			demand_enabled=demand_enabled,
			shift_off_percent_min=shift_off_percent_min,
			shift_off_percent_max=shift_off_percent_max,
			demand_percent_min=demand_percent_min,
			demand_percent_max=demand_percent_max,
		)
		relative = f"instances/{instance['instance_id']}.json"
		digest = _write_json(root / relative, instance)
		entries.append({
			"instance_id": instance["instance_id"],
			"nurses": n,
			"days": h,
			"seed": seed,
			"shift_off_enabled": shift_off_enabled,
			"demand_enabled": demand_enabled,
			"instance_path": relative,
			"instance_sha256": digest,
			"feasibility": "UNKNOWN",
		})
		generation = instance["generation"]
		counts = Counter(
			item["shift"] for row in instance["hard_shift_off"] for item in row
		)
		summaries.append({
			"instance_id": instance["instance_id"],
			"nurses": n,
			"days": h,
			"seed": seed,
			"shift_off_enabled": shift_off_enabled,
			"demand_enabled": demand_enabled,
			"shift_off_percent": generation["shift_off_percent"],
			"shift_off_per_nurse": generation["shift_off_count_per_nurse"],
			"shift_off_D": counts["D"],
			"shift_off_E": counts["E"],
			"shift_off_N": counts["N"],
			"demand_percent": generation["demand_percent"],
			"demand_per_shift": generation["demand_per_working_shift"],
			"feasibility": "UNKNOWN",
		})
	source_dir = Path(__file__).resolve().parent
	manifest = {
		"schema": "sequence-nurse-n-shift-off-manifest-v1",
		"generator_version": VERSION,
		"configuration": _configuration(
			nurses,
			horizons,
			seeds,
			shift_off_percent_min,
			shift_off_percent_max,
			demand_percent_min,
			demand_percent_max,
			shift_off_enabled,
			demand_enabled,
		),
		"python_version": platform.python_version(),
		"instance_count": len(entries),
		"instances": entries,
		"source_sha256": {
			name: hashlib.sha256((source_dir / name).read_bytes()).hexdigest()
			for name in (
				"sequence_nurse_n_shift_off_dataset.py",
				"validate_sequence_nurse_n_shift_off.py",
				"validate_sequence_nurse_n.py",
				"validate_sequence_nurse.py",
			)
		},
	}
	_write_json(root / "manifest.json", manifest)
	with (root / "summary.csv").open("x", encoding="utf-8", newline="") as stream:
		writer = csv.DictWriter(stream, fieldnames=list(summaries[0]))
		writer.writeheader()
		writer.writerows(summaries)
	report = validate_dataset(root)
	_write_json(root / "validation.json", report)
	with (root / "README.md").open("x", encoding="utf-8", newline="\n") as stream:
		stream.write(
			"# SequenceNurse-N hard shift-off dataset\n\n"
			"Each instance samples one integer shift-off rate and one integer demand rate "
			"from the configured inclusive ranges.\n"
			"Each selected nurse-day forbids exactly one uniformly random working shift "
			"from D/E/N; it does not force a day off.\n"
			"Demand is a minimum for every day and D/E/N shift.\n"
			"shift_off_enabled and demand_enabled control whether those constraints apply.\n"
			"Disabling a component retains its sampled data and preserves the other component's data.\n"
			"No solver, witness, feasibility filter or runtime-based selection is used.\n"
			"The default bounds fix shift-off at 10% and demand at 20%.\n"
		)
	return report


def main(argv=None):
	parser = argparse.ArgumentParser(description=__doc__)
	parser.add_argument("--nurses", type=int, nargs="+", required=True)
	parser.add_argument("--days", type=int, nargs="+", default=list(HORIZONS))
	parser.add_argument("--seeds", type=int, nargs="+", required=True)
	parser.add_argument("--shift-off-percent-min", type=int, default=DEFAULT_SHIFT_OFF_PERCENT)
	parser.add_argument("--shift-off-percent-max", type=int, default=DEFAULT_SHIFT_OFF_PERCENT)
	parser.add_argument("--demand-percent-min", type=int, default=DEFAULT_DEMAND_PERCENT)
	parser.add_argument("--demand-percent-max", type=int, default=DEFAULT_DEMAND_PERCENT)
	parser.add_argument(
		"--no-shift-off",
		action="store_true",
		help="set shift_off_enabled=false; retain the sampled mask and percentage bounds",
	)
	parser.add_argument(
		"--no-demand",
		action="store_true",
		help="set demand_enabled=false; retain the sampled demand and percentage bounds",
	)
	parser.add_argument("--output", type=Path)
	parser.add_argument(
		"--dry-run",
		action="store_true",
		help="show configuration/counts only; no masks or files are created",
	)
	args = parser.parse_args(argv)
	nurses, horizons, seeds = (
		sorted(set(args.nurses)),
		sorted(set(args.days)),
		sorted(set(args.seeds)),
	)
	shift_min, shift_max = args.shift_off_percent_min, args.shift_off_percent_max
	demand_min, demand_max = args.demand_percent_min, args.demand_percent_max
	try:
		validate_percent_bounds("shift-off", shift_min, shift_max)
		validate_percent_bounds("demand", demand_min, demand_max)
		for n in nurses:
			for h in horizons:
				validate_sequence_nurse_n_dimensions(n, h)
	except ValueError as error:
		parser.error(str(error))
	preview = {
		"mode": "dry_run_no_generation",
		"nurses": nurses,
		"days": horizons,
		"seeds": seeds,
		"planned_instances": len(nurses) * len(horizons) * len(seeds),
		"shift_off_enabled": not args.no_shift_off,
		"demand_enabled": not args.no_demand,
		"shift_off_percent_bounds": {
			"minimum": shift_min,
			"maximum": shift_max,
		},
		"demand_percent_bounds": {
			"minimum": demand_min,
			"maximum": demand_max,
		},
		"feasibility": "not_checked",
	}
	if args.dry_run:
		print(_json_text(preview), end="")
		return 0
	if args.output is None:
		parser.error("--output is required unless --dry-run is used")
	try:
		report = generate_dataset(
			args.output,
			nurses,
			horizons,
			seeds,
			shift_off_enabled=not args.no_shift_off,
			demand_enabled=not args.no_demand,
			shift_off_percent_min=shift_min,
			shift_off_percent_max=shift_max,
			demand_percent_min=demand_min,
			demand_percent_max=demand_max,
		)
	except (ValueError, OSError) as error:
		parser.error(str(error))
	print(_json_text(report), end="")
	return 0


if __name__ == "__main__":
	raise SystemExit(main())
