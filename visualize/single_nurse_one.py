#!/usr/bin/env python3
"""Create evidence-linked singleNurse-one figure prototypes; never run solvers."""

import argparse
from collections import Counter, defaultdict
import csv
import hashlib
from importlib.metadata import distributions, version
import io
import json
import math
import os
from pathlib import Path
from statistics import median
import sys

if os.name == "posix":
    os.environ.setdefault("MPLCONFIGDIR", "/tmp/sequenceconstraint-paper-figures-mpl")
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import FixedLocator, FuncFormatter, NullLocator
from PIL import Image
from pypdf import PdfReader

from theme import CLASSES, HORIZONS, HORIZON_MARKERS, HORIZON_OFFSETS, METHODS, STYLE, WIDTH_IN
from comparison_policy import include_in_main, method_family


ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "results/full_result_25_10_2026"
SELECTION = PACKAGE / "paper_selection/among_selected_results_20261025.jsonl"
AUDIT = ROOT / "results/ladder_cnf_audit_20261025/selected_count_checks.csv"
DEFAULT_OUTPUT = ROOT / "visualize/output/singleNurse_one_20261026"
GRID = {(c, h) for c in CLASSES for h in HORIZONS}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(content):
    return hashlib.sha256(content).hexdigest()


def write_text(path, content):
    path.write_text(content, encoding="utf-8", newline="\n")


def csv_content(rows):
    fields = list(dict.fromkeys(field for row in rows for field in row))
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue()


def load_data():
    with AUDIT.open(encoding="utf-8-sig", newline="") as stream:
        checked = {(int(row["class_id"]), int(row["horizon"])): row for row in csv.DictReader(stream)
                   if row["task"] == "singleNurse-one" and row["solver"] == "cadical195"}
    require(set(checked) == GRID, "Incomplete Ladder-version audit")
    selected = defaultdict(dict)
    points = []
    for line in SELECTION.read_text(encoding="utf-8").splitlines():
        item = json.loads(line)
        data, meta = item["result"], item["provenance"]
        if data["mode"] != "one" or not include_in_main(item):
            continue
        method, key = method_family(data["method"]), (data["class_id"], data["horizon"])
        require(method in METHODS and key in GRID and key not in selected[method], "Duplicate/unexpected main cell")
        require(data["benchmark"] == "amongNurse" and data["status"] == "complete" and data["solutions"] == 1,
                "The prototype requires the complete, feasible 15-instance OneSAT grid")
        require(data["timeout_s"] == 600 and data["memory_mb"] == 28672, "Different resource protocol")
        require(math.isfinite(data["real_time_s"]) and data["real_time_s"] > 0, "Invalid runtime")
        source = PACKAGE / meta["selected_result_path"]
        content = source.read_bytes()
        require(sha(content) == meta["selected_result_sha256"] and json.loads(content) == data,
                f"Canonical selection differs from raw source: {source}")
        require(meta["selected_result_path"] == meta["timing_result_path"] == meta["memory_result_path"],
                "Mixed-source measurement")
        if method in {"ladder", "pblib"}:
            require(data["solver"] == "cadical195" and data["api"] == "direct", "Uncontrolled SAT comparison")
            require(data["n_vars"] > key[1] and data["n_clauses"] > 0, "Missing CNF size")
        if method == "ladder":
            verified = checked[key]
            require(verified["count_verdict"] == "matches_current"
                    and int(verified["rebuilt_n_vars"]) == data["n_vars"]
                    and int(verified["rebuilt_n_clauses"]) == data["n_clauses"], "Ladder legacy/current count mismatch")
        selected[method][key] = item
        points.append({"method": method, "source_method": data["method"], "method_label": METHODS[method]["label"],
                       "class_id": key[0], "class_label": CLASSES[key[0]]["label"], "horizon": key[1],
                       "status": data["status"], "solutions": data["solutions"],
                       "real_time_s": data["real_time_s"], "runlim_space_mib": data["runlim_space_mb"],
                       "n_vars": data.get("n_vars"), "n_clauses": data.get("n_clauses"),
                       "solver": data["solver"], "api": data.get("api"),
                       "result_path": meta["selected_result_path"], "result_sha256": meta["selected_result_sha256"]})
    require(set(selected) == set(METHODS) and all(set(rows) == GRID for rows in selected.values()),
            "Main methods do not share the same 15 instances")
    pairs = []
    for key in sorted(GRID):
        ladder = selected["ladder"][key]["result"]
        de = selected["pblib"][key]["result"]
        row = {"class_id": key[0], "class_label": CLASSES[key[0]]["label"], "horizon": key[1],
               "ladder_n_vars": ladder["n_vars"], "de_n_vars": de["n_vars"],
               "ladder_aux_vars": ladder["n_vars"] - key[1], "de_aux_vars": de["n_vars"] - key[1],
               "ladder_n_clauses": ladder["n_clauses"], "de_n_clauses": de["n_clauses"],
               "ladder_time_s": ladder["real_time_s"], "de_time_s": de["real_time_s"],
               "variables_ratio_de_over_ladder": de["n_vars"] / ladder["n_vars"],
               "clauses_ratio_de_over_ladder": de["n_clauses"] / ladder["n_clauses"],
               "time_ratio_de_over_ladder": de["real_time_s"] / ladder["real_time_s"],
               "absolute_time_saving_ms": 1000 * (de["real_time_s"] - ladder["real_time_s"])}
        for method, prefix in (("ladder", "ladder"), ("pblib", "de")):
            meta = selected[method][key]["provenance"]
            row[prefix + "_result_path"] = meta["selected_result_path"]
            row[prefix + "_result_sha256"] = meta["selected_result_sha256"]
        pairs.append(row)
    return selected, sorted(points, key=lambda x: (list(METHODS).index(x["method"]), x["class_id"], x["horizon"])), pairs


