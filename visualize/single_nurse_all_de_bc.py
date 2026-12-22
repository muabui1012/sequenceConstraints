"""Verified 600 s DE (BC) replacement supplied by the author on 28 October 2026.

Read whole records from the supplied archive. Never combine old timing with
new memory measurements. This module does not run solvers or write LaTeX.
"""

import csv
from decimal import Decimal
import hashlib
import io
import json
from pathlib import Path
import re
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
RUN_ID = "20261028_084722_25797c"
RUN = ROOT / "results" / RUN_ID
ARCHIVE = RUN.with_suffix(".zip")
ARCHIVE_SHA256 = "863b0c31c4d70ced9ceab75f53a0e016d4567b6bb811aa458e5550b97a0c5d6e"
GRID = {(c, h) for c in (1, 2, 3) for h in (40, 50, 60, 70, 80)}
SOURCE_NOTE = "DE (BC): 15 whole records from 20261028_084722_25797c; 600 s; all complete."


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_de_bc(reference_rows):
    require(sha(ARCHIVE) == ARCHIVE_SHA256, "DE (BC) archive checksum mismatch")
    expected_solutions = {}
    for row in reference_rows:
        if row["status"] == "complete":
            key = int(row["class_id"]), int(row["horizon"])
            count = int(row["solutions"])
            require(expected_solutions.setdefault(key, count) == count,
                    "Reference solution counts disagree")
    require(set(expected_solutions) == GRID, "Incomplete reference grid")
    cnf_path = ROOT / "visualize/output/singleNurse_cnf_table_20261027/singleNurse_cnf_sizes.csv"
    with cnf_path.open(encoding="utf-8", newline="") as stream:
        cnfs = {(("C-I", "C-II", "C-III").index(r["class"]) + 1, int(r["horizon"])):
                (int(r["de_initial_n_vars"]), int(r["de_initial_n_clauses"]))
                for r in csv.DictReader(stream)}
    sources, rows, seen = [ARCHIVE, cnf_path], [], set()
    with ZipFile(ARCHIVE) as archive:
        def read(relative):
            path = RUN / relative
            data = archive.read(f"{RUN_ID}/{relative}")
            require(path.read_bytes() == data, f"Extracted file differs from ZIP: {relative}")
            sources.append(path)
            return data.decode("utf-8")

        summary_rows = list(csv.DictReader(io.StringIO(read("summary.csv"))))
        require(len(summary_rows) == 15, "Unexpected ZIP summary count")
        summary = {(int(r["class_id"]), int(r["horizon"])): r for r in summary_rows}
        require(set(summary) == GRID, "Unexpected ZIP summary grid")
        paths = sorted(RUN.glob("*/result.json"))
        require(len(paths) == 15, "Unexpected DE (BC) run count")
        for path in paths:
            relative = path.relative_to(RUN).as_posix()
            raw = json.loads(read(relative), parse_float=Decimal)
            key = raw["class_id"], raw["horizon"]
            require(key in GRID and key not in seen, "Unexpected/duplicate DE (BC) instance")
            seen.add(key)
            require((raw["benchmark"], raw["method"], raw["mode"], raw["solver"],
                     raw["api"], raw["all_backend"])
                    == ("amongNurse", "pblib", "all", "cadical195", "direct", "projected"),
                    "Unexpected DE (BC) configuration")
            require(raw["timeout_s"] == 600 and raw["memory_mb"] == 28672,
                    "Unexpected DE (BC) resource limits")
            require(raw["status"] == "complete" and raw["enumeration_complete"] is True
                    and raw["child_exit_code"] == raw["runlim_exit_code"] == 0
                    and raw["runlim_status"] == "ok", "DE (BC) did not complete")
            require(raw["solutions"] == expected_solutions[key], "DE (BC) solution count mismatch")
            require((raw["n_vars"], raw["n_clauses"]) == cnfs[key], "DE (BC) initial CNF mismatch")
            require(0 < raw["real_time_s"] < 600 and raw["runlim_space_mb"] > 0,
                    "Invalid DE (BC) runtime/RAM")
            require(raw["runlim_sample_us"] == 5000 and raw["runlim_samples"] > 0,
                    "Unexpected runlim sampling protocol")
            for field in ("real_time_s", "runlim_space_mb", "solutions", "n_vars", "n_clauses"):
                require(Decimal(summary[key][field]) == raw[field], f"ZIP summary mismatch: {field}")
            directory = path.parent.relative_to(RUN).as_posix()
            require(Decimal(read(directory + "/real_time_s.txt").strip()) == raw["real_time_s"],
                    "Elapsed timer mismatch")
            require(read(directory + "/exit_code.txt").strip() == "0"
                    and not read(directory + "/stderr.log").strip(), "Unexpected process output")
            log = read(directory + "/runlim.log")
            for label, value in (("real time limit", 600), ("space limit", 28672),
                                 ("real", raw["runlim_real_s"]), ("space", raw["runlim_space_mb"]),
                                 ("samples", raw["runlim_samples"])):
                match = re.search(r"^\[runlim\] " + re.escape(label) + r":\s+([0-9.]+)", log, re.M)
                require(match and Decimal(match[1]) == value, f"Runlim log mismatch: {label}")
            stdout = read(directory + "/stdout.log")
            for label, field in (("solns", "solutions"), ("nvars", "n_vars"), ("nclauses", "n_clauses")):
                match = re.search('"' + label + r'"\s*:\s*(\d+)', stdout)
                require(match and int(match[1]) == raw[field], f"Solver stdout mismatch: {label}")
            rows.append({
                "config": "pblib_bc", "method_label": "DE (BC)", "source_method": "pblib",
                "class_id": str(key[0]), "horizon": str(key[1]), "status": raw["status"],
                "enumeration_complete": str(raw["enumeration_complete"]), "solutions": str(raw["solutions"]),
                "real_time_s": str(raw["real_time_s"]), "timeout_s": str(raw["timeout_s"]),
                "runlim_space_mib": str(raw["runlim_space_mb"]),
                "solver": raw["solver"], "api": raw["api"], "all_backend": raw["all_backend"],
                "result_path": path.relative_to(ROOT).as_posix(), "result_sha256": sha(path),
            })
    require(seen == GRID, "Incomplete DE (BC) grid")
    return rows, sources
