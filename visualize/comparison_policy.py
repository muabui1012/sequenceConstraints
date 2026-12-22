"""Author-approved HADDOCK selection by benchmark, superseding old main flags.

The 25 October canonical records remain unchanged. Pick one tested profile per
benchmark task, by completion coverage and then matched-instance geometric mean
runtime. In Sequence-N every candidate fails; retain the prior representative
without calling it a best-performing configuration.
"""

HADDOCK_BY_TASK = {
    "singleNurse-one": "haddock_2022_resw_first_exact",
    "singleNurse-all": "haddock_2022_resw_first_exact",
    "sequenceNurse-1": "haddock_2022_lr_minpi_approx_exact",
    "sequenceNurse-N": "haddock_2022_lr_minpi_approx_exact",
}
ASSESSMENT = "results/haddock_profile_selection_20261026/selection.json"

# Author decision, 26 October 2026: one common binary formulation for both
# sequenceNurse-1 and sequenceNurse-N; do not choose DENO/DEN per solver.
SEQUENCE_BINARY_FORMULATION = "deno"
FORMULATION_ASSESSMENT = "results/deno_den_comparison_20261026/manifest.json"


def method_family(method):
    return "haddock" if method.startswith("haddock_") else method


def include_in_main(item):
    data = item["result"]
    if method_family(data["method"]) == "haddock":
        task = "singleNurse-" + data["mode"]
        return data["method"] == HADDOCK_BY_TASK[task]
    return item["provenance"]["selected_for_main_comparison"]


def manifest_policy(task):
    return {"task": task, "haddock_profile": HADDOCK_BY_TASK[task],
            "scope": "one tested profile for the entire benchmark task; not an instance-wise minimum",
            "assessment": ASSESSMENT,
            "historical_main_flags": "only HADDOCK flags from the 25 October snapshot are superseded"}
