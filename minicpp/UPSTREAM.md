# MiniCPP and HADDOCK

The Classic and HADDOCK baselines use [MiniCPP v1.1](https://bitbucket.org/ldmbouge/minicpp/src/v1.1/), commit `58e42e4c060b004f03150a66011e3aefd193255f`. Please cite the [original MiniCP and HADDOCK papers](../README.md#minicp-and-haddock-references) when using these baselines.

The [installer](prepare.sh) obtains the solver separately from [the authors' repository](https://bitbucket.org/ldmbouge/minicpp). It applies [nurse-models.patch](nurse-models.patch) to the two examples under `examples/mdd/` and adds four headers from [include/](include/). The solver core stays unchanged. See the [build and offline installation instructions](../docs/SOLVER_SETUP.md).

## Changes to the original examples

| Date | Example modified by the Sequence Constraints project | Header added | Changes |
| --- | --- | --- | --- |
| 2026-10-05 | `amongNurse.cpp` | [amongNurseProfiles.hpp](include/amongNurseProfiles.hpp) | Named profiles, search for one or all schedules, optional JSONL output, and reporting of the effective refinement limit. |
| 2026-10-06 | `sequenceNurse.cpp` | [sequenceNurseProfiles.hpp](include/sequenceNurseProfiles.hpp) | Configurable dimensions and search modes, Classic cumulative sums, and HADDOCK windows using `amongMDD2`. |
| 2026-10-07 | `sequenceNurse.cpp` | [sequenceNurseN.hpp](include/sequenceNurseN.hpp) | Multiple-nurse model and input format. |
| 2026-10-08 | `sequenceNurse.cpp` | [sequenceNurseNShiftOff.hpp](include/sequenceNurseNShiftOff.hpp) | Hard shift-off constraints and staffing demand bounds. |

The [six SHA-256 hashes](frontends.sha256) cover the reconstructed files under `minicpp/source/`. The original positional command-line interface remains available.

## License notices

Original MiniCPP nurse examples © 2018 Laurent Michel, Pierre Schaus, and Pascal Van Hentenryck. The original files carry the GNU Lesser General Public License version 3. The modifications to those examples are distributed under the same terms, without warranty. Keep the original copyright, license, and warranty notices.

This directory includes the [GNU LGPL v3](COPYING.LESSER) and the [GNU GPL v3](COPYING) it incorporates. The separate upstream distribution retains its own file-specific notices.
