"""Common public and direct PySAT solver calls."""


def _direct_functions(solver_name: str):
	import pysolvers

	if solver_name == "g421":
		return (
			pysolvers.glucose421_new,
			pysolvers.glucose421_add_cl,
			pysolvers.glucose421_solve,
			pysolvers.glucose421_model,
			pysolvers.glucose421_del,
		)
	if solver_name == "cadical195":
		return (
			pysolvers.cadical195_new,
			pysolvers.cadical195_add_cl,
			pysolvers.cadical195_solve,
			pysolvers.cadical195_model,
			lambda handle: pysolvers.cadical195_del(handle, None),
		)
	if solver_name == "cadical300":
		return (
			pysolvers.cadical300_new,
			pysolvers.cadical300_add_cl,
			pysolvers.cadical300_solve,
			pysolvers.cadical300_model,
			lambda handle: pysolvers.cadical300_del(handle, None),
		)
	if solver_name in ("kissat", "kissat404"):
		return (
			pysolvers.kissat404_new,
			pysolvers.kissat404_add_cl,
			lambda handle, assumptions, main_thread: pysolvers.kissat404_solve(handle, main_thread),
			pysolvers.kissat404_model,
			pysolvers.kissat404_del,
		)
	raise ValueError("unknown direct solver")


def solve_one(
	clauses: list[list[int]],
	schedule_variables: list[int],
	solver_name: str = "g421",
	api: str = "public",
	*,
	measurements: dict | None = None,
) -> list[int] | None:
	"""Return a schedule, optionally recording CaDiCaL195 stats and solve time.

	The dictionary adds one final stats read on the same native handle.
	Solving time covers only solve(), excluding load, model extraction and delete.
	No solver options are changed. Existing calls retain their return contract.
	"""
	if measurements is not None and (solver_name != "cadical195" or api != "direct"):
		raise ValueError("OneSAT measurements require CaDiCaL195/direct")
	if api == "public":
		from pysat.solvers import Solver

		with Solver(
			name=solver_name,
			bootstrap_with=clauses,
		) as solver:
			if not solver.solve():
				return None
			model = solver.get_model()
			return [
				int(model[variable - 1] > 0)
				for variable in schedule_variables
			]

	if api != "direct":
		raise ValueError("api must be 'public' or 'direct'")

	create, add_clause, solve, get_model, delete = _direct_functions(
		solver_name
	)
	handle = create()
	try:
		for clause in clauses:
			add_clause(handle, clause)
		if solver_name == "cadical300":
			import pysolvers

			pysolvers.cadical300_set(handle, "factor", 0)
		if measurements is None:
			satisfiable = solve(handle, [], 1)
		else:
			import time

			started = time.perf_counter()
			satisfiable = solve(handle, [], 1)
			measurements["solving_time_s"] = time.perf_counter() - started
		assignment = None
		if satisfiable:
			model = get_model(handle)
			assignment = [int(model[variable - 1] > 0) for variable in schedule_variables]
		if measurements is not None:
			measurements["solver_accum_stats"] = _final_stats(handle)
		return assignment
	finally:
		delete(handle)


def _final_stats(handle):
	import pysolvers

	stats = pysolvers.cadical195_acc_stats(handle)
	keys = ("conflicts", "decisions", "propagations", "restarts")
	if (not isinstance(stats, dict) or set(stats) != set(keys) or
			any(type(value) is not int or value < 0 for value in stats.values())):
		raise ValueError("Invalid CaDiCaL195 accumulated statistics")
	return dict(stats)


def print_one_measurements(measurements):
	"""Append compact numeric fields to legacy stdout without another import."""
	print(f'"solving_time_s" : {measurements["solving_time_s"]!r}', flush=True)
	stats = measurements["solver_accum_stats"]
	if stats is None:
		print('"accum_stats" : null', flush=True)
		print('"accum_stats_status" : "not_started_empty_clause"', flush=True)
	else:
		print('"accum_stats" : {' + ','.join(f'"{key}":{value}' for key, value in stats.items()) + '}', flush=True)
		print('"accum_stats_status" : "collected"', flush=True)
	for key in ("solve_calls", "blocking_clauses"):
		if key in measurements:
			print(f'"{key}" : {measurements[key]}', flush=True)


