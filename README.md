# Sequence-SAT

SAT encodings, nurse rostering benchmarks and experimental data for *Solving Sequence Constraints in SAT*.

## Run an example

Use Python 3.12 or later on Linux. See [solver setup](docs/SOLVER_SETUP.md) for dependencies and native solvers.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python run.py singleNurse-one ladder -H 40 -C 1
python run.py sequenceNurse-1 ladder-cross -H 40
```

The first example finds a binary schedule for class I. The second assigns day, evening, night or off shifts. Each command prints the number of variables and clauses, the solution count and the schedule.

## Compare encodings

| Method | What the counters share |
|---|---|
| [Ladder](src/encoding/ladder.py) | Overlapping windows and both bounds of a Sequence constraint |
| [Ladder-Cross](src/encoding/ladder_cross.py) | Also shares counters across constraints on the same ordered variables |
| [Ladder-Separate](src/encoding/ladder_separate.py) | Overlapping windows within each bound, with separate counters for the two bounds |

[Model construction](src/models.py) shows which constraints share counters. The [benchmark guide](docs/BENCHMARKS.md) gives commands for the four tasks, direct SAT encodings, TabularAllSAT and the other solvers. See [supplementary comparisons](docs/SUPPLEMENTARY_METHODS.md) for Artigues SAT(2), Artigues SAT(3) and Global-prefix.

## Inspect the results

The [main CSV](results/paper_selection/all_methods_data.csv) contains 1,269 runs across 102 benchmark cases. Three [supplementary comparisons](results/supplementary/) add 351 runs. The [64 multiple-nurse instances](datasets/sequenceNurse-N/instances/) are included.

```bash
python results/verify.py
python -m pytest -q
```

The first command checks the archived records and stored schedules using the Python standard library. The second runs the encoding and solver tests. See [results](results/README.md) for log extraction and table and figure generation.

## MiniCP and HADDOCK references

Both `Classic` and `HADDOCK` run on [MiniCPP v1.1](https://bitbucket.org/ldmbouge/minicpp/src/v1.1/), the C++ implementation of the MiniCP API. If you use these baselines, please cite the relevant original papers.

- **MiniCP.** Laurent Michel, Pierre Schaus, and Pascal Van Hentenryck (2021). [MiniCP: a lightweight solver for constraint programming](https://doi.org/10.1007/s12532-020-00190-7). *Mathematical Programming Computation* 13(1), 133–184.
- **HADDOCK.** Rebecca Gentzel, Laurent Michel, and Willem-Jan van Hoeve (2020). [HADDOCK: A Language and Architecture for Decision Diagram Compilation](https://doi.org/10.1007/978-3-030-58475-7_31). *CP 2020*, LNCS 12333, 531–547.
- **Refinement heuristics.** Rebecca Gentzel, Laurent Michel, and Willem-Jan van Hoeve (2022). [Heuristics for MDD Propagation in HADDOCK](https://doi.org/10.4230/LIPIcs.CP.2022.24). *CP 2022*, LIPIcs 235, 24:1–24:17.

See [MiniCPP source and license notices](minicpp/UPSTREAM.md) for the exact version, model changes, and license terms.
