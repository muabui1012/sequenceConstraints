#!/usr/bin/env python3
"""Plot all 64 Sequence-N instances with explicit resource-limit outcomes."""

import argparse
from collections import Counter, defaultdict
import csv
from decimal import Decimal
from importlib.metadata import distributions
import json
import math
import platform

from comparison_policy import ASSESSMENT, FORMULATION_ASSESSMENT, HADDOCK_BY_TASK, SEQUENCE_BINARY_FORMULATION
from single_nurse_one import ROOT, csv_content, export, plt, require, sha, write_text
from sequence_data_source import AUDIT, PACKAGE
from matplotlib.lines import Line2D
from matplotlib.ticker import FixedLocator, FuncFormatter, NullLocator
from theme import FONT_PROVENANCE, METHODS, STYLE, TIME_LABEL_S_LOG, WIDTH_IN

SOURCE = PACKAGE / "paper_selection/sequence_nurse_n_demand15_post_20261025.csv"
INVENTORY = PACKAGE / "ALL_RESULTS.csv"
OUTPUT = ROOT / "visualize/output/sequenceNurse_N_cadical_20261102"
NURSES = (30, 40, 50, 60, 70, 80, 100, 120)
HORIZONS = (40, 60, 80, 84, 100, 112, 140, 168)
GRID = {(n, h) for n in NURSES for h in HORIZONS}
PROFILES = {
    "ladder": ("Ladder / CaDiCaL 1.9.5 / direct PySAT", "ladder", "cadical195", "direct"),
    "pblib": ("PBLib BDD / CaDiCaL 1.9.5 / direct PySAT", "pblib", "cadical195", "direct"),
    "classic": ("Classic MiniCPP", "classic", "MiniCPP", ""),
    "haddock": ("HADDOCK 2022 / LR min-pi approx-exact", "haddock_2022_lr_minpi_approx_exact", "HADDOCK", ""),
    "cplex_cp": ("CP Optimizer / DENO (D,E,N,O)", "cplex_cp", "CP Optimizer", ""),
    "picat": ("Picat CP / DENO (D,E,N,O)", "picat", "Picat CP", ""),
    "gurobi": ("Gurobi / DENO (D,E,N,O)", "gurobi", "Gurobi", ""),
    "cplex_mip": ("CPLEX MIP / DENO (D,E,N,O)", "cplex_mip", "CPLEX", ""),
}
NO_COMPLETIONS = ("classic", "haddock", "cplex_cp", "picat")


def decimal(value):
    return Decimal(str(value)) if value not in (None, "") else None