def statistics(selected, pairs):
    result = {"paired_instances": len(pairs), "measurements_per_method_instance": 1,
              "completed_cells": sum(len(rows) for rows in selected.values()),
              "cnf_variables_scope": "total input CNF variables, including H decision variables and all auxiliaries",
              "cnf_clauses_scope": "initial complete-instance CNF, including disjoint weekly Binomial constraints",
              "time_field": "real_time_s", "time_scope": "process startup through exit; input/model construction/solving",
              "sat_solver": "CaDiCaL 1.9.5", "sat_api": "direct", "ratios": {}}
    for key in ("variables", "clauses", "time"):
        values = [row[key + "_ratio_de_over_ladder"] for row in pairs]
        result["ratios"][key] = {"min": min(values), "median": median(values), "max": max(values),
                                  "above_1": sum(x > 1 for x in values), "below_1": sum(x < 1 for x in values)}
    result["de_faster_pairs"] = [{key: row[key] for key in ("class_label", "horizon", "ladder_time_s", "de_time_s", "absolute_time_saving_ms")}
                                  for row in pairs if row["time_ratio_de_over_ladder"] < 1]
    result["median_time_ratio_by_class"] = {CLASSES[c]["label"]: median(row["time_ratio_de_over_ladder"] for row in pairs if row["class_id"] == c)
                                            for c in CLASSES}
    return result


