# Benchmark & Per-Instance Execution Guide

This guide documents all **four benchmarks** evaluated in the paper (`102` benchmark cases in total), introduces every evaluated method on each benchmark, and gives exact commands to run **each individual instance** for **each method**, as well as independent schedule validation.

> **Common conventions**
> - Run `python -m zipfile -e results/logs.zip results/` once before using the archived result directories in the validation examples.
> - Run all commands from the repository root (`<REPO_ROOT>`).
> - Replace `<H>`, `<C>`, `<INSTANCE_JSON>`, `/path/to/picat`, `/path/to/tabularallsat/solver`, and `./minicpp/build/...` according to your local installation (see `docs/SOLVER_SETUP.md`).
> - To replicate the paper's 600 s wall-clock / 28 GiB memory limit, prefix any command with `runlim --real-time-limit=600 --space-limit=28672`.
> - For supplementary global-prefix SAT comparisons (`Artigues SAT(2)`, `Artigues SAT(3)`, `Global-prefix`), see `docs/SUPPLEMENTARY_METHODS.md`.

---

## Benchmark 1: `singleNurse-one` (15 Instances, Find 1 Schedule)

Single-nurse binary scheduling over $H$ days ($x_d \in \{0,1\}$, work vs. off).

- **Instances (15):** Classes `C-I` (`class_id=1`), `C-II` (`class_id=2`), `C-III` (`class_id=3`) $\times$ Horizons $H \in \{40, 50, 60, 70, 80\}$.
- **Constraints:** Disjoint 7-day calendar weeks ($4 \le \sum \le 5$), plus two sliding-window Sequence constraints:
  - `C-I`: $\operatorname{Sequence\text{-}AMK}(X, 8, 6) \land \operatorname{Sequence\text{-}ALK}(X, 30, 22)$
  - `C-II`: $\operatorname{Sequence\text{-}AMK}(X, 9, 6) \land \operatorname{Sequence\text{-}ALK}(X, 30, 20)$
  - `C-III`: $\operatorname{Sequence\text{-}AMK}(X, 9, 7) \land \operatorname{Sequence\text{-}ALK}(X, 30, 22)$

### Evaluated Methods (11 Methods)

Notice that `Ladder-Separate` is identical to `Ladder` on `singleNurse-*` because the two Sequence constraints in `C-I`..`C-III` are already one-sided (`AMK` at $w_1 \in \{8,9\}$ and `ALK` at $w_2 = 30$) and thus do not share counters within a single constraint.

