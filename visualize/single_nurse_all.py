#!/usr/bin/env python3
"""Preview all main AllSAT configurations, explicitly retaining censored runs."""

import argparse
from collections import Counter, defaultdict
import csv
from importlib.metadata import distributions
import json
import math
from pathlib import Path

from single_nurse_one import (
    AUDIT, PACKAGE, ROOT, SELECTION, csv_content, export, plt, require, sha, write_text,
)
from matplotlib.lines import Line2D
from matplotlib.ticker import FixedLocator, FuncFormatter, NullLocator
from single_nurse_all_style import ALL_METHODS, method_legend
from single_nurse_all_de_bc import SOURCE_NOTE, load_de_bc
from theme import CLASSES, FONT_PROVENANCE, HORIZONS, LINE_LAYOUT, STYLE, TIME_LABEL_S_LOG, WIDTH_IN
from comparison_policy import include_in_main, manifest_policy, method_family

DEFAULT_OUTPUT = ROOT / "visualize/output/singleNurse_all_selected_20261028"
MANUSCRIPT_ASSETS = ROOT / "results/generated_manuscript_assets/amongNurse_all"
GRID = {(c, h) for c in CLASSES for h in HORIZONS}


def config_key(data):
    if data["method"] == "ladder":
        if data["solver"] == "TabularAllSAT" and data["all_backend"] == "tabularallsat":
            return "ladder_tab"
        require(data["solver"] == "cadical195" and data["api"] == "direct"
                and data["all_backend"] == "projected", "Unexpected Ladder enumeration configuration")
        return "ladder_bc"
    if data["method"] == "pblib":
        require(data["solver"] == "TabularAllSAT" and data["all_backend"] == "tabularallsat",
                "Unexpected DE enumeration configuration")
    return method_family(data["method"])