def ratio_figure(pairs, stats):
    fig, axes = plt.subplots(1, 3, figsize=(WIDTH_IN, 2.75), sharex=True, sharey=True)
    fig.subplots_adjust(left=0.095, right=0.985, bottom=0.235, top=0.79, wspace=0.14)
    fields = (("variables", "(a) CNF variables"), ("clauses", "(b) CNF clauses"), ("time", "(c) Runtime"))
    for ax, (metric, title) in zip(axes, fields):
        ax.set_yscale("log", base=2)
        ax.set_ylim(0.75, 8.4)
        ax.set_xlim(35, 85)
        ax.yaxis.set_major_locator(FixedLocator((1, 2, 4, 8)))
        ax.yaxis.set_major_formatter(FuncFormatter(lambda value, _: f"{value:g}"))
        ax.yaxis.set_minor_locator(NullLocator())
        ax.set_xticks(HORIZONS)
        ax.set_axisbelow(True)
        ax.grid(axis="y", color="#E1E6EB", linewidth=0.55)
        ax.axhline(1, color="#5C636C", linewidth=0.9, linestyle=(0, (4, 3)), zorder=1)
        for c, style in CLASSES.items():
            rows = [row for row in pairs if row["class_id"] == c]
            ax.scatter([row["horizon"] + style["offset"] for row in rows],
                       [row[metric + "_ratio_de_over_ladder"] for row in rows],
                       color=style["color"], marker=style["marker"], s=25,
                       edgecolor="white", linewidth=0.35, zorder=4)
        ax.set_title(title, loc="left", pad=21)
        count = stats["ratios"][metric]["above_1"]
        verb = "faster" if metric == "time" else "smaller"
        ax.text(0, 1.035, f"Ladder {verb} in {count}/15", transform=ax.transAxes,
                fontsize=7.4, color="#59616B")
        ax.spines[["top", "right"]].set_visible(False)
    axes[0].set_ylabel("DE / Ladder (log scale)", labelpad=7)
    for row in pairs:
        if row["time_ratio_de_over_ladder"] < 1:
            style = CLASSES[row["class_id"]]
            offset = (2, 14) if row["class_id"] == 1 else (13, 5)
            axes[2].annotate(row["class_label"],
                             xy=(row["horizon"] + style["offset"], row["time_ratio_de_over_ladder"]),
                             xytext=offset, textcoords="offset points", fontsize=6.9,
                             color=style["color"], annotation_clip=False,
                             arrowprops={"arrowstyle": "-", "color": style["color"], "linewidth": 0.4})
    handles = [Line2D([], [], linestyle="none", marker=style["marker"], markersize=4.5,
                      color=style["color"], label=style["label"]) for style in CLASSES.values()]
    fig.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.54, 1.015), ncol=3,
               handletextpad=0.35, columnspacing=1.5)
    fig.text(0.54, 0.095, "Horizon H (days)", ha="center", fontsize=9)
    fig.text(0.54, 0.015, "Ratio > 1 favors Ladder; dashed line: equal values", ha="center", fontsize=7.6)
    return fig


def runtime_figure(selected):
    fig, axes = plt.subplots(1, 3, figsize=(WIDTH_IN, 3.9), sharex=True, sharey=True)
    fig.subplots_adjust(left=0.16, right=0.985, bottom=0.22, top=0.90, wspace=0.13)
    positions = {method: len(METHODS) - 1 - index for index, method in enumerate(METHODS)}
    for ax, (c, class_style) in zip(axes, CLASSES.items()):
        ax.set_xscale("log", base=10)
        ax.set_xlim(0.02, 2.5)
        ax.set_ylim(-0.56, len(METHODS) - 0.44)
        ax.set_axisbelow(True)
        ax.xaxis.set_major_locator(FixedLocator((0.02, 0.05, 0.1, 0.2, 0.5, 1, 2)))
        ax.xaxis.set_major_formatter(FuncFormatter(lambda value, _: f"{value:g}"))
        ax.xaxis.set_minor_locator(NullLocator())
        for index, (method, style) in enumerate(METHODS.items()):
            y = positions[method]
            if index % 2 == 0:
                ax.axhspan(y - 0.47, y + 0.47, color="#F3F6F8", zorder=0)
            for h in HORIZONS:
                data = selected[method][(c, h)]["result"]
                ax.scatter(data["real_time_s"], y + HORIZON_OFFSETS[h],
                           color=style["color"], marker=HORIZON_MARKERS[h],
                           s=27 if method == "ladder" else 22, edgecolor="white", linewidth=0.4,
                           zorder=5 if method == "ladder" else 3)
        ax.grid(axis="x", color="#DCE2E8", linewidth=0.5)
        ax.set_title(class_style["label"], pad=9)
        ax.spines[["top", "right"]].set_visible(False)
        ax.tick_params(axis="y", length=0)
    axes[0].set_yticks(list(positions.values()), [METHODS[method]["label"] for method in positions])
    axes[0].tick_params(axis="y", labelsize=8.4, pad=5)
    for tick, method in zip(axes[0].get_yticklabels(), positions):
        tick.set_color(METHODS[method]["color"])
        if method == "ladder":
            tick.set_fontweight("bold")
    for ax in axes[1:]:
        ax.spines["left"].set_visible(False)
    fig.text(0.575, 0.115, "End-to-end runtime (s, log scale)", ha="center", fontsize=9)
    handles = [Line2D([], [], linestyle="none", marker=HORIZON_MARKERS[h], markersize=4,
                      color="#4E5660", label=f"H={h}") for h in HORIZONS]
    fig.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.57, 0.015), ncol=5,
               handletextpad=0.3, columnspacing=0.85, fontsize=7.8)
    return fig


