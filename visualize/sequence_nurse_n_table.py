#!/usr/bin/env python3
"""Generate the sequenceNurse-N appendix table from verified figure records.

Default: Markdown preview, unrounded CSV, provenance manifest and checksums.
Use --write-latex only within an author-approved manuscript-editing scope.
No solver, validator, figure generation or manuscript compilation is run.
"""

import argparse
from collections import Counter, defaultdict
import csv
from decimal import Decimal
import json
from pathlib import Path

from comparison_policy import HADDOCK_BY_TASK, SEQUENCE_BINARY_FORMULATION
from sequence_data_source import raw_path_allowed
from sequence_nurse_one_table import AUDIT, METRICS, PACKAGE, ROOT, decimal, read_csv, require, sha, write
from table_notation import UNITS_NOTE, latex_units_note

SOURCE_DIR = ROOT / "visualize/output/sequenceNurse_N_cadical_20261102"
OUTPUT = ROOT / "visualize/output/sequenceNurse_N_table_cadical_20261102"
LATEX = ROOT / "results/generated_manuscript_assets/sequenceNurse_n/sequenceNurse_N_detailed.tex"
NURSES = (30, 40, 50, 60, 70, 80, 100, 120)
HORIZONS = (40, 60, 80, 84, 100, 112, 140, 168)
GRID = tuple((n, h) for n in NURSES for h in HORIZONS)
STATUS_LABELS = {"timeout": "TO", "memout": "MO"}


