"""Bounded core correctness checks, NOT experiment/model benchmarks.

The oracle directly sums signed input values on all full sliding windows.
CaDiCaL is used only to check existence of auxiliary extensions under every
original-variable assignment in the stated finite grids (n <= 7).
No dataset generation, result-directory writes, or experiment runner calls.
"""

from copy import deepcopy
from contextlib import contextmanager
from dataclasses import dataclass
from itertools import permutations, product
import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pysat.solvers import Solver

from src.encoding import ladder_sequence as legacy
from src.encoding import ladder_sequence_shared_widths as shared


SOLVER = "cadical195"  # No automatic fallback to Glucose or another backend.
AUDIT = {"cnf_projections_checked": 0, "original_assignments_checked": 0,
         "opposite_state_checks": 0, "host_cnf_identity_checks": 0}


@contextmanager
def cnf_solver(clauses):
    # PySAT 1.9.dev15's CaDiCaL bootstrap_with indexes clause[0]. Adding
    # clauses individually preserves the empty clause and correctly yields UNSAT.
    with Solver(name=SOLVER) as solver:
        for clause in clauses:
            solver.add_clause(clause)
        yield solver


@dataclass(frozen=True)
class Rule:
    kind: str
    width: int
    lower: int | None = None
    upper: int | None = None

    def kwargs(self):
        return dict(kind=self.kind, lower_bound=self.lower, upper_bound=self.upper)


def oracle(values, rule):
    """No encoder/helper normalization is called by the oracle."""
    return all(
        (rule.lower is None or sum(values[s:s + rule.width]) >= rule.lower)
        and (rule.upper is None or sum(values[s:s + rule.width]) <= rule.upper)
        for s in range(len(values) - rule.width + 1)
    )


def rules(width):
    bounds = range(-1, width + 2)
    return (
        [Rule("amk", width, upper=u) for u in bounds]
        + [Rule("alk", width, lower=l) for l in bounds]
        + [Rule("among", width, lower=l, upper=u) for l in bounds for u in bounds]
    )


