"""Opt-in native Tabular sidecar and validated projected model streaming.

No counter polling or signal-time access. Read this sidecar after process
termination as well as on successful completion; outer status stays separate.
"""

from __future__ import annotations

import json
import math
import os
from pathlib import Path
import subprocess
import time


METRICS_VERSION = "tabular-native-metrics-v2"
COUNTERS = ("conflicts", "decisions", "propagations", "restarts")
SCOPES = {
    "after_load": "native cumulative counters after DIMACS load, before first solve; not search partials",
    "final": "native cumulative counters after enumeration and model stdout flush, before solver destruction",
    "delta": "same native solver instance: enumeration including native model generation and output",
    "cnf_load": "native Solver creation + argument/configuration + input open + parse/import + input close; excludes pre-main startup and sidecar snapshot logging",
    "native_enumeration": "native search, enumeration and model output/flush; may block on Python pipe reads",
    "python_stream": "parent read/validate/count/write stream span; overlaps native enumeration; do not add",
}


def _uint(value) -> bool:
    return type(value) is int and value >= 0


def _valid_record(record: object) -> bool:
    if not isinstance(record, dict):
        return False
    event = record.get("event")
    if (record.get("metrics_version") != METRICS_VERSION
            or event not in ("after_load", "final")
            or not isinstance(record.get("solver_instance_id"), str)
            or not record["solver_instance_id"]
            or not _uint(record.get("monotonic_ns"))
            or not _uint(record.get("process_cpu_ns"))):
        return False
    counters = record.get("counters")
    if (not isinstance(counters, dict) or set(counters) != set(COUNTERS)
            or not all(_uint(counters[key]) for key in COUNTERS)):
        return False
    if event == "after_load" and record.get("native_result") is not None:
        return False
    if event == "final" and (type(record.get("native_result")) is not int
                             or record["native_result"] not in (0, 10, 20)):
        return False
    phases = record.get("phases")
    names = (("cnf_load_wall_s", "cnf_load_cpu_s") if event == "after_load"
             else ("native_enumeration_wall_s", "native_enumeration_cpu_s"))
    return (isinstance(phases, dict) and set(phases) == set(names)
            and all(type(phases[key]) in (int, float)
                    and math.isfinite(phases[key]) and phases[key] >= 0
                    for key in names))


def read_native_metrics(path: Path, run_status: str = "complete") -> dict:
    """Recover independently valid flushed records, even under timeout/memout.

    A malformed/truncated record never becomes a final snapshot. Valid earlier
    records are preserved. Delta requires matching instance, ordered clocks and
    non-decreasing counters, not merely two parseable dictionaries.
    """
    path = Path(path)
    snapshots = {"after_load": None, "final": None}
    errors = []
    accepted_events = []
    if path.is_file():
        with path.open("r", encoding="utf-8", errors="replace") as stream:
            for number, line in enumerate(stream, 1):
                if not line.strip():
                    continue
                try:
                    record = json.loads(line)
                except (json.JSONDecodeError, ValueError):
                    errors.append(f"line_{number}:malformed_json")
                    continue
                if not _valid_record(record):
                    errors.append(f"line_{number}:invalid_record")
                    continue
                event = record["event"]
                if snapshots[event] is not None:
                    errors.append(f"line_{number}:duplicate_{event}")
                    continue
                snapshots[event] = record
                accepted_events.append(event)
    else:
        errors.append("sidecar_missing")
    initial, final = snapshots["after_load"], snapshots["final"]
    delta = None
    if initial is None or final is None:
        delta_reason = "missing_valid_snapshot_pair"
    elif accepted_events != ["after_load", "final"]:
        delta_reason = "invalid_snapshot_order"
    elif initial["solver_instance_id"] != final["solver_instance_id"]:
        delta_reason = "solver_instance_mismatch"
    elif (final["monotonic_ns"] < initial["monotonic_ns"]
          or final["process_cpu_ns"] < initial["process_cpu_ns"]):
        delta_reason = "nonmonotonic_clock"
    elif any(final["counters"][key] < initial["counters"][key]
             for key in COUNTERS):
        delta_reason = "nonmonotonic_counters"
    else:
        delta = {key: final["counters"][key] - initial["counters"][key]
                 for key in COUNTERS}
        delta_reason = None
    reasons = {
        name: None if snapshot is not None else f"unavailable_{run_status}"
        for name, snapshot in snapshots.items()
    }
    phases = {}
    for snapshot in snapshots.values():
        if snapshot:
            phases.update(snapshot["phases"])
    return {
        "metrics_version": METRICS_VERSION,
        "run_status": run_status,
        "solver_instance_id": (initial or final or {}).get("solver_instance_id"),
        "snapshots": snapshots,
        "snapshot_reasons": reasons,
        "delta": delta,
        "delta_reason": delta_reason,
        "phases": phases,
        "scopes": SCOPES,
        "errors": errors,
        "complete": run_status == "complete" and delta is not None and not errors,
        "solver_seed": None,
    }