def verified_data():
    names = ("all_methods_data.csv", "method_styles.json", "manifest.json", "coverage.json")
    sources = [SOURCE_DIR / name for name in names]
    checksums = dict(line.split("  ", 1)[::-1]
                     for line in (SOURCE_DIR / "SHA256SUMS").read_text().splitlines())
    for path in sources:
        require(sha(path) == checksums[path.name], f"Changed figure input: {path.name}")
    manifest = json.loads(sources[2].read_text(encoding="utf-8"))
    for name, expected in manifest["sources_sha256"].items():
        path = ROOT / name
        require(sha(path) == expected, f"Changed canonical/policy source: {name}")
        sources.append(path)
    for name in ("theme.py", "comparison_policy.py", "sequence_data_source.py"):
        path = ROOT / "visualize" / name
        require(sha(path) == manifest["code_sha256"][name], f"Changed figure registry/policy: {name}")
        sources.append(path)
    require(SEQUENCE_BINARY_FORMULATION == manifest["common_binary_formulation"] == "deno",
            "Different approved common formulation")
    require(manifest["haddock_profile"] == HADDOCK_BY_TASK["sequenceNurse-N"], "Different HADDOCK profile")
    styles = json.loads(sources[1].read_text(encoding="utf-8"))
    require(len(styles) == 8, "Expected eight method families")
    canonical = PACKAGE / "paper_selection/sequence_nurse_n_demand15_post_20261025.csv"
    with canonical.open(encoding="utf-8-sig", newline="") as stream:
        table = list(csv.reader(stream))
    starts = [(index, label) for index, label in enumerate(table[0]) if label]
    columns = {label: (start, starts[index + 1][0] if index + 1 < len(starts) else len(table[0]))
               for index, (start, label) in enumerate(starts)}
    canonical_rows = {(int(row[2]), int(row[3])): row for row in table[2:] if any(row)}
    require(len([row for row in table[2:] if any(row)]) == len(canonical_rows) == 64
            and set(canonical_rows) == set(GRID), "Different canonical N/H grid")
    audited = {row["result_path"]: row for row in read_csv(AUDIT)
               if row["task"] == "sequenceNurse-N" and row["method"] == "ladder"}
    rows = read_csv(sources[0])
    require(len(rows) == 512, "Expected eight methods on 64 instances")
    cells, raw_hashes = {}, {}
    instance_hashes = defaultdict(set)
    for row in rows:
        family, n, horizon = row["method_family"], int(row["nurses"]), int(row["horizon"])
        key = n, horizon
        require(family in styles and key in GRID and (family, key) not in cells,
                "Unexpected or duplicate method/instance")
        require(row["method_label"] == styles[family]["label"], "Different method label")
        path = (PACKAGE / row["result_path"]).resolve()
        require(raw_path_allowed(path), "Raw path outside approved result roots")
        require(sha(path) == row["result_sha256"], "Changed whole raw record")
        raw = json.loads(path.read_bytes())
        require(raw["benchmark"] == "sequenceNurse-N" and raw["mode"] == "one"
                and (raw["n_nurses"], raw["horizon"]) == key, "Different task or instance")
        require((raw["method"], raw["solver"], raw.get("api") or "", raw["status"])
                == (row["source_method"], row["solver"], row["api"], row["status"]), "Raw/figure identity mismatch")
        require(raw["instance_id"] == row["instance_id"] == canonical_rows[key][1]
                and "shift_off_demand_range_v1_so10-10_d15-15" in row["instance_id"], "Different instance family")
        require(raw["instance_sha256"] == row["instance_sha256"] and len(row["instance_sha256"]) == 64,
                "Changed instance hash")
        instance_hashes[key].add(row["instance_sha256"])
        require(raw["timeout_s"] == int(row["timeout_s"]) == 600
                and raw["memory_mb"] == int(row["memory_limit_mib"]) == 28672, "Different resource protocol")
        require(raw.get("formulation") == (row["formulation"] or None), "Changed formulation")
        if family in ("gurobi", "cplex_mip", "cplex_cp", "picat"):
            require(raw["formulation"] == "deno", "Mixed DEN/DENO formulation")
        if family == "haddock":
            require(raw["method"] == HADDOCK_BY_TASK["sequenceNurse-N"], "Different HADDOCK profile")
        if family in ("ladder", "pblib"):
            require((raw["solver"], raw["api"]) == ("cadical195", "direct"), "Different SAT configuration")
        start, end = columns[row["source_column"]]
        canonical_cell = dict(zip(table[1][start:end], canonical_rows[key][start:end]))
        status = row["status"]
        require(status == canonical_cell["Status"].lower() and status in ("complete", "timeout", "memout"),
                "Unhandled or inconsistent status")
        require(decimal(raw["real_time_s"]) == decimal(row["real_time_s"])
                == decimal(canonical_cell["Real time (s)"]), "Mixed or changed runtime")
        require(decimal(raw["runlim_space_mb"]) == decimal(row["runlim_space_mib"])
                == decimal(canonical_cell["Peak RAM (MiB)"])
                and decimal(row["runlim_space_mib"]).is_finite() and decimal(row["runlim_space_mib"]) > 0,
                "Mixed or invalid RAM")
        require(decimal(raw["runlim_real_s"]) == decimal(row["runlim_real_s"])
                == decimal(canonical_cell["Runlim real (s)"]), "Changed selected raw run")
        require(raw.get("validation_status") == row["validation_status"]
                == canonical_cell["Validation"].lower(), "Changed recorded validation status")
        require(decimal(raw.get("solutions")) == decimal(row["solutions"])
                == decimal(canonical_cell["Solutions"]), "Changed solution count")
        if status == "complete":
            require(raw["solutions"] == 1 and raw["validation_status"] == "pass"
                    and 0 < raw["real_time_s"] < 600, "Completion lacks recorded validated SAT witness")
        else:
            require(raw["real_time_s"] is None, "Incomplete run has an exact completed runtime")
        if family == "ladder":
            check = audited[row["result_path"]]
            require(check["count_verdict"] == "matches_current" and check["result_sha256"] == sha(path)
                    and int(check["rebuilt_n_vars"]) == raw["n_vars"]
                    and int(check["rebuilt_n_clauses"]) == raw["n_clauses"], "Ladder current/legacy mismatch")
        cells[family, key] = row
        raw_hashes[row["result_path"]] = row["result_sha256"]
    require(set(cells) == {(family, key) for family in styles for key in GRID}, "Incomplete table grid")
    require(len(raw_hashes) == 512 and all(len(values) == 1 for values in instance_hashes.values()),
            "Duplicate raw records or inconsistent instance contents")
    coverage = {family: dict(Counter(cells[family, key]["status"] for key in GRID)) for family in styles}
    require(coverage == manifest["coverage"] == json.loads((SOURCE_DIR / "coverage.json").read_text()),
            "Table/figure completion coverage differs")
    return styles, cells, coverage, sources, raw_hashes


def formatted_rows(styles, cells):
    result = []
    for key in GRID:
        metrics = []
        for metric in METRICS:
            values = {family: format(decimal(cells[family, key][metric["field"]]),
                                     f".{metric['decimal_places']}f")
                      for family in styles if (metric["field"] != "real_time_s"
                                               and cells[family, key]["status"] != "memout")
                      or cells[family, key]["status"] == "complete"}
            best = min((Decimal(value) for family, value in values.items()
                        if cells[family, key]["status"] == "complete"), default=None)
            metrics.append([(values.get(family, "TO" if cells[family, key]["status"] == "timeout"
                                        else "MO" if metric["field"] == "runlim_space_mib" else "--"),
                             cells[family, key]["status"] == "complete" and Decimal(values[family]) == best,
                             cells[family, key]["status"]) for family in styles])
        result.append((key, *metrics))
    return result