def load_data():
    with SOURCE.open(encoding="utf-8-sig", newline="") as stream:
        table = list(csv.reader(stream))
    starts = [(i, label) for i, label in enumerate(table[0]) if label]
    columns = {label: (start, starts[i + 1][0] if i + 1 < len(starts) else len(table[0]))
               for i, (start, label) in enumerate(starts)}
    with INVENTORY.open(encoding="utf-8-sig", newline="") as stream:
        inventory = [row for row in csv.DictReader(stream) if row["benchmark"] == "sequenceNurse-N"]
    with AUDIT.open(encoding="utf-8-sig", newline="") as stream:
        audited = {row["result_path"]: row for row in csv.DictReader(stream)
                   if row["task"] == "sequenceNurse-N" and row["method"] == "ladder"}
    require(SEQUENCE_BINARY_FORMULATION == "deno", "Different approved common formulation")
    require(HADDOCK_BY_TASK["sequenceNurse-N"] == PROFILES["haddock"][1], "Different HADDOCK selection")
    selected, rows = {}, []
    hashes = defaultdict(set)
    for family, (label, method, solver, api) in PROFILES.items():
        start, end = columns[label]
        fields = table[1][start:end]
        records = {}
        for source_row in table[2:]:
            if not any(source_row):
                continue
            instance_id, n, h = source_row[1], int(source_row[2]), int(source_row[3])
            key = n, h
            require(key in GRID and key not in records, "Duplicate or unexpected instance")
            require("shift_off_demand_range_v1_so10-10_d15-15" in instance_id, "Wrong instance family")
            cell = dict(zip(fields, source_row[start:end]))
            status = cell["Status"].lower()
            matches = [item for item in inventory
                       if (item["method"], item["solver"], item["api"], item["instance_id"], item["status"])
                       == (method, solver, api, instance_id, status)
                       and decimal(item["real_time_s"]) == decimal(cell["Real time (s)"])
                       and decimal(item["runlim_space_mb"]) == decimal(cell["Peak RAM (MiB)"])
                       and decimal(item["runlim_real_s"]) == decimal(cell["Runlim real (s)"])]
            require(len(matches) == 1, f"Ambiguous raw match: {family}/N{n}/H{h}")
            source = PACKAGE / matches[0]["result_path"]
            content = source.read_bytes()
            raw = json.loads(content)
            require((raw["method"], raw["solver"], raw.get("api") or "", raw["instance_id"], raw["status"])
                    == (method, solver, api, instance_id, status), "Raw identity mismatch")
            require(raw["benchmark"] == "sequenceNurse-N" and raw["mode"] == "one"
                    and raw["n_nurses"] == n and raw["horizon"] == h, "Different task or grid")
            require(raw["timeout_s"] == 600 and raw["memory_mb"] == 28672, "Different resource protocol")
            require(decimal(raw["real_time_s"]) == decimal(cell["Real time (s)"])
                    and decimal(raw["runlim_space_mb"]) == decimal(cell["Peak RAM (MiB)"])
                    and raw["runlim_space_mb"] > 0, "Raw/canonical metric mismatch")
            require(status in {"complete", "timeout", "memout"}, "Unhandled outcome")
            if status == "complete":
                require(raw["solutions"] == int(cell["Solutions"]) == 1
                        and raw["validation_status"] == cell["Validation"].lower() == "pass"
                        and 0 < raw["real_time_s"] < 600, "Completion lacks validated SAT witness")
            else:
                require(raw["real_time_s"] is None, "Incomplete run has exact completed runtime")
            if family in ("gurobi", "cplex_mip", "cplex_cp", "picat"):
                require(raw["formulation"] == "deno", "Mixed DEN/DENO formulation")
            if family == "ladder":
                audit = audited[matches[0]["result_path"]]
                require(audit["result_sha256"] == sha(content) and audit["count_verdict"] == "matches_current"
                        and int(audit["rebuilt_n_vars"]) == raw["n_vars"]
                        and int(audit["rebuilt_n_clauses"]) == raw["n_clauses"], "Ladder current/legacy mismatch")
            require(raw.get("instance_sha256"), "Missing instance hash")
            hashes[key].add(raw["instance_sha256"])
            row = {"method_family": family, "method_label": METHODS[family]["label"], "source_method": method,
                   "source_column": label, "nurses": n, "horizon": h, "instance_id": instance_id,
                   "instance_sha256": raw["instance_sha256"], "status": status,
                   "solutions": raw.get("solutions"), "validation_status": raw.get("validation_status"),
                   "real_time_s": raw["real_time_s"], "runlim_space_mib": raw["runlim_space_mb"],
                   "runlim_real_s": raw["runlim_real_s"], "timeout_s": 600, "memory_limit_mib": 28672,
                   "time_marker_y_s": raw["real_time_s"] if status == "complete" else 600 if status == "timeout" else None,
                   "time_marker_is_completion": status == "complete", "ram_run_completed": status == "complete",
                   "solver": solver, "api": api, "formulation": raw.get("formulation"), "git_commit": raw["git_commit"],
                   "result_path": matches[0]["result_path"], "result_sha256": sha(content)}
            records[key] = row
            rows.append(row)
        require(set(records) == GRID, "Incomplete method grid")
        selected[family] = records
    require(len(rows) == 512 and all(len(values) == 1 for values in hashes.values()),
            "Methods did not use the same 64 instance contents")
    require(tuple(family for family in METHODS if not any(row["status"] == "complete"
                                                         for row in selected[family].values())) == NO_COMPLETIONS,
            "Methods reported as having no completed run no longer match the data")
    return selected, rows


