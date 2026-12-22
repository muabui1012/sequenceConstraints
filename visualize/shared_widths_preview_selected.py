#!/usr/bin/env python3
"""Regenerate the Shared comparison booklet from the approved stats selection."""
import argparse
from collections import Counter, defaultdict
import copy
import html
import json
import math
from pathlib import Path

from matplotlib.ticker import FixedLocator
from pypdf import PdfReader, PdfWriter
import shared_widths_preview as previous
from shared_widths_detailed import make_table, page_figure, html_table, export_page
from single_nurse_one import ROOT, plt, export
from compare_sequence_n_ladder_noshare import SEPARATE_STYLE
import theme

SELECTION = ROOT / "results/paper_selection"
OUTPUT = ROOT / "visualize/output/shared_widths_preview_20261106"
TASKS = previous.TASKS
SHARED = previous.SHARED
STYLES = copy.deepcopy(previous.METHODS)
for task in TASKS[2:]:
    methods = {}
    for name, style in STYLES[task].items():
        methods[name] = style
        if name == "ladder":
            methods["ladder_noshare"] = {**SEPARATE_STYLE, "label": "NoShare"}
    STYLES[task] = methods


def load(*, selection=None, styles=None):
    selection = SELECTION if selection is None else Path(selection)
    styles = STYLES if styles is None else styles
    policy = previous.read(selection / "selection.json")
    records = []
    for row in previous.csv_rows(selection / "all_methods_data.csv"):
        path = ROOT / row["result_path"]
        assert previous.sha(path) == row["result_sha256"]
        raw = previous.read(path)
        task, method = row["task"], row["method"]
        record = previous.normalized(task, method, raw, path)
        assert record["real_time_s"] == (float(row["real_time_s"]) if row["real_time_s"] else None)
        assert record["runlim_space_mib"] == float(row["runlim_space_mib"])
        assert record["status"] == row["status"]
        for field in ("encoding_time_s", "solving_time_s", "solver_conflicts", "solver_decisions",
                      "solver_propagations", "solver_restarts", "accum_stats_status", "solver_stats_backend", "solving_time_scope"):
            record[field] = raw.get(field)
        record["source_policy"] = row["source_policy"]
        records.append(record)
    assert len(records) == policy["all_method_records"]
    if len(records) == 1035:
        assert sum(row["source_policy"].startswith("selected_sat") for row in records) == policy.get(
            "retained_previous_sat_encoding_records", policy.get("sat_records"))
        assert sum(row["accum_stats_status"] == "collected" for row in records) == policy.get(
            "original_sat_records_with_final_counters", policy.get("completed_with_all_final_counters"))
    else:
        assert len(records) == 1269
        assert previous.sha(selection / "all_methods_data.csv") == policy["outputs"]["all_methods_data.csv"]
        assert sum(row["method"].startswith("de_") for row in records) == 234
        assert len({(r['task'],r['method'],r['class_id'],r['nurses'],r['horizon']) for r in records}) == 1269
        for row in previous.csv_rows(selection / "all_methods_data.csv"):
            raw = previous.read(ROOT / row['result_path'])
            for field in ('n_vars', 'n_clauses', 'solver_conflicts', 'solver_decisions',
                          'solver_propagations', 'solver_restarts'):
                assert raw.get(field) == (int(row[field]) if row.get(field) else None), (row['method'], field)
            stats_status = raw.get('accum_stats_status') or ''
            if row.get('source_policy') == 'stats_off_whole_record_v1':
                assert raw.get('accum_stats') is False and not stats_status
                stats_status = 'disabled'
            assert stats_status == row.get('accum_stats_status', '')
    for task, size in zip(TASKS, (15, 15, 8, 64)):
        selected = [row for row in records if row["task"] == task]
        assert len(selected) == len(styles[task]) * size
        keys = [(row["method"], row["class_id"], row["nurses"], row["horizon"]) for row in selected]
        assert len(keys) == len(set(keys))
        assert {row["method"] for row in selected} == set(styles[task])
    return records, policy


