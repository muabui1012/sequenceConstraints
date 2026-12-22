"""Nurse rostering CNF builders for the counter-based SAT encodings."""

from dataclasses import dataclass

from .encoding import ladder, ladder_separate, sequence_prefix
from .encoding.artigues import Encoder
from .encoding.ladder_cross import build_shared_ladder


@dataclass(frozen=True)
class NurseModels:
    encoding: object
    cross: bool = False

    def build_among(self, horizon, class_id):
        """Binary schedules for singleNurse-one and singleNurse-all."""
        from .among_nurse import _CLASS_CONSTRAINTS, _encode_binomial_range

        if type(horizon) is not int or horizon <= 0:
            raise ValueError("horizon must be a positive integer")
        if type(class_id) is not int or class_id not in _CLASS_CONSTRAINTS:
            raise ValueError("class_id must be 1, 2 or 3")
        xs = list(range(1, horizon + 1))
        clauses = []
        for start in range(0, horizon - 6, 7):
            _encode_binomial_range(xs[start:start + 7], 4, 5, clauses)

        (upper, short), (lower, long) = _CLASS_CONSTRAINTS[class_id]
        if self.cross:
            bank = build_shared_ladder(
                xs, long, kind="alk", lower_bound=lower, first_auxiliary=horizon + 1,
                clauses=clauses, collect_statistics=False, name=f"sequence.ALK_{long}_{lower}",
            )
            bank.add_sequence(short, kind="amk", upper_bound=upper,
                              name=f"sequence.AMK_{short}_{upper}")
            return xs, clauses, bank.next_id

        next_id = self.encoding.encode_sequence_at_most(xs, short, upper, horizon + 1, clauses)
        next_id = self.encoding.encode_sequence_at_least(xs, long, lower, next_id, clauses)
        return xs, clauses, next_id

    def append_sequences(self, shifts, en, next_id, clauses, *, statistics=None, nurse=1):
        """Append the rules for one nurse using the shared ID space of the model."""
        from .sequence_nurse import ladder as base

        if statistics is not None:
            raise ValueError("The released configurations disable counter statistics")
        off, night, evening = ([day[j] for day in shifts] for j in (3, 2, 1))
        base._encode_work_at_most_six_per_seven_days(off, clauses)
        base._encode_night_at_most_one_per_two_days(night, clauses)

        # The two off-day constraints use the same ordered variables.
        if self.cross:
            local = []
            bank = build_shared_ladder(
                off, 28, kind="amk", upper_bound=8, first_auxiliary=next_id,
                clauses=local, collect_statistics=False, name="O.AMK_28_8",
            )
            bank.add_sequence(14, kind="alk", lower_bound=4, name="O.ALK_14_4")
            clauses.extend(local)
            next_id = bank.next_id
        else:
            next_id = self.encoding.encode_sequence_at_least(off, 14, 4, next_id, clauses)

        for xs, width, low, high in ((evening, 14, 4, 8), (night, 14, 1, 4), (en, 7, 2, 4)):
            next_id = self.encoding.encode_sequence_range(xs, width, low, high, next_id, clauses)
        if not self.cross:
            next_id = self.encoding.encode_sequence_at_most(off, 28, 8, next_id, clauses)
        return next_id

    def build_single(self, horizon):
        from .sequence_nurse.ladder import _build_base_cnf

        shifts, en, clauses, next_id = _build_base_cnf(horizon)
        next_id = self.append_sequences(shifts, en, next_id, clauses)
        return shifts, en, clauses, next_id

    def build_multi(self, instance):
        from .sequence_nurse_n.baseline_model import build_instance

        return build_instance(instance, append_sequences=self.append_sequences)


def model_for(method):
    if method in ("artigues-sat2", "artigues-sat3"):
        return NurseModels(Encoder(local_counters=method == "artigues-sat3"))
    return {
        "ladder": NurseModels(ladder),
        "ladder-cross": NurseModels(ladder, cross=True),
        "ladder-separate": NurseModels(ladder_separate),
        "global-prefix": NurseModels(sequence_prefix),
    }[method]
