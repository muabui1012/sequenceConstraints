#!/usr/bin/env python3
"""Plot all eight main methods against horizon; retain exact size counts in a table."""

import argparse
from importlib.metadata import distributions
import json
from pathlib import Path

from single_nurse_one import (
    AUDIT, ROOT, SELECTION, csv_content, export, load_data, plt, require,
    sha, statistics, write_text,
)
from matplotlib.ticker import FixedLocator, FuncFormatter, NullLocator
from theme import CLASSES, FONT_PROVENANCE, HORIZONS, LINE_LAYOUT, METHODS, STYLE, TIME_LABEL_S, TIME_LABEL_S_LOG, WIDTH_IN, method_legend
from comparison_policy import manifest_policy

DEFAULT_OUTPUT = ROOT / "visualize/output/singleNurse_one_selected_20261026"


def runtime_figure(selected, scale):
    fig, axes = plt.subplots(1, 3, figsize=(WIDTH_IN, 3.6), sharex=True, sharey=True)
    fig.subplots_adjust(**LINE_LAYOUT)
    handles = []
    for ax, (class_id, class_style) in zip(axes, CLASSES.items()):
        ax.set_xlim(38, 82)
        ax.set_xticks(HORIZONS)
        if scale == "log":
            ax.set_yscale("log", base=10)
            ax.set_ylim(0.01, 2.5)
            ax.yaxis.set_major_locator(FixedLocator((0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1, 2)))
            ax.yaxis.set_minor_locator(NullLocator())
        else:
            ax.set_ylim(0, 2)
            ax.yaxis.set_major_locator(FixedLocator((0, 0.5, 1, 1.5, 2)))
        ax.yaxis.set_major_formatter(FuncFormatter(lambda value, _: f"{value:g}"))
        ax.set_axisbelow(True)
        ax.grid(axis="y", color="#DFE4EA", linewidth=0.55)
        ax.spines[["top", "right"]].set_visible(False)
        ax.set_title(class_style["label"], pad=8)
        for method, style in METHODS.items():
            values = [selected[method][(class_id, h)]["result"]["real_time_s"] for h in HORIZONS]
            require(all(ax.get_ylim()[0] <= value <= ax.get_ylim()[1] for value in values),
                    "Runtime outside displayed range")
            line, = ax.plot(HORIZONS, values, color=style["color"], marker=style["marker"],
                            linestyle=style["linestyle"], label=style["label"],
                            linewidth=1.8 if method == "ladder" else 1.15,
                            markersize=4.5 if method == "ladder" else 4.0,
                            markeredgecolor="white", markeredgewidth=0.35,
                            zorder=5 if method == "ladder" else 3)
            require(list(line.get_xdata()) == list(HORIZONS) and list(line.get_ydata()) == values,
                    "Line data differ from selected records")
            if class_id == 1:
                handles.append(line)
    axes[0].set_ylabel(TIME_LABEL_S_LOG if scale == "log" else TIME_LABEL_S)
    fig.text(0.55, 0.055, "Horizon H (days)", ha="center", fontsize=9,
             fontweight=STYLE["axes.labelweight"])
    method_legend(axes[0], handles)
    return fig