def solve_all(
	clauses: list[list[int]],
	schedule_variables: list[int],
	solver_name: str = "g421",
	api: str = "public",
	schedule_path: str | None = None,
	*,
	measurements: dict | None = None,
) -> int:
	"""Count distinct assignments to the schedule variables."""
	if solver_name in ("kissat", "kissat404"):
		raise ValueError("Kissat is non-incremental; projected AllSAT requires another solver")
	if measurements is not None:
		if solver_name != "cadical195" or api != "direct":
			raise ValueError("AllSAT measurements require CaDiCaL195/direct")
		import time

		solving_time_s, calls = 0.0, 0
	if api == "public":
		from pysat.solvers import Solver

		with Solver(
			name=solver_name,
			bootstrap_with=clauses,
		) as solver:
			if schedule_path is None:
				solution_count = 0
				while solver.solve():
					model = solver.get_model()
					schedule = [
						model[variable - 1]
						for variable in schedule_variables
					]
					solution_count += 1
					solver.add_clause([-literal for literal in schedule])
				return solution_count

			with open(schedule_path, "w", encoding="utf-8", newline="\n") as output:
				solution_count = 0
				while solver.solve():
					model = solver.get_model()
					schedule = [
						model[variable - 1]
						for variable in schedule_variables
					]
					output.write(
						"["
						+ ",".join(
							"1" if literal > 0 else "0"
							for literal in schedule
						)
						+ "]\n"
					)
					solution_count += 1
					solver.add_clause([-literal for literal in schedule])
				return solution_count

	if api != "direct":
		raise ValueError("api must be 'public' or 'direct'")

	create, add_clause, solve, get_model, delete = _direct_functions(
		solver_name
	)
	handle = create()
	try:
		for clause in clauses:
			add_clause(handle, clause)
		if solver_name == "cadical300":
			import pysolvers

			pysolvers.cadical300_set(handle, "factor", 0)

		if schedule_path is None:
			solution_count = 0
			while True:
				if measurements is None:
					satisfiable = solve(handle, [], 1)
				else:
					started = time.perf_counter()
					satisfiable = solve(handle, [], 1)
					solving_time_s += time.perf_counter() - started
					calls += 1
				if not satisfiable:
					break
				model = get_model(handle)
				schedule = [
					model[variable - 1]
					for variable in schedule_variables
				]
				solution_count += 1
				add_clause(handle, [-literal for literal in schedule])
			if measurements is not None:
				measurements.update(solving_time_s=solving_time_s, solve_calls=calls,
					blocking_clauses=solution_count, solver_accum_stats=_final_stats(handle))
			return solution_count

		with open(schedule_path, "w", encoding="utf-8", newline="\n") as output:
			solution_count = 0
			while True:
				if measurements is None:
					satisfiable = solve(handle, [], 1)
				else:
					started = time.perf_counter()
					satisfiable = solve(handle, [], 1)
					solving_time_s += time.perf_counter() - started
					calls += 1
				if not satisfiable:
					break
				model = get_model(handle)
				schedule = [
					model[variable - 1]
					for variable in schedule_variables
				]
				output.write(
					"["
					+ ",".join(
						"1" if literal > 0 else "0"
						for literal in schedule
					)
					+ "]\n"
				)
				solution_count += 1
				add_clause(handle, [-literal for literal in schedule])
			if measurements is not None:
				measurements.update(solving_time_s=solving_time_s, solve_calls=calls,
					blocking_clauses=solution_count, solver_accum_stats=_final_stats(handle))
			return solution_count
	finally:
		delete(handle)
