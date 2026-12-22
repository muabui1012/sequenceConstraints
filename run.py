"""Run one SAT configuration from the Sequence nurse rostering benchmarks."""

import argparse
from importlib import import_module
from pathlib import Path

TASKS = ("singleNurse-one", "singleNurse-all", "sequenceNurse-1", "sequenceNurse-N")
DIRECT = {"de-bdd": "pblib", "de-seq": "cardenc", "de-tot": "cardenc"}
METHODS = ("ladder", "ladder-cross", "ladder-separate", *DIRECT,
           "artigues-sat2", "artigues-sat3", "global-prefix")


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", choices=TASKS)
    parser.add_argument("method", choices=METHODS)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--horizon", "-H", type=int, help="number of days")
    source.add_argument("--instance", type=Path, help="sequenceNurse-N instance JSON")
    parser.add_argument("--class-id", "-C", type=int, choices=(1, 2, 3), help="singleNurse class")
    parser.add_argument("--tabular", type=Path, help="TabularAllSAT executable for singleNurse-all")
    parser.add_argument("--cnf", type=Path, help="new projected CNF file for TabularAllSAT")
    parser.add_argument("--save-schedules", type=Path, help="write all enumerated schedules")
    args = parser.parse_args(argv)
    if (args.task == "sequenceNurse-N") != (args.instance is not None):
        parser.error("use --instance for sequenceNurse-N and --horizon for other tasks")
    if args.horizon is not None and args.horizon <= 0:
        parser.error("--horizon must be positive")
    if args.task.startswith("singleNurse") != (args.class_id is not None):
        parser.error("--class-id is required only for singleNurse tasks")
    if args.class_id and args.method == "ladder-separate":
        parser.error("singleNurse has only one-sided constraints, use ladder")
    if args.task != "singleNurse-all" and (args.tabular or args.cnf or args.save_schedules):
        parser.error("--tabular, --cnf and --save-schedules apply only to singleNurse-all")
    if bool(args.tabular) != bool(args.cnf):
        parser.error("specify --tabular and --cnf together")
    if args.cnf and args.cnf.exists():
        parser.error("--cnf must be a new file")
    return args


def command(args):
    """Translate paper labels to the corresponding solver interface."""
    engine = DIRECT.get(args.method, "ladder")
    card = "totalizer" if args.method == "de-tot" else "seqcounter"
    if args.tabular:
        module = "src.among_nurse_tabular"
        params = [engine, args.horizon, args.class_id, args.tabular, args.cnf, card]
    else:
        if args.class_id:
            module = "src.among_nurse" + ("" if engine == "ladder" else "_" + engine)
            params = [args.horizon, args.class_id, args.task.split("-")[1]]
        else:
            module = "src.sequence_nurse." + engine
            params = ["--instance", args.instance] if args.instance else [args.horizon]
        params.extend(["cadical195", "direct"])
        if engine == "cardenc":
            params.append(card)
    if args.save_schedules:
        params.append(args.save_schedules)
    return module, list(map(str, params))


def main(argv=None):
    args = parse_args(argv)
    module_name, params = command(args)
    solver = import_module(module_name)
    print(f'"method" : "{args.method}"', flush=True)
    if args.method in DIRECT:
        return solver.main(params)
    from src.models import model_for

    return solver.main(params, models=model_for(args.method))


if __name__ == "__main__":
    raise SystemExit(main())
