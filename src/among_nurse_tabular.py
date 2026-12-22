"""Enumerate projected amongNurse schedules with TabularAllSAT."""

from pathlib import Path
import sys
import time

from .tabular_allsat import count_projected_models, write_projected_cnf


def _build(
	method: str,
	horizon: int,
	class_id: int,
	card_encoding: str,
):
	# Import only the selected encoding.  In particular, a Ladder run does
	# not pay the import cost of PBLib or CardEnc.
	if method == "ladder":
		from .among_nurse import build_among_nurse_ladder

		return build_among_nurse_ladder(horizon, class_id)
	if method == "pblib":
		from .among_nurse_pblib import build_among_nurse_pblib

		return build_among_nurse_pblib(horizon, class_id)
	if method == "ladder_shared_widths":
		from .among_nurse_shared_widths import build_among_nurse_shared_widths

		return build_among_nurse_shared_widths(horizon, class_id)
	if method == "cardenc":
		from .among_nurse_cardenc import build_among_nurse_cardenc

		return build_among_nurse_cardenc(
			horizon, class_id, card_encoding
		)
	raise ValueError("method must be 'ladder', 'pblib', 'ladder_shared_widths', or 'cardenc'")


def main(argv: list[str] | None = None, *, models=None) -> int:
	if argv is None:
		argv = sys.argv[1:]
	accum_stats = "--accum-stats" in argv
	if accum_stats:
		argv = [value for value in argv if value != "--accum-stats"]
	if len(argv) not in (6, 7):
		raise SystemExit(
			"Usage: python -m src.among_nurse_tabular "
			"METHOD H CLASS SOLVER_BIN CNF_PATH CARD_ENCODING "
			"[SCHEDULE_PATH] [--accum-stats]"
		)

	method = argv[0]
	horizon = int(argv[1])
	class_id = int(argv[2])
	solver_binary = Path(argv[3]).resolve()
	cnf_path = Path(argv[4]).resolve()
	card_encoding = argv[5]
	schedule_path = Path(argv[6]).resolve() if len(argv) == 7 else None
	if not solver_binary.is_file():
		raise SystemExit(f"TabularAllSAT binary not found: {solver_binary}")

	started = time.perf_counter()
	if models is not None:
		variables, clauses, first_new_variable = models.build_among(horizon, class_id)
	else:
		variables, clauses, first_new_variable = _build(method, horizon, class_id, card_encoding)
	if accum_stats:
		encoding_time_s = time.perf_counter() - started
		print(f'"encoding_time_s" : {encoding_time_s!r}', flush=True)
		print(f'"nvars" : {first_new_variable - 1}', flush=True)
		print(f'"nclauses" : {len(clauses)}', flush=True)
	if variables != list(range(1, horizon + 1)):
		raise RuntimeError("unexpected schedule-variable mapping")

	cnf_started = time.perf_counter()
	write_projected_cnf(
		cnf_path,
		clauses,
		first_new_variable - 1,
		variables,
	)
	cnf_write_s = time.perf_counter() - cnf_started
	result = count_projected_models(
		solver_binary,
		cnf_path,
		len(variables),
		schedule_path,
		**({"metrics_path": cnf_path.parent / "native_metrics.jsonl"} if accum_stats else {}),
	)
	elapsed_ms = (time.perf_counter() - started) * 1000

	print(f'"time_ms" : {elapsed_ms:.3f}')
	print(f'"solns" : {result["solutions"]}')
	print('"schedule" : null')
	if not accum_stats:
		print(f'"nvars" : {first_new_variable - 1}')
		print(f'"nclauses" : {len(clauses)}')
	print(f'"cnf_write_ms" : {cnf_write_s * 1000:.3f}')
	print(f'"solver_wall_ms" : {result["solver_wall_s"] * 1000:.3f}')
	print(f'"model_lines" : {result["model_lines"]}')
	print(f'"solver_exit_code" : {result["solver_exit_code"]}')
	print('"enumeration_complete" : true')
	return 0


if __name__ == "__main__":
	raise SystemExit(main())
