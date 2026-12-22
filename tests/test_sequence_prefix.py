"""Arithmetic and structural checks for the global-prefix Sequence prototype.

Use only small in-memory Boolean sequences, with no performance measurements
and no official benchmark runner or dataset generator.
"""

from itertools import combinations_with_replacement, product
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

EXPERIMENTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EXPERIMENTS))

from pysat.solvers import Solver
from src.encoding import ladder_sequence as original
from src.encoding import sequence_prefix as prefix


def valid(values, width, lower, upper):
    return all(lower <= sum(values[start:start + width]) <= upper
        for start in range(len(values) - width + 1))


def load_solver(clauses):
    solver = Solver(name="cadical195")
    for clause in clauses:
        solver.add_clause(clause)
    return solver


class SequencePrefixChecks(unittest.TestCase):
    def check_formula(self, n, width, lower, upper, *, signed=False):
        variables = [(3 * position + 5) * (-1 if signed and position % 2 else 1)
            for position in range(n)]
        first_id = max(map(abs, variables), default=0) + 7
        before = variables[:]
        clauses, reference = [[first_id - 1]], [[first_id - 1]]
        next_id = prefix.encode_sequence_range(variables, width, lower, upper, first_id, clauses)
        original.encode_sequence_range(variables, width, lower, upper, first_id, reference)
        self.assertEqual(variables, before)
        self.assertEqual(clauses[0], [first_id - 1])
        used = {abs(literal) for clause in clauses[1:] for literal in clause} - set(map(abs, variables))
        self.assertEqual(used, set(range(first_id, next_id)))
        with load_solver(clauses) as solver, load_solver(reference) as baseline:
            for assignment in product((False, True), repeat=n):
                values = [value if variable > 0 else not value
                    for variable, value in zip(variables, assignment)]
                assumptions = [abs(variable) if value else -abs(variable)
                    for variable, value in zip(variables, assignment)]
                expected = valid(values, width, lower, upper)
                case = (n, width, lower, upper, signed, assignment)
                self.assertEqual(solver.solve(assumptions=assumptions), expected, case)
                self.assertEqual(baseline.solve(assumptions=assumptions), expected, case)
        return 2 ** n

    def test_all_small_bounds_partial_windows_and_signed_inputs(self):
        formulas = assignments = 0
        for n in range(8):
            for width in range(1, n + 2):
                for lower, upper in product(range(-1, width + 2), repeat=2):
                    for signed in (False, True):
                        assignments += self.check_formula(n, width, lower, upper, signed=signed)
                        formulas += 1
        for n, width, lower, upper in ((9, 3, 1, 2), (12, 4, 2, 3), (13, 6, 2, 3)):
            assignments += self.check_formula(n, width, lower, upper)
            formulas += 1
        print(f"Global-prefix/original/arithmetic: {formulas} formulas, {assignments} assignments")

    def test_one_continuous_counter_and_binary_window_clauses(self):
        calls, windows = [], []
        original_append = prefix.append_segment_range

        class RecordedCounter(original._SequentialCounter):
            def build(self, variables, bound, pool, clauses):
                calls.append((tuple(variables), bound))
                return super().build(variables, bound, pool, clauses)

        def append(counter, start, end, lower, upper, clauses):
            before = len(clauses)
            original_append(counter, start, end, lower, upper, clauses)
            self.assertTrue(all(len(clause) <= 2 for clause in clauses[before:]))
            windows.append((start, end))

        variables, clauses = list(range(1, 14)), []
        with patch.object(prefix, "_SequentialCounter", RecordedCounter), \
                patch.object(prefix, "append_segment_range", append):
            next_id = prefix.encode_sequence_range(variables, 6, 2, 3, 20, clauses)
        self.assertEqual(calls, [(tuple(variables), 7)])
        self.assertEqual(windows, [(start, start + 6) for start in range(8)])
        self.assertEqual(next_id - 20, sum(min(i, 7) for i in range(1, 14)) - 1)
        self.assertTrue(any(len(clause) == 3 for clause in clauses))

    def test_incremental_composition_disjoint_ids(self):
        inputs = [2 + 3 * i for i in range(7)]
        specifications = ((inputs, 4, 1, 2), ([-v for v in inputs], 3, 1, 2),
            (inputs[1:], 5, 2, 5))
        clauses, next_id, previous_aux = [], 30, set()
        with load_solver([]) as solver:
            for stage, (variables, width, lower, upper) in enumerate(specifications, 1):
                before = len(clauses)
                next_id = prefix.encode_sequence_range(variables, width, lower, upper, next_id, clauses)
                new_aux = {abs(lit) for clause in clauses[before:] for lit in clause} - set(map(abs, variables))
                self.assertTrue(previous_aux.isdisjoint(new_aux))
                previous_aux.update(new_aux)
                for clause in clauses[before:]:
                    solver.add_clause(clause)
                for assignment in product((False, True), repeat=len(inputs)):
                    values = dict(zip(inputs, assignment))
                    expected = all(valid([values[abs(v)] if v > 0 else not values[abs(v)]
                        for v in sequence], w, lo, hi)
                        for sequence, w, lo, hi in specifications[:stage])
                    self.assertEqual(solver.solve(assumptions=[v if bit else -v
                        for v, bit in zip(inputs, assignment)]), expected)

    def test_public_one_sided_entries(self):
        variables = [1, -3, 5, -7, 9]
        for lower, upper, encoder, bound in ((0, 2, prefix.encode_sequence_at_most, 2),
                (1, 3, prefix.encode_sequence_at_least, 1)):
            clauses = []
            encoder(variables, 3, bound, 20, clauses)
            with load_solver(clauses) as solver:
                for bits in product((False, True), repeat=5):
                    values = [bit if v > 0 else not bit for v, bit in zip(variables, bits)]
                    self.assertEqual(solver.solve(assumptions=[abs(v) if bit else -abs(v)
                        for v, bit in zip(variables, bits)]), valid(values, 3, lower, upper))

    def test_malformed_inputs_do_not_change_clauses(self):
        for variables, width, first_id in (([1, 0, 3], 3, 20), ([1, 1, 3], 3, 20),
                ([1, -1, 3], 3, 20), ([1, 2, 3], 0, 20), ([1, 2, 3], -1, 20),
                ([1, 2, 3], 3, 3), ([1, -7, 3], 3, 7)):
            clauses = [[19]]
            with self.assertRaises(ValueError):
                prefix.encode_sequence_range(variables, width, 1, 2, first_id, clauses)
            self.assertEqual(clauses, [[19]])

    def test_binary_only_glue_cannot_always_replace_reset_block_counters(self):
        # A concrete obstruction, not an empirical performance claim.
        # Binary CNF preserves the coordinate-wise majority of three models.
        # These three valid inputs have a majority (including EVERY existing
        # input/counter variable) satisfying the block definitions/bounds but
        # violating the crossing window. Thus no added unit/binary clauses on
        # these existing variables can keep all valid schedules and reject it.
        width, upper, n = 3, 2, 6
        pool, base, blocks = original._VariablePool(n + 1), [], []
        for start in (0, 3):
            counter = original._SequentialCounter()
            counter.build(list(range(start + 1, start + 4)), upper, pool, base)
            counter.require_at_most(base)
            blocks.append((start, counter.counter_variables))

        def complete(bits):
            values = dict(enumerate(bits, 1))
            for start, counter in blocks:
                for length in range(1, width + 1):
                    for required in range(1, min(length, upper) + 1):
                        values[counter.r(length, required)] = sum(bits[start:start + length]) >= required
            return values

        inputs = ((0, 0, 1, 1, 0, 0), (0, 1, 1, 0, 0, 0), (1, 1, 0, 1, 0, 0))
        bad_input = (0, 1, 1, 1, 0, 0)
        good, bad = [complete(bits) for bits in inputs], complete(bad_input)
        for bits in inputs:
            self.assertTrue(valid(bits, width, 0, upper))
        self.assertFalse(valid(bad_input, width, 0, upper))
        self.assertEqual({v: sum(values[v] for values in good) >= 2 for v in bad}, bad)

        def holds(clause, values):
            return any(values[abs(lit)] if lit > 0 else not values[abs(lit)] for lit in clause)

        for values in good + [bad]:
            self.assertTrue(all(holds(clause, values) for clause in base))
        literals = [sign * v for v in bad for sign in (1, -1)]
        for clause in [(lit,) for lit in literals] + list(combinations_with_replacement(literals, 2)):
            if all(holds(clause, values) for values in good):
                self.assertTrue(holds(clause, bad), clause)


if __name__ == "__main__":
    unittest.main(verbosity=2)