def size_table(pairs):
    lines = [
        "# Initial CNF size: Ladder and DE",
        "",
        "Ratios are DE / Ladder on the same instance. For example, 4.00× means",
        "that DE uses four times as many variables or clauses as Ladder.",
        "Variables include the H original decision variables and all auxiliaries.",
        "Clauses include the identical weekly Binomial constraints used by both encodings.",
        "",
        "| Class | H | Ladder variables | DE variables | DE/Ladder | Ladder clauses | DE clauses | DE/Ladder |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in pairs:
        lines.append(f"| {row['class_label']} | {row['horizon']} | {row['ladder_n_vars']:,} | "
                     f"{row['de_n_vars']:,} | {row['variables_ratio_de_over_ladder']:.2f}× | "
                     f"{row['ladder_n_clauses']:,} | {row['de_n_clauses']:,} | "
                     f"{row['clauses_ratio_de_over_ladder']:.2f}× |")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    directory = args.output.resolve()
    require(directory.is_relative_to((ROOT / "visualize/output").resolve()), "Output outside visualize/output")
    if directory.exists() and any(directory.iterdir()) and not args.overwrite:
        raise SystemExit("Inspect the existing output before using --overwrite")
    selected, points, pairs = load_data()
    stats = statistics(selected, pairs)
    directory.mkdir(parents=True, exist_ok=True)
    figures = {}
    with plt.rc_context(STYLE):
        for scale in ("log", "linear"):
            stem = "singleNurse_one_all_methods_lines_" + scale
            description = (
                "Eight fixed main methods on all 15 singleNurse-one instances: three panels for C-I, C-II, "
                "and C-III, with horizon H on x and total time in seconds on y. Every panel "
                f"uses the same {scale} y scale. Each method keeps the same color, marker, and line style. "
                "Markers show the 120 selected measurements; straight segments only guide the eye between "
                "tested horizons and do not represent additional measurements or a fitted trend. All runs completed."
            )
            figures[stem] = export(runtime_figure(selected, scale), directory, stem,
                                    "All-method runtime against horizon on singleNurse-one", description)
    write_text(directory / "all_methods_runtime_data.csv", csv_content(points))
    write_text(directory / "ladder_de_paired_data.csv", csv_content(pairs))
    write_text(directory / "cnf_size_table.md", size_table(pairs))
    write_text(directory / "statistics.json", json.dumps(stats, ensure_ascii=False, indent=2) + "\n")
    write_text(directory / "method_styles.json", json.dumps(METHODS, ensure_ascii=False, indent=2) + "\n")
    write_text(directory / "captions.md", """# Proposed caption for discussion

**Selected manuscript caption:** Total time of the evaluated methods on
singleNurse-one.

The log figure uses seconds and retains all 120 runs. Markers show the tested
horizons; segments guide the eye. The linear alternative uses the same data.
The axis labels and the Ladder legend entry are bold; ticks and other method
names retain regular weight. The figure and its caption are installed in the
manuscript separately from this generation step.
""")
    script_dir = Path(__file__).parent
    manifest = {
        "phase": "discussion figure; not inserted into manuscript",
        "source_selection": SELECTION.relative_to(ROOT).as_posix(),
        "source_selection_sha256": sha(SELECTION.read_bytes()),
        "version_audit": AUDIT.relative_to(ROOT).as_posix(),
        "version_audit_sha256": sha(AUDIT.read_bytes()),
        "code_sha256": {name: sha((script_dir / name).read_bytes()) for name in
                        (Path(__file__).name, "single_nurse_one.py", "theme.py", "manuscript_fonts.py", "comparison_policy.py")},
        "comparison_policy": manifest_policy("singleNurse-one"),
        "fonts": FONT_PROVENANCE,
        "methods": list(METHODS), "instance_count": len(pairs), "runtime_measurements": len(points),
        "selection": "all eight preselected main methods; all three classes and all five horizons",
        "time_field": "real_time_s", "display_time_unit": "s",
        "transformations": [],
        "aggregation": "none; one selected complete source record per marker",
        "lines": "straight guides between measured horizons; no smoothing or fitted trend",
        "uncertainty": "one selected run per cell; no error bars or significance claim",
        "missing_or_censored": "none among the 120 selected runs",
        "scales": {"log": {"base": 10, "limits_s": [0.01, 2.5]},
                   "linear": {"limits_s": [0, 2]}},
        "style_registry": "visualize/theme.py; stable colors and method-specific markers/line styles",
        "legend": "inside C-I, upper left, two columns; verified above all C-I data",
        "cnf_table": "15 pairs; exact integer counts; DE/Ladder ratios rounded only for display",
        "template_width_source": "journal_template/informs4.cls:932 (textwidth 6.5in)",
        "publisher_requirements": "not assessed for this discussion prototype",
        "figures": figures,
    }
    write_text(directory / "manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    write_text(directory / "requirements-plot.lock.txt", "\n".join(sorted(
        f"{dist.metadata['Name']}=={dist.version}" for dist in distributions())) + "\n")
    assets = sorted(path for path in directory.iterdir() if path.name != "SHA256SUMS")
    write_text(directory / "SHA256SUMS", "".join(f"{sha(path.read_bytes())}  {path.name}\n" for path in assets))
    print(json.dumps({"output": str(directory), "methods": len(selected), "instances": len(pairs),
                      "measurements": len(points), "figures": figures}, indent=2))


if __name__ == "__main__":
    main()
