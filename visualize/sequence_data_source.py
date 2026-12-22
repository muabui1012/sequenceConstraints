"""Versioned, author-approved Sequence results; singleNurse sources stay fixed."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "results/sequence_cadical_selection_20261102"
AUDIT = PACKAGE / "selected_count_checks.csv"
RAW_ROOTS = (ROOT / "results/full_result_25_10_2026",
             ROOT / "results/sequence_cadical_runs")


def raw_path_allowed(path):
    return any(path.resolve().is_relative_to(root.resolve()) for root in RAW_ROOTS)
