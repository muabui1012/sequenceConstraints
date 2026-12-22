"""Fast checks for the public CLI and recorded formula sizes, without a solver."""

from contextlib import redirect_stderr
import csv
from io import StringIO
from pathlib import Path
import unittest

from run import command, parse_args
from src.models import model_for

ROOT = Path(__file__).resolve().parents[1]


class InterfaceTests(unittest.TestCase):
    def test_binary_task(self):
        args = parse_args("singleNurse-one ladder-cross -H 40 -C 1".split())
        self.assertEqual(command(args), ("src.among_nurse", ["40", "1", "one", "cadical195", "direct"]))

    def test_blocking_clauses(self):
        args = parse_args("singleNurse-all de-seq -H 40 -C 2 --save-schedules out.jsonl".split())
        self.assertEqual(command(args), ("src.among_nurse_cardenc",
                         ["40", "2", "all", "cadical195", "direct", "seqcounter", "out.jsonl"]))

    def test_tabular(self):
        for method, engine, encoding in (("ladder", "ladder", "seqcounter"),
                                         ("de-bdd", "pblib", "seqcounter"),
                                         ("de-tot", "cardenc", "totalizer")):
            args = parse_args(f"singleNurse-all {method} -H 40 -C 1 --tabular solver --cnf new.cnf".split())
            self.assertEqual(command(args), ("src.among_nurse_tabular",
                             [engine, "40", "1", "solver", "new.cnf", encoding]))

    def test_instance(self):
        args = parse_args("sequenceNurse-N ladder-separate --instance data.json".split())
        self.assertEqual(command(args), ("src.sequence_nurse.ladder",
                         ["--instance", "data.json", "cadical195", "direct"]))

    def test_invalid_inputs(self):
        for line in ("singleNurse-one ladder -H 40",
                     "singleNurse-all ladder-separate -C 1 -H 40",
                     "sequenceNurse-1 ladder -H 40 -C 1",
                     "sequenceNurse-N ladder -H 40",
                     "singleNurse-all ladder -C 1 -H 40 --tabular solver",
                     "singleNurse-all ladder -C 1 -H 40 --tabular solver --cnf README.md",
                     "sequenceNurse-1 ladder -H 40 --save-schedules file"):
            with self.subTest(line=line), redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                parse_args(line.split())

    def test_recorded_sizes(self):
        names = {"ladder": "ladder", "ladder_shared_widths": "ladder-cross",
                 "ladder_noshare": "ladder-separate"}
        count = 0
        with (ROOT / "results/paper_selection/all_methods_data.csv").open(encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                if row["method"] not in names or row["task"] not in ("singleNurse-one", "sequenceNurse-1"):
                    continue
                model = model_for(names[row["method"]])
                h = int(row["horizon"])
                if row["task"] == "singleNurse-one":
                    _, clauses, next_id = model.build_among(h, int(row["class_id"]))
                else:
                    _, _, clauses, next_id = model.build_single(h)
                self.assertEqual((next_id - 1, len(clauses)), (int(row["n_vars"]), int(row["n_clauses"])))
                count += 1
        self.assertEqual(count, 54)


if __name__ == "__main__":
    unittest.main()
