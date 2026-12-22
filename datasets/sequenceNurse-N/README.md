# SequenceNurse-N Dataset (`seed=20260916`)

This directory contains the **64 frozen benchmark instances** used for the `sequenceNurse-N` evaluation (`instances/`), together with provenance metadata (`manifest.json`), summary statistics (`summary.csv`), independent structural validation output (`validation.json`), and the derivation script (`derive.py`).

## Instance Grid

- **Nurses ($N$):** $\{30, 40, 50, 60, 70, 80, 100, 120\}$
- **Horizons ($H$):** $\{40, 60, 80, 84, 100, 112, 140, 168\}$
- **Total instances:** $8 \times 8 = 64$
- **Base seed:** `20260916`

## Problem Structure

Each instance extends the single-nurse 4-shift rostering rules (shifts `{D, E, N, O}`, Rules R1–R8 over full non-wrapping sliding windows) to $N$ nurses over $H$ days with two coupling/restriction families:

1. **Hard shift-off prohibitions (R9, 10%):** For each nurse, $\lceil 0.10 \cdot H \rceil$ distinct days are selected and assigned a single forbidden working shift in `{D, E, N}`. Stored in `hard_shift_off` as sorted 1-based `{day, shift}` entries per nurse.
2. **Minimum daily staffing demand (R10, 15%):** On every day $d \in \{1, \ldots, H\}$ and for each working shift $s \in \{D, E, N\}$, at least $\lfloor 0.15 \cdot N \rfloor$ nurses must be assigned to shift $s$ ($\ge$ semantics). Stored in `demand`.

Both `shift_off_enabled` and `demand_enabled` are `true` in all 64 instances.

## JSON Schema (`sequence-nurse-n-shift-off-instance-v1`)

Key top-level fields in each file under `instances/`:

- `schema`: `"sequence-nurse-n-shift-off-instance-v1"`
- `instance_id`: deterministic instance identifier
- `nurses` ($N$), `days` ($H$), `shifts` (`["D", "E", "N", "O"]`)
- `index_base`: `1` (days in `hard_shift_off` are 1-based)
- `sequence_constraints`: exact definition of the seven sliding-window Sequence rules (R2–R8)
- `hard_shift_off`: list of length $N$; entry $n-1$ lists `{"day": d, "shift": s}` restrictions
- `demand`: list of length $H$; entry $d-1$ maps `{"D": k, "E": k, "N": k}` with $k = \lfloor 0.15 \cdot N \rfloor$
- `generation`: seed and derivation provenance (`generation.derivation`)

## Derivation Note

`derive.py` preserves the original shift-off masks and sets daily demand to 15%. The script is archived byte for byte to match `derivation.script_sha256` in `manifest.json`. Its generated README uses the original directory layout.

Use the included 64 instances to run the benchmarks. Regenerating them requires the separate 10% shift-off / 20% demand dataset identified by `derivation.source_manifest_sha256`. To see the options from this repository's root, run

```bash
python -B datasets/sequenceNurse-N/derive.py --help
```

Check instance filenames and SHA-256 checksums against `datasets/sequenceNurse-N/manifest.json`.