def summaries(records, *, selection=None, styles=None):
    selection = SELECTION if selection is None else Path(selection)
    styles = STYLES if styles is None else styles
    result = []
    for task in TASKS:
        selected = [row for row in records if row["task"] == task]
        grid = defaultdict(list)
        for row in selected:
            grid[row["class_id"], row["nurses"], row["horizon"]].append(row)
        fastest = Counter()
        for group in grid.values():
            completed = [row for row in group if row["status"] == "complete"]
            best = min(row["real_time_s"] for row in completed)
            fastest.update(row["method"] for row in completed if row["real_time_s"] == best)
        for method, style in styles[task].items():
            group = [row for row in selected if row["method"] == method]
            states = Counter(row["status"] for row in group)
            ram_valid = all(row["runlim_space_mib"] is not None and row["runlim_space_mib"] > 0 for row in group)
            result.append(dict(task=task, method=method, label=style["label"], instances=len(group),
                completed=states["complete"], fastest=fastest[method], timeouts=states["timeout"], memouts=states["memout"],
                total_time_s=None if states["memout"] else sum(row["real_time_s"] if row["status"] == "complete" else row["timeout_s"] for row in group),
                sum_peak_ram_mib=sum(row["runlim_space_mib"] for row in group) if ram_valid else None,
                unavailable_peak_ram_records=sum(row["runlim_space_mib"] is None or row["runlim_space_mib"] <= 0 for row in group)))
    expected = {(row["task"], row["method"]): row for row in previous.csv_rows(selection / "summary.csv")}
    for row in result:
        selected = expected[row["task"], row["method"]]
        for field in ("completed", "fastest", "timeouts", "memouts", "instances"):
            assert row[field] == int(selected[field])
        for field in ("total_time_s", "sum_peak_ram_mib"):
            value = float(selected[field]) if selected[field] else None
            assert row[field] == value or value is not None and row[field] is not None and math.isclose(row[field], value, abs_tol=1e-9)
    return result


def formatted(value, places):
    return "—" if value is None else f"{value:.{places}f}"


def summary_figure(task, rows, *, source_note="SAT: selected original-CLI campaign, 4 Nov 2026."):
    rows = [row for row in rows if row["task"] == task]
    cells = [[row["label"], str(row["completed"]), str(row["fastest"]), formatted(row["total_time_s"], 3), formatted(row["sum_peak_ram_mib"], 1)] for row in rows]
    bold = []
    for column, field, maximize in ((1, "completed", True), (2, "fastest", True), (3, "total_time_s", False), (4, "sum_peak_ram_mib", False)):
        values = [row[field] for row in rows if row[field] is not None]
        best = (max if maximize else min)(values)
        bold.extend((i, column) for i, row in enumerate(rows) if row[field] == best)
    return previous.table_figure(task, ["Method", "Completed", "Fastest", "Total time", "Σ Peak RAM"], cells,
        widths=[0.31, 0.17, 0.13, 0.19, 0.20],
        colors=[previous.SHARED_STYLE["color"] if row["method"].startswith(SHARED) else None for row in rows], bold_cells=bold,
        notes="Time in seconds; RAM in MiB. " + source_note + "\n"
              "Timeouts contribute 600 s. —: unavailable total (memout or missing RAM).\n"
              "Σ Peak RAM includes incomplete runs; it is not simultaneous memory usage.")


def one_memory(records):
    fig, axes = plt.subplots(1, 3, figsize=(theme.WIDTH_IN, 3.6), sharex=True, sharey=True)
    fig.subplots_adjust(**theme.LINE_LAYOUT)
    handles = []
    lookup = {(row["method"], row["class_id"], row["horizon"]): row for row in records if row["task"] == "singleNurse-one"}
    for ax, (class_id, class_style) in zip(axes, theme.CLASSES.items()):
        ax.set(xlim=(38, 82), ylim=(0, 125), xticks=theme.HORIZONS, yticks=(0, 25, 50, 75, 100, 125))
        ax.set_axisbelow(True)
        ax.grid(axis="y", color="#DFE4EA", linewidth=0.55)
        ax.spines[["top", "right"]].set_visible(False)
        ax.set_title(class_style["label"], pad=8)
        for method, style in STYLES["singleNurse-one"].items():
            values = [lookup[method, class_id, h]["runlim_space_mib"] for h in theme.HORIZONS]
            values = [value if value is not None and value > 0 else math.nan for value in values]
            assert all(not math.isfinite(value) or 0 < value <= 125 for value in values)
            line, = ax.plot(theme.HORIZONS, values, color=style["color"], marker=style["marker"], linestyle=style["linestyle"],
                label=style["label"], linewidth=1.8 if method == "ladder" else 1.15, markersize=4.5 if method == "ladder" else 4,
                markeredgecolor="white", markeredgewidth=0.35, zorder=5 if method == "ladder" else 3)
            if class_id == 1:
                handles.append(line)
    axes[0].set_ylabel("Peak RAM (MiB)")
    fig.text(0.55, 0.055, "Horizon H (days)", ha="center", fontsize=9, fontweight="bold")
    previous.legend_inside(axes[0], handles)
    return fig


