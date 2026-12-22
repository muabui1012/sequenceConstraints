"""Standalone release regression tests for official and supplementary SAT encodings.

Verifies small-n truth-table equivalence, exact CNF size parity with archived
benchmark CSVs, and end-to-end subprocess worker execution with independent
schedule validation.
"""

import csv
from itertools import product
import json
from pathlib import Path
import re
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pysat.solvers import Solver

from src.encoding import ladder, ladder_separate, ladder_cross
from src.encoding.artigues import Encoder as ArtiguesEncoder
from src.models import model_for
from src import among_nurse_cardenc, among_nurse_pblib
from src.encoding import sequence_prefix as gp_enc
from src.sequence_nurse import cardenc as sn1_cardenc, pblib as sn1_pblib
from src.sequence_nurse_n.shift_off_instance import load_sequence_nurse_n_instance_auto
from src.validate_among_nurse import validate_among_nurse_schedule
from src.validate_sequence_nurse import validate_sequence_nurse_schedule
from src.validate_sequence_nurse_n_shift_off import validate_sequence_nurse_n_shift_off_schedule


shared = model_for("ladder")
cross = model_for("ladder-cross")
separate = model_for("ladder-separate")

N30_H40_INSTANCE = (
    ROOT
    / "datasets/sequenceNurse-N/instances"
    / "sequence_nurse_n_shift_off_demand_range_v1_so10-10_d15-15_N30_H40_seed20260916.json"
)


def _cadical_check(clauses: list[list[int]], assumptions: list[int]) -> bool:
    with Solver(name="cadical195") as solver:
        for clause in clauses:
            solver.add_clause(clause)
        return solver.solve(assumptions=assumptions)


def _expected_window_ok(bits: tuple[int, ...], w: int, low: int, up: int) -> bool:
    if len(bits) < w:
        return True
    return all(low <= sum(bits[i : i + w]) <= up for i in range(len(bits) - w + 1))


def _parse_kv(stdout: str) -> dict[str, str]:
    return dict(re.findall(r'^"([^"\n]+)"\s*:\s*(\S.*)$', stdout, re.MULTILINE))