def markdown_table(styles, formatted, coverage):
    header = ["N", "H"] + [style["label"] + " " + metric for style in styles.values()
                          for metric in ("Time", "RAM")]
    lines = ["| " + " | ".join(header) + " |",
             "| " + " | ".join(["---:", "---:"] + ["---:", "---:"] * len(styles)) + " |"]
    for (n, horizon), times, rams in formatted:
        entries = [str(n), str(horizon)]
        for time, ram in zip(times, rams):
            entries.extend(f"**{value}**" if bold else value for value, bold, _ in (time, ram))
        lines.append("| " + " | ".join(entries) + " |")
    entries = ["Completed runs", ""]
    for family in styles:
        entries.extend((f"{coverage[family].get('complete', 0)}/64", ""))
    lines.append("| " + " | ".join(entries) + " |")
    return "\n".join(lines) + "\n"


def latex_table(styles, formatted, coverage):
    labels = []
    for style in styles.values():
        label = style["label"]
        require(not any(character in label for character in "\\&%#_{}$"), "Unexpected TeX label character")
        labels.append(r"\multicolumn{2}{c}{" + label + "}")
    header = [
        r"\multirow{2}{*}{$N$} & \multirow{2}{*}{$H$} & " + " & ".join(labels) + r" \\",
        " ".join(r"\cmidrule(lr){" + str(3 + 2 * i) + "-" + str(4 + 2 * i) + "}" for i in range(8)),
        " & & " + " & ".join(["Time & RAM"] * 8) + r" \\",
    ]
    lines = [
        "% Generated by visualize/sequence_nurse_n_table.py --write-latex.",
        "% Source: " + (SOURCE_DIR / "all_methods_data.csv").relative_to(ROOT).as_posix(),
        "% Source SHA256: " + sha(SOURCE_DIR / "all_methods_data.csv"),
        "% 512 whole raw records verified; DENO; one fixed HADDOCK representative, not a per-instance minimum.",
        r"\begingroup",
        r"\fontsize{9}{11}\selectfont",
        r"\setlength{\tabcolsep}{1pt}",
        r"\renewcommand{\arraystretch}{1.0}",
        r"\setlength{\LTcapwidth}{\linewidth}",
        r"\setlength{\LTpre}{0pt}",
        "% Use the active INFORMS caption style locally for this multipage table.",
        r"\makeatletter",
        r"\def\LT@makecaption#1#2#3{%",
        r"  \LT@mcol\LT@cols c{\hbox to\z@{\hss\parbox[t]\LTcapwidth{%",
        r"    \@maketablecaption{#1{#2}}{#3}}\hss}}}",
        r"\makeatother",
        r"\begin{longtable}{@{}rr*{8}{rr}@{}}",
        r"\caption{Detailed results on \textit{sequenceNurse-N}.}\label{tab:sequence-nurse-n-detailed}\\",
        r"\toprule", *header, r"\midrule", r"\endfirsthead",
        r"\caption[]{Detailed results on \textit{sequenceNurse-N} (continued).}\\",
        r"\toprule", *header, r"\midrule", r"\endhead",
        r"\bottomrule", latex_units_note(18), r"\endfoot",
        r"\midrule", r"\multicolumn{2}{@{}l}{\shortstack[l]{Completed\\runs}} & "
        + " & ".join(r"\multicolumn{2}{c}{" + f"{coverage[m].get('complete', 0)}/64" + "}" for m in styles) + r" \\",
        r"\bottomrule", latex_units_note(18), r"\endlastfoot",
    ]
    for (n, horizon), times, rams in formatted:
        entries = [r"\multirow{8}{*}{" + str(n) + "}" if horizon == HORIZONS[0] else "", str(horizon)]
        for time, ram in zip(times, rams):
            entries.extend(r"\textbf{" + value + "}" if bold else value for value, bold, _ in (time, ram))
        end_group = horizon == HORIZONS[-1]
        lines.append(" & ".join(entries) + (r" \\" if end_group else r" \\*"))
        if end_group and n != NURSES[-1]:
            lines.append(r"\pagebreak" if NURSES.index(n) % 4 == 3 else r"\midrule")
    lines += [r"\end{longtable}", r"\endgroup"]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--write-latex", action="store_true", help="Use only within an author-approved LaTeX scope")
    args = parser.parse_args()
    require(not OUTPUT.exists() or not any(OUTPUT.iterdir()) or args.overwrite,
            "Inspect existing output before using --overwrite")
    require(not args.write_latex or not LATEX.exists() or args.overwrite,
            "LaTeX destination exists; inspect before overwrite")
    styles, cells, coverage, sources, raw_hashes = verified_data()
    formatted = formatted_rows(styles, cells)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    write(OUTPUT / "sequenceNurse_N_detailed_preview.md", "# Detailed results on sequenceNurse-N\n\n"
          "One row per instance; each method has Time (s, three decimal places) and RAM (MiB, one decimal place). "
          "Bold: minimum displayed value among completed runs, including ties. TO in Time: timeout; MO in RAM: memout. "
          "Time is -- for memout. Numeric RAM paired with TO is the sampled peak up to timeout and is excluded from the minimum.\n\n"
          + markdown_table(styles, formatted, coverage) + "\n" + UNITS_NOTE + "\n")
    (OUTPUT / "sequenceNurse_N_detailed_data.csv").write_bytes((SOURCE_DIR / "all_methods_data.csv").read_bytes())
    if args.write_latex:
        write(LATEX, latex_table(styles, formatted, coverage))
    sources.append(SOURCE_DIR / "SHA256SUMS")
    manifest = {
        "phase": "author-approved appendix table" if args.write_latex else "non-LaTeX preview",
        "sources_sha256": {path.relative_to(ROOT).as_posix(): sha(path) for path in sources},
        "code_sha256": {path.name: sha(path) for path in (Path(__file__), ROOT / "visualize/sequence_nurse_one_table.py",
                                                        ROOT / "visualize/table_notation.py")},
        "raw_records_verified": len(cells), "raw_results_sha256": raw_hashes, "instance_hash_agreement": 64,
        "instances": len(GRID), "data_rows": len(formatted), "time_cells": len(cells), "ram_cells": len(cells),
        "ram_values": sum(row["status"] != "memout" for row in cells.values()),
        "methods": list(styles), "coverage": coverage,
        "common_binary_formulation": SEQUENCE_BINARY_FORMULATION,
        "haddock_profile": HADDOCK_BY_TASK["sequenceNurse-N"],
        "haddock_selection_limit": "all tested profiles complete zero; retained representative, not a winning profile",
        "sat_configuration": "Ladder and DE both CaDiCaL 1.9.5/direct PySAT",
        "verification_scope": "whole raw hashes, canonical selection, shared instance contents, task/protocol, recorded validation status, current Ladder audit and agreement with both figures; no solver or independent validator rerun",
        "recorded_validation_status_counts": dict(Counter(row["validation_status"] for row in cells.values())),
        "format": {"metrics": METRICS, "layout": "one two-page portrait longtable; four complete N groups per page; merged N; one row per instance; eight method groups with Time/RAM subcolumns",
                   "font_pt": 9, "baseline_skip_pt": 11, "tabcolsep_pt": 1, "failure_labels": STATUS_LABELS,
                   "highlight": "minimum displayed value among completed runs for each instance/metric, including ties; none if no method completes",
                   "incomplete_time": "TO for timeout; -- for memout; never an exact completed time",
                   "incomplete_ram": "MO for memout; numeric sampled peak for timeout with TO in Time, excluded from minimum; unrounded raw RAM for all runs remains in CSV",
                   "table_notes": "one unit-notation line beneath each portrait page; other shared definitions remain in the appendix text",
                   "units_note": UNITS_NOTE},
        "latex_written": {"path": LATEX.relative_to(ROOT).as_posix(), "sha256": sha(LATEX)} if args.write_latex else None,
    }
    write(OUTPUT / "manifest.json", json.dumps(manifest, indent=2) + "\n")
    write(OUTPUT / "README.md", "# sequenceNurse-N appendix table\n\n"
          "Run from the repository root: `python -B visualize/sequence_nurse_n_table.py --overwrite`. "
          "Add `--write-latex` only within an author-approved editing scope. "
          "The script does not edit main/evaluation sources or compile the manuscript.\n\n"
          "The CSV is byte-identical to the current two-figure input. "
          "DENO and the HADDOCK representative are fixed across the benchmark. "
          "Full raw hashes and status semantics are in manifest.json. "
          "No new solver run or independent validation is performed.\n")
    write(OUTPUT / "SHA256SUMS", "".join(f"{sha(path)}  {path.name}\n" for path in sorted(OUTPUT.iterdir())
                                        if path.name != "SHA256SUMS"))
    print(json.dumps({"output": str(OUTPUT), "raw_records_verified": len(cells), "coverage": coverage,
                      "latex_written": manifest["latex_written"]}, indent=2))


if __name__ == "__main__":
    main()
