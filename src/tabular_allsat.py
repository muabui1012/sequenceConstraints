"""Projected-DIMACS support for the pinned TabularAllSAT solver."""

from pathlib import Path
import subprocess
import time


def write_projected_cnf(
	path: Path,
	clauses: list[list[int]],
	n_variables: int,
	projection: list[int],
) -> None:
	"""Write the projected DIMACS dialect expected by TabularAllSAT."""
	if any(variable <= 0 or variable > n_variables for variable in projection):
		raise ValueError("projection contains an invalid variable")

	with path.open("w", encoding="ascii", newline="\n") as stream:
		stream.write(
			f"p cnf {n_variables} {len(clauses)} {len(projection)}\n"
		)
		# TabularAllSAT requires no trailing zero on this line.
		stream.write("c p show " + " ".join(map(str, projection)) + "\n")
		for clause in clauses:
			stream.write(" ".join(map(str, clause)) + " 0\n")


def count_projected_models(
	solver_binary: Path,
	cnf_path: Path,
	n_projected: int,
	schedule_path: Path | None = None,
	*,
	strict_projection: bool = False,
	metrics_path: Path | None = None,
) -> dict[str, int | float | bool]:
	"""Run TabularAllSAT and count its streamed projected models.

	Count-only defaults to the historical token-count check. Opt into exact
	literal-ID validation with strict_projection=True. Saved schedules always
	validate literal IDs, as they did before instrumentation was introduced.
	The separate instrumentation worker always validates IDs in its own parser.
	"""
	command = [str(solver_binary), "-q", "--enum_total", str(cnf_path)]
	model_lines = 0
	reported_count = None
	waiting_for_count = False
	options = {}
	if metrics_path is not None:
		import os

		metrics_path = Path(metrics_path).resolve()
		if metrics_path.exists() or metrics_path.is_symlink():
			raise FileExistsError(f"refusing to overwrite native metrics: {metrics_path}")
		options["env"] = dict(os.environ, SEQUENCE_TABULAR_METRICS=str(metrics_path))
	started = time.perf_counter()

	# stderr is inherited by this method process.  The outer experiment
	# runner already redirects it to the per-run stderr log.
	process = subprocess.Popen(
		command,
		stdout=subprocess.PIPE,
		text=True,
		bufsize=1,
		**options,
	)
	try:
		assert process.stdout is not None
		if schedule_path is None:
			for raw_line in process.stdout:
				line = raw_line.strip()
				if not line:
					continue
				if waiting_for_count:
					reported_count = int(line)
					waiting_for_count = False
				elif line == "s MODEL COUNT":
					waiting_for_count = True
				else:
					if strict_projection:
						literals = [int(value) for value in line.split()]
						valid_projection = len(literals) == n_projected and {
							abs(literal) for literal in literals
						} == set(range(1, n_projected + 1))
					else:
						valid_projection = len(line.split()) == n_projected
					if not valid_projection:
						raise RuntimeError(
							"TabularAllSAT returned a non-projected model line"
						)
					model_lines += 1
		else:
			with schedule_path.open(
				"w", encoding="utf-8", newline="\n"
			) as output:
				for raw_line in process.stdout:
					line = raw_line.strip()
					if not line:
						continue
					if waiting_for_count:
						reported_count = int(line)
						waiting_for_count = False
					elif line == "s MODEL COUNT":
						waiting_for_count = True
					else:
						literals = [int(value) for value in line.split()]
						variables = {abs(literal) for literal in literals}
						if len(literals) != n_projected or variables != set(
							range(1, n_projected + 1)
						):
							raise RuntimeError(
								"TabularAllSAT returned a non-projected model line"
							)
						schedule = [0] * n_projected
						for literal in literals:
							schedule[abs(literal) - 1] = int(literal > 0)
						output.write(
							"["
							+ ",".join(
								str(value) for value in schedule
							)
							+ "]\n"
						)
						model_lines += 1
		return_code = process.wait()
	except BaseException:
		process.kill()
		process.wait()
		raise
	finally:
		if process.stdout is not None:
			process.stdout.close()

	elapsed_s = time.perf_counter() - started
	complete = (
		return_code == 20
		and not waiting_for_count
		and reported_count is not None
		and reported_count == model_lines
	)
	if not complete:
		raise RuntimeError(
			"TabularAllSAT enumeration incomplete: "
			f"exit={return_code}, reported={reported_count}, "
			f"model_lines={model_lines}"
		)

	return {
		"solutions": reported_count,
		"model_lines": model_lines,
		"solver_exit_code": return_code,
		"solver_wall_s": elapsed_s,
		"enumeration_complete": True,
	}
