# Experimental Results Archive

This directory contains the complete experimental records, summary CSVs, and integrity manifests backing the computational evaluation in the paper, together with three supplementary global-prefix SAT comparison batches.

## Verify or extract the logs

Run `python results/verify.py` from the repository root to check the ZIP, CSV paths, SHA-256 digests of the main results and all stored schedules. The check uses only the Python standard library. Enumeration runs report counts and do not store individual schedules.

The CSV files can be read directly. To recreate the log directories below, run `python -m zipfile -e results/logs.zip results/` once in a fresh checkout. The archive retains the original method identifiers and command records. Use the current [run commands](../docs/BENCHMARKS.md) for new runs.

## Directory Layout

- `paper_selection/` — Official **1,269 selected run records** across all four benchmarks (`singleNurse-one`, `singleNurse-all`, `sequenceNurse-1`, `sequenceNurse-N`):
  - `all_methods_data.csv` (1,269 rows): Complete per-instance results, runtimes (`real_time_s`), peak memory (`runlim_space_mib`), pre-solving CNF sizes (`n_vars`, `n_clauses`), solution counts, validation status, solver metadata, and relative log path `result_path`.
  - `summary.csv` (51 rows): Aggregated metrics per `(task, method)` (`completed`, `fastest`, `timeouts`, `memouts`, `total_time_s`, `sum_peak_ram_mib`).
  - `selection.json`: Selection policy metadata and SHA-256 checksums of the CSV files in `paper_selection/`.
  - `replacement_manifest.csv`: Provenance of the 2 `singleNurse-one` `DE-BDD` runs (`C1_H40`, `C3_H40`) re-measured with `runlim 2.0.0rc14` at a 5 ms sampling interval to obtain valid peak RAM samples while preserving unchanged CNF counts and runtime behavior.
  - `sanitization_manifest.csv`: Mapping of `(task, method, instance_key)` to both `raw_result_sha256` (from the benchmark host) and `sanitized_result_sha256` (after scrubbing local paths/hostname for public/double-blind release).

- `logs/<task>/<method>/<instance_key>/` — Individual per-run log folders for all **1,269 official runs**, containing:
  - `result.json`: Structured solver, CNF/model size, timing, status, and schedule output
  - `runlim.log`: Process wall-clock time, CPU time, and peak RSS memory report
  - `stdout.log`, `stderr.log`: Raw solver/runner console output
  - `exit_code.txt`, `real_time_s.txt` (where recorded by the harness)
  - The archive omits intermediate projected CNF files. Use the TabularAllSAT commands in [the benchmark guide](../docs/BENCHMARKS.md) to generate them.

- `supplementary/` — Three supplementary global-prefix SAT evaluations (**117 runs each**, covering all instances of `singleNurse-one`, `singleNurse-all (Tab)`, `singleNurse-all (BC)`, `sequenceNurse-1`, and `sequenceNurse-N`):
  - `artigues_sat2/`: Adaptation of global prefix + difference encoding (Artigues et al., CPAIOR 2014, SAT(2) without redundant local counters), with `summary.csv`, `campaign.json`, and 117 log directories under `logs/`.
  - `artigues_sat3/`: Adaptation with local per-window counters (SAT(3)), with `summary.csv`, `campaign.json`, and 117 log directories under `logs/`.
  - `global_prefix/`: Independent per-Sequence global forward counter variant, with `summary.csv`, `setup.json`, and 117 log directories under `logs/`.

## Log Sanitization Placeholders

To keep this release free of machine-specific home paths and hostnames, local filesystem prefixes and host identifiers inside `result.json`, `runlim.log`, and metadata JSONs have been deterministically replaced with symbolic placeholders:

- `<REPO_ROOT>` — Repository checkout root on the benchmark machine
- `<DATASET_DIR>` / `<REPO_ROOT>/datasets/sequenceNurse-N` — Official 64-instance dataset root
- `<PICAT_BIN>` — Picat `3.9#12` executable path
- `<TABULAR_ALLSAT_BIN>` — TabularAllSAT `1.0` (`cdcl-vsads`) executable path
- `<SOLVER_OPT>` — Native tool installation root
- `<ARCHIVE_ROOT>` — Internal experiment archive prefix
- `<HOME>` — User home directory
- `<BENCHMARK_HOST>` — Benchmark workstation hostname

In `paper_selection/all_methods_data.csv`, `result_sha256` matches the exact SHA-256 of the sanitized `result.json` in the archive. Original pre-sanitization digests are preserved in `paper_selection/sanitization_manifest.csv`.

## Reproducing Paper Tables and Figures

From the repository root:

```bash
python -B visualize/paper_result_tables.py --de-baselines --include-cnf --source-selection results/paper_selection --output-directory visualize/output/tables
python -B visualize/paper_time_figures.py --source-csv results/paper_selection/all_methods_data.csv --output-directory visualize/output/figures
```
