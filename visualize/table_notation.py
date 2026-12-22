"""Shared unit notation for the four detailed appendix tables."""

UNITS_NOTE = "Time is reported in seconds and RAM denotes peak memory usage in MiB."
TOTALS_NOTE = ("Total time counts each TO as 600 s and is unavailable after MO. "
               "Total RAM sums per-run peaks. Bold totals require all instances solved.")


def latex_units_note(columns, *, size=r"\footnotesize", totals=False):
    notes = [UNITS_NOTE, TOTALS_NOTE] if totals else [UNITS_NOTE]
    return r"\addlinespace[3pt]" + "\n" + "\n".join(
        r"\multicolumn{" + str(columns) + r"}{@{}l@{}}{" + size + " "
        + note + r"} \\" for note in notes)
