#!/usr/bin/env python3
"""Plot sequenceNurse-1 time/RAM from whole, traceable canonical records."""

import argparse
from collections import Counter
import csv
from decimal import Decimal
from importlib.metadata import distributions
import json
import math
from pathlib import Path
import platform

from comparison_policy import ASSESSMENT, FORMULATION_ASSESSMENT, HADDOCK_BY_TASK, SEQUENCE_BINARY_FORMULATION
from single_nurse_one import ROOT, csv_content, export, plt, require, sha, write_text
from sequence_data_source import AUDIT, PACKAGE
from matplotlib.lines import Line2D
from matplotlib.ticker import FixedLocator, FuncFormatter, NullLocator
from theme import FONT_PROVENANCE, METHODS, STYLE, TIME_LABEL_S_LOG, WIDTH_IN

SOURCE = PACKAGE / "paper_selection/sequence_nurse_1_20261025.csv"
INVENTORY = PACKAGE / "ALL_RESULTS.csv"
OUTPUT = ROOT / "visualize/output/sequenceNurse_1_cadical_20261102"
HORIZONS = (40, 60, 80, 84, 100, 112, 140, 168)
PROFILES = {
    "ladder": ("Ladder / CaDiCaL 1.9.5 / direct PySAT", "ladder", "cadical195", "direct"),
    "pblib": ("PBLib BDD / CaDiCaL 1.9.5 / direct PySAT", "pblib", "cadical195", "direct"),
    "classic": ("Classic MiniCPP", "classic", "MiniCPP", ""),
    "haddock": ("HADDOCK 2022 / LR min-pi approx-exact", "haddock_2022_lr_minpi_approx_exact", "HADDOCK", ""),
    "gurobi_deno": ("Gurobi / DENO (D,E,N,O)", "gurobi", "Gurobi", ""),
    "gurobi_den": ("Gurobi / DEN (D,E,N)", "gurobi_3vars", "Gurobi", ""),
    "cplex_mip_deno": ("CPLEX MIP / DENO (D,E,N,O)", "cplex_mip", "CPLEX", ""),
    "cplex_mip_den": ("CPLEX MIP / DEN (D,E,N)", "cplex_mip_3vars", "CPLEX", ""),
    "cplex_cp_deno": ("CP Optimizer / DENO (D,E,N,O)", "cplex_cp", "CP Optimizer", ""),
    "cplex_cp_den": ("CP Optimizer / DEN (D,E,N)", "cplex_cp_3vars", "CP Optimizer", ""),
    "picat_deno": ("Picat CP / DENO (D,E,N,O)", "picat", "Picat CP", ""),
    "picat_den": ("Picat CP / DEN (D,E,N)", "picat_3vars", "Picat CP", ""),
}


def decimal(value):
    return Decimal(str(value)) if value not in ("", None) else None


def geomean(values):
    return math.exp(sum(math.log(value) for value in values) / len(values)) if values else None