def representative_hosts(width):
    return (
        Rule("amk", width, upper=width // 2),
        Rule("alk", width, lower=max(1, width // 2)),
        Rule("among", width, lower=1, upper=max(1, width - 1)),
    )


def stream(length, polarity="mixed"):
    ids = [2 + 3 * i for i in range(length)]  # Deliberately nonconsecutive IDs.
    if polarity == "positive":
        return ids
    if polarity == "negative":
        return [-var for var in ids]
    return [-var if i % 3 == 1 else var for i, var in enumerate(ids)]


def assignments(inputs):
    for bits in product((0, 1), repeat=len(inputs)):
        assumptions = [abs(lit) if bit else -abs(lit) for lit, bit in zip(inputs, bits)]
        values = [bit if lit > 0 else 1 - bit for lit, bit in zip(inputs, bits)]
        yield assumptions, values


def build(inputs, host, *, statistics=False, prefix=None):
    clauses = [] if prefix is None else deepcopy(prefix)
    bank = shared.build_shared_ladder(
        inputs, host.width, **host.kwargs(), first_auxiliary=100,
        clauses=clauses, collect_statistics=statistics,
    )
    return bank


def old_encode(inputs, rule, first, clauses):
    if rule.kind == "amk":
        return legacy.encode_sequence_at_most(inputs, rule.width, rule.upper, first, clauses)
    if rule.kind == "alk":
        return legacy.encode_sequence_at_least(inputs, rule.width, rule.lower, first, clauses)
    return legacy.encode_sequence_range(inputs, rule.width, rule.lower, rule.upper, first, clauses)


class ProjectionChecks(unittest.TestCase):
    def check_projection(self, inputs, clauses, predicate, label):
        AUDIT["cnf_projections_checked"] += 1
        with cnf_solver(clauses) as solver:
            for assumptions, values in assignments(inputs):
                expected = bool(predicate(values))
                actual = solver.solve(assumptions=assumptions)
                AUDIT["original_assignments_checked"] += 1
                if actual != expected:
                    self.fail(f"projection mismatch: {label}; values={values}; "
                              f"oracle={expected}, SAT={actual}; CNF={clauses}")

    def check_bank(self, bank, applied):
        self.check_projection(
            bank.variables, bank.clauses,
            lambda values: all(oracle(values, rule) for rule in applied),
            applied,
        )

    def check_accounting(self, bank):
        report = bank.report()
        self.assertEqual(sum(row.n_clauses for row in bank.contributions), report["n_clauses"])
        self.assertEqual(sum(row.allocated_aux_vars for row in bank.contributions),
                         report["allocated_aux_vars"])
        cursor, next_id = report["start_clause"], report["first_auxiliary"]
        for row in bank.contributions:
            self.assertEqual(row.start_clause, cursor)
            self.assertEqual(row.first_auxiliary, next_id)
            self.assertEqual(sum(dict(row.components).values()), row.n_clauses)
            expected_inside = expected_cross = 0
            for s in range(len(bank.variables) - row.window_size + 1):
                if s // bank.window_size == (s + row.window_size - 1) // bank.window_size:
                    expected_inside += 1
                else:
                    expected_cross += 1
            self.assertEqual((row.inside_windows, row.cross_windows),
                             (expected_inside, expected_cross))
            used = {
                abs(lit) for clause in bank.clauses[row.start_clause:row.stop_clause]
                for lit in clause
            }
            self.assertTrue(all(type(lit) is int and lit != 0
                                for clause in bank.clauses[row.start_clause:row.stop_clause]
                                for lit in clause))
            self.assertTrue(all(var < bank.next_id for var in used))
            if report["statistics_enabled"]:
                inputs = {abs(lit) for lit in bank.variables}
                aux = used - inputs
                new = {var for var in aux if row.first_auxiliary <= var < row.next_id}
                self.assertEqual(row.n_vars, len(used))
                self.assertEqual(row.used_input_vars, len(used & inputs))
                self.assertEqual(row.used_aux_vars, len(aux))
                self.assertEqual(row.used_new_aux_vars, len(new))
                self.assertEqual(row.reused_aux_vars, len(aux - new))
            else:
                self.assertIsNone(row.n_vars)
                self.assertIsNone(row.reused_aux_vars)
            cursor, next_id = row.stop_clause, row.next_id
        self.assertEqual(cursor, report["stop_clause"])
        self.assertEqual(next_id, bank.next_id)
        json.dumps(report)  # The exported metadata must be JSON-safe.

    def test_host_grid_exact_legacy_cnf_and_projection(self):
        # Every bound pair in [-1, W+1], including impossible/vacuous cases.
        for n in range(0, 7):
            inputs = stream(n)
            for width in range(1, 6):
                for host in rules(width):
                    bank = build(inputs, host, statistics=True, prefix=[[83]])
                    old = [[83]]
                    next_id = old_encode(inputs, host, 100, old)
                    self.assertEqual(bank.clauses, old, (n, host))
                    self.assertEqual(bank.next_id, next_id, (n, host))
                    AUDIT["host_cnf_identity_checks"] += 1
                    self.check_bank(bank, [host])
                    self.check_accounting(bank)

    def test_all_three_host_query_kinds_small_grid(self):
        # Exhaustive X for these finite configurations, not arbitrary n/W.
        for n in range(0, 8):
            inputs = stream(n)
            for width in range(1, 5):
                for host in representative_hosts(width):
                    for query_width in range(1, width + 1):
                        for query in rules(query_width):
                            bank = build(inputs, host)
                            bank.add_sequence(query.width, **query.kwargs())
                            self.check_bank(bank, [host, query])
                            self.check_accounting(bank)

    def test_all_positive_and_all_negative_streams(self):
        for polarity in ("positive", "negative"):
            inputs = stream(7, polarity)
            for host in representative_hosts(3):
                for query in (Rule("amk", 2, upper=1), Rule("alk", 2, lower=1),
                              Rule("among", 3, lower=1, upper=2)):
                    bank = build(inputs, host, statistics=True)
                    bank.add_sequence(query.width, **query.kwargs())
                    self.check_bank(bank, [host, query])
                    self.check_accounting(bank)

    def test_multi_add_each_prefix_orders_and_old_state_preservation(self):
        inputs = stream(7)
        queries = (Rule("amk", 2, upper=1), Rule("alk", 3, lower=1),
                   Rule("among", 2, lower=0, upper=1))
        for host in representative_hosts(3):
            for order in permutations(queries):
                bank = build(inputs, host, statistics=True)
                snapshots = [
                    (view.old, deepcopy(vars(view.old)))
                    for block in bank._blocks for view in (block.prefix, block.suffix)
                    if view.old is not None
                ]
                applied = [host]
                self.check_bank(bank, applied)
                for query in order + (order[-1],):
                    prefix = deepcopy(bank.clauses)
                    bank.add_sequence(query.width, **query.kwargs(), name="repeatable label")
                    self.assertEqual(bank.clauses[:len(prefix)], prefix)
                    applied.append(query)
                    self.check_bank(bank, applied)
                    self.check_accounting(bank)
                    for old, snapshot in snapshots:
                        self.assertEqual(vars(old), snapshot)
                self.assertEqual(bank.contributions[-1].allocated_aux_vars, 0)

    def test_combined_queries_can_be_unsat_without_individually_impossible_bounds(self):
        host = Rule("amk", 3, upper=3)
        bank = build(stream(5), host, statistics=True)
        applied = [host]
        for query in (Rule("amk", 1, upper=0), Rule("alk", 1, lower=1)):
            bank.add_sequence(query.width, **query.kwargs())
            applied.append(query)
            self.check_bank(bank, applied)
        self.check_accounting(bank)

    def test_statistics_do_not_change_cnf_ids_or_state_choice(self):
        for host in representative_hosts(4):
            plain, measured = build(stream(7), host), build(stream(7), host, statistics=True)
            for query in (Rule("alk", 3, lower=1), Rule("amk", 2, upper=1),
                          Rule("among", 4, lower=1, upper=3)):
                plain.add_sequence(query.width, **query.kwargs())
                measured.add_sequence(query.width, **query.kwargs())
                self.assertEqual(plain.clauses, measured.clauses)
                self.assertEqual(plain.next_id, measured.next_id)
                self.check_accounting(plain)
                self.check_accounting(measured)
            self.assertGreater(sum(row.reused_aux_vars for row in measured.contributions), 0)

    def test_untouched_model_with_disjoint_auxiliaries(self):
        inputs = stream(5)
        # Existentially eliminating y from (v0 OR y) AND (!y OR v1)
        # gives v0 OR v1; input polarity may differ from literal value.
        prefix = [[abs(inputs[0]), 92], [-92, abs(inputs[1])]]
        host, query = Rule("amk", 3, upper=2), Rule("alk", 2, lower=1)
        bank = build(inputs, host, statistics=True, prefix=prefix)
        bank.add_sequence(query.width, **query.kwargs())
        self.assertEqual(bank.clauses[:len(prefix)], prefix)
        self.check_projection(
            inputs, bank.clauses,
            lambda values: oracle(values, host) and oracle(values, query)
            and bool(values[0] or (1 - values[1])),
            "untouched model R and shared core",
        )
        self.check_accounting(bank)

    def fixture(self, n, old_length=0, depth=1, polarity="mixed"):
        inputs, pool, clauses = stream(n, polarity), legacy._VariablePool(100), []
        old = None
        if old_length:
            old = legacy._SequentialCounter()
            old.build(inputs[:old_length], depth, pool, clauses)
        block = shared._SharedBlock(0, tuple(inputs), 0, n)
        view = shared._CounterView(block, "prefix", old)
        return inputs, pool, clauses, view

    def check_state_invariants(self, inputs, clauses, view):
        states = {
            (i, t): view.known(i, t)
            for i in range(1, len(inputs) + 1) for t in range(1, i + 1)
            if view.known(i, t) is not None
        }
        with cnf_solver(clauses) as solver:
            for assumptions, values in assignments(inputs):
                self.assertTrue(solver.solve(assumptions=assumptions))
                for (i, t), literal in states.items():
                    expected = sum(values[:i]) >= t
                    opposite = -literal if expected else literal
                    self.assertFalse(solver.solve(assumptions=assumptions + [opposite]),
                                     (values, i, t, literal))
                    AUDIT["opposite_state_checks"] += 1

    def test_sparse_extra_column_three_vars_eleven_clauses(self):
        inputs, pool, clauses, view = self.fixture(7, old_length=6, depth=3)
        before, first = len(clauses), pool.first_new_var()
        snapshot = deepcopy(vars(view.old))
        missing = view.missing({(6, 4)})
        self.assertEqual(missing, {(4, 4), (5, 4), (6, 4)})
        view.ensure(missing, pool, clauses)
        self.assertEqual((pool.first_new_var() - first, len(clauses) - before), (3, 11))
        self.assertEqual(vars(view.old), snapshot)
        self.assertEqual(view.missing({(6, 4)}), set())
        self.check_state_invariants(inputs, clauses, view)

    def test_sparse_last_row_and_omitted_signed_tail(self):
        inputs, pool, clauses, view = self.fixture(
            7, old_length=6, depth=3, polarity="negative"
        )
        self.assertLess(inputs[-1], 0)
        before, first = len(clauses), pool.first_new_var()
        view.ensure(view.missing({(7, 1), (7, 2), (7, 3)}), pool, clauses)
        self.assertEqual((pool.first_new_var() - first, len(clauses) - before), (3, 11))
        self.check_state_invariants(inputs, clauses, view)

    def test_inside_x3_to_x6_directly_from_x1_to_x7(self):
        for lower, upper in ((None, 2), (2, None), (2, 2)):
            inputs, pool, clauses, view = self.fixture(7, old_length=6, depth=1)
            plan = shared._inside_plan(view, 3, 6, lower, upper)
            plan.emit(pool, clauses, {})
            self.check_projection(
                inputs, clauses,
                lambda values: (lower is None or sum(values[2:6]) >= lower)
                and (upper is None or sum(values[2:6]) <= upper),
                ("x3..x6", lower, upper),
            )

    def test_cross_amk_endpoint_and_alk_units(self):
        inputs = stream(7)
        for lower, upper in ((None, 2), (4, None), (2, 3)):
            pool, clauses = legacy._VariablePool(100), []
            left = shared._SharedBlock(0, tuple(inputs[:5]), 0, 5)
            right = shared._SharedBlock(1, tuple(inputs[5:]), 0, 2)
            shared._cross_plan(left.suffix, right.prefix, 3, 2, lower, upper).emit(pool, clauses, {})
            self.check_projection(
                inputs, clauses,
                lambda values: (lower is None or sum(values[2:]) >= lower)
                and (upper is None or sum(values[2:]) <= upper),
                ("cross: suffix length 3 plus prefix length 2", lower, upper),
            )

    def test_host_definition_component_count_against_generated_build(self):
        for host in representative_hosts(3):
            bank = build(stream(7), host)
            actual = 0
            for block in bank._blocks:
                for view in (block.prefix, block.suffix):
                    if view.old is not None:
                        fresh = legacy._SequentialCounter()
                        clauses = []
                        fresh.build([view.old.x(i) for i in range(1, view.old.get_n() + 1)],
                                    view.old.get_bound(), legacy._VariablePool(1000), clauses)
                        actual += len(clauses)
            self.assertEqual(dict(bank.contributions[0].components)["counter_definitions"], actual)

    def test_boolean_constants_and_negative_alias_are_not_variable_zero_or_abs_id(self):
        inputs, _, _, view = self.fixture(2)
        negative = shared._SharedBlock(0, (-17, 19), 0, 2).prefix
        self.assertEqual(negative.threshold(1, 1), -17)
        self.assertEqual(shared._not(negative.threshold(1, 1)), 17)
        self.assertIs(view.threshold(0, 0), True)
        self.assertIs(view.threshold(0, 1), False)
        self.assertIs(shared._not(True), False)
        self.assertIsNone(shared._simplify((True, -2)))
        self.assertEqual(shared._simplify((False,)), ())
        self.assertEqual(shared._simplify((1,)), (1,))
        self.assertEqual(inputs, stream(2))


class ValidationChecks(unittest.TestCase):
    def test_loader_distinguishes_empty_cnf_from_empty_clause(self):
        with cnf_solver([]) as solver:
            self.assertTrue(solver.solve())
        with cnf_solver([[]]) as solver:
            self.assertFalse(solver.solve())

    def test_invalid_host_arguments_do_not_change_target(self):
        cases = (
            dict(window_size=0), dict(window_size=True), dict(kind="unknown"),
            dict(upper_bound=True), dict(upper_bound=None), dict(lower_bound=0),
            dict(variables=[0]), dict(variables=[1, -1]), dict(variables=[True]),
            dict(first_auxiliary=2), dict(first_auxiliary=True),
            dict(first_auxiliary=83), dict(collect_statistics=1), dict(name=""),
        )
        for changes in cases:
            clauses = [[83]]
            params = dict(variables=stream(3), window_size=3, kind="amk",
                          upper_bound=2, first_auxiliary=100, clauses=clauses)
            params.update(changes)
            with self.subTest(changes=changes):
                with self.assertRaises(ValueError):
                    shared.build_shared_ladder(**params)
                self.assertEqual(clauses, [[83]])

    def test_invalid_add_does_not_change_cnf_pool_or_history(self):
        bank = build(stream(5), Rule("amk", 3, upper=2))
        for changes in (dict(window_size=0), dict(window_size=4),
                        dict(window_size=True), dict(kind="unknown"),
                        dict(upper_bound=None), dict(upper_bound=1.5),
                        dict(lower_bound=1), dict(name="")):
            before = deepcopy(bank.clauses), bank.next_id, bank.contributions
            params = dict(window_size=2, kind="amk", upper_bound=1)
            params.update(changes)
            with self.subTest(changes=changes):
                with self.assertRaises(ValueError):
                    bank.add_sequence(**params)
                self.assertEqual((bank.clauses, bank.next_id, bank.contributions), before)

    def test_external_encoder_append_is_rejected(self):
        bank = build(stream(5), Rule("amk", 3, upper=2))
        bank.clauses.append([90])
        before = deepcopy(bank.clauses), bank.next_id
        with self.assertRaisesRegex(ValueError, "outside this bank"):
            bank.add_sequence(2, kind="amk", upper_bound=1)
        self.assertEqual((bank.clauses, bank.next_id), before)

    def test_core_import_does_not_load_solver_libraries(self):
        code = """
import importlib.abc
import sys
class BlockSolvers(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'pysat', 'pysolvers', 'pypblib', 'cplex', 'gurobipy'}:
            raise ImportError('solver import blocked: ' + fullname)
sys.meta_path.insert(0, BlockSolvers())
from src.encoding.ladder_sequence_shared_widths import build_shared_ladder
bank = build_shared_ladder([1, -2, 3], 3, kind='alk', lower_bound=1,
                           clauses=[], first_auxiliary=4)
bank.add_sequence(2, kind='amk', upper_bound=1)
print('solver-free core import/build/add: PASS')
"""
        result = subprocess.run([sys.executable, "-B", "-c", code], cwd=ROOT,
                                text=True, capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("PASS", result.stdout)


if __name__ == "__main__":
    result = unittest.main(exit=False)
    print("CORE_CHECK_COUNTS " + json.dumps(AUDIT, sort_keys=True), flush=True)
    raise SystemExit(not result.result.wasSuccessful())