def legend(fig, metric, methods=None, no_completions=None, *, has_timeout=True, has_memout=True):
    methods = METHODS if methods is None else methods
    no_completions = NO_COMPLETIONS if no_completions is None else no_completions
    families = [family for family in methods if metric != "time" or family not in no_completions]
    handles = [Line2D([], [], label=style["label"], color=style["color"], marker=style["marker"],
                      linestyle=style["linestyle"], linewidth=1.6 if family == "ladder" else 1.1,
                      markersize=4, markeredgecolor="white", markeredgewidth=0.35)
               for family in families for style in (methods[family],)]
    if has_timeout:
        handles.append(Line2D([], [], label="Timeout", color="#49515A", marker="^", markerfacecolor="none",
                              linestyle="none", markersize=4.5))
    if metric == "ram" and has_memout:
        handles.append(Line2D([], [], label="Memout", color="#49515A", marker="x",
                              linestyle="none", markersize=4.5))
    original = list(methods) == list(METHODS) and has_timeout and (metric == "time" or has_memout)
    order = ([0, 4, 8, 1, 5, 9, 2, 6, 3, 7] if metric == "ram" else [0, 1, 2, 3, 4]) if original else list(range(len(handles)))
    columns = (4 if metric == "ram" else 5) if original else min(4, len(handles))
    item = fig.legend(handles=[handles[i] for i in order], loc="upper center", ncol=columns,
                      bbox_to_anchor=(0.55, 0.995), fontsize=8.0, handlelength=1.5,
                      columnspacing=1.1, handletextpad=0.4, labelspacing=0.25, frameon=False)
    for text in item.get_texts():
        if text.get_text() == "Ladder":
            text.set_fontweight("bold")
    return item


