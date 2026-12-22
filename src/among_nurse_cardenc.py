"""Standalone CardEnc decomposition for the amongNurse benchmark."""

from itertools import combinations

from pysat.card import CardEnc, EncType

from .sat_solver import solve_all, solve_one


_CLASS_CONSTRAINTS = {
	1: ((6, 8), (22, 30)),
	2: ((6, 9), (20, 30)),
	3: ((7, 9), (22, 30)),
}

_CARD_ENCODINGS = {
	"seqcounter": EncType.seqcounter,
	"sortnetwrk": EncType.sortnetwrk,
	"cardnetwrk": EncType.cardnetwrk,
	"totalizer": EncType.totalizer,
	"mtotalizer": EncType.mtotalizer,
	"kmtotalizer": EncType.kmtotalizer,
}


def _encode_binomial_range(
	variables: list[int],
	lower_bound: int,
	upper_bound: int,
	clauses: list[list[int]],
) -> None:
	for selected in combinations(
		variables,
		len(variables) - lower_bound + 1,
	):
		clauses.append(list(selected))
	for selected in combinations(variables, upper_bound + 1):
		clauses.append([-variable for variable in selected])


def build_among_nurse_cardenc(
	horizon: int,
	class_id: int,
	card_encoding: str,
) -> tuple[list[int], list[list[int]], int]:
	"""Build a separate CardEnc cardinality constraint for every window."""
	if horizon <= 0:
		raise ValueError("horizon must be positive")
	if class_id not in _CLASS_CONSTRAINTS:
		raise ValueError("class_id must be 1, 2, or 3")
	if card_encoding not in _CARD_ENCODINGS:
		raise ValueError(
			f"card_encoding must be one of {tuple(_CARD_ENCODINGS)}"
		)

	variables = list(range(1, horizon + 1))
	clauses: list[list[int]] = []
	encoding = _CARD_ENCODINGS[card_encoding]

	for start in range(0, horizon - 6, 7):
		_encode_binomial_range(
			variables[start:start + 7], 4, 5, clauses
		)

	(upper_bound, upper_window), (lower_bound, lower_window) = (
		_CLASS_CONSTRAINTS[class_id]
	)
	first_new_variable = horizon + 1

	for start in range(horizon - upper_window + 1):
		window = variables[start:start + upper_window]
		cnf = CardEnc.atmost(
			lits=window,
			bound=upper_bound,
			top_id=first_new_variable - 1,
			encoding=encoding,
		)
		clauses.extend(cnf.clauses)
		first_new_variable = cnf.nv + 1

	for start in range(horizon - lower_window + 1):
		window = variables[start:start + lower_window]
		cnf = CardEnc.atleast(
			lits=window,
			bound=lower_bound,
			top_id=first_new_variable - 1,
			encoding=encoding,
		)
		clauses.extend(cnf.clauses)
		first_new_variable = cnf.nv + 1

	return variables, clauses, first_new_variable


def main(argv: list[str] | None = None) -> int:
	import sys
	import time

	if argv is None:
		argv = sys.argv[1:]
	if len(argv) not in (6, 7):
		raise SystemExit(
			"Usage: python -m src.among_nurse_cardenc "
			"H CLASS {one|all} SOLVER {public|direct} "
			"CARD_ENCODING [SCHEDULE_PATH]"
		)

	horizon = int(argv[0])
	class_id = int(argv[1])
	mode = argv[2]
	solver_name = argv[3]
	api = argv[4]
	card_encoding = argv[5]
	schedule_path = argv[6] if len(argv) == 7 else None
	if mode not in ("one", "all"):
		raise SystemExit("MODE must be 'one' or 'all'")
	if api not in ("public", "direct"):
		raise SystemExit("API must be 'public' or 'direct'")
	if mode != "all" and schedule_path is not None:
		raise SystemExit("SCHEDULE_PATH is only valid in all mode")

	started = time.perf_counter()
	variables, clauses, first_new_variable = build_among_nurse_cardenc(
		horizon, class_id, card_encoding
	)
	if mode == "one":
		schedule = solve_one(clauses, variables, solver_name, api)
		solution_count = int(schedule is not None)
	else:
		schedule = None
		solution_count = solve_all(
			clauses,
			variables,
			solver_name,
			api,
			schedule_path,
		)
	elapsed_ms = (time.perf_counter() - started) * 1000

	print(f'"time_ms" : {elapsed_ms:.3f}')
	print(f'"solns" : {solution_count}')
	print(
		'"schedule" : '
		+ (str(schedule).replace(" ", "") if schedule is not None else "null")
	)
	print(f'"nvars" : {first_new_variable - 1}')
	print(f'"nclauses" : {len(clauses)}')
	return 0


if __name__ == "__main__":
	raise SystemExit(main())
