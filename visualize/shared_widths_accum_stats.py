#!/usr/bin/env python3
"""Show final accumulated counters from the selected SAT raw records."""
import argparse
from collections import defaultdict
import csv
import hashlib
import html
import io
import json
import math
from pathlib import Path

# Byte-identical local font caching avoids repeated small font reads over WSL's
# Windows mount. These are rendering resources, never experiment measurements.
import os
import manuscript_fonts
if os.name == "posix" and all((manuscript_fonts.FONT_DIR / font_name).is_file() for font_name in manuscript_fonts.FONT_FILES):
    font_cache = Path("/tmp/sequenceconstraint-accum-stats-fonts")
    font_cache.mkdir(parents=True, exist_ok=True)
    for font_name in manuscript_fonts.FONT_FILES:
        font_bytes = (manuscript_fonts.FONT_DIR / font_name).read_bytes()
        cached_font = font_cache / font_name
        if not cached_font.exists() or cached_font.read_bytes() != font_bytes:
            cached_font.write_bytes(font_bytes)
    manuscript_fonts.FONT_DIR = font_cache

from single_nurse_one import ROOT, plt
import theme
from pypdf import PdfReader, PdfWriter

SOURCE = ROOT / "results/sat_stats_selection_20261106"
PARENT = ROOT / "visualize/output/shared_widths_preview_20261106"
OUT = PARENT / "accum_stats"
FIELDS = ("conflicts", "decisions", "propagations", "restarts")
HEADERS = [name.capitalize() for name in FIELDS]
TASKS = ("singleNurse-one", "singleNurse-all-BC", "singleNurse-all-Tab", "sequenceNurse-1", "sequenceNurse-N")
METHODS = {
    task: (("ladder", "ladder_shared_widths", "pblib") if task.startswith("single") else
           ("ladder", "ladder_noshare", "ladder_shared_widths", "pblib")) for task in TASKS}
STYLE = (
    json.loads((PARENT / "manifest.json").read_text())["methods"]["sequenceNurse-1"]
    if (PARENT / "manifest.json").is_file()
    else json.loads((ROOT / "visualize/paper_time_styles.json").read_text())["one_solution"]
)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def csv_rows(path):
    return list(csv.DictReader(io.StringIO(path.read_text(encoding="utf-8-sig"))))


def write_csv(name, rows):
    keys = list(dict.fromkeys(key for row in rows for key in row))
    with (OUT / name).open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=keys)
        writer.writeheader()
        writer.writerows(rows)


def fmt(value):
    return "—" if value is None else f"{value:,}"


def load():
    records = []
    for selected in csv_rows(SOURCE / "sat_records.csv"):
        path = ROOT / selected["result_path"]
        content = path.read_bytes()
        assert sha(content) == selected["result_sha256"]
        raw = json.loads(content)
        task = selected["task"]
        if task == "singleNurse-all":
            task += "-Tab" if raw["all_backend"] == "tabularallsat" else "-BC"
        counters = raw["solver_accum_stats"]
        if raw["status"] == "complete":
            assert raw["accum_stats_status"] == "collected" and set(counters) == set(FIELDS)
            assert all(type(counters[key]) is int and counters[key] >= 0 for key in FIELDS)
            assert all(counters[key] == raw["solver_"+key] == int(selected["solver_"+key]) for key in FIELDS)
        else:
            assert raw["status"] == "timeout" and counters is None
            assert task == "sequenceNurse-N" and raw["method"] == "pblib"
        records.append(dict(task=task, method=raw["method"], class_id=int(raw.get("class_id") or 0),
            nurses=int(raw.get("n_nurses") or 1), horizon=raw["horizon"], status=raw["status"],
            solver_stats_backend=raw["solver_stats_backend"], accum_stats_status=raw["accum_stats_status"],
            **{key: counters[key] if counters is not None else None for key in FIELDS},
            raw_returned_stats_json=json.dumps(counters, separators=(",", ":")),
            encoding_time_s=raw["encoding_time_s"], solving_time_s=raw["solving_time_s"], real_time_s=raw["real_time_s"],
            solving_time_scope=raw["solving_time_scope"], result_path=selected["result_path"], result_sha256=selected["result_sha256"]))
    assert len(records) == 423 and sum(row["accum_stats_status"] == "collected" for row in records) == 421
    assert all(row["method"] in METHODS[row["task"]] for row in records)
    return records


