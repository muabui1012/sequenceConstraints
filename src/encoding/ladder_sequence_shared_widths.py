"""Opt-in, solver-independent Ladder bank for multiple Sequence widths.

The host uses the existing builders/glue without changing their clauses.
Queries use exact prefix differences or suffix+prefix sums on fixed host
blocks. Missing states are defined lazily with this project's six counter
clause families, not by treating missing cells as FALSE.

The AMK prefix-difference connector follows Artigues et al. (CPAIOR 2014),
Section 5.2, clause 6. The ALK connector is the corresponding lower-bound
adaptation in the lower-bound prefix-difference formulation. This module does not
import their counter, a global cardinality constraint, or their GAC claim.

Build the host and perform ALL adds before handing next_id to another
encoder. Do not edit/append to the target clauses while the bank is active.
The caller must reserve all model input IDs before first_auxiliary. No SAT
solver, PySAT, model adapter, file IO, or experiment runner is imported here.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Iterable

from .ladder_sequence import (
    _VariablePool,
    _build_at_least_blocks,
    _build_at_most_blocks,
    _build_range_blocks,
    _glue_at_least,
    _glue_at_most,
)


__all__ = ["CNFContribution", "SharedLadder", "build_shared_ladder"]


def _integer(value, name: str) -> None:
    if type(value) is not int:
        raise ValueError(f"{name} must be an integer (not a Boolean)")


def _validate_rule(kind, width, lower, upper) -> None:
    if kind not in ("amk", "alk", "among"):
        raise ValueError("kind must be 'amk', 'alk', or 'among'")
    _integer(width, "window_size")
    if width <= 0:
        raise ValueError("window_size must be positive")
    if kind in ("alk", "among"):
        _integer(lower, "lower_bound")
    elif lower is not None:
        raise ValueError("an AMK rule does not take lower_bound")
    if kind in ("amk", "among"):
        _integer(upper, "upper_bound")
    elif upper is not None:
        raise ValueError("an ALK rule does not take upper_bound")


def _normalise(kind, width, lower, upper, length):
    # Vacuity precedes contradictory bounds, as in the original public API.
    if length < width:
        return "true", None, None
    if kind == "among":
        if lower > upper or upper < 0 or lower > width:
            return "false", None, None
        if lower <= 0:
            kind, lower = "amk", None
        elif upper >= width:
            kind, upper = "alk", None
    if kind == "amk":
        if upper < 0:
            return "false", None, None
        if upper >= width:
            return "true", None, None
    if kind == "alk":
        if lower <= 0:
            return "true", None, None
        if lower > width:
            return "false", None, None
    return kind, lower, upper


@dataclass(frozen=True)
class CNFContribution:
    """One host/add owner; allocated counts are additive, used counts are not."""

    name: str
    kind: str
    window_size: int
    lower_bound: int | None
    upper_bound: int | None
    is_host: bool
    status: str
    start_clause: int
    stop_clause: int
    first_auxiliary: int
    next_id: int
    inside_windows: int
    cross_windows: int
    components: tuple[tuple[str, int], ...]
    # Distinct IDs in this contribution's clauses, only when explicitly enabled.
    n_vars: int | None = None
    used_input_vars: int | None = None
    used_aux_vars: int | None = None
    used_new_aux_vars: int | None = None
    reused_aux_vars: int | None = None

    @property
    def allocated_aux_vars(self) -> int:
        return self.next_id - self.first_auxiliary

    @property
    def n_clauses(self) -> int:
        return self.stop_clause - self.start_clause

    def as_dict(self) -> dict:
        return {
            **vars(self),
            "components": dict(self.components),
            "allocated_aux_vars": self.allocated_aux_vars,
            "n_clauses": self.n_clauses,
            "n_windows": self.inside_windows + self.cross_windows,
        }


@dataclass(frozen=True)
class _StateLiteral:
    view: _CounterView
    row: int
    threshold: int
    negated: bool = False

# Avoid not(not(x)) clauses
def _not(literal):
    # bool is a subclass of int; never negate a constant as a SAT ID.
    if type(literal) is bool:
        return not literal
    if isinstance(literal, _StateLiteral):
        return replace(literal, negated=not literal.negated)
    return -literal


def _simplify(literals):
    result, seen = [], set()
    for literal in literals:
        if literal is True:
            return None  # A tautology, NOT an empty CNF clause.
        if literal is False:
            continue
        if _not(literal) in seen:
            return None
        if literal not in seen:
            result.append(literal)
            seen.add(literal)
    return tuple(result)  # () is a real contradiction and must be retained.


class _CounterView:
    """Read old states in-place; own only the sparse, separately added states."""

    def __init__(self, block, direction, old_counter=None):
        self.block = block
        self.direction = direction
        # prefix = upper part (R'): count forwards from the start of the block.
        # suffix = lower part (R): count backwards from the end of the block.
        # Upper/lower refer to the drawing, not to the AMK/ALK bounds.
        self.inputs = block.inputs if direction == "prefix" else block.inputs[::-1]
        self.old = None if old_counter is None else old_counter.counter_variables
        self.extra: dict[tuple[int, int], int] = {}
        if self.old is not None:
            actual = tuple(self.old.x(i) for i in range(1, self.old.get_n() + 1))
            if actual != self.inputs[:len(actual)]:
                raise RuntimeError("old counter is not a prefix of its signed view")

    def known(self, i, t):
        if i == 1 and t == 1:
            return self.inputs[0]  # The alias may be a NEGATIVE input literal.
        if (self.old is not None and i <= self.old.get_n()
                and t <= min(i, self.old.get_bound())):
            return self.old.r(i, t)
        return self.extra.get((i, t))

    def maximum(self, i):
        return min(i, self.block.maximum)

    def threshold(self, i, t):
        if not 0 <= i <= len(self.inputs):
            raise ValueError("counter row outside its full view")
        minimum = max(0, self.block.minimum - (len(self.inputs) - i))
        if t <= minimum:
            return True
        if t > self.maximum(i):
            return False
        known = self.known(i, t)
        return known if known is not None else _StateLiteral(self, i, t)

    @staticmethod
    def parents(i, t):
        if t == 1:
            return ((i - 1, 1),)
        if t == i:
            return ((i - 1, t - 1),)
        return ((i - 1, t), (i - 1, t - 1))

    def missing(self, requested):
        """Dependency closure; only length constants/aliases, never host caps."""
        pending, missing = list(requested), set()
        while pending:
            i, t = pending.pop()
            if not 1 <= t <= i <= len(self.inputs):
                raise RuntimeError("invalid state requested from ensure-state")
            if (i, t) in missing or self.known(i, t) is not None:
                continue
            missing.add((i, t))
            pending.extend(self.parents(i, t))
        return missing

    def ensure(self, missing, pool, clauses):
        """Emit the unchanged A1--A6 families for each new cell (SPEC 13.3)."""
        start = len(clauses)
        for i, t in sorted(missing):
            if self.known(i, t) is not None:
                continue
            literal = pool.new()
            xi = self.inputs[i - 1]
            if t == 1:
                previous = self.known(i - 1, 1)
                definitions = [
                    [-xi, literal],  # A1
                    [-previous, literal],  # A2
                    [xi, previous, -literal],  # A4
                ]
            elif t == i:
                previous = self.known(i - 1, t - 1)
                definitions = [
                    [-xi, -previous, literal],  # A3
                    [xi, -literal],  # A5
                    [previous, -literal],  # A6
                ]
            else:
                same = self.known(i - 1, t)
                previous = self.known(i - 1, t - 1)
                definitions = [
                    [-same, literal],  # A2
                    [-xi, -previous, literal],  # A3
                    [xi, same, -literal],  # A4
                    [previous, -literal],  # A6
                ]
            clauses.extend(definitions)
            self.extra[i, t] = literal
        return len(clauses) - start


class _SharedBlock:
    def __init__(self, index, inputs, minimum, maximum, old=None):
        self.index = index
        self.inputs = inputs
        self.minimum = minimum
        self.maximum = maximum
        # Upper part (R'): forward counter for the first i inputs of this block.
        self.prefix = _CounterView(self, "prefix", None if old is None else old.prefix)
        # Lower part (R): reverse counter for the last i inputs of this block.
        self.suffix = _CounterView(self, "suffix", None if old is None else old.suffix)


class _QueryPlan:
    def __init__(self):
        self.clauses = []

    def add(self, component, *literals):
        simplified = _simplify(literals)
        if simplified is not None:
            self.clauses.append((component, simplified))

    def missing(self):
        requested = {}
        for _, clause in self.clauses:
            for literal in clause:
                if isinstance(literal, _StateLiteral):
                    requested.setdefault(literal.view, set()).add(
                        (literal.row, literal.threshold)
                    )
        return {view: view.missing(cells) for view, cells in requested.items()}

    def cost(self):
        cells = [cell for missing in self.missing().values() for cell in missing]
        return len(cells), sum(3 if t in (1, i) else 4 for i, t in cells)

    def emit(self, pool, clauses, components):
        missing = self.missing()
        for view in sorted(missing, key=lambda v: (v.block.index, v.direction)):
            count = view.ensure(missing[view], pool, clauses)
            components["counter_definitions"] = (
                components.get("counter_definitions", 0) + count
            )
        for component, template in self.clauses:
            actual = []
            for literal in template:
                if isinstance(literal, _StateLiteral):
                    value = literal.view.known(literal.row, literal.threshold)
                    if value is None:
                        raise RuntimeError("connector references an undefined counter state")
                    literal = -value if literal.negated else value
                actual.append(literal)
            # Resolving aliases can expose a tautology not visible symbolically.
            simplified = _simplify(actual)
            if simplified is not None:
                clauses.append(list(simplified))
                components[component] = components.get(component, 0) + 1


def _inside_plan(view, a, b, lower, upper):
    plan = _QueryPlan()
    width = b - a + 1
    cap = view.maximum(b)  # A bound on P_b, NOT the old counter depth.
    maximum = min(width, cap)
    if upper is not None and upper < maximum:
        if upper < 0:
            plan.add("inside.amk")
        else:
            # Artigues clause 6: S(b,j) -> S(a-1,j-u), j=t+u.
            for t in range(1, min(a, cap - upper) + 1):
                plan.add("inside.amk", _not(view.threshold(b, t + upper)),
                         view.threshold(a - 1, t))
    if lower is not None and lower > 0:
        if lower > maximum:
            plan.add("inside.alk")
        else:
            for t in range(0, min(a - 1, cap - lower + 1) + 1):
                plan.add("inside.alk", _not(view.threshold(a - 1, t)),
                         view.threshold(b, t + lower))
    return plan


def _cross_plan(left, right, p, q, lower, upper):
    plan = _QueryPlan()
    maximum = left.maximum(p) + right.maximum(q)
    if upper is not None and upper < maximum:
        if upper < 0:
            plan.add("cross.amk")
        else:
            # Keep BOTH endpoint units unless a proven cap makes them TRUE.
            for t in range(0, upper + 2):
                plan.add("cross.amk", _not(left.threshold(p, t)),
                         _not(right.threshold(q, upper + 1 - t)))
    if lower is not None and lower > 0:
        if lower > maximum:
            plan.add("cross.alk")
        else:
            for t in range(1, lower + 1):
                plan.add("cross.alk", left.threshold(p, t),
                         right.threshold(q, lower - t + 1))
    return plan


def _definition_count(counter):
    """Count the six existing build() families without regenerating clauses."""
    if counter is None:
        return 0
    g = counter.counter_variables
    return sum(
        1 + 2 * min(i - 1, g.get_bound())
        + 2 * (min(i, g.get_bound()) - 1) + int(i <= g.get_bound())
        for i in range(2, g.get_n() + 1)
    )


class SharedLadder:
    """Own one fixed-width host and append narrower/equal-width Sequences.

    Prefer build_shared_ladder(). The stream is copied to an immutable tuple.
    Aux allocation is exclusive and contiguous for the lifetime of this bank:
    finish all add_sequence() calls before using next_id in another encoder.
    """

    def __init__(
        self, variables: Iterable[int], window_size: int, *, kind: str,
        first_auxiliary: int, clauses: list[list[int]],
        lower_bound: int | None = None, upper_bound: int | None = None,
        collect_statistics: bool = False, name: str = "host",
    ):
        _validate_rule(kind, window_size, lower_bound, upper_bound)
        inputs = tuple(variables)
        for literal in inputs:
            _integer(literal, "input literal")
            if literal == 0:
                raise ValueError("input literals must be nonzero")
        input_ids = {abs(literal) for literal in inputs}
        if len(input_ids) != len(inputs):
            raise ValueError("input literals must use distinct absolute variable IDs")
        _integer(first_auxiliary, "first_auxiliary")
        if not isinstance(clauses, list):
            raise ValueError("clauses must be a caller-owned list")
        largest = max(input_ids, default=0)
        for clause in clauses:
            for literal in clause:
                _integer(literal, "existing clause literal")
                if literal == 0:
                    raise ValueError("existing clauses cannot contain literal 0")
                largest = max(largest, abs(literal))
        if first_auxiliary <= largest:
            raise ValueError("first_auxiliary must exceed every input and existing CNF variable ID")
        if type(collect_statistics) is not bool:
            raise ValueError("collect_statistics must be Boolean")
        if not isinstance(name, str) or not name:
            raise ValueError("name must be a nonempty string")

        self._inputs = inputs
        self._input_ids = input_ids
        self._width = window_size
        self._clauses = clauses
        self._first_auxiliary = first_auxiliary
        self._pool = _VariablePool(first_auxiliary)
        self._start_clause = len(clauses)
        self._expected_stop = len(clauses)
        self._collect_statistics = collect_statistics
        self._history: list[CNFContribution] = []
        mode, low, up = _normalise(kind, window_size, lower_bound, upper_bound, len(inputs))
        self._known_unsat = mode == "false"
        legacy = []
        if mode == "false":
            clauses.append([])
        elif mode == "amk" and up == 0:
            clauses.extend([[-literal] for literal in inputs])
        elif mode == "alk" and low == window_size:
            clauses.extend([[literal] for literal in inputs])
        elif mode not in ("true", "false"):
            arguments = [list(inputs), window_size]
            builder = {
                "amk": _build_at_most_blocks,
                "alk": _build_at_least_blocks,
                "among": _build_range_blocks,
            }[mode]
            arguments.extend(
                [low, up] if mode == "among" else [up if mode == "amk" else low]
            )
            legacy = builder(*arguments, self._pool, clauses)
            for left, right in zip(legacy, legacy[1:]):
                if mode in ("amk", "among"):
                    _glue_at_most(left, right, window_size, up, clauses)
                if mode in ("alk", "among"):
                    _glue_at_least(left, right, window_size, low, clauses)

        self._blocks = []
        for index, start in enumerate(range(0, len(inputs), window_size)):
            block_inputs = inputs[start:start + window_size]
            size = len(block_inputs)
            minimum, maximum = 0, size
            if mode in ("alk", "among"):
                minimum = max(0, low - (window_size - size))
            if mode in ("amk", "among"):
                maximum = min(size, up)
            old = legacy[index] if legacy else None
            self._blocks.append(_SharedBlock(index, block_inputs, minimum, maximum, old))
        definitions = sum(
            _definition_count(block.prefix) + _definition_count(block.suffix)
            for block in legacy
        )
        components = {
            "counter_definitions": definitions,
            "host_bounds": len(clauses) - self._start_clause - definitions,
        }
        inside, cross = self._window_counts(window_size)
        self._record(name, kind, window_size, lower_bound, upper_bound, True,
                     mode, self._start_clause, first_auxiliary, inside, cross, components)

    @property
    def variables(self) -> tuple[int, ...]:
        return self._inputs

    @property
    def window_size(self) -> int:
        return self._width

    @property
    def clauses(self) -> list[list[int]]:
        """Caller-owned CNF; read-only by contract while the bank is active."""
        return self._clauses

    @property
    def next_id(self) -> int:
        return self._pool.first_new_var()

    @property
    def contributions(self) -> tuple[CNFContribution, ...]:
        return tuple(self._history)

    def _check_target(self):
        if len(self._clauses) != self._expected_stop:
            raise ValueError(
                "target CNF changed outside this bank; finish all adds before another encoder"
            )

    def _window_counts(self, width):
        inside = sum(max(0, len(block.inputs) - width + 1) for block in self._blocks)
        cross = sum(min(width - 1, len(block.inputs)) for block in self._blocks[1:])
        return inside, cross

    def _record(self, name, kind, width, lower, upper, host, status,
                start, first, inside, cross, components):
        stop = len(self._clauses)
        if sum(components.values()) != stop - start:
            raise RuntimeError("component clause counts do not match the appended CNF")
        counts = {}
        if self._collect_statistics:
            used = {abs(lit) for i in range(start, stop) for lit in self._clauses[i]}
            aux = used - self._input_ids
            new = {var for var in aux if first <= var < self.next_id}
            counts = dict(
                n_vars=len(used), used_input_vars=len(used & self._input_ids),
                used_aux_vars=len(aux), used_new_aux_vars=len(new),
                reused_aux_vars=len(aux - new),
            )
        row = CNFContribution(name, kind, width, lower, upper, host, status, start, stop,
                              first, self.next_id, inside, cross, tuple(sorted(components.items())), **counts)
        self._history.append(row)
        self._expected_stop = stop
        return row

    def add_sequence(
        self, window_size: int, *, kind: str,
        lower_bound: int | None = None, upper_bound: int | None = None,
        name: str | None = None,
    ) -> CNFContribution:
        """Append a rule on the SAME full signed stream, with 1 <= w <= W.

        Returns allocation/clause deltas even with collect_statistics=False.
        Distinct used/reused ID counts require collect_statistics=True at build.
        Names are labels, not keys: repeated rules/names remain separate adds.
        """
        _validate_rule(kind, window_size, lower_bound, upper_bound)
        if window_size > self._width:
            raise ValueError("query window_size must not exceed the fixed host width")
        if name is None:
            name = f"add_{len(self._history)}"
        if not isinstance(name, str) or not name:
            raise ValueError("name must be a nonempty string")
        self._check_target()
        start, first = len(self._clauses), self.next_id
        inside, cross = self._window_counts(window_size)
        mode, low, up = _normalise(
            kind, window_size, lower_bound, upper_bound, len(self._inputs)
        )
        components = {}
        if self._known_unsat:
            status = "already_unsat"
        elif mode == "false":
            self._clauses.append([])
            components["query.bounds"] = 1
            self._known_unsat = True
            status = "false"
        elif mode == "true":
            status = "true"
        else:
            status = "encoded"
            # Exactly one visit per full window (SPEC G.1--G.3).
            for s in range(0, len(self._inputs) - window_size + 1):
                e = s + window_size - 1
                left_index, right_index = s // self._width, e // self._width
                left = self._blocks[left_index]
                a = s - left_index * self._width + 1
                if left_index == right_index:
                    b = e - left_index * self._width + 1
                    forward = _inside_plan(left.prefix, a, b, low, up)
                    size = len(left.inputs)
                    reverse = _inside_plan(
                        left.suffix, size - b + 1, size - a + 1, low, up
                    )
                    # Local missing-aux, then defining-clause cost; prefix wins ties.
                    plan = forward if forward.cost() <= reverse.cost() else reverse
                else:
                    right = self._blocks[right_index]
                    p = len(left.inputs) - a + 1
                    q = e - right_index * self._width + 1
                    plan = _cross_plan(left.suffix, right.prefix, p, q, low, up)
                plan.emit(self._pool, self._clauses, components)
            if any(not self._clauses[i] for i in range(start, len(self._clauses))):
                self._known_unsat = True
        return self._record(name, kind, window_size, lower_bound, upper_bound, False,
                            status, start, first, inside, cross, components)

    def report(self) -> dict:
        """JSON-safe build-only accounting, excluding pre-existing target CNF."""
        self._check_target()
        if (sum(row.n_clauses for row in self._history)
                != self._expected_stop - self._start_clause
                or sum(row.allocated_aux_vars for row in self._history)
                != self.next_id - self._first_auxiliary):
            raise RuntimeError("contribution totals do not match the bank")
        used_counts = {}
        if self._collect_statistics:
            used = {
                abs(lit) for i in range(self._start_clause, self._expected_stop)
                for lit in self._clauses[i]
            }
            used_counts = dict(
                n_vars_in_clauses=len(used),
                used_input_vars=len(used & self._input_ids),
                used_aux_vars=len(used - self._input_ids),
            )
        return {
            "schema_version": 1, "method": "ladder_shared_widths",
            "statistics_enabled": self._collect_statistics,
            "host_width": self._width, "stream_length": len(self._inputs),
            "n_input_vars": len(self._input_ids),
            "first_auxiliary": self._first_auxiliary, "next_id": self.next_id,
            "allocated_aux_vars": self.next_id - self._first_auxiliary,
            "start_clause": self._start_clause, "stop_clause": self._expected_stop,
            "n_clauses": self._expected_stop - self._start_clause,
            "known_unsat": self._known_unsat,
            "contributions": [row.as_dict() for row in self._history],
            "notes": [
                "Each contribution owns its new auxiliary IDs and appended clauses exactly once.",
                "Used/reused ID counts are not additive; existing counter auxiliaries are not inputs.",
                "Components are included in their contribution, not additional root groups.",
                "Host counter-definition counts follow the existing six build() clause families.",
                "Counts precede solver preprocessing; no solver or validator was run.",
            ],
            **used_counts,
        }


def build_shared_ladder(
    variables: Iterable[int], window_size: int, *, kind: str,
    first_auxiliary: int, clauses: list[list[int]],
    lower_bound: int | None = None, upper_bound: int | None = None,
    collect_statistics: bool = False, name: str = "host",
) -> SharedLadder:
    """Build an AMK/ALK/Among host and retain its bank for later additions.

    Bounds are integers, including trivial/impossible ones. A missing bound
    is NOT inferred. Widths/IDs are validated even if no full window exists.
    Aux IDs must exceed all reserved model inputs, including those not yet
    present in clauses. The target CNF must not be changed outside the bank
    until all additions have finished. Distinct-ID statistics are opt-in.
    """
    return SharedLadder(
        variables, window_size, kind=kind, first_auxiliary=first_auxiliary,
        clauses=clauses, lower_bound=lower_bound, upper_bound=upper_bound,
        collect_statistics=collect_statistics, name=name,
    )
