#!/usr/bin/env python3
"""Generate the sequenceNurse-1 appendix table from verified figure records.

Default: Markdown preview, unrounded CSV, provenance manifest and checksums.
Use --write-latex only within an author-approved manuscript-editing scope.
No solver, validator, figure generation or manuscript compilation is run.
"""

import argparse
from collections import Counter
import csv
from decimal import Decimal
import hashlib
import json
from pathlib import Path

from comparison_policy import HADDOCK_BY_TASK, SEQUENCE_BINARY_FORMULATION
from sequence_data_source import AUDIT, PACKAGE, raw_path_allowed
from table_notation import UNITS_NOTE, latex_units_note

ROOT = Path(__file__).resolve().parents[1]
SOURCE_DIR = ROOT / "visualize/output/sequenceNurse_1_cadical_20261102"
OUTPUT = ROOT / "visualize/output/sequenceNurse_1_table_cadical_20261102"
LATEX = ROOT / "results/generated_manuscript_assets/sequenceNurse_1/sequenceNurse_1_detailed.tex"
HORIZONS = (40, 60, 80, 84, 100, 112, 140, 168)
METRICS = (
    {"label": "Time", "field": "real_time_s", "unit": "s", "decimal_places": 3},
    {"label": "RAM", "field": "runlim_space_mib", "unit": "MiB", "decimal_places": 1},
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, content):
    path.write_text(content, encoding="utf-8", newline="\n")


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def decimal(value):
    return Decimal(str(value)) if value not in (None, "") else None


def verified_data():
    names = ("all_methods_data.csv", "method_styles.json", "manifest.json")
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
    require(manifest["haddock_profile"] == HADDOCK_BY_TASK["sequenceNurse-1"],
            "Different HADDOCK profile from the figures")
    styles = json.loads(sources[1].read_text(encoding="utf-8"))
    require(len(styles) == 8, "Expected eight method families")
    canonical = PACKAGE / "paper_selection/sequence_nurse_1_20261025.csv"
    with canonical.open(encoding="utf-8-sig", newline="") as stream:
        table = list(csv.reader(stream))
    starts = [(index, label) for index, label in enumerate(table[0]) if label]
    columns = {label: (start, starts[index + 1][0] if index + 1 < len(starts) else len(table[0]))
               for index, (start, label) in enumerate(starts)}
    require(tuple(int(row[0]) for row in table[2:] if any(row)) == HORIZONS,
            "Different canonical horizon grid")
    canonical_rows = {int(row[0]): row for row in table[2:] if any(row)}
    audited = {row["result_path"]: row for row in read_csv(AUDIT)
               if row["task"] == "sequenceNurse-1" and row["solver"] == "cadical195"}
    rows = read_csv(sources[0])
    require(len(rows) == 64, "Expected eight methods on eight instances")
    cells, raw_hashes = {}, {}
    for row in rows:
        family, horizon = row["method_family"], int(row["horizon"])
        key = family, horizon
        require(family in styles and horizon in HORIZONS and key not in cells,
                "Unexpected or duplicate method/instance")
        require(row["method_label"] == styles[family]["label"]
                and row["profile"] == manifest["selected_profiles"][family], "Different selected method")
        path = (PACKAGE / row["result_path"]).resolve()
        require(raw_path_allowed(path), "Raw path outside approved result roots")
        require(sha(path) == row["result_sha256"], "Changed whole raw record")
        raw = json.loads(path.read_bytes())
        require(raw["benchmark"] == "sequenceNurse-1" and raw["mode"] == "one"
                and raw["n_nurses"] == 1 and raw["horizon"] == horizon, "Different task or instance")
        require((raw["method"], raw["solver"], raw.get("api") or "", raw["status"])
                == (row["source_method"], row["solver"], row["api"], row["status"]),
                "Raw/figure identity mismatch")
        require(raw["timeout_s"] == int(row["timeout_s"]) == 600 and raw["memory_mb"] == 28672,
                "Different resource protocol")
        require(raw.get("formulation") == (row["formulation"] or None), "Changed formulation")
        if family in ("gurobi", "cplex_mip", "cplex_cp", "picat"):
            require(raw["formulation"] == "deno", "Mixed DEN/DENO formulation")
        if family == "haddock":
            require(raw["method"] == HADDOCK_BY_TASK["sequenceNurse-1"], "Different HADDOCK profile")
        if family in ("ladder", "pblib"):
            require((raw["solver"], raw["api"]) == ("cadical195", "direct"), "Different SAT configuration")
        start, end = columns[row["source_column"]]
        canonical_cell = dict(zip(table[1][start:end], canonical_rows[horizon][start:end]))
        status = row["status"]
        require(status == canonical_cell["Status"].lower() and status in ("complete", "timeout"),
                "Unhandled or inconsistent status")
        require(decimal(raw["real_time_s"]) == decimal(row["real_time_s"])
                == decimal(canonical_cell["Real time (s)"]), "Mixed or changed runtime")
        require(decimal(raw["runlim_space_mb"]) == decimal(row["runlim_space_mib"])
                == decimal(canonical_cell["Peak RAM (MiB)"])
                and decimal(row["runlim_space_mib"]).is_finite()
                and decimal(row["runlim_space_mib"]) > 0, "Mixed or invalid RAM")
        require(decimal(raw["runlim_real_s"]) == decimal(canonical_cell["Runlim real (s)"]),
                "Canonical record differs from selected raw run")
        require(raw.get("validation_status") == row["validation_status"]
                == canonical_cell["Validation"].lower(), "Changed recorded validation status")
        require(decimal(raw.get("solutions")) == decimal(row["solutions"])
                == decimal(canonical_cell["Solutions"]), "Changed solution count")
        if status == "complete":
            require(raw["solutions"] == 1 and raw["validation_status"] == "pass"
                    and 0 < raw["real_time_s"] < 600, "Completion lacks recorded validated SAT witness")
        else:
            require(raw["real_time_s"] is None, "Timeout has an exact completed runtime")
        if family == "ladder":
            check = audited[row["result_path"]]
            require(check["count_verdict"] == "matches_current" and check["result_sha256"] == sha(path)
                    and int(check["rebuilt_n_vars"]) == raw["n_vars"]
                    and int(check["rebuilt_n_clauses"]) == raw["n_clauses"], "Ladder current/legacy mismatch")
        cells[key] = row
        raw_hashes[row["result_path"]] = row["result_sha256"]
    require(set(cells) == {(family, horizon) for family in styles for horizon in HORIZONS},
            "Incomplete table grid")
    coverage = {family: dict(Counter(cells[family, h]["status"] for h in HORIZONS)) for family in styles}
    require(coverage == manifest["coverage"], "Table/figure completion coverage differs")
    return styles, cells, coverage, sources, raw_hashes