def draw_table(title, headers, rows, widths, *, groups=None, notes=(), colors=None, separators=(), font_size=8.0):
    """Inch-based landscape layout with explicit text-in-cell checks."""
    width = sum(widths) + .6
    row_height = .18 if len(rows) > 24 else .22
    header_rows = 2 if groups else 1
    height = max(3.5, 1.0 + row_height*(len(rows)+header_rows) + .18*len(notes))
    assert height <= 8.27
    fig, ax = plt.subplots(figsize=(width, height), dpi=200)
    fig.subplots_adjust(left=0, right=1, bottom=0, top=1)
    ax.set(xlim=(0, width), ylim=(height, 0))
    ax.axis("off")
    edges = [.3]
    for value in widths:
        edges.append(edges[-1]+value)
    top, bounds = .68, []
    ax.text(.3, .27, title, fontsize=11, weight="bold", va="center")

    def cell(text, column, row, *, span=1, center=False, bold=False, color="#252A30", size=None):
        lo, hi = edges[column], edges[column+span]
        obj = ax.text((lo+hi)/2 if center else hi-.035, top+row_height*(row+.5), str(text),
            ha="center" if center else "right", va="center", fontsize=size or font_size,
            weight="bold" if bold else "normal", color=color)
        bounds.append((obj, lo, hi))

    def rule(y, weight=.45):
        ax.plot([edges[0], edges[-1]], [y, y], color="#7B8289", linewidth=weight)

    rule(top, .8)
    if groups:
        for label, column, span, color in groups:
            cell(label, column, 0, span=span, center=True, bold=True, color=color)
    for column, text in enumerate(headers):
        cell(text, column, header_rows-1, center=True, bold=True)
    rule(top+header_rows*row_height)
    for i, row in enumerate(rows):
        if i in separators:
            rule(top+(i+header_rows)*row_height, .25)
        for column, text in enumerate(row):
            cell(text, column, i+header_rows, color=colors[i][column] if colors else "#252A30")
    bottom = top+(len(rows)+header_rows)*row_height
    rule(bottom, .8)
    for i, note in enumerate(notes):
        ax.text(.3, bottom+.18+i*.18, note, fontsize=7.2, va="top")
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    for obj, lo, hi in bounds:
        box = obj.get_window_extent(renderer)
        assert box.x0 >= ax.transData.transform((lo, 0))[0]-.7, f"Cell overflow: {obj.get_text()}"
        assert box.x1 <= ax.transData.transform((hi, 0))[0]+.7, f"Cell overflow: {obj.get_text()}"
    return fig


