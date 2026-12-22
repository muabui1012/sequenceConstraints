#!/usr/bin/env python3
"""Preview sampled peak RAM for all eight singleNurse-one methods."""

import argparse
from importlib.metadata import distributions
import json
import math
from pathlib import Path
from statistics import median

from single_nurse_one import (
    AUDIT, ROOT, SELECTION, csv_content, export, load_data, plt, require, sha, write_text,
)
from theme import CLASSES, FONT_PROVENANCE, HORIZONS, LINE_LAYOUT, METHODS, STYLE, WIDTH_IN, method_legend
from comparison_policy import manifest_policy

DEFAULT_OUTPUT = ROOT / "visualize/output/singleNurse_one_ram_selected_20261026"


def memory_figure(selected):
    fig, axes = plt.subplots(1, 3, figsize=(WIDTH_IN, 3.6), sharex=True, sharey=True)
    fig.subplots_adjust(**LINE_LAYOUT)
    handles = []
    for ax, (class_id, class_style) in zip(axes, CLASSES.items()):
        ax.set_xlim(38, 82)
        ax.set_xticks(HORIZONS)
        ax.set_ylim(0, 125)
        ax.set_yticks((0, 25, 50, 75, 100, 125))
        ax.set_axisbelow(True)
        ax.grid(axis="y", color="#DFE4EA", linewidth=0.55)
        ax.spines[["top", "right"]].set_visible(False)
        ax.set_title(class_style["label"], pad=8)
        for method, style in METHODS.items():
            values = [selected[method][(class_id, h)]["result"]["runlim_space_mb"] for h in HORIZONS]
            require(all(math.isfinite(value) and 0 < value <= 125 for value in values),
                    "Missing, nonpositive, or clipped RAM observation")
            line, = ax.plot(HORIZONS, values, color=style["color"], marker=style["marker"],
                            linestyle=style["linestyle"], label=style["label"],
                            linewidth=1.8 if method == "ladder" else 1.15,
                            markersize=4.5 if method == "ladder" else 4.0,
                            markeredgecolor="white", markeredgewidth=0.35,
                            zorder=5 if method == "ladder" else 3)
            require(list(line.get_xdata()) == list(HORIZONS) and list(line.get_ydata()) == values,
                    "Plotted RAM differs from the selected records")
            if class_id == 1:
                handles.append(line)
    axes[0].set_ylabel("Peak RAM (MiB)")
    fig.text(0.55, 0.055, "Horizon H (days)", ha="center", fontsize=9,
             fontweight=STYLE["axes.labelweight"])
    method_legend(axes[0], handles)
    return fig


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    directory = args.output.resolve()
    require(directory.is_relative_to((ROOT / "visualize/output").resolve()), "Output outside visualize/output")
    if directory.exists() and any(directory.iterdir()) and not args.overwrite:
        raise SystemExit("Inspect existing files before using --overwrite")
    selected, points, pairs = load_data()
    for row in points:
        require(math.isfinite(row["runlim_space_mib"]) and row["runlim_space_mib"] > 0,
                "Invalid sampled peak RAM; no replacement by zero is allowed")
    stats = {METHODS[method]["label"]: {
        "min_mib": min(item["result"]["runlim_space_mb"] for item in records.values()),
        "median_mib": median(item["result"]["runlim_space_mb"] for item in records.values()),
        "max_mib": max(item["result"]["runlim_space_mb"] for item in records.values()),
    } for method, records in selected.items()}
    directory.mkdir(parents=True, exist_ok=True)
    description = (
        "Sampled peak RAM of all eight main methods on the same 15 singleNurse-one instances. "
        "Three panels show C-I, C-II, and C-III against horizon H, sharing a linear 0-125 MiB scale. "
        "Colors, markers, line styles, Times New Roman fonts, and bold axis labels and Ladder legend "
        "match the current time figure. Every marker is one selected complete run; segments guide the eye. "
        "RAM is the maximum sampled runlim measurement, not a claim about an instantaneous maximum."
    )
    stem = "singleNurse_one_all_methods_ram_linear"
    with plt.rc_context(STYLE):
        figure = export(memory_figure(selected), directory, stem,
                        "Sampled peak RAM on singleNurse-one", description)
    write_text(directory / "all_methods_memory_data.csv", csv_content(points))
    write_text(directory / "statistics.json", json.dumps(stats, ensure_ascii=False, indent=2) + "\n")
    write_text(directory / "method_styles.json", json.dumps(METHODS, ensure_ascii=False, indent=2) + "\n")
    script_dir = Path(__file__).parent
    manifest = {
        "phase": "RAM preview only; not inserted into manuscript",
        "source_selection": SELECTION.relative_to(ROOT).as_posix(),
        "source_selection_sha256": sha(SELECTION.read_bytes()),
        "version_audit": AUDIT.relative_to(ROOT).as_posix(),
        "version_audit_sha256": sha(AUDIT.read_bytes()),
        "code_sha256": {name: sha((script_dir / name).read_bytes()) for name in
                        (Path(__file__).name, "single_nurse_one.py", "theme.py", "manuscript_fonts.py", "comparison_policy.py")},
        "comparison_policy": manifest_policy("singleNurse-one"),
        "methods": list(METHODS), "instance_count": len(pairs), "observations": len(points),
        "source_field": "runlim_space_mb", "display_unit": "MiB",
        "metric": "maximum sampled memory reported by runlim over the method process",
        "transformation": "none; source values used unchanged",
        "aggregation": "none; one selected complete record per method-instance marker",
        "scale": {"type": "linear", "limits_mib": [0, 125], "shared_across_panels": True},
        "lines": "guides between the five tested horizons; no fitted trend or smoothing",
        "uncertainty": "one selected run per cell; no uncertainty intervals estimated",
        "missing_or_censored": "none among the 120 selected main runs",
        "fonts": FONT_PROVENANCE, "figure": figure,
        "legend": "inside C-I, upper left, two columns; verified above all C-I data",
        "publisher_requirements": "not assessed for this preview",
    }
    write_text(directory / "manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    write_text(directory / "caption.md", "# Proposed caption\n\nPeak RAM of the evaluated methods on singleNurse-one.\n\n"
               "RAM denotes the maximum sampled memory reported by runlim, in MiB.\n")
    write_text(directory / "requirements-plot.lock.txt", "\n".join(sorted(
        f"{dist.metadata['Name']}=={dist.version}" for dist in distributions())) + "\n")
    assets = sorted(path for path in directory.iterdir() if path.name != "SHA256SUMS")
    write_text(directory / "SHA256SUMS", "".join(f"{sha(path.read_bytes())}  {path.name}\n" for path in assets))
    print(json.dumps({"output": str(directory), "observations": len(points), "methods": len(selected),
                      "statistics": stats, "figure": figure}, indent=2))


if __name__ == "__main__":
    main()
