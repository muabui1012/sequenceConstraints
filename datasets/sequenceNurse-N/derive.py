"""Reproduce the paired 10%-shift-off / 15%-demand dataset from frozen 10-20 inputs.

This is a dataset-local derivation, not a change to the standard generator.
New rate/ID metadata is built by that generator; its new random masks are
discarded and replaced by the source masks with explicit provenance.
"""

import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import sys


for ancestor in Path(__file__).resolve().parents:
    if (ancestor / "src" / "sequence_nurse_n_shift_off_dataset.py").is_file():
        sys.path.insert(0, str(ancestor))
        break
else:
    raise RuntimeError("Run this script from a SequenceConstraint checkout")

from src.sequence_nurse_n_shift_off_dataset import generate_dataset, validate_dataset


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, value):
    with path.open("w", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                indent=2, allow_nan=False) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    source, output = args.source.resolve(), args.output.resolve()
    if source == output or output.exists():
        parser.error("output must be a new directory, separate from the source")
    source_report = validate_dataset(source)
    manifest = read_json(source / "manifest.json")
    config = manifest["configuration"]
    assert source_report["instances_checked"] == 64
    assert config["shift_off_percent_bounds"] == {"minimum": 10, "maximum": 10}
    assert config["demand_percent_bounds"] == {"minimum": 20, "maximum": 20}
    assert config["shift_off_enabled"] is True and config["demand_enabled"] is True
    before = {path.relative_to(source).as_posix(): digest(path)
              for path in source.rglob("*") if path.is_file()}
    sources = {(entry["nurses"], entry["days"], entry["seed"]):
               (entry, read_json(source / entry["instance_path"]))
               for entry in manifest["instances"]}

    generate_dataset(output, config["nurses"], config["days"], config["seeds"],
                     shift_off_percent_min=10, shift_off_percent_max=10,
                     demand_percent_min=15, demand_percent_max=15)
    target_manifest = read_json(output / "manifest.json")
    paired = 0
    for entry in target_manifest["instances"]:
        previous_entry, previous = sources[(entry["nurses"], entry["days"], entry["seed"])]
        path = output / entry["instance_path"]
        instance = read_json(path)
        instance["hard_shift_off"] = previous["hard_shift_off"]
        instance["generation"]["shift_off_sampling"] = "copied_unchanged_from_source_instance"
        instance["generation"]["derivation"] = {
            "method": "replace_demand_preserve_hard_shift_off",
            "source_dataset": source.name,
            "source_instance_id": previous["instance_id"],
            "source_instance_path": previous_entry["instance_path"],
            "source_instance_sha256": previous_entry["instance_sha256"],
            "source_instance_seed": previous["generation"]["instance_seed"],
            "source_demand_percent": 20,
            "mask_sampling": "source RNG realization; new generator mask discarded",
        }
        for field in previous.keys() - {"instance_id", "generation", "demand"}:
            assert instance[field] == previous[field], field
        assert instance["demand"] == [dict.fromkeys(("D", "E", "N"), entry["nurses"] * 15 // 100)
                                       for _ in range(entry["days"])]
        write_json(path, instance)
        entry["instance_sha256"] = digest(path)
        paired += 1

    script_bytes = Path(__file__).read_bytes()
    (output / "derive.py").write_bytes(script_bytes)
    target_manifest["derivation"] = {
        "version": "paired_demand_only_v1",
        "method": "replace_demand_preserve_hard_shift_off",
        "source_dataset": source.name,
        "source_manifest_sha256": digest(source / "manifest.json"),
        "script": "derive.py",
        "script_sha256": hashlib.sha256(script_bytes).hexdigest(),
        "paired_instances": paired,
    }
    write_json(output / "manifest.json", target_manifest)
    with (output / "summary.csv").open(encoding="utf-8", newline="") as stream:
        summaries = list(csv.DictReader(stream))
    for row in summaries:
        _, previous = sources[(int(row["nurses"]), int(row["days"]), int(row["seed"]))]
        counts = Counter(item["shift"] for nurse in previous["hard_shift_off"] for item in nurse)
        for shift in ("D", "E", "N"):
            row[f"shift_off_{shift}"] = counts[shift]
    with (output / "summary.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(summaries[0]))
        writer.writeheader()
        writer.writerows(summaries)

    report = validate_dataset(output)
    for entry in target_manifest["instances"]:
        previous_entry, previous = sources[(entry["nurses"], entry["days"], entry["seed"])]
        instance = read_json(output / entry["instance_path"])
        assert instance["hard_shift_off"] == previous["hard_shift_off"]
        assert instance["generation"]["derivation"]["source_instance_sha256"] == previous_entry["instance_sha256"]
    assert before == {path.relative_to(source).as_posix(): digest(path)
                      for path in source.rglob("*") if path.is_file()}
    report.update({"source_dataset": source.name, "paired_shift_off_instances": paired,
                   "source_files_unchanged": True, "demand_percent": 15})
    write_json(output / "validation.json", report)
    readme = """# SequenceNurse-N: paired 10% shift-off / 15% demand

64 frozen instances: N={30,40,50,60,70,80,100,120},
H={40,60,80,84,100,112,140,168}, base seed 20260916.

Each nurse retains exactly the hard shift-off mask from the committed 10-20
dataset: ceil(0.10*H) distinct dates, each forbidding one D/E/N shift.
Demand is floor(0.15*N) for each D/E/N shift on every date, with >= semantics.
Both components are enabled. The seven original Sequence rules are unchanged.

This is a demand-only paired variant of
`sequence_nurse_n_shift10_demand20_v1_seed20260916`, not an independent draw.
The standard generator includes demand bounds in its RNG seed and would change
the masks at 15%. Here it supplies the new IDs/rate metadata; its new masks are
discarded. `generation.instance_seed` belongs to that metadata generation.
Actual mask provenance, including the source instance seed and SHA256, is
recorded separately in `generation.derivation`. Do not reproduce this paired
dataset by invoking the standard generator alone.

Reproduce from the repository's `new_experiments` directory into a NEW folder:

```bash
python -B datasets/sequence_nurse_n_shift10_demand15_paired_v1_seed20260916/derive.py \\
  --source datasets/sequence_nurse_n_shift10_demand20_v1_seed20260916 \\
  --output datasets/sequence_nurse_n_shift10_demand15_paired_v1_seed20260916_reproduced
```

The existing `run_sequence_nurse.py` runner accepts each instance through
`--instance PATH`. Point the batch script's dataset root at this directory
and use a separate result directory for this 10-15 run.
Instance JSON files, SHA256 manifest, summary and independent data validation
are included. No solver, witness, SAT filter or runtime selection was used.
Feasibility and runtime are not checked during dataset construction.
"""
    with (output / "README.md").open("w", encoding="utf-8", newline="\n") as stream:
        stream.write(readme)
    print(json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    main()