def export(fig, directory, stem, title, description):
    # No tight bounding box: keep the measured manuscript width exactly 6.5 in.
    fig.savefig(directory / (stem + ".pdf"), metadata={"Title": title,
                "Creator": "Sequence-AMONG figure prototype", "CreationDate": None, "ModDate": None})
    fig.savefig(directory / (stem + ".svg"), metadata={"Title": title, "Date": None, "Description": description})
    fig.savefig(directory / (stem + ".png"), dpi=300, metadata={"Description": description})
    reader = PdfReader(directory / (stem + ".pdf"))
    require(len(reader.pages) == 1, "Unexpected PDF page count")
    page = reader.pages[0]
    require(abs(float(page.mediabox.width) - WIDTH_IN * 72) < 0.01, "PDF width changed")
    fonts = page["/Resources"].get("/Font")
    fonts = fonts.get_object() if fonts is not None else {}
    font_types = sorted({str(font.get_object().get("/Subtype")) for font in fonts.values()})
    require("/Type3" not in font_types, "Type 3 fonts in export")
    xobjects = page["/Resources"].get("/XObject")
    xobjects = xobjects.get_object() if xobjects is not None else {}
    image_count = sum(obj.get_object().get("/Subtype") == "/Image" for obj in xobjects.values())
    require(image_count == 0, "Unexpected raster image in vector PDF")
    with Image.open(directory / (stem + ".png")) as raster:
        require(raster.width == int(WIDTH_IN * 300), "PNG/PDF width mismatch")
        dimensions = raster.size
    plt.close(fig)
    return {"pdf_inches": [float(page.mediabox.width) / 72, float(page.mediabox.height) / 72],
            "png_pixels": list(dimensions), "png_dpi": 300, "pdf_font_subtypes": font_types,
            "pdf_raster_images": image_count, "description": description}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--overwrite", action="store_true", help="replace only this prototype's named outputs")
    args = parser.parse_args()
    directory = args.output.resolve()
    require(directory.is_relative_to((ROOT / "visualize/output").resolve()), "Output must stay in visualize/output")
    if directory.exists() and any(directory.iterdir()) and not args.overwrite:
        raise SystemExit("Prototype directory exists; inspect it before explicitly using --overwrite")
    selected, points, pairs = load_data()
    stats = statistics(selected, pairs)
    directory.mkdir(parents=True, exist_ok=True)
    descriptions = {
        "singleNurse_one_ladder_de_ratios": (
            "Three matched-instance scatter panels show DE/Ladder ratios for total CNF variables, initial CNF clauses, "
            "and end-to-end runtime on the same 15 instances, grouped by class and horizon. "
            "All panels use the same logarithmic ratio scale. Every size ratio exceeds one. "
            f"Ladder is faster in {stats['ratios']['time']['above_1']}/15 pairs; DE is slightly faster at H=40 in C-I and C-III."),
        "singleNurse_one_all_methods_runtime": (
            "Three class panels show individual runtimes of the eight fixed main methods. Each method row contains "
            "five points identified by horizon marker, with small vertical offsets to separate the observations. "
            "All panels share a logarithmic seconds axis; all 120 runs completed. The exact source observations "
            "remain in the accompanying CSV."),
    }
    with plt.rc_context(STYLE):
        figures = {
            "singleNurse_one_ladder_de_ratios": export(ratio_figure(pairs, stats), directory,
                "singleNurse_one_ladder_de_ratios", "Ladder and DE on singleNurse-one", descriptions["singleNurse_one_ladder_de_ratios"]),
            "singleNurse_one_all_methods_runtime": export(runtime_figure(selected), directory,
                "singleNurse_one_all_methods_runtime", "Main-method runtimes on singleNurse-one", descriptions["singleNurse_one_all_methods_runtime"]),
        }
    write_text(directory / "ladder_de_paired_data.csv", csv_content(pairs))
    write_text(directory / "all_methods_runtime_data.csv", csv_content(points))
    write_text(directory / "statistics.json", json.dumps(stats, ensure_ascii=False, indent=2) + "\n")
    manifest = {"phase": "figure prototype; not inserted into manuscript", "source_selection": SELECTION.relative_to(ROOT).as_posix(),
                "source_selection_sha256": sha(SELECTION.read_bytes()), "version_audit": AUDIT.relative_to(ROOT).as_posix(),
                "version_audit_sha256": sha(AUDIT.read_bytes()),
                "script_sha256": sha(Path(__file__).read_bytes()), "theme_sha256": sha((Path(__file__).parent / "theme.py").read_bytes()),
                "template_width_source": "journal_template/informs4.cls:932 (textwidth 6.5in)",
                "figure_destination": "INFORMS manuscript template; current publisher submission requirements not assessed",
                "selection": "all 8 preselected main methods; same 15 OneSAT instances; no fastest-run/configuration selection",
                "normalization": "DE value / Ladder value on the exact matching instance; unrounded source fields",
                "offsets": {"ratio_horizon_by_class": {str(c): style["offset"] for c, style in CLASSES.items()},
                            "runtime_method_row_by_horizon": HORIZON_OFFSETS},
                "uncertainty": "one selected run per method-instance pair; no invented error bars or significance claims",
                "missing_or_censored": "none in the selected 120 OneSAT cells", "smoothing": "none", "exclusions": "none within the fixed main-method OneSAT grid",
                "libraries": {name: version(name) for name in ("matplotlib", "numpy", "pillow", "pypdf")},
                "python_version": sys.version, "figures": figures}
    write_text(directory / "manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    installed = sorted({f"{dist.metadata['Name']}=={dist.version}" for dist in distributions()}, key=str.lower)
    write_text(directory / "requirements-plot.lock.txt", "\n".join(installed) + "\n")
    captions = """# Draft figure captions

**Matched encoding comparison.** Ratios of DE to Ladder for total CNF variables,
initial CNF clauses, and end-to-end runtime on the 15 singleNurse-one instances.
Both SAT encodings use CaDiCaL 1.9.5 through the same direct API. Values above
one favor Ladder. The three panels share a logarithmic ratio scale; minor
horizontal offsets distinguish the classes at each horizon. CNF sizes include
the weekly constraints and all auxiliary variables. Each runtime is one selected
measurement, and no uncertainty interval is inferred from the 15 distinct instances.

**Main-method runtime comparison.** End-to-end runtimes of the eight fixed main
methods on singleNurse-one. Panels correspond to the three instance classes.
The marker identifies the horizon, with small vertical offsets within each method
row. The panels share a logarithmic seconds axis. All 120 runs completed.
"""
    write_text(directory / "captions.md", captions)
    checksums = []
    for path in sorted(directory.iterdir()):
        if path.is_file() and path.name != "SHA256SUMS":
            checksums.append(f"{sha(path.read_bytes())}  {path.name}\n")
    write_text(directory / "SHA256SUMS", "".join(checksums))
    print(json.dumps({"output": str(directory), "statistics": stats, "figures": figures}, indent=2), flush=True)


if __name__ == "__main__":
    main()