def save(fig, stem):
    for extension in ("pdf", "svg"):
        metadata = {"Title": stem, "Creator": "Sequence-AMONG accum_stats preview", "CreationDate": None, "ModDate": None} if extension == "pdf" else {"Title": stem, "Date": None}
        fig.savefig(OUT / (stem+"."+extension), metadata=metadata)
    fig.savefig(OUT / (stem+".png"), dpi=180)
    plt.close(fig)
    page = PdfReader(OUT / (stem+".pdf")).pages[0]
    fonts = page["/Resources"].get("/Font").get_object()
    assert all(font.get_object().get("/Subtype") != "/Type3" for font in fonts.values())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    if OUT.exists() and any(OUT.iterdir()) and not args.overwrite:
        raise SystemExit("Inspect existing accum_stats preview before --overwrite.")
    OUT.mkdir(parents=True, exist_ok=True)
    records = load()
    write_csv("accum_stats_records.csv", records)
    lookup = {(row["task"], row["method"], row["class_id"], row["nurses"], row["horizon"]): row for row in records}
    assert len(lookup) == 423
    summaries, summary_cells, breaks = [], [], []
    for task in TASKS:
        if summary_cells:
            breaks.append(len(summary_cells))
        for i, method in enumerate(METHODS[task]):
            rows = [row for row in records if row["task"] == task and row["method"] == method]
            known = [row for row in rows if row["accum_stats_status"] == "collected"]
            total = {key: sum(row[key] for row in known) if len(known) == len(rows) else None for key in FIELDS}
            summaries.append(dict(task=task, method=method, expected_runs=len(rows), final_stats_runs=len(known),
                **{"total_"+key: total[key] for key in FIELDS},
                **{"available_subset_"+key: sum(row[key] for row in known) for key in FIELDS}))
            summary_cells.append([task if i == 0 else "", STYLE[method]["label"], f"{len(known)}/{len(rows)}", *[fmt(total[key]) for key in FIELDS]])
    write_csv("accum_stats_summary.csv", summaries)
    common_keys = sorted({(row["class_id"], row["nurses"], row["horizon"]) for row in records if row["task"] == "sequenceNurse-N" and row["method"] == "pblib" and row["status"] == "complete"})
    assert len(common_keys) == 62
    common = []
    for method in METHODS["sequenceNurse-N"]:
        rows = [lookup[("sequenceNurse-N", method, *key)] for key in common_keys]
        assert all(row["accum_stats_status"] == "collected" for row in rows)
        common.append(dict(method=method, instances=62, **{key: sum(row[key] for row in rows) for key in FIELDS}))
    write_csv("sequenceNurse_N_common62_stats.csv", common)
    assets = []
    with plt.rc_context(theme.STYLE):
        stem = "accum_stats_summary"
        save(draw_table("Final accumulated solver statistics: benchmark totals", ["Benchmark / Task", "Method", "Stats", *HEADERS], summary_cells,
            [2.1, 1.0, .65, 1.45, 1.65, 1.9, 1.2], separators=breaks,
            notes=("Exact integer sums over all selected runs; Stats shows available final snapshots / expected runs.",
                   "—: full-benchmark sum unavailable because two DE Sequence-N runs timed out; no zero substitution.",
                   "BC/OneSAT: CaDiCaL 1.9.5. Tab: native TabularAllSAT; cross-solver counter definitions need not coincide.",
                   "AllSAT counters cover the full enumeration. Tab restarts are disabled in the fixed native configuration.")), stem)
        assets.append(stem)
        stem = "sequenceNurse_N_common62_stats"
        save(draw_table("SequenceNurse-N: the same 62 completed instances", ["Method", "Instances", *HEADERS],
            [[STYLE[row["method"]]["label"], row["instances"], *[fmt(row[key]) for key in FIELDS]] for row in common],
            [1.25, .85, 1.5, 1.8, 2.0, 1.2], notes=(
                "All four methods use CaDiCaL 1.9.5/direct; exactly the same 62 inputs are summed.",
                "N120/H112 and N120/H168 are excluded from every method in this matched-subset table.",
                "Conflicts: conflicts recorded; decisions: branching decisions; propagations: native propagation counter; restarts: search restarts.",
                "Raw counters may legitimately be zero. Fewer counts in one category do not alone establish better overall performance.")), stem)
        assets.append(stem)
        for task in TASKS:
            methods = METHODS[task]
            keys = sorted({(row["class_id"], row["nurses"], row["horizon"]) for row in records if row["task"] == task})
            labels = ["Class", "H"] if task.startswith("single") else ["H"] if task.endswith("1") else ["N", "H"]
            id_widths = [.48]*len(labels)
            data_width = (15.0 if len(methods) == 4 else 12.4) - .6 - sum(id_widths)
            widths = id_widths + [data_width/(4*len(methods))]*(4*len(methods))
            for offset in range(0, len(keys), 32):
                cells, colors, breaks = [], [], []
                last_group = None
                for i, (c, n, h) in enumerate(keys[offset:offset+32]):
                    identifiers = ["C-"+"I"*c, str(h)] if task.startswith("single") else [str(h)] if task.endswith("1") else [str(n), str(h)]
                    group = c if task.startswith("single") else n
                    if last_group is not None and group != last_group:
                        breaks.append(i)
                    last_group = group
                    cells.append(identifiers + [fmt(lookup[task, method, c, n, h][key]) for method in methods for key in FIELDS])
                    colors.append(["#252A30"]*len(labels) + [STYLE[method]["color"] if method.startswith("ladder_shared") else "#252A30" for method in methods for key in FIELDS])
                groups = [(STYLE[method]["label"], len(labels)+4*j, 4, STYLE[method]["color"]) for j, method in enumerate(methods)]
                stem = task + "_accum_stats_" + str(offset//32+1)
                print("Rendering", stem, flush=True)
                save(draw_table(task+": final accum_stats" + (f" ({offset+1}–{offset+len(cells)} of {len(keys)})" if len(keys) > 32 else ""),
                    labels + HEADERS*len(methods), cells, widths, groups=groups, colors=colors, separators=breaks,
                    font_size=6.7 if len(methods) == 4 else 7.2,
                    notes=("One selected run per input and method. Values are final native accumulated counters, not input parameters.",
                           "—: final stats unavailable after timeout. Genuine returned zeros are retained as 0.",
                           "OneSAT/BC use CaDiCaL; Tab uses native TabularAllSAT. Stats remain paired with each run's original time and RAM.")), stem)
                assets.append(stem)
    writer = PdfWriter()
    for stem in assets:
        writer.append(PdfReader(OUT / (stem+".pdf")), outline_item=stem)
    assert len(writer.pages) == 8
    with (OUT / "accum_stats_preview.pdf").open("wb") as stream:
        writer.write(stream)
    full = PdfWriter()
    full.append(PdfReader(PARENT / "shared_widths_comparison_preview.pdf"), outline_item="Time, RAM and CNF comparison")
    full.append(PdfReader(OUT / "accum_stats_preview.pdf"), outline_item="Accumulated solver statistics")
    assert len(full.pages) == 30
    with (OUT / "shared_widths_comparison_with_stats.pdf").open("wb") as stream:
        full.write(stream)
    body = ["<!doctype html><html lang='en'><meta charset='utf-8'><title>Selected SAT accum_stats</title>",
        "<style>body{margin:30px;font:16px Georgia,serif;color:#252a30}table{border-collapse:collapse;margin-bottom:25px;font-variant-numeric:tabular-nums}td,th{padding:6px 10px;text-align:right;border-bottom:1px solid #ddd;white-space:nowrap}td:first-child,th:first-child{text-align:left}.scroll{overflow-x:auto}.shared{color:#b12f36}</style>",
        "<h1>Final accumulated solver statistics</h1><p>423 selected SAT runs; 421 final counter dictionaries; two DE Sequence-N timeouts have no final stats. Values below are exact returned integers, not solver configuration parameters.</p>",
        "<p><a href='accum_stats_preview.pdf'>Stats PDF (8 pages)</a> · <a href='shared_widths_comparison_with_stats.pdf'>Complete comparison + stats (30 pages)</a> · <a href='accum_stats_records.csv'>All 423 run dictionaries (CSV)</a> · <a href='sequenceNurse_N_common62_stats.csv'>Matched 62-instance totals (CSV)</a></p>"]
    for title, headers, cells in [("Benchmark totals", ["Task", "Method", "Stats", *HEADERS], summary_cells),
                                  ("Sequence-N: same 62 completed instances", ["Method", "Instances", *HEADERS], [[STYLE[row["method"]]["label"], row["instances"], *[fmt(row[key]) for key in FIELDS]] for row in common])]:
        body.append("<h2>"+title+"</h2><div class='scroll'><table><tr>"+"".join("<th>"+html.escape(str(value))+"</th>" for value in headers)+"</tr>")
        body.extend("<tr>"+"".join("<td>"+html.escape(str(value))+"</td>" for value in row)+"</tr>" for row in cells)
        body.append("</table></div>")
    body.append("<p>Counter scope differs between CaDiCaL and native TabularAllSAT. Zero is a returned count; — is missing. Full enumeration is included for AllSAT.</p>")
    for stem in assets[2:]:
        body.append(f"<h2>{html.escape(stem)}</h2><img src='{stem}.svg' style='width:100%;max-width:1500px' alt='{html.escape(stem)}: exact final counter values by input and encoding'>")
    (OUT / "index.html").write_text("\n".join(body), encoding="utf-8")
    manifest = dict(source_selection=SOURCE.relative_to(ROOT).as_posix(), source_selection_sha256=sha((SOURCE / "selection.json").read_bytes()),
        original_booklet_sha256=sha((PARENT / "shared_widths_comparison_preview.pdf").read_bytes()), script_sha256=sha(Path(__file__).read_bytes()),
        font=theme.FONT_PROVENANCE, counters=list(FIELDS), runs=423, complete_final_stats=421, missing_timeout_stats=2,
        summary_policy="Exact sums only when all final stats are available; available-subset sums kept separately in CSV. Common62 table uses the same inputs for every method.",
        stats_pdf_pages=8, combined_pdf_pages=30,
        output_checksums={path.name: sha(path.read_bytes()) for path in OUT.iterdir() if path.is_file() and path.name != "manifest.json"})
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps({"output":str(OUT), "stats_pages":8, "combined_pages":30, "sequence_n_common62":common}, indent=2))


if __name__ == "__main__":
    main()