def formatted_rows(styles, cells):
    result = []
    for horizon in HORIZONS:
        for metric in METRICS:
            values = {family: format(decimal(cells[family, horizon][metric["field"]]),
                                     f".{metric['decimal_places']}f")
                      for family in styles if metric["field"] != "real_time_s"
                      or cells[family, horizon]["status"] == "complete"}
            best = min(Decimal(value) for family, value in values.items()
                       if cells[family, horizon]["status"] == "complete")
            entries = [(values.get(family, "TO"),
                        cells[family, horizon]["status"] == "complete"
                        and Decimal(values[family]) == best, cells[family, horizon]["status"])
                       for family in styles]
            result.append((horizon, metric, entries))
    return result


def markdown_table(styles, formatted, coverage):
    header = ["H", "Metric"] + [style["label"] for style in styles.values()]
    lines = ["| " + " | ".join(header) + " |",
             "| " + " | ".join(["---:", ":---"] + ["---:"] * 8) + " |"]
    for horizon, metric, values in formatted:
        entries = [str(horizon), metric["label"]]
        entries.extend(f"**{value}**" if bold else value + (" (TO)" if status == "timeout" and value != "TO" else "")
                       for value, bold, status in values)
        lines.append("| " + " | ".join(entries) + " |")
    lines.append("| Completed runs | | " + " | ".join(f"{coverage[m].get('complete', 0)}/8" for m in styles) + " |")
    return "\n".join(lines) + "\n"