def _run_module(module: str, args: list[str], timeout: int = 60) -> dict[str, str]:
    proc = subprocess.run(
        [sys.executable, "-B", "-m", module, *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    if proc.returncode != 0:
        raise AssertionError(f"{module} {args} failed ({proc.returncode}):\n{proc.stdout}\n{proc.stderr}")
    return _parse_kv(proc.stdout)


class ExhaustiveTruthTableTests(unittest.TestCase):
    def _assert_equivalent(self, clauses: list[list[int]], n: int, w: int, low: int, up: int, label: str):
        # Touch input literals via tautologies so unconstrained n<w still preserves variables
        clauses_with_vars = [*clauses, *([v, -v] for v in range(1, n + 1))]
        for bits in product((0, 1), repeat=n):
            assumptions = [i + 1 if b else -(i + 1) for i, b in enumerate(bits)]
            sat = _cadical_check(clauses_with_vars, assumptions)
            self.assertEqual(sat, _expected_window_ok(bits, w, low, up), f"{label} n={n} w={w} [{low},{up}] bits={bits}")

    def test_single_constraint_encodings_small_n(self):
        cases = [(5, 3, 1, 2), (6, 4, 1, 3), (6, 3, 2, 2), (7, 4, 1, 2)]
        sat2 = ArtiguesEncoder(local_counters=False)
        sat3 = ArtiguesEncoder(local_counters=True)
        for n, w, low, up in cases:
            xs = list(range(1, n + 1))
            for name, fn, args in (
                ("ladder_amk", ladder.encode_sequence_at_most, (xs, w, up, n + 1)),
                ("ladder_alk", ladder.encode_sequence_at_least, (xs, w, low, n + 1)),
                ("ladder_range", ladder.encode_sequence_range, (xs, w, low, up, n + 1)),
                ("ladder-separate_range", ladder_separate.encode_sequence_range, (xs, w, low, up, n + 1)),
                ("artigues_sat2_range", sat2.encode_sequence_range, (xs, w, low, up, n + 1)),
                ("artigues_sat3_range", sat3.encode_sequence_range, (xs, w, low, up, n + 1)),
                ("global_prefix_range", gp_enc.encode_sequence_range, (xs, w, low, up, n + 1)),
            ):
                cl: list[list[int]] = []
                nid = fn(*args, cl)
                self.assertGreaterEqual(nid, n + 1)
                exp_low = 0 if "amk" in name else low
                exp_up = w if "alk" in name else up
                self._assert_equivalent(cl, n, w, exp_low, exp_up, name)

    def test_shared_width_cross_two_constraints_small_n(self):
        n, w1, l1, u1 = 7, 4, 1, 3
        w2, l2, u2 = 3, 1, 2
        xs = list(range(1, n + 1))
        cl = []
        bank = ladder_cross.build_shared_ladder(
            xs, w1, kind="among", lower_bound=l1, upper_bound=u1,
            first_auxiliary=n + 1, clauses=cl,
        )
        bank.add_sequence(w2, kind="among", lower_bound=l2, upper_bound=u2)
        for bits in product((0, 1), repeat=n):
            assumptions = [i + 1 if b else -(i + 1) for i, b in enumerate(bits)]
            sat = _cadical_check(cl, assumptions)
            ok = _expected_window_ok(bits, w1, l1, u1) and _expected_window_ok(bits, w2, l2, u2)
            self.assertEqual(sat, ok, f"Ladder-Cross bits={bits}")


class ReferenceCNFParityTests(unittest.TestCase):
    def setUp(self):
        with (ROOT / "results/paper_selection/all_methods_data.csv").open(encoding="utf-8", newline="") as f:
            self.paper = {(r["task"], r["method"], r["class_id"], r["nurses"], r["horizon"]): r for r in csv.DictReader(f)}
        self.supp = {}
        for slug in ("artigues_sat2", "artigues_sat3", "global_prefix"):
            with (ROOT / f"results/supplementary/{slug}/summary.csv").open(encoding="utf-8", newline="") as f:
                for r in csv.DictReader(f):
                    self.supp[(slug, r["task"], str(r["class_id"] or 0), str(r["nurses"]), str(r["horizon"]))] = r

    def _paper_counts(self, task, method, class_id=0, nurses=1, horizon=40):
        r = self.paper[(task, method, str(class_id), str(nurses), str(horizon))]
        return int(r["n_vars"]), int(r["n_clauses"])

    def _supp_counts(self, slug, task, class_id=0, nurses=1, horizon=40):
        r = self.supp[(slug, task, str(class_id), str(nurses), str(horizon))]
        return int(r["n_vars"]), int(r["n_clauses"])

    def test_official_sat_cnf_sizes_match_paper_csv(self):
        inst = load_sequence_nurse_n_instance_auto(N30_H40_INSTANCE)

        # singleNurse C1 H40
        _, cl, nid = shared.build_among(40, 1)
        self.assertEqual((nid - 1, len(cl)), self._paper_counts("singleNurse-one", "ladder", class_id=1, horizon=40))
        _, cl, nid = cross.build_among(40, 1)
        self.assertEqual((nid - 1, len(cl)), self._paper_counts("singleNurse-one", "ladder_shared_widths", class_id=1, horizon=40))
        _, cl, nid = among_nurse_pblib.build_among_nurse_pblib(40, 1)
        self.assertEqual((nid - 1, len(cl)), self._paper_counts("singleNurse-one", "pblib", class_id=1, horizon=40))
        _, cl, nid = among_nurse_cardenc.build_among_nurse_cardenc(40, 1, "seqcounter")
        self.assertEqual((nid - 1, len(cl)), self._paper_counts("singleNurse-one", "de_seqcounter", class_id=1, horizon=40))
        _, cl, nid = among_nurse_cardenc.build_among_nurse_cardenc(40, 1, "totalizer")
        self.assertEqual((nid - 1, len(cl)), self._paper_counts("singleNurse-one", "de_totalizer", class_id=1, horizon=40))

        # sequenceNurse-1 H40
        _, _, cl, nid = shared.build_single(40)
        self.assertEqual((nid - 1, len(cl)), self._paper_counts("sequenceNurse-1", "ladder", horizon=40))
        _, _, cl, nid = separate.build_single(40)
        self.assertEqual((nid - 1, len(cl)), self._paper_counts("sequenceNurse-1", "ladder_noshare", horizon=40))
        _, _, cl, nid = cross.build_single(40)
        self.assertEqual((nid - 1, len(cl)), self._paper_counts("sequenceNurse-1", "ladder_shared_widths", horizon=40))
        _, _, cl, nid = sn1_pblib.build_sequence_nurse_pblib(40)
        self.assertEqual((nid - 1, len(cl)), self._paper_counts("sequenceNurse-1", "pblib", horizon=40))
        _, _, cl, nid = sn1_cardenc.build_sequence_nurse_cardenc(40, "seqcounter")
        self.assertEqual((nid - 1, len(cl)), self._paper_counts("sequenceNurse-1", "de_seqcounter", horizon=40))
        _, _, cl, nid = sn1_cardenc.build_sequence_nurse_cardenc(40, "totalizer")
        self.assertEqual((nid - 1, len(cl)), self._paper_counts("sequenceNurse-1", "de_totalizer", horizon=40))

        # sequenceNurse-N N30 H40
        _, _, cl, nid = shared.build_multi(inst)
        self.assertEqual((nid - 1, len(cl)), self._paper_counts("sequenceNurse-N", "ladder", nurses=30, horizon=40))
        _, _, cl, nid = separate.build_multi(inst)
        self.assertEqual((nid - 1, len(cl)), self._paper_counts("sequenceNurse-N", "ladder_noshare", nurses=30, horizon=40))
        _, _, cl, nid = cross.build_multi(inst)
        self.assertEqual((nid - 1, len(cl)), self._paper_counts("sequenceNurse-N", "ladder_shared_widths", nurses=30, horizon=40))

    def test_supplementary_cnf_sizes_match_summary_csv(self):
        for slug in ("artigues_sat2", "artigues_sat3", "global_prefix"):
            model = model_for(slug.replace("_", "-"))
            _, cl, nid = model.build_among(40, 1)
            self.assertEqual((nid - 1, len(cl)), self._supp_counts(slug, "singleNurse-one", class_id=1))
            _, _, cl, nid = model.build_single(40)
            self.assertEqual((nid - 1, len(cl)), self._supp_counts(slug, "sequenceNurse-1"))


class CommandLineTests(unittest.TestCase):
    def test_single_nurse(self):
        for method, expected in (
            ("ladder", (730, 2943)), ("ladder-cross", (574, 2492)),
            ("de-bdd", (2680, 5204)), ("de-seq", (2372, 4896)), ("de-tot", (2460, 8383)),
            ("artigues-sat2", (2090, 9026)), ("artigues-sat3", (7876, 29662)),
            ("global-prefix", (1623, 7011)),
        ):
            with self.subTest(method=method):
                out = _run_module("run", ["singleNurse-one", method, "-H", "40", "-C", "1"])
                self.assertEqual((int(out["nvars"]), int(out["nclauses"])), expected)
                self.assertEqual(int(out["solns"]), 1)
                validate_among_nurse_schedule(json.loads(out["schedule"]), 40, 1)

    def test_projected_enumeration(self):
        for method in ("ladder", "ladder-cross"):
            out = _run_module("run", ["singleNurse-all", method, "-H", "40", "-C", "1"])
            self.assertEqual(int(out["solns"]), 2284)

    def test_four_shifts(self):
        for method, expected in (("ladder", (1316, 5281)), ("ladder-separate", (1613, 6326)),
                                 ("ladder-cross", (1137, 4655))):
            out = _run_module("run", ["sequenceNurse-1", method, "-H", "40"])
            self.assertEqual((int(out["nvars"]), int(out["nclauses"])), expected)
            self.assertEqual(int(out["solns"]), 1)
            validate_sequence_nurse_schedule(json.loads(out["schedule"]), 40)

    def test_multiple_nurses(self):
        instance = load_sequence_nurse_n_instance_auto(N30_H40_INSTANCE)
        for method, expected in (("ladder", (51960, 180870)), ("ladder-cross", (46590, 162090))):
            out = _run_module("run", ["sequenceNurse-N", method, "--instance", str(N30_H40_INSTANCE)],
                              timeout=120)
            self.assertEqual((int(out["nvars"]), int(out["nclauses"])), expected)
            self.assertEqual(int(out["solns"]), 1)
            validate_sequence_nurse_n_shift_off_schedule(instance, json.loads(out["schedule"]))


if __name__ == "__main__":
    unittest.main()