def load_data():
    with SOURCE.open(encoding="utf-8-sig", newline="") as stream:
        table = list(csv.reader(stream))
    starts = [(i, label) for i, label in enumerate(table[0]) if label]
    columns = {label: (start, starts[index + 1][0] if index + 1 < len(starts) else len(table[0]))
               for index, (start, label) in enumerate(starts)}
    require(tuple(int(row[0]) for row in table[2:] if any(row)) == HORIZONS, "Different horizon grid")
    with INVENTORY.open(encoding="utf-8-sig", newline="") as stream:
        inventory = [row for row in csv.DictReader(stream) if row["benchmark"] == "sequenceNurse-1"]
    with AUDIT.open(encoding="utf-8-sig", newline="") as stream:
        audited = {row["result_path"]: row for row in csv.DictReader(stream)
                   if row["task"] == "sequenceNurse-1" and row["solver"] == "cadical195"}
    profiles, normalized = {}, []
    for profile, (label, method, solver, api) in PROFILES.items():
        start, end = columns[label]
        fields = table[1][start:end]
        records = {}
        for source_row in table[2:]:
            if not any(source_row):
                continue
            horizon = int(source_row[0])
            cell = dict(zip(fields, source_row[start:end]))
            status = cell["Status"].lower()
            candidates = [row for row in inventory
                          if (row["method"], row["solver"], row["api"], int(row["horizon"]), row["status"])
                          == (method, solver, api, horizon, status)
                          and decimal(row["real_time_s"]) == decimal(cell["Real time (s)"])
                          and decimal(row["runlim_space_mb"]) == decimal(cell["Peak RAM (MiB)"])
                          and decimal(row["runlim_real_s"]) == decimal(cell["Runlim real (s)"])]
            require(len(candidates) == 1, f"Ambiguous canonical/raw match: {profile}/H{horizon}")
            origin = candidates[0]
            path = PACKAGE / origin["result_path"]
            content = path.read_bytes()
            raw = json.loads(content)
            require((raw["method"], raw["solver"], raw.get("api") or "", raw["horizon"], raw["status"])
                    == (method, solver, api, horizon, status), "Raw identity mismatch")
            require(raw["benchmark"] == "sequenceNurse-1" and raw["mode"] == "one"
                    and raw["timeout_s"] == 600 and raw["memory_mb"] == 28672, "Different task/resource protocol")
            require(decimal(raw["real_time_s"]) == decimal(cell["Real time (s)"])
                    and decimal(raw["runlim_space_mb"]) == decimal(cell["Peak RAM (MiB)"])
                    and raw["runlim_space_mb"] > 0, "Raw/canonical metric mismatch")
            require(status in {"complete", "timeout"}, "New failure status needs a separate display rule")
            if status == "complete":
                require(raw["solutions"] == int(cell["Solutions"]) == 1
                        and raw["validation_status"] == cell["Validation"].lower() == "pass"
                        and 0 < raw["real_time_s"] < 600, "Completion lacks valid SAT witness")
            else:
                require(raw["real_time_s"] is None and not cell["Real time (s)"], "Timeout contains an exact completion time")
            if profile == "ladder":
                check = audited[origin["result_path"]]
                require(check["count_verdict"] == "matches_current" and check["result_sha256"] == sha(content)
                        and int(check["rebuilt_n_vars"]) == raw["n_vars"]
                        and int(check["rebuilt_n_clauses"]) == raw["n_clauses"], "Ladder legacy/current audit mismatch")
            for field, raw_fields in (("Variables", ("n_vars", "mip_variables", "cp_variables")),
                                      ("Constraints", ("n_clauses", "mip_constraints", "cp_constraints"))):
                if cell[field]:
                    count = next((raw.get(name) for name in raw_fields if raw.get(name) is not None), None)
                    require(int(cell[field]) == count, f"Canonical size differs for {profile}/H{horizon}: {field}")
            row = {"profile": profile, "source_column": label, "source_method": method,
                   "horizon": horizon, "status": status, "solutions": raw.get("solutions"),
                   "validation_status": raw.get("validation_status"), "real_time_s": raw["real_time_s"],
                   "runlim_space_mib": raw["runlim_space_mb"], "timeout_s": 600,
                   "time_marker_y_s": raw["real_time_s"] if status == "complete" else 600,
                   "time_marker_is_completion": status == "complete", "ram_run_completed": status == "complete",
                   "solver": solver, "api": api, "formulation": raw.get("formulation"),
                   "git_commit": raw["git_commit"], "result_path": origin["result_path"],
                   "result_sha256": sha(content)}
            records[horizon] = row
            normalized.append(row)
        profiles[profile] = records
    require(HADDOCK_BY_TASK["sequenceNurse-1"] == PROFILES["haddock"][1], "Different HADDOCK policy")
    return profiles, normalized