def latex_table(styles, formatted, coverage):
    labels = [style["label"] for style in styles.values()]
    require(not any(character in label for label in labels for character in "\\&%#_{}$"),
            "Unexpected TeX label character")
    lines = [
        "% Generated by visualize/sequence_nurse_one_table.py --write-latex.",
        "% Source: " + (SOURCE_DIR / "all_methods_data.csv").relative_to(ROOT).as_posix(),
        "% Source SHA256: " + sha(SOURCE_DIR / "all_methods_data.csv"),
        "% 64 selected whole raw records verified; DENO; HADDOCK LR min-pi approx-exact.",
        r"\begin{table}[H]",
        r"\caption{Detailed results on \textit{sequenceNurse-1}.}",
        r"\label{tab:sequence-nurse-one-detailed}",
        r"\centering",
        r"\small",
        r"\setlength{\tabcolsep}{2.5pt}",
        r"\renewcommand{\arraystretch}{1.12}",
        r"\begin{tabular}{@{}rl*{8}{r}@{}}",
        r"\toprule",
        "$H$ & Metric & " + " & ".join(labels) + r" \\",
        r"\midrule",
    ]
    for horizon, metric, values in formatted:
        entries = [r"\multirow{2}{*}{" + str(horizon) + "}" if metric is METRICS[0] else "", metric["label"]]
        entries.extend(r"\textbf{" + value + "}" if bold else value + (r"$^{\mathrm{TO}}$"
                       if status == "timeout" and value != "TO" else "") for value, bold, status in values)
        lines.append(" & ".join(entries) + r" \\")
    lines += [r"\midrule", r"\multicolumn{2}{@{}l}{Completed runs} & "
              + " & ".join(f"{coverage[m].get('complete', 0)}/8" for m in styles) + r" \\",
              r"\bottomrule", latex_units_note(10), r"\end{tabular}", r"\end{table}"]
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
    write(OUTPUT / "sequenceNurse_1_detailed_preview.md", "# Detailed results on sequenceNurse-1\n\n"
          "Two rows per horizon: total time (s, three decimal places), then peak RAM (MiB, one decimal place). "
          "Bold: minimum displayed value among completed runs, including ties. TO: timeout at 600 s. "
          "RAM marked (TO) is the sampled peak up to timeout and is excluded from the minimum.\n\n"
          + markdown_table(styles, formatted, coverage) + "\n" + UNITS_NOTE + "\n")
    # Preserve the exact normalized records used for both current figures.
    (OUTPUT / "sequenceNurse_1_detailed_data.csv").write_bytes((SOURCE_DIR / "all_methods_data.csv").read_bytes())
    if args.write_latex:
        write(LATEX, latex_table(styles, formatted, coverage))
    sources.append(SOURCE_DIR / "SHA256SUMS")
    manifest = {
        "phase": "author-approved appendix table" if args.write_latex else "non-LaTeX preview",
        "sources_sha256": {path.relative_to(ROOT).as_posix(): sha(path) for path in sources},
        "code_sha256": {path.name: sha(path) for path in (Path(__file__), ROOT / "visualize/table_notation.py")},
        "raw_records_verified": len(cells), "raw_results_sha256": raw_hashes,
        "instances": len(HORIZONS), "data_rows": len(formatted), "time_cells": len(cells), "ram_values": len(cells),
        "methods": list(styles), "coverage": coverage,
        "common_binary_formulation": SEQUENCE_BINARY_FORMULATION,
        "haddock_profile": HADDOCK_BY_TASK["sequenceNurse-1"],
        "sat_configuration": "Ladder and DE both CaDiCaL 1.9.5/direct PySAT",
        "verification_scope": "whole raw hashes, canonical selection, task/protocol, recorded validation status, current Ladder audit and agreement with both figures; no solver or independent validator rerun",
        "recorded_validation_status_counts": dict(Counter(row["validation_status"] for row in cells.values())),
        "format": {"metrics": METRICS, "layout": "two rows per horizon; merged H; eight method columns",
                   "highlight": "minimum displayed value among completed runs for each instance/metric, including ties",
                   "incomplete_time": "TO, not a numeric completed time",
                   "incomplete_ram": "observed sampled peak with superscript TO; excluded from minimum",
                   "table_notes": "one unit-notation line beneath the table; other shared definitions remain in the appendix text",
                   "units_note": UNITS_NOTE},
        "latex_written": {"path": LATEX.relative_to(ROOT).as_posix(), "sha256": sha(LATEX)} if args.write_latex else None,
    }
    write(OUTPUT / "manifest.json", json.dumps(manifest, indent=2) + "\n")
    write(OUTPUT / "README.md", "# sequenceNurse-1 appendix table\n\n"
          "Run from the repository root: `python -B visualize/sequence_nurse_one_table.py --overwrite`. "
          "Add `--write-latex` only within an author-approved editing scope. "
          "The script does not edit the main/evaluation sources or compile the manuscript.\n\n"
          "DENO and the selected HADDOCK profile are fixed for the benchmark. "
          "The CSV is byte-identical to the current figure input; full raw-record hashes are in manifest.json. "
          "No new solver run or independent validation is performed.\n")
    write(OUTPUT / "SHA256SUMS", "".join(f"{sha(path)}  {path.name}\n" for path in sorted(OUTPUT.iterdir())
                                        if path.name != "SHA256SUMS"))
    print(json.dumps({"output": str(OUTPUT), "raw_records_verified": len(cells), "coverage": coverage,
                      "latex_written": manifest["latex_written"]}, indent=2))


if __name__ == "__main__":
    main()