| Paper Label | Raw Method ID | Family / Solver | Key Modeling Notes |
|---|---|---|---|
| **Ladder** | `ladder` | SAT (CaDiCaL 1.9.5) | Block-based counter with optional prefix/suffix link clauses |
| **Ladder-Cross** | `ladder_shared_widths` | SAT (CaDiCaL 1.9.5) | Reuses $w=30$ ALK host counters for narrower AMK ($w \in \{8,9\}$) |
| **DE-BDD** | `pblib` | SAT (CaDiCaL 1.9.5) | Independent per-window BDD via PBLib |
| **DE-Seq** | `de_seqcounter` | SAT (CaDiCaL 1.9.5) | Independent per-window sequential counter (PySAT CardEnc) |
| **DE-Tot** | `de_totalizer` | SAT (CaDiCaL 1.9.5) | Independent per-window Totalizer (PySAT CardEnc) |
| **Picat** | `picat_sat` | CP/SAT (Picat 3.9#12 `sat`) | Constraint model over binary vars compiled via Picat `sat` |
| **Gurobi** | `gurobi` | MIP (Gurobi 13.0.3) | Linear binary formulation, feasibility mode |
| **CPLEX-MIP** | `cplex_mip` | MIP (CPLEX 22.2.0.0) | Linear binary formulation via DOcplex/CPLEX |
| **CPLEX-CP** | `cplex_cp` | CP (CP Optimizer 22.2.0.0) | Integer/binary sum constraints via DOcplex CPO |
| **Classic** | `classic` | CP (MiniCPP 1.1) | Cumulative-sum decomposition baseline |
| **HADDOCK** | `haddock` | CP+MDD (MiniCPP 1.1) | Shared MDD width=64, profile `haddock_2022_resw_first_exact` |

### Per-Instance Run Commands (`H` in `{40,50,60,70,80}`, `C` in `{1,2,3}`; example shows `H=40, C=1`)

1. **Ladder:**
   ```bash
   python run.py singleNurse-one ladder -H 40 -C 1
   ```
2. **Ladder-Cross:**
   ```bash
   python run.py singleNurse-one ladder-cross -H 40 -C 1
   ```
3. **DE-BDD:**
   ```bash
   python run.py singleNurse-one de-bdd -H 40 -C 1
   ```
4. **DE-Seq:**
   ```bash
   python run.py singleNurse-one de-seq -H 40 -C 1
   ```
5. **DE-Tot:**
   ```bash
   python run.py singleNurse-one de-tot -H 40 -C 1
   ```
6. **Picat (SAT):**
   ```bash
   picat src/among_nurse_picat_sat.pi 40 1 one
   ```
7. **Gurobi:**
   ```bash
   python -B -m src.among_nurse_gurobi 40 1 one
   ```
8. **CPLEX-MIP:**
   ```bash
   python -B -m src.among_nurse_cplex_mip 40 1 one
   ```
9. **CPLEX-CP:**
   ```bash
   python -B -m src.among_nurse_cplex_cp 40 1 one
   ```
10. **Classic (MiniCPP):**
    ```bash
    ./minicpp/build/amongNurse --profile classic --class-id 1 --horizon 40 --run-mode one
    ```
11. **HADDOCK (MiniCPP):**
    ```bash
    ./minicpp/build/amongNurse --profile haddock_2022_resw_first_exact --class-id 1 --horizon 40 --run-mode one
    ```

---

## Benchmark 2: `singleNurse-all` (15 Instances, Enumerate All Schedules)

Uses the exact same **15 instances** (`C-I`, `C-II`, `C-III` $\times$ $H \in \{40, 50, 60, 70, 80\}$) as `singleNurse-one`, but enumerates **all** feasible binary schedules projected onto the $H$ schedule variables.

### Evaluated Configurations (16 Configurations)

Each of the 5 SAT encodings (`Ladder`, `Ladder-Cross`, `DE-BDD`, `DE-Seq`, `DE-Tot`) is evaluated with two all-solution backends, giving $5 \times 2 + 6 = 16$ configurations:
- **`(Tab)` — TabularAllSAT 1.0 (`cdcl-vsads`):** All-solution enumeration over projected DIMACS CNF using `/path/to/tabularallsat/solver` (see `docs/SOLVER_SETUP.md`). Notice the wrapper requires a non-existing temporary `.cnf` path `/tmp/inst.projected.cnf`.
- **`(BC)` — Projected Blocking Clauses (CaDiCaL 1.9.5):** Incremental CaDiCaL 1.9.5 enumeration adding a blocking clause over schedule variables per solution found.
- **MIP/CP baselines (`Gurobi`, `CPLEX-MIP`):** Exhaustive solution-pool search (`PoolSearchMode=2` / `populate`).
- **CP / Picat baselines (`Picat`, `CPLEX-CP`, `Classic`, `HADDOCK`):** Native exhaustive search (`count_all` / CP search / MiniCPP `--run-mode all`).

### Per-Instance Run Commands (`H` in `{40,50,60,70,80}`, `C` in `{1,2,3}`; example shows `H=40, C=1`)

> To save all schedules, add `--save-schedules /tmp/schedules.jsonl` to `run.py` or MiniCPP commands. For Picat, MIP and CPLEX-CP, append the output path as the last argument.

#### SAT with TabularAllSAT (`Tab`)
1. **Ladder (Tab):**
   ```bash
   python run.py singleNurse-all ladder -H 40 -C 1 --tabular /path/to/tabularallsat/solver --cnf /tmp/inst_ladder.cnf
   ```
2. **Ladder-Cross (Tab):**
   ```bash
   python run.py singleNurse-all ladder-cross -H 40 -C 1 --tabular /path/to/tabularallsat/solver --cnf /tmp/inst_cross.cnf
   ```
3. **DE-BDD (Tab):**
   ```bash
   python run.py singleNurse-all de-bdd -H 40 -C 1 --tabular /path/to/tabularallsat/solver --cnf /tmp/inst_debdd.cnf
   ```
4. **DE-Seq (Tab):**
   ```bash
   python run.py singleNurse-all de-seq -H 40 -C 1 --tabular /path/to/tabularallsat/solver --cnf /tmp/inst_deseq.cnf
   ```
5. **DE-Tot (Tab):**
   ```bash
   python run.py singleNurse-all de-tot -H 40 -C 1 --tabular /path/to/tabularallsat/solver --cnf /tmp/inst_detot.cnf
   ```

#### SAT with Projected Blocking Clauses (`BC`)
6. **Ladder (BC):**
   ```bash
   python run.py singleNurse-all ladder -H 40 -C 1
   ```
7. **Ladder-Cross (BC):**
   ```bash
   python run.py singleNurse-all ladder-cross -H 40 -C 1
   ```
8. **DE-BDD (BC):**
   ```bash
   python run.py singleNurse-all de-bdd -H 40 -C 1
   ```
9. **DE-Seq (BC):**
   ```bash
   python run.py singleNurse-all de-seq -H 40 -C 1
   ```
10. **DE-Tot (BC):**
    ```bash
    python run.py singleNurse-all de-tot -H 40 -C 1
    ```

#### Other Enumeration Baselines
11. **Picat (SAT):**
    ```bash
    picat src/among_nurse_picat_sat.pi 40 1 all
    ```
12. **Gurobi:**
    ```bash
    python -B -m src.among_nurse_gurobi 40 1 all
    ```
13. **CPLEX-MIP:**
    ```bash
    python -B -m src.among_nurse_cplex_mip 40 1 all
    ```
14. **CPLEX-CP:**
    ```bash
    python -B -m src.among_nurse_cplex_cp 40 1 all
    ```
15. **Classic (MiniCPP):**
    ```bash
    ./minicpp/build/amongNurse --profile classic --class-id 1 --horizon 40 --run-mode all
    ```
16. **HADDOCK (MiniCPP):**
    ```bash
    ./minicpp/build/amongNurse --profile haddock_2022_resw_first_exact --class-id 1 --horizon 40 --run-mode all
    ```

### Validating Archived `singleNurse` Result Directories

```bash
python -B -m src.validate_among_nurse results/logs/singleNurse-one/ladder/C1_H40
```

---

## Benchmark 3: `sequenceNurse-1` (8 Instances, Find 1 Schedule)

Single-nurse 4-shift rostering over $H$ days ($s \in \{D, E, N, O\}$, find 1 feasible schedule).

- **Instances (8):** Horizons $H \in \{40, 60, 80, 84, 100, 112, 140, 168\}$.
- **Constraints (R1–R8):**
  - R1: Exactly one shift in $\{D, E, N, O\}$ per day
  - R2: $\ge 20$ work shifts ($D, E, N$) per 28 consecutive days (equivalently $\le 8$ days off per 28)
  - R3: $\ge 4$ days off ($O$) per 14 consecutive days
  - R4: $\in [1, 4]$ night shifts ($N$) per 14 consecutive days
  - R5: $\in [4, 8]$ evening shifts ($E$) per 14 consecutive days
  - R6: $\le 1$ night shift ($N$) per 2 consecutive days
  - R7: $\in [2, 4]$ evening-or-night shifts ($E \cup N$) per 7 consecutive days
  - R8: $\le 6$ work shifts per 7 consecutive days (equivalently $\ge 1$ day off per 7)

### Evaluated Methods (12 Methods)

| Paper Label | Raw Method ID | Family / Solver | Key Modeling Notes |
|---|---|---|---|
| **Ladder** | `ladder` | SAT (CaDiCaL 1.9.5) | Shares counters within each two-sided Sequence (`E`, `N`, `E∪N`) |
| **Ladder-Cross** | `ladder_shared_widths` | SAT (CaDiCaL 1.9.5) | Also shares $O \le 8/28$ host counters with $O \ge 4/14$ |
| **Ladder-Separate** | `ladder_noshare` | SAT (CaDiCaL 1.9.5) | Encodes upper & lower bounds independently (no within-constraint sharing) |
| **DE-BDD** | `pblib` | SAT (CaDiCaL 1.9.5) | Direct window-by-window BDD (PBLib) |
| **DE-Seq** | `de_seqcounter` | SAT (CaDiCaL 1.9.5) | Direct window-by-window sequential counter (CardEnc) |
| **DE-Tot** | `de_totalizer` | SAT (CaDiCaL 1.9.5) | Direct window-by-window Totalizer (CardEnc) |
| **Picat** | `picat_sat` | CP/SAT (Picat 3.9#12 `sat`) | 4 Boolean vars/day, compiled to SAT via `sat` module |
| **Gurobi** | `gurobi` | MIP (Gurobi 13.0.3) | Binary variables $x_{d,s} \in \{0,1\}$ with linear window sums |
| **CPLEX-MIP** | `cplex_mip` | MIP (CPLEX 22.2.0.0) | Binary variables $x_{d,s} \in \{0,1\}$ with linear window sums |
| **CPLEX-CP** | `cplex_cp` | CP (CP Optimizer 22.2.0.0) | Integer sum constraints over $x_{d,s} \in \{0,1\}$ |
| **Classic** | `classic` | CP (MiniCPP 1.1) | Cumulative-sum decomposition over integer shift vars |
| **HADDOCK** | `haddock` | CP+MDD (MiniCPP 1.1) | Shared MDD width=64, profile `haddock_2022_lr_minpi_approx_exact` |

### Per-Instance Run Commands (`H` in `{40,60,80,84,100,112,140,168}`; example shows `H=40`)

1. **Ladder:**
   ```bash
   python run.py sequenceNurse-1 ladder -H 40
   ```
2. **Ladder-Cross:**
   ```bash
   python run.py sequenceNurse-1 ladder-cross -H 40
   ```
3. **Ladder-Separate:**
   ```bash
   python run.py sequenceNurse-1 ladder-separate -H 40
   ```
4. **DE-BDD:**
   ```bash
   python run.py sequenceNurse-1 de-bdd -H 40
   ```
5. **DE-Seq:**
   ```bash
   python run.py sequenceNurse-1 de-seq -H 40
   ```
6. **DE-Tot:**
   ```bash
   python run.py sequenceNurse-1 de-tot -H 40
   ```
7. **Picat (SAT):**
   ```bash
   picat src/sequence_nurse/picat_sat.pi 40
   ```
8. **Gurobi:**
   ```bash
   python -B -m src.sequence_nurse.gurobi 40
   ```
9. **CPLEX-MIP:**
   ```bash
   python -B -m src.sequence_nurse.cplex_mip 40
   ```
10. **CPLEX-CP:**
    ```bash
    python -B -m src.sequence_nurse.cplex_cp 40
    ```
11. **Classic (MiniCPP):**
    ```bash
    ./minicpp/build/sequenceNurse --profile classic -n 1 -d 40 --run-mode one
    ```
12. **HADDOCK (MiniCPP):**
    ```bash
    ./minicpp/build/sequenceNurse --profile haddock_2022_lr_minpi_approx_exact -n 1 -d 40 --run-mode one
    ```

---

## Benchmark 4: `sequenceNurse-N` (64 Instances, Find 1 Schedule)

Multi-nurse coupled rostering over $N$ nurses and $H$ days, combining R1–R8 per nurse with hard shift prohibitions (R9) and daily staffing demands (R10).

- **Instances (64):** Stored in `datasets/sequenceNurse-N/instances/`, covering $N \in \{30, 40, 50, 60, 70, 80, 100, 120\} \times H \in \{40, 60, 80, 84, 100, 112, 140, 168\}$ with 10% hard shift-off and 15% daily working-shift demand (`seed=20260916`).
- **Naming convention:**
  `datasets/sequenceNurse-N/instances/sequence_nurse_n_shift_off_demand_range_v1_so10-10_d15-15_N<N>_H<H>_seed20260916.json`

### Evaluated Methods (12 Methods)

| Paper Label | Raw Method ID | Demand Encoding (R10) | Notes |
|---|---|---|---|
| **Ladder** | `ladder` | Sequential counter (`seqcounter`) | Per-nurse counter sharing inside each two-sided Sequence |
| **Ladder-Cross** | `ladder_shared_widths` | Sequential counter (`seqcounter`) | Per-nurse counter sharing across $O \le 8/28$ and $O \ge 4/14$ |
| **Ladder-Separate** | `ladder_noshare` | Sequential counter (`seqcounter`) | Per-nurse independent AMK/ALK encodings |
| **DE-BDD** | `pblib` | PBLib BDD | Direct window BDD + BDD demand |
| **DE-Seq** | `de_seqcounter` | CardEnc `seqcounter` | Direct window `seqcounter` + `seqcounter` demand |
| **DE-Tot** | `de_totalizer` | CardEnc `totalizer` | Direct window `totalizer` + `totalizer` demand |
| **Picat** | `picat_sat` | Picat `sat` sum constraints | 4 vars/nurse/day, forbidden shifts fixed `= 0` |
| **Gurobi** | `gurobi` | Linear `>=` constraints | Binary $x_{n,d,s}$, `UB = 0` on forbidden shifts |
| **CPLEX-MIP** | `cplex_mip` | Linear `>=` constraints | Binary $x_{n,d,s}$, `UB = 0` on forbidden shifts |
| **CPLEX-CP** | `cplex_cp` | CP `>=` sum constraints | Binary $x_{n,d,s}$, fixed 0 on forbidden shifts |
| **Classic** | `classic` | Cumulative sums per day | Integer domain $\{D,E,N,O\}$ with domain pruning |
| **HADDOCK** | `haddock` | Separate `amongMDD2` per day | Per-nurse shared MDD + daily demand MDDs (`haddock_2022_lr_minpi_approx_exact`) |

### Per-Instance Run Commands (Example: `N=30, H=40`)

Set an instance variable first (swap `N30_H40` for any of the 64 `(N, H)` pairs):

```bash
INST=datasets/sequenceNurse-N/instances/sequence_nurse_n_shift_off_demand_range_v1_so10-10_d15-15_N30_H40_seed20260916.json
```

1. **Ladder:**
   ```bash
   python run.py sequenceNurse-N ladder --instance "$INST"
   ```
2. **Ladder-Cross:**
   ```bash
   python run.py sequenceNurse-N ladder-cross --instance "$INST"
   ```
3. **Ladder-Separate:**
   ```bash
   python run.py sequenceNurse-N ladder-separate --instance "$INST"
   ```
4. **DE-BDD:**
   ```bash
   python run.py sequenceNurse-N de-bdd --instance "$INST"
   ```
5. **DE-Seq:**
   ```bash
   python run.py sequenceNurse-N de-seq --instance "$INST"
   ```
6. **DE-Tot:**
   ```bash
   python run.py sequenceNurse-N de-tot --instance "$INST"
   ```
7. **Picat (SAT):**
   ```bash
   python -B -m src.sequence_nurse_n.picat_sat --instance "$INST" --picat-bin /path/to/picat
   ```
8. **Gurobi:**
   ```bash
   python -B -m src.sequence_nurse.gurobi --instance "$INST"
   ```
9. **CPLEX-MIP:**
   ```bash
   python -B -m src.sequence_nurse.cplex_mip --instance "$INST"
   ```
10. **CPLEX-CP:**
    ```bash
    python -B -m src.sequence_nurse.cplex_cp --instance "$INST"
    ```
11. **Classic (MiniCPP):**
    ```bash
    python -B -m src.sequence_nurse_n.minicpp --instance "$INST" --profile classic --sequence-nurse-bin ./minicpp/build/sequenceNurse
    ```
12. **HADDOCK (MiniCPP):**
    ```bash
    python -B -m src.sequence_nurse_n.minicpp --instance "$INST" --profile haddock_2022_lr_minpi_approx_exact --sequence-nurse-bin ./minicpp/build/sequenceNurse
    ```

### Independent Schedule Validation

```python
import json
from src.sequence_nurse_n.shift_off_instance import load_sequence_nurse_n_instance_auto
from src.validate_sequence_nurse import validate_sequence_nurse_schedule
from src.validate_sequence_nurse_n_shift_off import validate_sequence_nurse_n_shift_off_schedule

# Example for sequenceNurse-N:
inst = load_sequence_nurse_n_instance_auto("datasets/sequenceNurse-N/instances/sequence_nurse_n_shift_off_demand_range_v1_so10-10_d15-15_N30_H40_seed20260916.json")
res = json.load(open("results/logs/sequenceNurse-N/ladder/N30_H40/result.json"))
validate_sequence_nurse_n_shift_off_schedule(inst, res["schedule"])

# Example for sequenceNurse-1:
res1 = json.load(open("results/logs/sequenceNurse-1/ladder/H40/result.json"))
validate_sequence_nurse_schedule(res1["schedule"], 40)
```