def select_profiles(profiles):
    chosen = {family: family for family in ("ladder", "pblib", "classic", "haddock")}
    decisions = {}
    for family in ("gurobi", "cplex_mip", "cplex_cp", "picat"):
        candidates = [family + "_deno", family + "_den"]
        complete = {name: {h for h, row in profiles[name].items() if row["status"] == "complete"}
                    for name in candidates}
        maximum = max(map(len, complete.values()))
        leaders = [name for name in candidates if len(complete[name]) == maximum]
        common = set.intersection(*(complete[name] for name in leaders))
        require(bool(common), "No common completed instance for model selection")
        scores = {name: geomean([profiles[name][h]["real_time_s"] for h in sorted(common)]) for name in leaders}
        chosen[family] = family + "_" + SEQUENCE_BINARY_FORMULATION
        decisions[family] = {"selected_profile": chosen[family],
                             "selection_rule": "author-fixed common DENO formulation for both Sequence tasks",
                             "best_observed_by_coverage_then_time": min(scores, key=scores.get),
                             "common_completed_for_descriptive_comparison": len(common),
                             "descriptive_geomean_s": scores, "candidates": {
                                 name: {"completed": len(complete[name]), "instances": 8,
                                        "own_completed_geomean_s": geomean([profiles[name][h]["real_time_s"]
                                                                          for h in sorted(complete[name])])}
                                 for name in candidates}}
    require(SEQUENCE_BINARY_FORMULATION == "deno" and
            all(chosen[family].endswith("_deno") for family in ("gurobi", "cplex_mip", "cplex_cp", "picat")),
            "Different author-approved common formulation")
    selected = {family: profiles[chosen[family]] for family in METHODS}
    return selected, chosen, decisions


