"""Verify the archived results and check all stored schedules without extracting logs."""

import csv
import hashlib
import json
from pathlib import Path
import sys
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.sequence_nurse_n.shift_off_instance import load_sequence_nurse_n_instance_auto
from src.validate_among_nurse import validate_among_nurse_schedule
from src.validate_sequence_nurse import validate_sequence_nurse_schedule
from src.validate_sequence_nurse_n_shift_off import validate_sequence_nurse_n_shift_off_schedule


def check_schedule(row, schedule, instances):
    horizon = int(row["horizon"])
    if row["task"].startswith("singleNurse"):
        validate_among_nurse_schedule(schedule, horizon, int(row["class_id"]))
    elif row["task"] == "sequenceNurse-1":
        validate_sequence_nurse_schedule(schedule, horizon)
    elif row["task"] == "sequenceNurse-N":
        key = (int(row["nurses"]), horizon)
        if key not in instances:
            directory = ROOT / "datasets/sequenceNurse-N/instances"
            path, = directory.glob(f"*_N{key[0]}_H{horizon}_*.json")
            instances[key] = load_sequence_nurse_n_instance_auto(path)
        validate_sequence_nurse_n_shift_off_schedule(instances[key], schedule)
    else:
        raise ValueError(row["task"])


def main():
    folder = ROOT / "results"
    sources = [(folder / "paper_selection/all_methods_data.csv", 1269)]
    for method in ("artigues_sat2", "artigues_sat3", "global_prefix"):
        sources.append((folder / "supplementary" / method / "summary.csv", 117))
    instances, seen, schedules = {}, set(), 0
    with ZipFile(folder / "logs.zip") as logs:
        broken = logs.testzip()
        if broken is not None:
            raise ValueError(f"Corrupt ZIP entry {broken}")
        for source, expected in sources:
            with source.open(encoding="utf-8", newline="") as stream:
                rows = list(csv.DictReader(stream))
            if len(rows) != expected:
                raise ValueError(f"Unexpected row count in {source}")
            for row in rows:
                name = Path(row["result_path"]).relative_to("results").as_posix()
                if name in seen:
                    raise ValueError(f"Duplicate result {name}")
                seen.add(name)
                data = logs.read(name)
                if expected == 1269 and hashlib.sha256(data).hexdigest() != row["result_sha256"]:
                    raise ValueError(f"SHA-256 mismatch for {name}")
                schedule = json.loads(data).get("schedule")
                if schedule is not None:
                    check_schedule(row, schedule, instances)
                    schedules += 1
        if seen != {p for p in logs.namelist() if p.endswith("/result.json")}:
            raise ValueError("CSV and archive entries differ")
    print(f"Verified {len(seen)} records, 1269 SHA-256 digests and {schedules} schedules.")


if __name__ == "__main__":
    main()