def load_all_data():
    with AUDIT.open(encoding="utf-8-sig", newline="") as stream:
        audited = {(row["solver"], int(row["class_id"]), int(row["horizon"])): row
                   for row in csv.DictReader(stream) if row["task"] == "singleNurse-all"
                   and row["solver"] in {"cadical195", "TabularAllSAT"}}
    require(len(audited) == 30, "Incomplete main Ladder AllSAT size audit")
    selected, rows = defaultdict(dict), []
    for line in SELECTION.read_text(encoding="utf-8").splitlines():
        item = json.loads(line)
        data, meta = item["result"], item["provenance"]
        if data["mode"] != "all" or not include_in_main(item):
            continue
        config, key = config_key(data), (data["class_id"], data["horizon"])
        require(config in ALL_METHODS and key in GRID and key not in selected[config], "Unexpected or duplicate cell")
        require(data["benchmark"] == "amongNurse" and data["timeout_s"] == 600 and data["memory_mb"] == 28672,
                "Inconsistent AllSAT benchmark or resource protocol")
        require(data["status"] in {"complete", "timeout"}, "Unanticipated status requires separate presentation")
        source = PACKAGE / meta["selected_result_path"]
        content = source.read_bytes()
        require(sha(content) == meta["selected_result_sha256"] and json.loads(content) == data,
                "Selected record differs from its raw source")
        require(meta["selected_result_path"] == meta["timing_result_path"] == meta["memory_result_path"],
                "Mixed-source record")
        complete = data["status"] == "complete"
        if complete:
            require(data["enumeration_complete"] is True and isinstance(data["solutions"], int)
                    and data["solutions"] > 0, "Completion does not establish exhaustive enumeration")
            require(data["real_time_s"] is not None and math.isfinite(data["real_time_s"])
                    and 0 < data["real_time_s"] < data["timeout_s"], "Invalid completed runtime")
        else:
            require(data.get("enumeration_complete") is not True, "Timeout marked enumeration complete")
        ram = data["runlim_space_mb"]
        require(ram is not None and math.isfinite(ram) and ram > 0, "Invalid RAM observation")
        if config.startswith("ladder_"):
            check = audited[(data["solver"], *key)]
            require(check["count_verdict"] == "matches_current"
                    and int(check["rebuilt_n_vars"]) == data["n_vars"]
                    and int(check["rebuilt_n_clauses"]) == data["n_clauses"], "Ladder count/version mismatch")
        selected[config][key] = item
        rows.append({"config": config, "method_label": ALL_METHODS[config]["label"],
                     "method_family": method_family(data["method"]), "source_method": data["method"], "class_id": key[0],
                     "class_label": CLASSES[key[0]]["label"], "horizon": key[1],
                     "status": data["status"], "enumeration_complete": data.get("enumeration_complete"),
                     "solutions": data.get("solutions"), "real_time_s": data["real_time_s"],
                     "timeout_s": data["timeout_s"],
                     "time_marker_y_s": data["real_time_s"] if complete else data["timeout_s"],
                     "time_marker_is_completion": complete, "runlim_space_mib": ram,
                     "ram_run_completed": complete, "solver": data["solver"], "api": data["api"],
                     "all_backend": data["all_backend"], "result_path": meta["selected_result_path"],
                     "result_sha256": meta["selected_result_sha256"]})
    require(set(selected) == set(ALL_METHODS) - {"pblib_bc"}
            and all(set(records) == GRID for records in selected.values()),
            "Nine canonical configurations must share all 15 instances")
    replacement, replacement_sources = load_de_bc(rows)
    for row in replacement:
        key = int(row["class_id"]), int(row["horizon"])
        raw = json.loads((ROOT / row["result_path"]).read_text(encoding="utf-8"))
        selected["pblib_bc"][key] = {"result": raw}
        rows.append({
            "config": "pblib_bc", "method_label": ALL_METHODS["pblib_bc"]["label"],
            "method_family": "pblib", "source_method": "pblib", "class_id": key[0],
            "class_label": CLASSES[key[0]]["label"], "horizon": key[1],
            "status": raw["status"], "enumeration_complete": raw["enumeration_complete"],
            "solutions": raw["solutions"], "real_time_s": raw["real_time_s"], "timeout_s": raw["timeout_s"],
            "time_marker_y_s": raw["real_time_s"], "time_marker_is_completion": True,
            "runlim_space_mib": raw["runlim_space_mb"], "ram_run_completed": True,
            "solver": raw["solver"], "api": raw["api"], "all_backend": raw["all_backend"],
            "result_path": row["result_path"], "result_sha256": row["result_sha256"],
        })
    require(set(selected) == set(ALL_METHODS) and all(set(records) == GRID for records in selected.values()),
            "Ten fixed configurations must share all 15 instances")
    counts = {}
    for key in GRID:
        values = {item["result"]["solutions"] for records in selected.values()
                  if (item := records[key])["result"]["status"] == "complete"}
        require(len(values) == 1, "Completed configurations disagree on the solution count")
        counts[f"{CLASSES[key[0]]['label']}/H{key[1]}"] = values.pop()
    rows.sort(key=lambda row: (list(ALL_METHODS).index(row["config"]), row["class_id"], row["horizon"]))
    return selected, rows, counts, replacement_sources


