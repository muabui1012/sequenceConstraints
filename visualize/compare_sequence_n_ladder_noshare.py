"""Compare 64 Ladder/NoShare runs using the existing figure/table generators."""

import argparse
from collections import Counter
import csv
import hashlib
import json
import math
import os
from pathlib import Path
from statistics import median

from sequence_data_source import PACKAGE, ROOT, raw_path_allowed

SOURCE = ROOT / "visualize/output/sequenceNurse_N_cadical_20261102/all_methods_data.csv"
BATCH = ROOT / "results/sequence_baseline_runs/20261102_081544_dhbm_xmn"
OUTPUT = ROOT / "visualize/output/sequenceNurse_N_ladder_vs_noshare_20261102"
SEPARATE_STYLE = {"label": "Separate AMK+ALK", "color": "#138EA6", "marker": "s", "linestyle": "--"}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_existing_format_previews(normalized, styles, *, figures):
    from sequence_nurse_n_table import formatted_rows, markdown_table
    from table_notation import UNITS_NOTE

    cells = {(r["method_family"], (r["nurses"], r["horizon"])): r for r in normalized}
    coverage = {family: dict(Counter(r["status"] for r in normalized if r["method_family"] == family))
                for family in styles}
    formatted = formatted_rows(styles, cells)
    with (OUTPUT / "all_methods_data.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(normalized[0]))
        writer.writeheader()
        writer.writerows(normalized)
    text = ("# Detailed results on sequenceNurse-N: Ladder and Separate AMK+ALK\n\n"
            "Time and RAM use the existing appendix-table format and precision. "
            "Bold values are the displayed minimum for each instance/metric.\n\n"
            + markdown_table(styles, formatted, coverage) + "\n" + UNITS_NOTE + "\n")
    (OUTPUT / "sequenceNurse_N_detailed_preview.md").write_text(text, encoding="utf-8", newline="\n")
    (OUTPUT / "method_styles.json").write_text(json.dumps(styles, indent=2) + "\n", encoding="utf-8", newline="\n")
    (OUTPUT / "coverage.json").write_text(json.dumps(coverage, indent=2) + "\n", encoding="utf-8", newline="\n")
    exports = {}
    if figures:
        from sequence_nurse_n import plot
        from single_nurse_one import export, plt
        from theme import STYLE

        selected = {family: {(r["nurses"], r["horizon"]): r for r in normalized if r["method_family"] == family}
                    for family in styles}
        with plt.rc_context(STYLE):
            for metric in ("time", "ram"):
                stem = "sequenceNurse_N_ladder_noshare_" + metric
                description = ("Ladder and Separate AMK+ALK on the same 64 Sequence-N instances. "
                               "CaDiCaL 1.9.5/direct, DENO and seqcounter demand are fixed. "
                               "Both methods complete all 64 instances. Original recorded total times and sampled peak RAM.")
                exports[stem] = export(plot(selected, metric, methods=styles, no_completions=()),
                                       OUTPUT, stem, "sequenceNurse-N: " + metric, description)
    dependencies = [Path(__file__), ROOT / "visualize/sequence_nurse_n.py",
                    ROOT / "visualize/sequence_nurse_n_table.py", ROOT / "visualize/sequence_nurse_one_table.py",
                    ROOT / "visualize/single_nurse_one.py", ROOT / "visualize/theme.py",
                    ROOT / "visualize/table_notation.py", ROOT / "visualize/manuscript_fonts.py"]
    manifest = {"selected_records": len(normalized), "instances": 64, "coverage": coverage,
                "methods": styles, "common_binary_formulation": "deno", "demand_encoding": "seqcounter",
                "sat_configuration": "CaDiCaL 1.9.5/direct for both methods",
                "data_policy": "whole saved records; no solver run; original eight-method assets remain the default inputs/outputs",
                "table_generator": "sequence_nurse_n_table.formatted_rows and markdown_table",
                "figure_generator": "sequence_nurse_n.plot with an explicit two-method registry",
                "sources_sha256": {SOURCE.relative_to(ROOT).as_posix(): sha(SOURCE)},
                "code_sha256": {p.relative_to(ROOT).as_posix(): sha(p) for p in dependencies},
                "figures": exports, "latex_written": False}
    (OUTPUT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--figures", action="store_true", help="Reuse sequence_nurse_n.plot for time and RAM previews")
    args = parser.parse_args()
    if OUTPUT.exists() and any(OUTPUT.iterdir()) and not args.overwrite:
        parser.error("inspect the existing report before using --overwrite")
    with SOURCE.open(encoding="utf-8-sig", newline="") as stream:
        selected = [r for r in csv.DictReader(stream) if r["method_family"] == "ladder"]
    ladder = {(int(r["nurses"]), int(r["horizon"])): r for r in selected}
    assert len(selected) == len(ladder) == 64
    separate = {}
    for path in sorted((BATCH / "measurements").glob("*/result.json")):
        raw = json.loads(path.read_text())
        if raw.get("method") != "ladder_noshare" or raw.get("benchmark") != "sequenceNurse-N":
            continue
        key = raw["n_nurses"], raw["horizon"]
        assert key not in separate, f"duplicate NoShare measurement: {key}"
        separate[key] = raw, path
    assert ladder.keys() == separate.keys(), "comparison must contain exactly the same 64 instances"
    style_source = SOURCE.parent / "method_styles.json"
    styles = {"ladder": json.loads(style_source.read_text())["ladder"], "ladder_noshare": SEPARATE_STYLE}
    records, hashes, normalized = [], {}, []
    for (n, h), row in sorted(ladder.items()):
        shared_path = (PACKAGE / row["result_path"]).resolve()
        assert raw_path_allowed(shared_path) and sha(shared_path) == row["result_sha256"]
        shared = json.loads(shared_path.read_text())
        other, other_path = separate[n, h]
        assert row["status"] == shared["status"] == other["status"] == "complete"
        assert shared["validation_status"] == other["validation_status"] == "pass"
        assert shared["instance_sha256"] == other["instance_sha256"] == row["instance_sha256"]
        assert other["demand_encoding"] == "seqcounter"
        for raw in (shared, other):
            assert (raw["solver"], raw["api"], raw["formulation"]) == ("cadical195", "direct", "deno")
            assert raw["timeout_s"] == 600 and raw["memory_mb"] == 28672
        assert shared["source_sha256"]["run_sequence_nurse.py"] == other["source_sha256"]["run_sequence_nurse.py"]
        a, b = float(shared["real_time_s"]), float(other["real_time_s"])
        assert a == float(row["real_time_s"]) and all(math.isfinite(t) and 0 < t < 600 for t in (a, b))
        records.append({"N": n, "H": h, "ladder_s": a, "separate_s": b,
                        "ladder_over_separate": a / b, "delta_ladder_minus_separate_s": a - b,
                        "faster": "Ladder" if a < b else "Separate" if a > b else "Tie"})
        for family, raw, path in (("ladder", shared, shared_path), ("ladder_noshare", other, other_path)):
            normalized.append({"method_family": family, "method_label": styles[family]["label"],
                               "source_method": raw["method"], "nurses": n, "horizon": h,
                               "instance_id": raw["instance_id"], "instance_sha256": raw["instance_sha256"],
                               "status": raw["status"], "solutions": raw["solutions"],
                               "validation_status": raw["validation_status"], "real_time_s": raw["real_time_s"],
                               "runlim_space_mib": raw["runlim_space_mb"], "runlim_real_s": raw["runlim_real_s"],
                               "timeout_s": raw["timeout_s"], "memory_limit_mib": raw["memory_mb"],
                               "time_marker_y_s": raw["real_time_s"], "time_marker_is_completion": True,
                               "ram_run_completed": True, "solver": raw["solver"], "api": raw["api"],
                               "formulation": raw["formulation"], "git_commit": raw["git_commit"],
                               "result_path": Path(os.path.relpath(path, PACKAGE)).as_posix(), "result_sha256": sha(path)})
        for path in (shared_path, other_path):
            hashes[path.relative_to(ROOT).as_posix()] = sha(path)
    slower = [r for r in records if r["faster"] == "Separate"]
    faster = [r for r in records if r["faster"] == "Ladder"]
    a_total = sum(r["ladder_s"] for r in records)
    b_total = sum(r["separate_s"] for r in records)
    summary = {
        "instances": len(records), "wins": dict(Counter(r["faster"] for r in records)),
        "total_time_s": {"Ladder": a_total, "Separate": b_total},
        "ladder_total_reduction_percent": 100 * (b_total - a_total) / b_total,
        "geomean_ladder_over_separate": math.exp(sum(math.log(r["ladder_over_separate"]) for r in records) / len(records)),
        "median_ratio_when_ladder_slower": median(r["ladder_over_separate"] for r in slower),
        "median_extra_seconds_when_ladder_slower": median(r["delta_ladder_minus_separate_s"] for r in slower),
        "extra_seconds_on_ladder_losses": sum(r["delta_ladder_minus_separate_s"] for r in slower),
        "seconds_saved_on_ladder_wins": -sum(r["delta_ladder_minus_separate_s"] for r in faster),
        "slower_ratio_at_least": {str(t): sum(r["ladder_over_separate"] >= t for r in slower) for t in (1.25, 1.5, 2, 3, 5)},
        "slower_extra_seconds_at_least": {str(t): sum(r["delta_ladder_minus_separate_s"] >= t for r in slower) for t in (1, 5, 10, 50)},
        "ladder_losses_sorted_by_ratio": sorted(slower, key=lambda r: r["ladder_over_separate"], reverse=True),
        "ratio_definition": "Ladder total time / Separate total time; >1 means Ladder is slower",
        "delta_definition": "Ladder total time minus Separate total time; positive means Ladder is slower",
        "source_sha256": {SOURCE.relative_to(ROOT).as_posix(): sha(SOURCE), style_source.relative_to(ROOT).as_posix(): sha(style_source), **hashes},
        "generator_sha256": sha(Path(__file__)), "replicates": "one recorded run per configuration and instance",
    }
    OUTPUT.mkdir(parents=True, exist_ok=True)
    with (OUTPUT / "all_64_instances.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)
    lines = ["# Ladder so với AMK+ALK riêng: 64 instance sequenceNurse-N", "",
             "Thời gian tính bằng giây. R = Ladder / Separate; R > 1 nghĩa là Ladder chậm hơn.",
             "Delta = Ladder - Separate; số dương là thời gian Ladder mất thêm.",
             "Số in đậm đánh dấu các instance Ladder chậm hơn. Phân loại bằng số chưa làm tròn.", "",
             "| N | H | Ladder (s) | AMK+ALK riêng (s) | R | Delta (s) |",
             "|---:|---:|---:|---:|---:|---:|"]
    for r in records:
        ratio, delta = f"{r['ladder_over_separate']:.2f}", f"{r['delta_ladder_minus_separate_s']:+.3f}"
        if r["faster"] == "Separate":
            ratio, delta = f"**{ratio}**", f"**{delta}**"
        lines.append(f"| {r['N']} | {r['H']} | {r['ladder_s']:.3f} | {r['separate_s']:.3f} | {ratio} | {delta} |")
    (OUTPUT / "all_64_instances.md").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    (OUTPUT / "statistics.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8", newline="\n")
    write_existing_format_previews(normalized, styles, figures=args.figures)
    (OUTPUT / "SHA256SUMS").write_text("".join(f"{sha(p)}  {p.name}\n" for p in sorted(OUTPUT.iterdir())
                                             if p.is_file() and p.name != "SHA256SUMS"), encoding="utf-8", newline="\n")
    print(json.dumps({k: v for k, v in summary.items() if k != "source_sha256"}, indent=2))
    print(f"Full CSV and Markdown: {OUTPUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
