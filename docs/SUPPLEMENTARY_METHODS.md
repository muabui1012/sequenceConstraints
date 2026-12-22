# Supplementary Global-Prefix SAT Comparisons

In addition to the 12 official methods evaluated in the main paper tables, this release includes the source code, commands, and archived benchmark results (`results/supplementary/`) for three global-prefix SAT encodings on all **117 SAT tasks** (`15 singleNurse-one` + `15×2 singleNurse-all (Tab/BC)` + `8 sequenceNurse-1` + `64 sequenceNurse-N`).

## Methods Included

1. **`Artigues SAT(2)`** (`src.encoding.artigues.Encoder(local_counters=False)`, CLI `artigues-sat2`):
   - Adapts the global sequential-counter + prefix-difference formulation of Artigues et al. (CPAIOR 2014, Sections 5.1–5.2) to nurse rostering over signed SAT literals.
   - Uses a single global cardinality grid for each Sequence constraint without an exact demand constraint, enforcing window upper bounds via prefix-difference clauses and symmetric lower-window implications without duplicating counters per window.

2. **`Artigues SAT(3)`** (`src.encoding.artigues.Encoder(local_counters=True)`, CLI `artigues-sat3`):
   - Extends `Artigues SAT(2)` by additionally instantiating a local Artigues cardinality grid per sliding window.

3. **`Global-prefix`** (`src/encoding/sequence_prefix.py`, CLI `global-prefix`):
   - Uses one global forward sequential counter per Sequence constraint over the entire horizon (sharing that single counter between both bounds $[L, U]$ of a single two-sided Sequence constraint, without cross-width sharing across different Sequence constraints).

> **Note:** On `sequenceNurse-N`, all three supplementary configurations encode daily demand constraints (R10) using the same sequential counter (`seqcounter`) policy as the Ladder family.

---

## Examples

Choose `artigues-sat2`, `artigues-sat3`, or `global-prefix` as the method for any of the four tasks.

```bash
python run.py singleNurse-one artigues-sat2 -H 40 -C 1
python run.py singleNurse-all artigues-sat3 -H 40 -C 1
python run.py sequenceNurse-1 global-prefix -H 40
INST=datasets/sequenceNurse-N/instances/sequence_nurse_n_shift_off_demand_range_v1_so10-10_d15-15_N30_H40_seed20260916.json
python run.py sequenceNurse-N artigues-sat2 --instance "$INST"
```

For TabularAllSAT, append `--tabular /path/to/solver --cnf /tmp/inst.cnf` to the enumeration command. The CNF path must be new.

The three [summary files](../results/supplementary/) contain 117 rows each. [Archive instructions](../results/README.md) explain how to check the results and extract individual logs.