def plot(selected, metric):
    fig, axes = plt.subplots(1, 3, figsize=(WIDTH_IN, 3.6), sharex=True, sharey=True)
    fig.subplots_adjust(**LINE_LAYOUT)
    handles = []
    for ax, (class_id, class_style) in zip(axes, CLASSES.items()):
        ax.set_xlim(38, 82)
        ax.set_xticks(HORIZONS)
        ax.set_yscale("log", base=10)
        if metric == "time":
            ax.set_ylim(0.01, 900)
            ticks = (0.01, 0.1, 1, 10, 100, 600)
        else:
            ax.set_ylim(20, 2000)
            ticks = (20, 50, 100, 200, 500, 1000, 2000)
        ax.yaxis.set_major_locator(FixedLocator(ticks))
        ax.yaxis.set_major_formatter(FuncFormatter(lambda value, _: f"{value:g}"))
        ax.yaxis.set_minor_locator(NullLocator())
        ax.set_axisbelow(True)
        ax.grid(axis="y", color="#DFE4EA", linewidth=0.55)
        ax.spines[["top", "right"]].set_visible(False)
        ax.set_title(class_style["label"], pad=8)
        timeout_in_panel = False
        for config, style in ALL_METHODS.items():
            records = [selected[config][(class_id, h)]["result"] for h in HORIZONS]
            # NaN explicitly breaks the line across censored cells, for both metrics.
            completed = [data["real_time_s" if metric == "time" else "runlim_space_mb"]
                         if data["status"] == "complete" else math.nan for data in records]
            require(all(not math.isfinite(value) or ax.get_ylim()[0] <= value <= ax.get_ylim()[1]
                        for value in completed), "Completed observation clipped")
            line, = ax.plot(HORIZONS, completed, color=style["color"], marker=style["marker"],
                            linestyle=style["linestyle"], label=style["label"],
                            linewidth=1.6 if config.startswith("ladder_") else 1.15,
                            markersize=4.3 if config.startswith("ladder_") else 4,
                            markeredgecolor="white", markeredgewidth=0.35,
                            zorder=5 if config.startswith("ladder_") else 3)
            if class_id == 1:
                handles.append(line)
            for horizon, data in zip(HORIZONS, records):
                if data["status"] == "timeout":
                    timeout_in_panel = True
                    value = data["timeout_s"] if metric == "time" else data["runlim_space_mb"]
                    require(ax.get_ylim()[0] <= value <= ax.get_ylim()[1], "Censored marker clipped")
                    nested = config == "picat_sat" and metric == "time"
                    ax.scatter(horizon, value, marker="^", s=65 if nested else 30, facecolors="none",
                               edgecolors=style["color"], linewidths=1, zorder=6 if nested else 7)
        if timeout_in_panel and metric == "time":
            ax.axhline(600, color="#686F78", linewidth=0.8, linestyle=(0, (4, 3)), zorder=1)
    axes[0].set_ylabel(TIME_LABEL_S_LOG if metric == "time" else "Peak RAM (MiB, log scale)")
    fig.text(0.55, 0.055, "Horizon H (days)", ha="center", fontsize=9,
             fontweight=STYLE["axes.labelweight"])
    timeout_handle = Line2D([], [], linestyle="none", marker="^", markerfacecolor="none",
                           markeredgecolor="#49515A", markersize=4.5,
                           label="TO (600 s)" if metric == "time" else "TO run")
    method_legend(axes[0], handles, timeout_handle)
    return fig


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--install", action="store_true",
                        help="replace the two manuscript figure PDFs within an author-approved scope")
    args = parser.parse_args()
    directory = args.output.resolve()
    require(directory.is_relative_to((ROOT / "visualize/output").resolve()), "Output outside visualize/output")
    if directory.exists() and any(directory.iterdir()) and not args.overwrite:
        raise SystemExit("Inspect existing files before using --overwrite")
    selected, rows, counts, replacement_sources = load_all_data()
    timeout_rows = [row for row in rows if row["status"] == "timeout"]
    timeout_names = ", ".join(f"{row['method_label']}/{row['class_label']}/H{row['horizon']}" for row in timeout_rows)
    complete_count = sum(row["status"] == "complete" for row in rows)
    directory.mkdir(parents=True, exist_ok=True)
    figures = {}
    with plt.rc_context(STYLE):
        for metric in ("time", "ram"):
            stem = f"singleNurse_all_all_methods_{metric}"
            description = (
                "Ten fixed configurations of eight method families on 15 singleNurse-all instances. "
                "Ladder (Tab) and DE (Tab) use TabularAllSAT; Ladder (BC) and DE (BC) use "
                "projected blocking with CaDiCaL 1.9.5. Three class panels share a logarithmic y axis. "
                f"Timeout observations: {timeout_names}. Lines connect adjacent completed runs only. "
                + ("Hollow triangles at 600 seconds show right-censored completion times, not exact runtimes."
                   if metric == "time" else
                   "Hollow triangles show peak RAM sampled before timeout, not peaks of completed enumerations.")
            )
            figures[stem] = export(plot(selected, metric), directory, stem,
                                    "singleNurse-all: " + metric, description)
    stats = {config: {"label": ALL_METHODS[config]["label"],
                      "statuses": dict(Counter(item["result"]["status"] for item in records.values()))}
             for config, records in selected.items()}
    write_text(directory / "all_methods_data.csv", csv_content(rows))
    write_text(directory / "statistics.json", json.dumps({"coverage": stats, "complete_solution_counts": counts}, indent=2) + "\n")
    write_text(directory / "method_styles.json", json.dumps(ALL_METHODS, indent=2) + "\n")
    write_text(directory / "captions.md", f"""# Proposed captions for discussion

**Time.** Total time of the evaluated methods on singleNurse-all. Hollow
triangles at the 600 s limit denote timeouts.

**RAM.** Peak RAM of the evaluated methods on singleNurse-all. Hollow triangles
show peaks observed up to timeout.

Tab denotes TabularAllSAT; BC denotes projected blocking clauses with
CaDiCaL 1.9.5, for both Ladder and DE. The ten configurations
belong to the eight fixed method families. Each configuration has 15 selected
runs. There are {complete_count} completed enumerations and {len(timeout_rows)} timeouts; completed solution
counts agree for every instance. Lines break at timeouts in both figures.
The RAM values at timeouts describe only the observed incomplete runs.
The --install option copies the two PDFs to the existing manuscript asset paths.
""")
    script_dir = Path(__file__).parent
    manifest = {
        "phase": "singleNurse-all preview; no LaTeX changes",
        "source_selection": SELECTION.relative_to(ROOT).as_posix(),
        "source_selection_sha256": sha(SELECTION.read_bytes()),
        "version_audit": AUDIT.relative_to(ROOT).as_posix(), "version_audit_sha256": sha(AUDIT.read_bytes()),
        "code_sha256": {name: sha((script_dir / name).read_bytes()) for name in
                        (Path(__file__).name, "single_nurse_all_style.py", "single_nurse_all_de_bc.py",
                         "single_nurse_one.py", "theme.py", "manuscript_fonts.py", "comparison_policy.py")},
        "de_bc_replacement": SOURCE_NOTE,
        "replacement_sources_sha256": {path.relative_to(ROOT).as_posix(): sha(path.read_bytes())
                                       for path in replacement_sources},
        "source_path_bases": {"canonical": PACKAGE.relative_to(ROOT).as_posix(), "pblib_bc": "."},
        "comparison_policy": manifest_policy("singleNurse-all"),
        "fonts": FONT_PROVENANCE, "configurations": list(ALL_METHODS), "method_families": 8,
        "selected_records": len(rows), "instances_per_configuration": len(GRID),
        "source_time_field": "real_time_s", "source_ram_field": "runlim_space_mb",
        "protocol": {"timeout_s": 600, "memory_limit_mib": 28672},
        "timeouts": [{key: row[key] for key in ("config", "class_label", "horizon", "real_time_s",
                                               "time_marker_y_s", "runlim_space_mib", "result_path")}
                     for row in rows if row["status"] == "timeout"],
        "time_censoring": "timeout marker at cutoff; never replace source runtime or use marker as an exact completion time",
        "ram_timeout_semantics": "maximum sampled peak over observed truncated run; distinguish from completed enumeration",
        "line_policy": "NaN at incomplete cells; do not connect across timeouts",
        "scales": {"time": {"base": 10, "limits_s": [0.01, 900]}, "ram": {"base": 10, "limits_mib": [20, 2000]}},
        "legend": "C-I upper-left, two columns; ten fixed configurations plus timeout symbol",
        "uncertainty": "one selected run per cell; no invented uncertainty intervals or significance claims",
        "aggregation": "none; all selected observations retained with original source paths and hashes",
        "figures": figures,
    }
    if args.install:
        manifest["phase"] = "author-approved figure update; LaTeX source unchanged"
        manifest["installed_assets"] = {}
        for metric, name in (("time", "singleNurse_all_total_time.pdf"), ("ram", "singleNurse_all_peak_ram.pdf")):
            source = directory / f"singleNurse_all_all_methods_{metric}.pdf"
            destination = MANUSCRIPT_ASSETS / name
            destination.write_bytes(source.read_bytes())
            manifest["installed_assets"][destination.relative_to(ROOT).as_posix()] = sha(destination.read_bytes())
    write_text(directory / "manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    write_text(directory / "requirements-plot.lock.txt", "\n".join(sorted(
        f"{dist.metadata['Name']}=={dist.version}" for dist in distributions())) + "\n")
    assets = sorted(path for path in directory.iterdir() if path.name != "SHA256SUMS")
    write_text(directory / "SHA256SUMS", "".join(f"{sha(path.read_bytes())}  {path.name}\n" for path in assets))
    print(json.dumps({"output": str(directory), "records": len(rows), "coverage": stats, "figures": figures}, indent=2))


if __name__ == "__main__":
    main()
