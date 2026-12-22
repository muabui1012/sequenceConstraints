"""Opt-in AmongNurse adapter sharing an ALK/AMK counter bank across widths.

Only the two Sequence encodings are replaced. Input IDs, class parameters,
calendar-week Binomial clauses and the ordinary three-value return protocol
come from the existing AmongNurse model. No solver is selected/imported,
runner registered, result written, or global configuration changed here.
"""

from .among_nurse import _CLASS_CONSTRAINTS, _encode_binomial_range
from .encoding.ladder_sequence_shared_widths import build_shared_ladder


__all__ = [
    "build_among_nurse_shared_widths",
    "build_among_nurse_shared_widths_with_statistics",
]


def _build(horizon: int, class_id: int, *, collect_statistics: bool):
    if type(horizon) is not int or horizon <= 0:
        raise ValueError("horizon must be a positive integer")
    if type(class_id) is not int or class_id not in _CLASS_CONSTRAINTS:
        raise ValueError("class_id must be 1, 2, or 3")

    variables = list(range(1, horizon + 1))
    clauses: list[list[int]] = []
    for start in range(0, horizon - 6, 7):
        _encode_binomial_range(variables[start:start + 7], 4, 5, clauses)
    weekly_stop = len(clauses)

    (upper, upper_width), (lower, lower_width) = _CLASS_CONSTRAINTS[class_id]
    bank = build_shared_ladder(
        variables, lower_width, kind="alk", lower_bound=lower,
        first_auxiliary=horizon + 1, clauses=clauses,
        collect_statistics=collect_statistics, name=f"sequence.ALK_{lower_width}_{lower}",
    )
    bank.add_sequence(
        upper_width, kind="amk", upper_bound=upper,
        name=f"sequence.AMK_{upper_width}_{upper}",
    )
    model = variables, clauses, bank.next_id
    if not collect_statistics:
        return model, None

    bank_report = bank.report()
    weekly_used = {abs(lit) for clause in clauses[:weekly_stop] for lit in clause}
    weekly = {
        "name": "calendar.weekly_4_5", "kind": "binomial_range",
        "window_semantics": "disjoint_full_calendar_weeks",
        "window_size": 7, "lower_bound": 4, "upper_bound": 5,
        "n_windows": horizon // 7,
        "start_clause": 0, "stop_clause": weekly_stop,
        "n_clauses": weekly_stop, "n_vars": len(weekly_used),
        "first_auxiliary": horizon + 1, "next_id": horizon + 1,
        "allocated_aux_vars": 0, "used_input_vars": len(weekly_used),
        "used_aux_vars": 0, "used_new_aux_vars": 0, "reused_aux_vars": 0,
        "components": {"calendar_bounds": weekly_stop},
    }
    contributions = [weekly] + [
        {**row, "window_semantics": "all_full_sliding_windows"}
        for row in bank_report["contributions"]
    ]
    if sum(row["n_clauses"] for row in contributions) != len(clauses):
        raise RuntimeError("AmongNurse contribution clauses do not match the model")
    allocated = bank.next_id - horizon - 1
    if sum(row["allocated_aux_vars"] for row in contributions) != allocated:
        raise RuntimeError("AmongNurse contribution allocations do not match the model")
    report = {
        "schema_version": 1, "benchmark": "amongNurse",
        "method": "ladder_shared_widths", "sharing_scope": "ALK30_AMK_v1",
        "horizon": horizon, "class_id": class_id,
        "n_schedule_vars": horizon, "n_vars": bank.next_id - 1,
        "n_vars_in_clauses": len({abs(lit) for clause in clauses for lit in clause}),
        "allocated_aux_vars": allocated, "next_id": bank.next_id,
        "n_clauses": len(clauses),
        "host": {"kind": "alk", "window_size": lower_width, "lower_bound": lower},
        "query": {"kind": "amk", "window_size": upper_width, "upper_bound": upper},
        "contributions": contributions, "counter_bank": bank_report,
        "notes": [
            "Schedule IDs and the complete calendar-week Binomial clauses are unchanged.",
            "The host is the larger-width ALK, not the constraint with the larger upper bound.",
            "Partial final weeks receive no independent calendar-week bound.",
            "The nested counter_bank is included in the model totals; do not sum it twice.",
            "Used/reused variable counts are not additive across constraints.",
            "Build-only CNF accounting; no solver or independent validator was called by the builder.",
        ],
    }
    return model, report


def build_among_nurse_shared_widths(
    horizon: int, class_id: int,
) -> tuple[list[int], list[list[int]], int]:
    """Return (schedule IDs, CNF, next free ID), with statistics disabled."""
    model, _ = _build(horizon, class_id, collect_statistics=False)
    return model


def build_among_nurse_shared_widths_with_statistics(
    horizon: int, class_id: int,
) -> tuple[list[int], list[list[int]], int, dict]:
    """Build-only accounting; return the same model plus a JSON-safe report.

    Run this separately from timed/memory-measured solves. It uses the same
    encoding/state selection as the ordinary builder, not another method.
    """
    model, report = _build(horizon, class_id, collect_statistics=True)
    return *model, report