def count_with_metrics(
    solver_binary: Path,
    cnf_path: Path,
    n_projected: int,
    schedule_path: Path | None = None,
    *,
    metrics_path: Path,
) -> dict:
    """Keep '-q --enum_total' and all options, enabling only the sidecar env.

    The outer runner owns timeout/process-tree cleanup. If it terminates this
    worker, recover the flushed sidecar using read_native_metrics afterwards.
    """
    metrics_path = Path(metrics_path).resolve()
    if metrics_path.exists():
        raise FileExistsError(f"refusing to overwrite metrics: {metrics_path}")
    if not _uint(n_projected) or not n_projected:
        raise ValueError("n_projected must be a positive integer")
    command = [str(solver_binary), "-q", "--enum_total", str(cnf_path)]
    environment = dict(os.environ, SEQUENCE_TABULAR_METRICS=str(metrics_path))
    model_lines, reported_count, waiting_for_count = 0, None, False
    started = time.perf_counter()
    process = subprocess.Popen(command, stdout=subprocess.PIPE, text=True,
                               bufsize=1, env=environment)
    output = None
    stream_started, cpu_started = time.perf_counter(), time.process_time()
    try:
        if schedule_path is not None:
            output = Path(schedule_path).open("x", encoding="utf-8", newline="\n")
        assert process.stdout is not None
        expected = set(range(1, n_projected + 1))
        for raw_line in process.stdout:
            line = raw_line.strip()
            if not line:
                continue
            if waiting_for_count:
                reported_count = int(line)
                if reported_count < 0:
                    raise RuntimeError("negative native model count")
                waiting_for_count = False
            elif line == "s MODEL COUNT":
                if reported_count is not None:
                    raise RuntimeError("duplicate native model count")
                waiting_for_count = True
            else:
                if reported_count is not None:
                    raise RuntimeError("model after final native model count")
                literals = [int(value) for value in line.split()]
                if (len(literals) != n_projected
                        or {abs(value) for value in literals} != expected):
                    raise RuntimeError("TabularAllSAT returned a non-projected model line")
                if output:
                    schedule = [0] * n_projected
                    for literal in literals:
                        schedule[abs(literal) - 1] = int(literal > 0)
                    output.write(json.dumps(schedule, separators=(",", ":")) + "\n")
                model_lines += 1
        return_code = process.wait()
    except BaseException:
        if process.poll() is None:
            process.kill()
        process.wait()
        raise
    finally:
        if output:
            output.close()
        if process.stdout:
            process.stdout.close()
    stream_wall = time.perf_counter() - stream_started
    stream_cpu = time.process_time() - cpu_started
    elapsed = time.perf_counter() - started
    if (return_code != 20 or waiting_for_count or reported_count is None
            or reported_count != model_lines):
        raise RuntimeError(
            f"TabularAllSAT enumeration incomplete: exit={return_code}, "
            f"reported={reported_count}, model_lines={model_lines}")
    metrics = read_native_metrics(metrics_path, run_status="complete")
    if not metrics["complete"]:
        raise RuntimeError(f"TabularAllSAT metrics incomplete: {metrics}")
    return {
        "solutions": reported_count,
        "model_lines": model_lines,
        "solver_exit_code": return_code,
        "solver_wall_s": elapsed,
        "enumeration_complete": True,
        "python_stream_wall_s": stream_wall,
        "python_stream_cpu_s": stream_cpu,
        "native_metrics": metrics,
    }