def plot(selected, metric, *, methods=None, no_completions=None):
    methods = METHODS if methods is None else methods
    no_completions = NO_COMPLETIONS if no_completions is None else no_completions
    fig = plt.figure(figsize=(WIDTH_IN, 6.6 if metric == "time" else 8.1))
    grid = fig.add_gridspec(4, 2, left=0.13, right=0.985,
                           bottom=0.09 if metric == "time" else 0.07,
                           top=0.89 if metric == "time" else 0.86,
                           hspace=0.38, wspace=0.42)
    shown = 0
    for index, n in enumerate(NURSES):
        cell = grid[index // 2, index % 2]
        ax = fig.add_subplot(cell)
        ax.set_title(f"N = {n}", fontsize=9.5, fontweight="bold", pad=6)
        if metric == "time":
            ax.set_ylim(0.3, 900)
            ticks = (0.5, 5, 50, 600)
            ax.axhline(600, color="#687079", linewidth=0.6, linestyle=(0, (4, 3)), zorder=1)
        else:
            ax.set_ylim(60, 40000)
            ticks = (100, 1000, 10000, 28672)
            ax.axhline(28672, color="#687079", linewidth=0.6, linestyle=(0, (4, 3)), zorder=1)
        ax.set_xlim(35, 173)
        ax.set_xticks((40, 80, 112, 168))
        ax.xaxis.set_minor_locator(FixedLocator((60, 84, 100, 140)))
        ax.tick_params(axis="x", labelbottom=index >= 6)
        ax.tick_params(axis="y", labelleft=index % 2 == 0, labelsize=7.4)
        ax.set_yscale("log", base=10)
        ax.yaxis.set_major_locator(FixedLocator(ticks))
        ax.yaxis.set_major_formatter(FuncFormatter(lambda value, _: f"{value:g}"))
        ax.yaxis.set_minor_locator(NullLocator())
        ax.set_axisbelow(True)
        ax.grid(axis="y", color="#DFE4EA", linewidth=0.5)
        ax.spines[["top", "right"]].set_visible(False)
        field = "real_time_s" if metric == "time" else "runlim_space_mib"
        for family, style in methods.items():
            if metric == "time" and family in no_completions:
                continue
            records = [selected[family][n, h] for h in HORIZONS]
            values = [row[field] if row["status"] == "complete" else math.nan for row in records]
            require(all(not math.isfinite(value) or ax.get_ylim()[0] <= value <= ax.get_ylim()[1]
                        for value in values), "Completed point outside axes")
            line, = ax.plot(HORIZONS, values, color=style["color"], marker=style["marker"],
                            linestyle=style["linestyle"], linewidth=1.6 if family == "ladder" else 1.0,
                            markersize=3.5 if family == "ladder" else 3.1,
                            markeredgecolor="white", markeredgewidth=0.3,
                            zorder=5 if family == "ladder" else 3)
            require(list(line.get_xdata()) == list(HORIZONS), "Measured horizon coordinates moved")
            for row in records:
                shown += 1
                if row["status"] == "complete":
                    continue
                require(metric == "ram" or row["status"] == "timeout", "MEMOUT must not be mapped to 600 s")
                value = row["time_marker_y_s"] if metric == "time" else row[field]
                require(ax.get_ylim()[0] <= value <= ax.get_ylim()[1], "Incomplete point clipped")
                marker = "^" if row["status"] == "timeout" else "x"
                kwargs = {"facecolors": "none", "edgecolors": style["color"]} if marker == "^" else {"color": style["color"]}
                # Nested hollow triangles expose simultaneous timeouts while
                # preserving the exact measured horizon/cutoff coordinates.
                size = {"pblib": 22, "gurobi": 43, "cplex_mip": 70, "picat_sat": 100}.get(family, 22) if metric == "time" else 22
                layer = {"pblib": 9, "gurobi": 8, "cplex_mip": 7}.get(family, 6) if metric == "time" else 6
                ax.scatter(row["horizon"], value, marker=marker, s=size, linewidths=0.8, zorder=layer, **kwargs)
    expected = (len(methods) - len(no_completions) if metric == "time" else len(methods)) * len(GRID)
    require(shown == expected, "Not every observation in the declared plotted subset is displayed")
    label = TIME_LABEL_S_LOG if metric == "time" else "Peak RAM (MiB, log scale)"
    fig.text(0.02, 0.46, label, va="center", rotation="vertical", fontsize=9, fontweight="bold")
    fig.text(0.55, 0.018, "Horizon H (days)", ha="center", fontsize=9, fontweight="bold")
    outcomes = {row["status"] for family in methods for row in selected[family].values()}
    item = legend(fig, metric, methods, no_completions,
                  has_timeout="timeout" in outcomes, has_memout="memout" in outcomes)
    fig.canvas.draw()
    box = item.get_window_extent()
    require(box.y0 > fig.bbox.height * 0.90 and box.y1 <= fig.bbox.height, "Legend overlaps panel titles")
    require(0 <= box.x0 and box.x1 <= fig.bbox.width, "Legend extends outside figure")
    return fig


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    if OUTPUT.exists() and any(OUTPUT.iterdir()) and not args.overwrite:
        raise SystemExit("Inspect existing output before using --overwrite")
    selected, rows = load_data()
    coverage = {family: dict(Counter(row["status"] for row in records.values())) for family, records in selected.items()}
    OUTPUT.mkdir(parents=True, exist_ok=True)
    figures = {}
    with plt.rc_context(STYLE):
        for metric in ("time", "ram"):
            stem = "sequenceNurse_N_all_methods_" + metric
            description = (
                "Eight method families on the full 8-by-8 N/H grid, with one fixed-N panel per nurse count. "
                "DENO for Gurobi/CPLEX-MIP/CPLEX-CP/Picat; Ladder and DE both CaDiCaL 1.9.5/direct. "
                "HADDOCK approx-exact is retained as a representative; all its profiles complete zero instances. "
                "No line crosses an incomplete observation. "
                + ("Runtime panels show the four methods with at least one completed instance. Hollow triangles at "
                   "600 s denote timeouts. Classic, CPLEX-CP and Picat-CP each time out on all 64 instances; "
                   "HADDOCK has 40 timeouts and 24 memouts. Those outcomes are reported once in the manuscript "
                   "text rather than repeated in each panel. Simultaneous timeout markers are nested at their exact coordinates. No exact time is assigned to memout."
                   if metric == "time" else "All sampled RAM observations are retained. Hollow triangles denote timeout "
                   "and crosses memout; those values are peaks of truncated runs. Dashed line: 28672 MiB limit.")
            )
            figures[stem] = export(plot(selected, metric), OUTPUT, stem, "sequenceNurse-N: " + metric, description)
    write_text(OUTPUT / "all_methods_data.csv", csv_content(rows))
    write_text(OUTPUT / "coverage.json", json.dumps(coverage, indent=2) + "\n")
    write_text(OUTPUT / "coverage_by_n.csv", csv_content([
        {"nurses": n, "method_family": family, "method_label": METHODS[family]["label"],
         **{status: sum(row["status"] == status for (nn, h), row in records.items() if nn == n)
            for status in ("complete", "timeout", "memout")}}
        for n in NURSES for family, records in selected.items()]))
    write_text(OUTPUT / "method_styles.json", json.dumps(METHODS, indent=2) + "\n")
    write_text(OUTPUT / "captions.md", """# Proposed figure captions

**Time.** Total time on sequenceNurse-N for methods completing at least one
instance. Hollow triangles at 600 s indicate timeouts.
Simultaneous timeout markers are nested at the same H and cutoff coordinates.

**Accompanying text.** Classic, CPLEX-CP, and Picat-CP reach the 600 s time
limit on all 64 instances. HADDOCK times out on 40 instances and exceeds the
28 GiB memory limit on the remaining 24. Their outcomes are reported here
rather than repeated in each runtime panel.

**RAM.** Peak RAM of the evaluated methods on sequenceNurse-N. Each panel fixes
N. Triangles and crosses show peaks observed up to timeout and memout,
respectively. Dashed lines mark the 28 GiB memory limit.

All eight H values are measured and retained; only a subset is labelled on the
x axes to avoid overlapping labels at H=80 and H=84. The main runtime axes
show completed times, plus cutoff markers for timeouts of methods that complete
some instances. The four zero-completion methods have no runtime curves;
their complete outcome counts remain in the data and accompanying text.
RAM includes all 512 observations and is not interpreted as memory required
to complete an unsuccessful run. Sampled peaks slightly above 28672 MiB are
retained without clipping. Source times for incomplete runs remain empty.
The figure-generation step does not modify LaTeX.
""")
    source_paths = [SOURCE, INVENTORY, AUDIT, ROOT / ASSESSMENT, ROOT / FORMULATION_ASSESSMENT]
    script_dir = ROOT / "visualize"
    manifest = {
        "phase": "figures generated separately; manuscript installation is a distinct step",
        "sources_sha256": {path.relative_to(ROOT).as_posix(): sha(path.read_bytes()) for path in source_paths},
        "code_sha256": {name: sha((script_dir / name).read_bytes()) for name in
                        ("sequence_nurse_n.py", "single_nurse_one.py", "theme.py", "manuscript_fonts.py", "comparison_policy.py", "sequence_data_source.py")},
        "selected_records": len(rows), "raw_records_verified": len(rows), "instance_hash_agreement": 64,
        "nurses": NURSES, "horizons": HORIZONS, "coverage": coverage,
        "common_binary_formulation": SEQUENCE_BINARY_FORMULATION,
        "haddock_profile": HADDOCK_BY_TASK["sequenceNurse-N"],
        "haddock_selection_limit": "all profiles complete zero; no best identified; retain prior representative",
        "protocol": {"timeout_s": 600, "memory_limit_mib": 28672},
        "sat_configuration": "Ladder and DE both CaDiCaL 1.9.5/direct; demand encodings remain seqcounter/BDD",
        "timing_field": "real_time_s", "ram_field": "runlim_space_mb",
        "line_policy": "complete observations only; NaN at failures; no connection across failure",
        "time_failure_policy": "TO at cutoff for methods with at least one completion; zero-completion methods reported once in accompanying text; MO never assigned exact time",
        "ram_failure_policy": "observed sampled peak at timeout/memout, separate markers, no connecting line",
        "time_methods_reported_in_text": NO_COMPLETIONS,
        "time_plotted_records": (len(METHODS) - len(NO_COMPLETIONS)) * len(GRID),
        "layout": "four rows, two columns; fixed N per panel; common logarithmic y axes; no status strips",
        "scales": {"time": {"limits_s": [0.3, 900], "base": 10}, "ram": {"limits_mib": [60, 40000], "base": 10}},
        "fonts": FONT_PROVENANCE, "environment": {"python": platform.python_version(), "platform": platform.system()},
        "uncertainty": "one selected run per method/instance; no inferred uncertainty or significance",
        "figures": figures,
    }
    write_text(OUTPUT / "manifest.json", json.dumps(manifest, indent=2) + "\n")
    write_text(OUTPUT / "requirements-plot.lock.txt", "\n".join(sorted(
        f"{dist.metadata['Name']}=={dist.version}" for dist in distributions())) + "\n")
    assets = sorted(path for path in OUTPUT.iterdir() if path.name != "SHA256SUMS")
    write_text(OUTPUT / "SHA256SUMS", "".join(f"{sha(path.read_bytes())}  {path.name}\n" for path in assets))
    print(json.dumps({"output": str(OUTPUT), "records": len(rows), "coverage": coverage, "figures": figures}, indent=2))


if __name__ == "__main__":
    main()
