"""Explicit CLI wiring for new Sequence baselines, without global patching.

No old method or runner imports this file. Method modules supply their own
builders and reuse the unchanged SAT solver/decoder. This is a method CLI,
not a resource-limited batch runner or a statistics collection command.
"""


def run_single_cli(
	argv, *, description, single_builder, single_solver, instance_methods,
):
	"""Use the established H/instance, solver/API and SAT output conventions."""
	import argparse
	import time

	parser = argparse.ArgumentParser(description=description)
	parser.add_argument("--instance", metavar="PATH", help="existing SequenceNurse-N JSON")
	parser.add_argument("--accum-stats", action="store_true", help="final counters and CNF/solve wall times")
	parser.add_argument("arguments", nargs="*", metavar="H/SOLVER/API")
	args = parser.parse_args(argv)
	arguments = args.arguments
	if args.instance is None:
		if len(arguments) not in (1, 2, 3):
			parser.error("provide H [SOLVER [API]], or --instance PATH [SOLVER [API]]")
		try:
			horizon = int(arguments[0])
		except ValueError:
			parser.error("H must be a positive integer")
		if horizon <= 0:
			parser.error("H must be a positive integer")
		arguments = arguments[1:]
	elif len(arguments) > 2:
		parser.error("--instance takes [SOLVER [API]]; H is read from the file")
	solver_name = arguments[0] if arguments else "g421"
	api = arguments[1] if len(arguments) == 2 else "public"
	if solver_name not in ("g421", "cadical195", "cadical300", "kissat", "kissat404"):
		parser.error("SOLVER must be g421, cadical195, cadical300, kissat, or kissat404")
	if solver_name in ("kissat", "kissat404") and args.instance is not None:
		parser.error("Kissat is currently enabled only for Sequence-1")
	if api not in ("public", "direct"):
		parser.error("API must be 'public' or 'direct'")
	if args.accum_stats and (solver_name != "cadical195" or api != "direct"):
		parser.error("--accum-stats requires cadical195/direct")

	started = time.perf_counter()
	if args.instance is None:
		shifts, _, clauses, next_id = single_builder(horizon)
		if args.accum_stats:
			encoding_time_s = time.perf_counter() - started
		solve = single_solver
	else:
		from ..sequence_nurse_n.shift_off_instance import load_sequence_nurse_n_instance_auto

		try:
			instance_builder, solve = instance_methods()
			instance = load_sequence_nurse_n_instance_auto(args.instance)
			if args.accum_stats:
				encoding_started = time.perf_counter()
			shifts, _, clauses, next_id = instance_builder(instance)
			if args.accum_stats:
				encoding_time_s = time.perf_counter() - encoding_started
		except (OSError, ValueError) as error:
			parser.error(str(error))
	# Flush before solve: a solver timeout should not discard CNF totals.
	print(f'"nvars" : {next_id - 1}', flush=True)
	print(f'"nclauses" : {len(clauses)}', flush=True)
	if args.accum_stats:
		print(f'"encoding_time_s" : {encoding_time_s!r}', flush=True)
		measurements = {}
		schedule = solve(clauses, shifts, solver_name, api, measurements=measurements)
	else:
		schedule = solve(clauses, shifts, solver_name, api)
	print(f'"time_ms" : {(time.perf_counter() - started) * 1000:.3f}')
	print(f'"solns" : {int(schedule is not None)}')
	print('"schedule" : ' + (str(schedule).replace(" ", "") if schedule is not None else "null"))
	if args.accum_stats:
		from ..sat_solver import print_one_measurements

		print_one_measurements(measurements)
	return 0
