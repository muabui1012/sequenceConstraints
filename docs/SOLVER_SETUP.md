# Solver Setup and Execution Environment

All experiments in the paper were measured sequentially on Linux x86-64 (Ubuntu 24.04 LTS, Python 3.14, 32 GiB RAM, per-run limit of **600 s wall-clock time** and **28,672 MiB (28 GiB) RAM** via `runlim`). Below are setup instructions for each solver family.

## 1. Core Python Environment (SAT Encodings & Visualization)

Using Python 3.12+ (tested on Python 3.14.4 / 3.14.7):

```bash
python -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

This installs:
- `python-sat==1.9.dev15` (provides CaDiCaL 1.9.5 via `pysolvers` and `CardEnc` for `seqcounter`/`totalizer`)
- `pypblib==0.0.4` (provides PBLib BDD encodings for `DE-BDD`)
- `psutil`, `pytest`, `matplotlib`, `pypdf`

> **Note on PySAT direct/private API:** The paper's `cadical195` + `direct` mode calls `pysolvers.cadical195_new()` directly via `src/sat_solver.py`. Verify that `python -B -c "import pysolvers; s = pysolvers.cadical195_new(); print(bool(s))"` succeeds.

## 2. MiniCPP / HADDOCK (`Classic` and `HADDOCK`)

The two baselines use [MiniCPP v1.1](https://bitbucket.org/ldmbouge/minicpp/src/v1.1/) at commit `58e42e4c060b004f03150a66011e3aefd193255f`. This package supplies the [model changes](../minicpp/UPSTREAM.md) and [profile settings](../configs/haddock_profiles.json). On first use, the installer downloads the original sources directly from Bitbucket.

On Linux, install Bash, Git, GNU tar, sed, patch, coreutils, CMake 3.20 or later, and a C++17 compiler. Run these commands from the project root.

```bash
bash minicpp/prepare.sh
cmake -S minicpp/source -B minicpp/build -DCMAKE_BUILD_TYPE=Release
cmake --build minicpp/build --target amongNurse sequenceNurse -j4
```

The installer checks the tag against the pinned commit, verifies the two original examples, then verifies all six resulting model files against [frontends.sha256](../minicpp/frontends.sha256). Rerunning it checks the prepared models without overwriting local changes. If a previous installation failed, inspect and move `minicpp/source/` aside before retrying. Git ignores both `minicpp/source/` and `minicpp/build/`.

For offline installation, create a trusted tar archive from a local MiniCPP checkout on a connected machine. Transfer the archive and run the second command in place of the first setup command above. The archive must have no directory prefix. In this mode the installer checks the model hashes, but cannot verify the Git commit of the entire archive.

```bash
git -C /path/to/minicpp archive --format=tar 58e42e4c060b004f03150a66011e3aefd193255f > minicpp-v1.1.tar
bash minicpp/prepare.sh --archive minicpp-v1.1.tar
```

Verify the compiled frontends:

```bash
./minicpp/build/amongNurse --list-profiles
./minicpp/build/sequenceNurse --list-profiles
```

Paper profiles:
- `singleNurse-one` & `singleNurse-all`: `--profile classic` and `--profile haddock_2022_resw_first_exact`
- `sequenceNurse-1` & `sequenceNurse-N`: `--profile classic` and `--profile haddock_2022_lr_minpi_approx_exact`

Note that as inherited from MiniCPP `v1.1`, `-i 10` (refinement factor 10) at `-w 64` produces an effective MDD refinement cap of $64 \times 10 = 640$.

## 3. Picat (`Picat (SAT)`)

1. Download **Picat 3.9#12** for Linux x86-64 from the official site (`https://picat-lang.org/download.html`).
2. Either add `picat` to your `PATH` or pass `--picat-bin /path/to/picat` (or set `PICAT_RUN_PATH=/path/to/picat`).
3. Verify:

```bash
picat --version
picat tests/picat_sat_windows.pi
```

Notice that all paper Picat runs use Picat's `sat` module (`src/among_nurse_picat_sat.pi`, `src/sequence_nurse/picat_sat.pi`, `src/sequence_nurse_n/picat_sat.py`), not `cp`.

## 4. TabularAllSAT (`Tab` backend on `singleNurse-all`)

The `(Tab)` columns in `singleNurse-all` use **TabularAllSAT 1.0** (`cdcl-vsads`, source commit `ad4a071310581990b7834f1f076ccfb54d592bbf`):

1. Build the `cdcl-vsads/solver` binary from the TabularAllSAT repository (`ad4a071310581990b7834f1f076ccfb54d592bbf`).
2. Pass the binary and a new output path to `run.py singleNurse-all` using `--tabular /path/to/solver --cnf /tmp/inst.cnf`.

## 5. Commercial Solvers (`Gurobi`, `CPLEX-MIP`, `CPLEX-CP`)

1. **Gurobi 13.0.3:** Install Gurobi Optimizer + valid license, then install `gurobipy==13.0.3`.
2. **IBM ILOG CPLEX & CP Optimizer 22.2.0.0:** Install CPLEX Optimization Studio 22.2, ensure `cpoptimizer` binary is on `PATH` (or in `cplex/bin/...`), and install `cplex==22.2.0.1` and `docplex==2.32.264`.

## 6. Resource Measurement with `runlim`

To enforce the exact 600 s wall-clock and 28 GiB memory limits used in the paper, wrap any single-instance command with `runlim`:

```bash
runlim --real-time-limit=600 --space-limit=28672 \
  -o /tmp/runlim.log \
  <COMMAND>
```

The paper's timing metric `real_time_s` includes process startup, model/CNF construction, solving/enumeration, and process exit, with independent schedule validation executed outside the timed command.
