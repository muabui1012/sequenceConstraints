"""CardEnc cardinality helpers for sequenceNurse-N; no model or solving."""

from pysat.card import CardEnc, EncType


__all__ = ["encode_at_least_k"]


_CARD_ENCODINGS = {
	"seqcounter": EncType.seqcounter,
	"sortnetwrk": EncType.sortnetwrk,
	"cardnetwrk": EncType.cardnetwrk,
	"totalizer": EncType.totalizer,
	"mtotalizer": EncType.mtotalizer,
	"kmtotalizer": EncType.kmtotalizer,
}


def encode_at_least_k(
	lits: list[int],
	k: int,
	first_new_variable: int,
	clauses: list[list[int]],
	*,
	card_encoding: str = "seqcounter",
) -> int:
	"""Append sum(lits)>=k with CardEnc and return the next free variable ID.

	Literals must be nonzero integers over distinct variables. The supplied
	next ID must exceed all input IDs and reserve any variables already used
	by the caller. Existing clauses and literal order are preserved.
	The default seqcounter is the current proposed-method demand choice;
	card_encoding can be set separately from the Sequence encoding.
	"""
	if card_encoding not in _CARD_ENCODINGS:
		raise ValueError(f"card_encoding must be one of {tuple(_CARD_ENCODINGS)}")
	if type(k) is not int:
		raise ValueError("k must be an integer")
	if any(type(lit) is not int or lit == 0 for lit in lits):
		raise ValueError("lits must contain nonzero integer SAT literals")
	if len({abs(lit) for lit in lits}) != len(lits):
		raise ValueError("lits must not repeat SAT variable IDs")
	if type(first_new_variable) is not int or first_new_variable <= max((abs(lit) for lit in lits), default=0):
		raise ValueError("first_new_variable must exceed every input variable ID")
	if k <= 0:
		return first_new_variable
	if k > len(lits):
		clauses.append([])
		return first_new_variable

	cnf = CardEnc.atleast(
		lits=lits, bound=k, top_id=first_new_variable - 1,
		encoding=_CARD_ENCODINGS[card_encoding],
	)
	clauses.extend(cnf.clauses)
	return max(first_new_variable, cnf.nv + 1)
