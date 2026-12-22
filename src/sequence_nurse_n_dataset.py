"""Generate sequenceNurse-N data: uniform 10% hard day-off and fixed 20% demand.

No solver, witness, SAT filtering or timing-based selection is used. N and seeds
are explicit; the default horizons cover both Bergman and ISCIT grids.
"""

import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import platform
import random

from .validate_sequence_nurse_n import validate_sequence_nurse_n_instance


VERSION = "10_20_uniform_v1"
HORIZONS = (40, 60, 80, 84, 100, 112, 140, 168)
RULES = (
	(("D", "E", "N"), 28, 20, 28), (("O",), 14, 4, 14),
	(("N",), 14, 1, 4), (("E",), 14, 4, 8), (("N",), 2, 0, 1),
	(("E", "N"), 7, 2, 4), (("D", "E", "N"), 7, 0, 6),
)


def _dimensions(nurses, horizon):
	if type(nurses) is not int or nurses < 2 or type(horizon) is not int or horizon < 28:
		raise ValueError("requires integer N>=2 and H>=28")


def fixed_demand(nurses):
	if type(nurses) is not int or nurses < 2:
		raise ValueError("nurses must be an integer >= 2")
	return {shift: nurses // 5 for shift in ("D", "E", "N")}


def hard_off_count(horizon):
	if type(horizon) is not int or horizon < 28:
		raise ValueError("horizon must be an integer >= 28")
	return (horizon + 9) // 10


def build_instance(nurses, horizon, seed):
	_dimensions(nurses, horizon)
	if type(seed) is not int:
		raise ValueError("seed must be an integer")
	label = f"{VERSION}|{nurses}|{horizon}|{seed}"
	instance_seed = int.from_bytes(hashlib.sha256(label.encode("ascii")).digest()[:8], "big")
	rng = random.Random(instance_seed)
	count = hard_off_count(horizon)
	demand = fixed_demand(nurses)
	instance = {
		"schema": "sequence-nurse-n-instance-v2",
		"instance_id": f"sequence_nurse_n_{VERSION}_N{nurses}_H{horizon}_seed{seed}",
		"nurses": nurses, "days": horizon, "shifts": ["D", "E", "N", "O"],
		"assignment_semantics": "exactly_one_shift_per_nurse_per_day",
		"index_base": 1, "window_semantics": "all_full_windows_no_wrap",
		"sequence_constraints": [
			{"shifts": list(shifts), "window": window, "lower": lower, "upper": upper}
			for shifts, window, lower, upper in RULES
		],
		"hard_day_off": [sorted(rng.sample(range(1, horizon + 1), count)) for _ in range(nurses)],
		"coverage_semantics": "minimum_per_day_per_working_shift",
		"demand": [dict(demand) for _ in range(horizon)],
		"generation": {
			"version": VERSION, "seed": seed, "instance_seed": instance_seed,
			"hard_off_rate": "1/10", "hard_off_count_per_nurse": count,
			"off_count_rounding": "ceil(H/10)",
			"off_sampling": "uniform_without_replacement_whole_horizon",
			"demand_rate_per_working_shift": "1/5", "demand_rounding": "floor(N/5)",
			"feasibility": "UNKNOWN", "uses_witness": False,
			"selection_by_solver_status": False, "selection_by_solver_runtime": False,
		},
	}
	validate_sequence_nurse_n_instance(instance)
	return instance


def _json_text(value):
	return json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n"


def _write_json(path, value):
	text = _json_text(value)
	with path.open("x", encoding="utf-8", newline="\n") as stream:
		stream.write(text)
	return hashlib.sha256(text.encode("utf-8")).hexdigest()


def validate_dataset(root):
	root = Path(root).resolve()
	manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
	if manifest.get("schema") != "sequence-nurse-n-manifest-v2":
		raise ValueError("unknown manifest schema")
	config, entries = manifest["configuration"], manifest["instances"]
	expected = Counter((n, h, s) for n in config["nurses"] for h in config["days"] for s in config["seeds"])
	observed = Counter((e["nurses"], e["days"], e["seed"]) for e in entries)
	if not entries or manifest["instance_count"] != len(entries) or observed != expected:
		raise ValueError("manifest instance grid/count mismatch")
	listed = set()
	for entry in entries:
		path = (root / entry["instance_path"]).resolve()
		if not path.is_relative_to(root / "instances") or path.suffix != ".json" or not path.is_file() or path in listed:
			raise ValueError("invalid/duplicate instance path")
		listed.add(path)
		content = path.read_bytes()
		if hashlib.sha256(content).hexdigest() != entry["instance_sha256"]:
			raise ValueError(f"instance checksum mismatch: {entry['instance_id']}")
		instance = json.loads(content)
		validate_sequence_nurse_n_instance(instance)
		if (instance["instance_id"], instance["nurses"], instance["days"], instance["generation"]["seed"]) != (
			entry["instance_id"], entry["nurses"], entry["days"], entry["seed"]):
			raise ValueError("manifest/instance identity mismatch")
	if listed != {path.resolve() for path in (root / "instances").glob("*.json")}:
		raise ValueError("instance inventory mismatch")
	return {"schema": "sequence-nurse-n-validation-v2", "data_valid": True,
		"instances_checked": len(entries), "feasibility": "not_checked", "schedules_checked": 0}


def generate_dataset(output, nurses, horizons, seeds):
	grid = [(n, h, s) for n in sorted(set(nurses)) for h in sorted(set(horizons)) for s in sorted(set(seeds))]
	if not grid:
		raise ValueError("N/H/seed grids must be non-empty")
	for n, h, s in grid:
		_dimensions(n, h)
		if type(s) is not int:
			raise ValueError("seeds must be integers")
	root = Path(output).expanduser().resolve()
	# Exclusive directory creation prevents overwriting an earlier dataset.
	root.mkdir()
	(root / "instances").mkdir()
	entries, summaries = [], []
	for n, h, s in grid:
		instance = build_instance(n, h, s)
		relative = f"instances/{instance['instance_id']}.json"
		digest = _write_json(root / relative, instance)
		entries.append({"instance_id": instance["instance_id"], "nurses": n, "days": h, "seed": s,
			"instance_path": relative, "instance_sha256": digest, "feasibility": "UNKNOWN"})
		residues = [len({(d - 1) % 14 for d in row}) for row in instance["hard_day_off"]]
		summaries.append({"instance_id": instance["instance_id"], "nurses": n, "days": h, "seed": s,
			"hard_off_per_nurse": hard_off_count(h), "hard_off_density": hard_off_count(h) / h,
			"demand_D": n // 5, "demand_E": n // 5, "demand_N": n // 5,
			"off_residues_min": min(residues), "off_residues_max": max(residues), "feasibility": "UNKNOWN"})
	source_dir = Path(__file__).resolve().parent
	manifest = {"schema": "sequence-nurse-n-manifest-v2", "generator_version": VERSION,
		"configuration": {"nurses": sorted(set(nurses)), "days": sorted(set(horizons)), "seeds": sorted(set(seeds))},
		"python_version": platform.python_version(), "instance_count": len(entries), "instances": entries,
		"source_sha256": {name: hashlib.sha256((source_dir / name).read_bytes()).hexdigest()
			for name in ("sequence_nurse_n_dataset.py", "validate_sequence_nurse_n.py", "validate_sequence_nurse.py")}}
	_write_json(root / "manifest.json", manifest)
	with (root / "summary.csv").open("x", encoding="utf-8", newline="") as stream:
		writer = csv.DictWriter(stream, fieldnames=list(summaries[0]))
		writer.writeheader()
		writer.writerows(summaries)
	report = validate_dataset(root)
	_write_json(root / "validation.json", report)
	with (root / "README.md").open("x", encoding="utf-8", newline="\n") as stream:
		stream.write("# sequenceNurse-N 10–20, uniform hard day-off\n\n"
			"Each nurse has ceil(H/10) distinct hard day-off dates, sampled uniformly over 1..H.\n"
			"Every day requires at least floor(N/5) nurses for each of D/E/N; no demand for O.\n"
			"The seven original full-window rules and daily exactly-one D/E/N/O are unchanged.\n"
			"No witness, feasibility filtering or solver runtime is used in generation.\n"
			"Instance status is UNKNOWN. validation.json checks data/integrity, not SAT/UNSAT.\n"
			"N/H/seeds and file checksums are in manifest.json. Many instances may be UNSAT.\n")
	return report


def main(argv=None):
	parser = argparse.ArgumentParser(description=__doc__)
	parser.add_argument("--nurses", type=int, nargs="+", required=True)
	parser.add_argument("--days", type=int, nargs="+", default=list(HORIZONS))
	parser.add_argument("--seeds", type=int, nargs="+", required=True)
	parser.add_argument("--output", type=Path)
	parser.add_argument("--dry-run", action="store_true", help="show configuration/counts only; no masks or file writes")
	args = parser.parse_args(argv)
	nurses, horizons, seeds = sorted(set(args.nurses)), sorted(set(args.days)), sorted(set(args.seeds))
	try:
		for n in nurses:
			for h in horizons:
				_dimensions(n, h)
	except ValueError as error:
		parser.error(str(error))
	if args.dry_run:
		print(_json_text({"mode": "dry_run_no_generation", "nurses": nurses, "days": horizons, "seeds": seeds,
			"planned_instances": len(nurses) * len(horizons) * len(seeds),
			"demand_by_nurses": {str(n): fixed_demand(n) for n in nurses},
			"hard_off_by_days": {str(h): hard_off_count(h) for h in horizons}, "feasibility": "not_checked"}), end="")
		return 0
	if args.output is None:
		parser.error("--output is required unless --dry-run is used")
	try:
		report = generate_dataset(args.output, nurses, horizons, seeds)
	except (ValueError, OSError) as error:
		parser.error(str(error))
	print(_json_text(report), end="")
	return 0


if __name__ == "__main__":
	raise SystemExit(main())