def figure(selected, metric, *, time_min=0.04):
    fig, ax = plt.subplots(figsize=(WIDTH_IN, 3.6))
    fig.subplots_adjust(left=0.105, right=0.985, bottom=0.18, top=0.77)
    ax.set_xlim(35, 173)
    ax.set_xticks(HORIZONS)
    ax.set_yscale("log", base=10)
    if metric == "time":
        ax.set_ylim(time_min, 1000)
        ticks = ((0.02,) if time_min <= 0.02 else ()) + (0.05, 0.1, 0.5, 1, 5, 10, 50, 100, 600)
        field = "real_time_s"
        ax.axhline(600, color="#686F78", linewidth=0.8, linestyle=(0, (4, 3)), zorder=1)
        ylabel = TIME_LABEL_S_LOG
    else:
        ax.set_ylim(20, 10000)
        ticks = (20, 50, 100, 200, 500, 1000, 2000, 5000, 10000)
        field = "runlim_space_mib"
        ylabel = "Peak RAM (MiB, log scale)"
    ax.yaxis.set_major_locator(FixedLocator(ticks))
    ax.yaxis.set_major_formatter(FuncFormatter(lambda value, _: f"{value:g}"))
    ax.yaxis.set_minor_locator(NullLocator())
    ax.set_axisbelow(True)
    ax.grid(axis="y", color="#DFE4EA", linewidth=0.55)
    ax.spines[["top", "right"]].set_visible(False)
    handles = []
    for family, style in METHODS.items():
        rows = [selected[family][h] for h in HORIZONS]
        values = [row[field] if row["status"] == "complete" else math.nan for row in rows]
        require(all(not math.isfinite(value) or ax.get_ylim()[0] <= value <= ax.get_ylim()[1]
                    for value in values), "Completed point clipped")
        line, = ax.plot(HORIZONS, values, color=style["color"], marker=style["marker"],
                        linestyle=style["linestyle"], label=style["label"],
                        linewidth=1.8 if family == "ladder" else 1.15,
                        markersize=4.5 if family == "ladder" else 4,
                        markeredgecolor="white", markeredgewidth=0.35,
                        zorder=5 if family == "ladder" else 3)
        handles.append(line)
        require(list(line.get_xdata()) == list(HORIZONS), "Measured horizons moved")
        for row in rows:
            if row["status"] == "timeout":
                value = row["time_marker_y_s"] if metric == "time" else row[field]
                require(ax.get_ylim()[0] <= value <= ax.get_ylim()[1], "Timeout marker clipped")
                ax.scatter(row["horizon"], value, marker="^", s=30, facecolors="none",
                           edgecolors=style["color"], linewidths=1, zorder=7)
    handles.append(Line2D([], [], linestyle="none", marker="^", markerfacecolor="none",
                          markeredgecolor="#49515A", markersize=4.5,
                          label="TO (600 s)" if metric == "time" else "TO run"))
    order = [0, 3, 6, 1, 4, 7, 2, 5, 8]
    legend = fig.legend(handles=[handles[i] for i in order], loc="upper center", ncol=3,
                        bbox_to_anchor=(0.55, 0.995), fontsize=8.2, handlelength=1.7,
                        columnspacing=1.3, handletextpad=0.4, labelspacing=0.25, frameon=False)
    for text in legend.get_texts():
        if text.get_text() == "Ladder":
            text.set_fontweight("bold")
    ax.set_ylabel(ylabel)
    ax.set_xlabel("Horizon H (days)", labelpad=8)
    fig.canvas.draw()
    box, panel = legend.get_window_extent(), ax.get_window_extent()
    require(box.y0 > panel.y1 + 3 and box.y1 <= fig.bbox.y1, "Legend does not fit above axes")
    tick_boxes = [tick.get_window_extent() for tick in ax.get_xticklabels()]
    require(all(a.x1 < b.x0 for a, b in zip(tick_boxes, tick_boxes[1:])), "Horizon tick labels overlap")
    return fig


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    if OUTPUT.exists() and any(OUTPUT.iterdir()) and not args.overwrite:
        raise SystemExit("Inspect existing output before using --overwrite")
    profiles, candidates = load_data()
    selected, chosen, decisions = select_profiles(profiles)
    rows = [{"method_family": family, "method_label": METHODS[family]["label"], **row}
            for family, records in selected.items() for row in records.values()]
    require(len(rows) == 64 and sum(row["status"] == "timeout" for row in rows) == 2,
            "Unexpected selected coverage")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    figures = {}
    with plt.rc_context(STYLE):
        for metric in ("time", "ram"):
            stem = "sequenceNurse_1_all_methods_" + metric
            description = (
                "Eight fixed method configurations on the eight sequenceNurse-1 horizons. "
                "Ladder and DE: CaDiCaL 1.9.5/direct. "
                "Gurobi, CPLEX-CP, CPLEX-MIP and Picat-CP all use DENO. "
                "HADDOCK uses the approx-exact profile and times out at H=140 and H=168. "
                "Straight lines connect adjacent completed observations only. "
                + ("Hollow triangles at 600 seconds denote right-censored completion times."
                   if metric == "time" else "Hollow triangles show sampled peaks observed up to timeout.")
            )
            figures[stem] = export(figure(selected, metric), OUTPUT, stem,
                                    "sequenceNurse-1: " + metric, description)
    coverage = {family: dict(Counter(row["status"] for row in records.values())) for family, records in selected.items()}
    write_text(OUTPUT / "all_methods_data.csv", csv_content(rows))
    write_text(OUTPUT / "candidate_model_data.csv", csv_content(candidates))
    write_text(OUTPUT / "model_selection.json", json.dumps(decisions, indent=2) + "\n")
    write_text(OUTPUT / "method_styles.json", json.dumps(METHODS, indent=2) + "\n")
    write_text(OUTPUT / "captions.md", """# Proposed captions

**Time.** Total time of the evaluated methods on sequenceNurse-1. Hollow
triangles at the 600 s limit denote timeouts.

**RAM.** Peak RAM of the evaluated methods on sequenceNurse-1. Hollow triangles
show peaks observed up to timeout.

Configuration note: Ladder and DE both use CaDiCaL 1.9.5 through the direct API.
The eight original Ladder/CaDiCaL records are retained; DE uses the eight
author-approved replacement records from the 30 October campaign.
Gurobi, CPLEX-CP, CPLEX-MIP and Picat-CP all use DENO. The author selected one
common binary formulation for both sequenceNurse-1 and sequenceNurse-N after
comparing the two formulations on both benchmarks. Alternative DEN results
remain available for inspection; the displayed model is not selected per solver.
HADDOCK uses the previously selected approx-exact profile. Its only two timeouts
are H=140 and H=168. All remaining selected methods complete all eight runs.
RAM at timeouts is observed sampled peak for an incomplete run. Times remain
empty in source data for timeouts; 600 s is only the plotted censoring coordinate.
The figures have not been inserted into LaTeX.
""")
    script_dir = Path(__file__).parent
    source_paths = [SOURCE, INVENTORY, AUDIT, ROOT / ASSESSMENT, ROOT / FORMULATION_ASSESSMENT]
    manifest = {
        "phase": "sequenceNurse-1 discussion figures; no LaTeX changes",
        "sources_sha256": {path.relative_to(ROOT).as_posix(): sha(path.read_bytes()) for path in source_paths},
        "code_sha256": {name: sha((script_dir / name).read_bytes()) for name in
                        (Path(__file__).name, "single_nurse_one.py", "theme.py", "manuscript_fonts.py", "comparison_policy.py", "sequence_data_source.py")},
        "selected_profiles": chosen, "haddock_profile": HADDOCK_BY_TASK["sequenceNurse-1"],
        "model_selection_rule": "author-fixed DENO for all Boolean CP/MIP baselines in both Sequence benchmarks",
        "common_binary_formulation": SEQUENCE_BINARY_FORMULATION,
        "coverage": coverage, "instances": 8, "selected_records": 64, "verified_candidate_raw_records": len(candidates),
        "horizons": HORIZONS, "time_field": "real_time_s", "ram_field": "runlim_space_mb",
        "protocol": {"timeout_s": 600, "memory_limit_mib": 28672},
        "sat_comparison_limit": "Ladder and DE both CaDiCaL 1.9.5/direct; one recorded run per configuration/instance",
        "data_policy": "whole matching raw records; no timing/RAM mixing and no instance-wise profile minimum",
        "line_policy": "NaN at timeout; no connection across incomplete runs",
        "time_censoring": "plot timeout at 600 s only; retain missing exact completed time in CSV",
        "ram_censoring": "sampled peak before timeout; hollow triangles, no connection to complete runs",
        "scales": {"time": {"log_base": 10, "limits_s": [0.04, 1000]},
                   "ram": {"log_base": 10, "limits_mib": [20, 10000]}},
        "fonts": FONT_PROVENANCE, "environment": {"python": platform.python_version(), "platform": platform.system()},
        "uncertainty": "one recorded run per cell; no error bars or significance claims",
        "figures": figures,
    }
    write_text(OUTPUT / "manifest.json", json.dumps(manifest, indent=2) + "\n")
    write_text(OUTPUT / "requirements-plot.lock.txt", "\n".join(sorted(
        f"{dist.metadata['Name']}=={dist.version}" for dist in distributions())) + "\n")
    assets = sorted(path for path in OUTPUT.iterdir() if path.name != "SHA256SUMS")
    write_text(OUTPUT / "SHA256SUMS", "".join(f"{sha(path.read_bytes())}  {path.name}\n" for path in assets))
    print(json.dumps({"output": str(OUTPUT), "selected_profiles": chosen, "coverage": coverage, "figures": figures}, indent=2))


if __name__ == "__main__":
    main()