def draw(records, task, metric, *, sequence_one_time_min=0.04):
    if task == "singleNurse-one" and metric == "ram":
        fig = one_memory(records)
    else:
        # Display-only gaps. Raw records and exported CSV retain original zeros.
        displayed = [dict(row) for row in records]
        if metric == "ram":
            for row in displayed:
                if row["runlim_space_mib"] is None or row["runlim_space_mib"] <= 0:
                    row["runlim_space_mib"] = math.nan
        fig = previous.draw(displayed, task, metric, sequence_one_time_min=sequence_one_time_min)
    previous.emphasize(fig)
    missing = sum(row["task"] == task and (row["runlim_space_mib"] is None or row["runlim_space_mib"] <= 0) for row in records)
    if metric == "ram" and missing:
        fig.text(0.55, 0.012, f"Gaps: {missing} unavailable RAM samples (runlim reported 0).", ha="center", fontsize=7.1)
    return fig


def cnf_figures(records):
    figures, data = [], []
    for task in ("singleNurse-one", "sequenceNurse-1", "sequenceNurse-N"):
        methods = ("pblib", "ladder", SHARED) if task.startswith("single") else ("pblib", "ladder_noshare", "ladder", SHARED)
        lookup = {(row["class_id"], row["nurses"], row["horizon"], row["method"]): row for row in records if row["task"] == task}
        grid = sorted({key[:3] for key in lookup})
        for offset in range(0, len(grid), 24):
            cells, bold = [], []
            for i, (c, n, h) in enumerate(grid[offset:offset+24]):
                instance = f"C-{'I'*c}/H{h}" if task.startswith("single") else f"N{n}/H{h}" if task.endswith("N") else f"H{h}"
                counts = [lookup[c, n, h, method][field] for method in methods for field in ("n_vars", "n_clauses")]
                cells.append([instance, *[f"{value:,}" if value is not None else "—" for value in counts]])
                for parity in (0, 1):
                    available = [value for value in counts[parity::2] if value is not None]
                    best = min(available)
                    bold.extend((i, j+1) for j, value in enumerate(counts) if j % 2 == parity and value == best)
                for method in methods:
                    row = lookup[c, n, h, method]
                    data.append(dict(task="singleNurse" if task.startswith("single") else task, class_id=c, nurses=n, horizon=h,
                        method=method, initial_n_vars=row["n_vars"], initial_n_clauses=row["n_clauses"], result_path=row["result_path"], result_sha256=row["result_sha256"]))
            title = "singleNurse" if task.startswith("single") else task
            suffix = f" ({offset+1}–{offset+len(cells)})" if len(grid) > 24 else ""
            headers = ["Instance", *[STYLES[task][method]["label"] + " " + field for method in methods for field in ("Vars", "Clauses")]]
            widths = [0.16] + [0.84/(2*len(methods))]*(2*len(methods))
            fig = previous.table_figure(title + ": initial CNF" + suffix, headers, cells, widths=widths, bold_cells=bold,
                notes="Initial full-model CNF before solving; learned and blocking clauses excluded.\n"
                      "—: count not emitted before timeout. Counts come from selected new SAT runs.")
            if len(methods) == 4:
                next(iter(fig.axes[0].tables)).set_fontsize(6.8)
            figures.append((title+"_cnf_"+str(offset//24+1), fig))
    return figures, data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--reuse-figures", action="store_true", help="Keep existing checked summary/time/RAM figures only when their source CSV is unchanged; rebuild tables/CNF/booklet.")
    args = parser.parse_args()
    if OUTPUT.exists() and any(OUTPUT.iterdir()) and not args.overwrite:
        raise SystemExit("Inspect the new preview before using --overwrite.")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    records, policy = load()
    summary = summaries(records)
    previous.METHODS = STYLES
    if args.reuse_figures:
        def serialized(rows):
            return [{key: "" if value is None else str(value) for key, value in row.items()} for row in rows]
        assert previous.csv_rows(OUTPUT / "all_methods_data.csv") == serialized(records), "Figure source data changed"
        assert previous.csv_rows(OUTPUT / "summary.csv") == serialized(summary), "Summary source data changed"
    previous.csv_write(OUTPUT / "all_methods_data.csv", records)
    previous.csv_write(OUTPUT / "summary.csv", summary)
    (OUTPUT / "statistics.json").write_text(json.dumps({"summaries": summary}, indent=2), encoding="utf-8")
    assets, detail_assets, tables, exports = [], [], {}, {}
    with plt.rc_context(theme.STYLE):
        for task in TASKS:
            print("Rendering", task, flush=True)
            stem = task + "_summary"
            if not args.reuse_figures:
                exports[stem] = export(summary_figure(task, summary), OUTPUT, stem, task+" summary", "All-method comparison with SAT from the approved 4 November original-CLI campaign.")
            else:
                assert all((OUTPUT / (stem+extension)).is_file() for extension in (".pdf", ".png", ".svg"))
                exports[stem] = {"reused": True, "source_csv_unchanged": True}
            assets.append((stem, task+" summary"))
            for metric in ("time", "ram"):
                stem = task + "_" + metric
                if not args.reuse_figures:
                    exports[stem] = export(draw(records, task, metric), OUTPUT, stem, task+" "+metric,
                        "Recorded total time or sampled peak RAM. Missing RAM appears as a gap; incomplete runs retain timeout/memout markers.")
                else:
                    assert all((OUTPUT / (stem+extension)).is_file() for extension in (".pdf", ".png", ".svg"))
                    exports[stem] = {"reused": True, "source_csv_unchanged": True}
                assets.append((stem, task+" "+metric))
            table = make_table(task, records, STYLES[task], summary)
            tables[task] = table
            previous.csv_write(OUTPUT / (task+"_detailed_data.csv"), table["wide"])
            task_writer = PdfWriter()
            for offset in range(0, len(table["rows"]), 32):
                stem = task+"_detailed_"+str(offset//32+1)
                export_page(page_figure(table, offset, previous.SHARED_STYLE["color"]), OUTPUT, stem)
                plt.close("all")
                assets.append((stem, task+" detailed Time/RAM"))
                detail_assets.append(stem)
                task_writer.append(PdfReader(OUTPUT / (stem+".pdf")))
            with (OUTPUT / (task+"_detailed.pdf")).open("wb") as stream:
                task_writer.write(stream)
        cnf, counts = cnf_figures(records)
        previous.csv_write(OUTPUT / "cnf_sizes.csv", counts)
        for stem, fig in cnf:
            exports[stem] = export(fig, OUTPUT, stem, stem, "Initial CNF sizes from the same selected SAT raw records; missing timeout counts remain unavailable.")
            assets.append((stem, stem))
    combined, detailed = PdfWriter(), PdfWriter()
    for stem, title in assets:
        reader = PdfReader(OUTPUT / (stem+".pdf"))
        assert len(reader.pages) == 1 and "Shared" in reader.pages[0].extract_text()
        combined.append(reader, outline_item=title)
        if stem in detail_assets:
            detailed.append(reader, outline_item=title)
    with (OUTPUT / "shared_widths_comparison_preview.pdf").open("wb") as stream:
        combined.write(stream)
    with (OUTPUT / "detailed_results_preview.pdf").open("wb") as stream:
        detailed.write(stream)
    body = ["<!doctype html><html lang='en'><meta charset='utf-8'><title>Shared-widths comparison: new results</title>",
        "<style>body{max-width:1080px;margin:30px auto;font:17px Georgia,serif;padding:0 20px;color:#252a30}img{width:100%;height:auto}section{margin:40px 0}table{border-collapse:collapse;width:100%;font-size:15px}td,th{padding:6px 10px;text-align:right;border-bottom:1px solid #ddd}td:first-child,th:first-child{text-align:left}.shared{color:#b12f36;font-weight:bold}.detail-scroll{overflow-x:auto}.detail-table{width:max-content;font-size:14px;font-variant-numeric:tabular-nums}.detail-table td,.detail-table th{white-space:nowrap;padding:5px 8px}.shared-column{color:#b12f36}p{line-height:1.5}</style>",
        "<h1>Shared-widths comparison: new results</h1>",
        "<p>SAT uses the complete original-CLI lightweight campaign of 4 Nov 2026; CP/MIP baselines retain their approved records. Shared reuses counters across widths. NoShare composes separate AMK and ALK encodings and is shown on the Sequence benchmarks. Native solver defaults are unchanged.</p>",
        "<p>423 SAT runs; 421 completed runs have all four final counters and both added timers. Two DE Sequence-N timeouts have no final counters. Fourteen RAM readings reported as zero are unavailable measurements, shown as gaps/—. No timing, RAM or counters are borrowed from another campaign.</p>",
        "<p><a href='shared_widths_comparison_preview.pdf'>Complete comparison PDF</a> · <a href='detailed_results_preview.pdf'>Detailed Time/RAM tables PDF</a> · <a href='all_methods_data.csv'>All observations and SAT stats</a> · <a href='summary.csv'>Summary CSV</a> · <a href='cnf_sizes.csv'>CNF counts CSV</a></p>"]
    for task in TASKS:
        body.append("<section><h2>"+task+"</h2><table><tr><th>Method</th><th>Completed</th><th>Fastest</th><th>Total time (s)</th><th>Σ Peak RAM (MiB)</th></tr>")
        for row in summary:
            if row["task"] == task:
                values = (row["label"], row["completed"], row["fastest"], formatted(row["total_time_s"], 3), formatted(row["sum_peak_ram_mib"], 1))
                body.append("<tr"+(" class='shared'" if row["method"].startswith(SHARED) else "")+">"+"".join("<td>"+html.escape(str(value))+"</td>" for value in values)+"</tr>")
        body.append("</table><p>Timeouts contribute 600 s. Totals with memout or unavailable RAM samples are —.</p>")
        for metric in ("time", "ram"):
            body.append(f"<h3>{'Total time' if metric == 'time' else 'Peak RAM'}</h3><img src='{task}_{metric}.svg' alt='{task}: comparison by horizon; data are available in the CSV'>")
            if task == "sequenceNurse-N" and metric == "time":
                body.append("<p>Classic, HADDOCK, CPLEX-CP and Picat-CP complete no instance; their outcomes remain in the summary and RAM figure.</p>")
        body.append(f"<h3>Detailed results</h3><p><a href='{task}_detailed.pdf'>Download table PDF</a> · <a href='{task}_detailed_data.csv'>Full-precision CSV</a></p>")
        body.append(html_table(tables[task]))
        body.append("</section>")
    body.append("<h2>Initial CNF</h2><p>Counts come from selected new records. Missing counts on timeouts remain —; no old counts are substituted.</p>")
    for stem, title in assets:
        if "_cnf_" in stem:
            body.append(f"<img src='{stem}.svg' alt='{html.escape(title)}: initial variables and clauses'>")
    (OUTPUT / "index.html").write_text("\n".join(body), encoding="utf-8")
    manifest = dict(selection=SELECTION.relative_to(ROOT).as_posix(), selection_sha256=previous.sha(SELECTION / "selection.json"),
        selected_campaign=policy["selected_campaign"], source_csv_sha256=previous.sha(SELECTION / "all_methods_data.csv"),
        script_sha256=previous.sha(Path(__file__)), detailed_script_sha256=previous.sha(Path(__file__).with_name("shared_widths_detailed.py")),
        font=theme.FONT_PROVENANCE, methods=STYLES, observations=len(records), selected_sat_observations=423,
        completed_sat_with_stats=421, timeout_without_final_stats=2, unavailable_ram_observations=14,
        policy="Whole selected runs; no per-instance minima or metric splicing. CP/MIP fixed. NoShare additionally shown on Sequence only.",
        missing_policy="RAM <= 0 is a display gap/—; original readings remain in CSV. Missing timeout stats and CNF counts stay unavailable.",
        pdf_pages=len(combined.pages), detailed_pages=len(detailed.pages), exports=exports,
        outputs_sha256={path.name: previous.sha(path) for path in OUTPUT.iterdir() if path.is_file() and path.name != "manifest.json"})
    (OUTPUT / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps({"output":str(OUTPUT), "pages":len(combined.pages), "observations":len(records), "selected_sat":423}, indent=2))


if __name__ == "__main__":
    main()
