"""Standalone Ladder encoding for sequenceNurse.

Based on ladder_among.py at Git commit 2256bfe, with signed-input validation.

Inputs are nonzero signed SAT literals over distinct variables. Auxiliary
variable IDs must be greater than every absolute input literal ID.
"""


__all__ = [
	"encode_sequence_at_most",
	"encode_sequence_at_least",
	"encode_sequence_range",
]


class _VariablePool:
	"""Allocate consecutive auxiliary variables."""

	def __init__(self, first_auxiliary: int):
		# Smallest variable ID that has not been allocated yet.
		self._next = first_auxiliary

	def new(self) -> int:
		variable = self._next
		self._next += 1
		return variable

	def first_new_var(self) -> int:
		return self._next

	def current_used_var(self) -> int:
		return self._next - 1


class _CounterVariables:
	"""Map input literals x_i and the counter variables r[i][j]."""

	def __init__(self, variables: list[int], bound: int, pool: _VariablePool):
		self._variables = variables
		self._n = len(variables)
		self._bound = bound
		self._r: list[list[int]] = []

		for i in range(1, self._n + 1):
			if i == 1:
				# The old encoding identifies r[1][1] with x[1].
				self._r.append([variables[0]])
				continue

			row = []
			for _ in range(1, min(i, bound) + 1):
				row.append(pool.new())
			self._r.append(row)

	def x(self, i: int) -> int:
		return self._variables[i - 1]

	def not_x(self, i: int) -> int:
		return -self.x(i)

	def r(self, i: int, j: int) -> int:
		return self._r[i - 1][j - 1]

	def not_r(self, i: int, j: int) -> int:
		return -self.r(i, j)

	def get_n(self) -> int:
		return self._n

	def get_bound(self) -> int:
		return self._bound

	def at_most_literal(self, prefix_length: int, bound: int) -> list[int]:
		if prefix_length <= bound:
			return []
		return [self.not_r(prefix_length, bound + 1)]

	def at_least_literal(self, prefix_length: int, bound: int) -> list[int]:
		if prefix_length < bound:
			return []
		return [self.r(prefix_length, bound)]


class _SequentialCounter:
	"""Build one sequential counter without applying a cardinality bound."""

	def __init__(self, full: bool = False):
		self._full = full
		self.counter_variables: _CounterVariables | None = None

	def _encode_xi_to_ri1(self, clauses: list[list[int]]) -> None:
		g = self.counter_variables
		for i in range(2, g.get_n() + 1):
			clauses.append([g.not_x(i), g.r(i, 1)])

	def _encode_copy_column(self, clauses: list[list[int]]) -> None:
		g = self.counter_variables
		for i in range(2, g.get_n() + 1):
			for j in range(1, min(i - 1, g.get_bound()) + 1):
				clauses.append([g.not_r(i - 1, j), g.r(i, j)])

	def _encode_count_one(self, clauses: list[list[int]]) -> None:
		g = self.counter_variables
		for i in range(2, g.get_n() + 1):
			for j in range(2, min(i, g.get_bound()) + 1):
				clauses.append([
					g.not_x(i),
					g.not_r(i - 1, j - 1),
					g.r(i, j),
				])

	def _encode_count_zero(self, clauses: list[list[int]]) -> None:
		g = self.counter_variables
		for i in range(2, g.get_n() + 1):
			for j in range(1, min(i - 1, g.get_bound()) + 1):
				clauses.append([
					g.x(i),
					g.r(i - 1, j),
					g.not_r(i, j),
				])

	def _encode_not_xi_to_not_rii(self, clauses: list[list[int]]) -> None:
		g = self.counter_variables
		for i in range(2, min(g.get_bound(), g.get_n()) + 1):
			clauses.append([g.x(i), g.not_r(i, i)])

	def _encode_advance_zero(self, clauses: list[list[int]]) -> None:
		g = self.counter_variables
		for i in range(2, g.get_n() + 1):
			for j in range(2, min(i, g.get_bound()) + 1):
				clauses.append([g.r(i - 1, j - 1), g.not_r(i, j)])

	def build(
		self,
		variables: list[int],
		bound: int,
		pool: _VariablePool,
		clauses: list[list[int]],
	) -> None:
		self.counter_variables = _CounterVariables(variables, bound, pool)
		self._encode_xi_to_ri1(clauses)
		self._encode_copy_column(clauses)
		self._encode_count_one(clauses)
		self._encode_count_zero(clauses)
		self._encode_not_xi_to_not_rii(clauses)
		self._encode_advance_zero(clauses)

	# IMPORTANT: Keep build() and require_*() consistent.
	# - After build(block, ...), use require_at_most() / require_at_least().
	# - After build(block[:-1], ...), use the *_with_tail() variants with
	#   block[-1].  Calling the ordinary variants in this case would constrain
	#   only block[:-1], not the complete block.
	def require_at_most(
		self,
		clauses: list[list[int]],
	) -> None:
		"""Require the inputs represented by the full counter to be at most U."""
		g = self.counter_variables
		upper_bound = g.get_bound()

		if g.get_n() < upper_bound:
			return

		# Forbid the (upper_bound + 1)-th true input inside the counter.
		for i in range(upper_bound + 1, g.get_n() + 1):
			clauses.append([
				g.not_x(i),
				g.not_r(i - 1, upper_bound),
			])

	def require_at_most_with_tail(
		self,
		following_literal: int,
		clauses: list[list[int]],
	) -> None:
		"""Require the counter inputs plus one following literal to be at most U."""
		g = self.counter_variables
		upper_bound = g.get_bound()

		self.require_at_most(clauses)
		if g.get_n() < upper_bound:
			return

		# If the tail is true, the counter prefix may contain at most U-1.
		clauses.append([
			-following_literal,
			g.not_r(g.get_n(), upper_bound),
		])

	def require_at_least(
		self,
		bound: int,
		clauses: list[list[int]],
	) -> None:
		"""Require at least ``bound`` true inputs in the built counter."""
		g = self.counter_variables
		clauses.append([g.r(g.get_n(), bound)])

	def require_at_least_with_tail(
		self,
		bound: int,
		following_literal: int,
		clauses: list[list[int]],
	) -> None:
		"""Require at least ``bound`` true inputs after appending one tail literal."""
		g = self.counter_variables

		# r[n][bound] OR (tail AND r[n][bound - 1])
		clauses.append([
			g.r(g.get_n(), bound),
			following_literal,
		])
		if bound > 1:
			clauses.append([g.r(g.get_n(), bound - 1)])


# ============================================================
# Ladder blocks
# ============================================================

class _Block:
	"""Hold the prefix and suffix counters associated with one Ladder block."""

	__slots__ = ("variables", "prefix", "suffix")

	def __init__(self, variables: list[int]):
		# Variables belonging to this disjoint block, in their original order.
		self.variables = variables

		# Forward counter: x[first], x[first + 1], ...
		self.prefix: _SequentialCounter | None = None

		# Reverse counter: x[last], x[last - 1], ...
		self.suffix: _SequentialCounter | None = None


def _build_at_most_blocks(
	variables: list[int],
	window_size: int,
	upper_bound: int,
	pool: _VariablePool,
	clauses: list[list[int]],
) -> list[_Block]:
	blocks = []
	for start in range(0, len(variables), window_size):
		blocks.append(_Block(variables[start:start + window_size]))

	for block_number, block in enumerate(blocks):
		is_first = block_number == 0
		is_last = block_number == len(blocks) - 1

		if is_first:
			ordered_variables = block.variables[::-1]
			block.suffix = _SequentialCounter()
			block.suffix.build(
				ordered_variables[:-1], upper_bound, pool, clauses
			)
			block.suffix.require_at_most_with_tail(
				ordered_variables[-1], clauses
			)
		elif is_last:
			block.prefix = _SequentialCounter()
			if len(block.variables) == window_size:
				block.prefix.build(
					block.variables[:-1], upper_bound, pool, clauses
				)
				block.prefix.require_at_most_with_tail(
					block.variables[-1], clauses
				)
			else:
				block.prefix.build(
					block.variables, upper_bound, pool, clauses
				)
				block.prefix.require_at_most(clauses)
		else:
			block.prefix = _SequentialCounter()
			block.prefix.build(
				block.variables[:-1], upper_bound, pool, clauses
			)
			block.prefix.require_at_most(clauses)

			ordered_variables = block.variables[::-1]
			block.suffix = _SequentialCounter()
			block.suffix.build(
				ordered_variables[:-1], upper_bound, pool, clauses
			)
			block.suffix.require_at_most_with_tail(
				ordered_variables[-1], clauses
			)

	return blocks


def _build_at_least_blocks(
	variables: list[int],
	window_size: int,
	lower_bound: int,
	pool: _VariablePool,
	clauses: list[list[int]],
) -> list[_Block]:
	blocks = []
	for start in range(0, len(variables), window_size):
		blocks.append(_Block(variables[start:start + window_size]))

	for block_number, block in enumerate(blocks):
		is_first = block_number == 0
		is_last = block_number == len(blocks) - 1

		if is_first:
			block.suffix = _SequentialCounter()
			block.suffix.build(
				block.variables[::-1], lower_bound, pool, clauses
			)
			if len(block.variables) == window_size:
				block.suffix.require_at_least(lower_bound, clauses)
		elif is_last:
			block.prefix = _SequentialCounter()
			block.prefix.build(
				block.variables, lower_bound, pool, clauses
			)
			if len(block.variables) == window_size:
				block.prefix.require_at_least(lower_bound, clauses)
		else:
			block.prefix = _SequentialCounter()
			block.prefix.build(
				block.variables[:-1], lower_bound, pool, clauses
			)

			block.suffix = _SequentialCounter()
			block.suffix.build(
				block.variables[::-1], lower_bound, pool, clauses
			)
			block.suffix.require_at_least(lower_bound, clauses)

	return blocks


def _build_range_blocks(
	variables: list[int],
	window_size: int,
	lower_bound: int,
	upper_bound: int,
	pool: _VariablePool,
	clauses: list[list[int]],
) -> list[_Block]:
	blocks = []
	for start in range(0, len(variables), window_size):
		blocks.append(_Block(variables[start:start + window_size]))

	for block_number, block in enumerate(blocks):
		is_first = block_number == 0
		is_last = block_number == len(blocks) - 1

		if is_first:
			block.suffix = _SequentialCounter()
			block.suffix.build(
				block.variables[::-1], upper_bound, pool, clauses
			)
			if len(block.variables) == window_size:
				block.suffix.require_at_most(clauses)
				block.suffix.require_at_least(lower_bound, clauses)
		elif is_last:
			block.prefix = _SequentialCounter()
			block.prefix.build(
				block.variables, upper_bound, pool, clauses
			)
			block.prefix.require_at_most(clauses)
			if len(block.variables) == window_size:
				block.prefix.require_at_least(lower_bound, clauses)
		else:
			block.prefix = _SequentialCounter()
			block.prefix.build(
				block.variables[:-1], upper_bound, pool, clauses
			)

			block.suffix = _SequentialCounter()
			block.suffix.build(
				block.variables[::-1], upper_bound, pool, clauses
			)
			block.suffix.require_at_most(clauses)
			block.suffix.require_at_least(lower_bound, clauses)

	return blocks


# ============================================================
# Glue adjacent blocks
# ============================================================

def _glue_at_most(
	left_block: _Block,
	right_block: _Block,
	window_size: int,
	upper_bound: int,
	clauses: list[list[int]],
) -> None:
	"""Add upper-bound clauses for windows crossing one block boundary."""
	if left_block.suffix is None or right_block.prefix is None:
		raise RuntimeError("adjacent blocks do not have the counters needed for glue")

	left = left_block.suffix.counter_variables
	if left is None:
		raise RuntimeError("left suffix counter has not been built")

	right = right_block.prefix.counter_variables
	if right is None:
		raise RuntimeError("right prefix counter has not been built")

	max_right_length = min(window_size - 1, len(right_block.variables))
	for right_length in range(1, max_right_length + 1):
		left_length = window_size - right_length

		# Forbid every pair of partial counts whose sum is U + 1.
		for left_required in range(1, upper_bound + 1):
			right_required = upper_bound - left_required + 1
			left_literal = left.at_most_literal(
				left_length, left_required - 1
			)
			right_literal = right.at_most_literal(
				right_length, right_required - 1
			)

			# An empty at-most literal means that side is always within
			# the requested bound, so this disjunction is a tautology.
			if left_literal and right_literal:
				clauses.append(left_literal + right_literal)


def _glue_at_least(
	left_block: _Block,
	right_block: _Block,
	window_size: int,
	lower_bound: int,
	clauses: list[list[int]],
) -> None:
	"""Add lower-bound clauses for windows crossing one block boundary."""
	if left_block.suffix is None or right_block.prefix is None:
		raise RuntimeError("adjacent blocks do not have the counters needed for glue")

	left = left_block.suffix.counter_variables
	if left is None:
		raise RuntimeError("left suffix counter has not been built")

	right = right_block.prefix.counter_variables
	if right is None:
		raise RuntimeError("right prefix counter has not been built")

	max_right_length = min(window_size - 1, len(right_block.variables))
	for right_length in range(1, max_right_length + 1):
		left_length = window_size - right_length
		only_left = None
		only_right = None
		both_left_right = []

		# If the left part has fewer than j true variables, the right
		# part must contain at least L - j + 1 true variables.
		for left_required in range(1, lower_bound + 1):
			right_required = lower_bound - left_required + 1
			left_literal = left.at_least_literal(
				left_length, left_required
			)
			right_literal = right.at_least_literal(
				right_length, right_required
			)

			if left_literal and right_literal:
				both_left_right.append(left_literal + right_literal)
			elif left_literal:
				# Later left-only units require a larger count and imply
				# all earlier left-only units, so retain only the last one.
				only_left = left_literal
			elif right_literal:
				# The first right-only unit has the largest required count
				# and implies all later right-only units.
				if only_right is None:
					only_right = right_literal
			else:
				raise RuntimeError("lower bound exceeds the crossing-window size")

		if only_left is not None:
			clauses.append(only_left)
		clauses.extend(both_left_right)
		if only_right is not None:
			clauses.append(only_right)


# ============================================================
# Public API
# ============================================================

def encode_sequence_at_most(
	variables: list[int],
	window_size: int,
	upper_bound: int,
	first_auxiliary: int,
	clauses: list[list[int]],
) -> int:
	"""Encode sum(window) <= upper_bound for every full sliding window."""
	if window_size <= 0:
		raise ValueError("window_size must be positive")
	if any(variable == 0 for variable in variables):
		raise ValueError("variables must contain nonzero SAT literals")
	if len({abs(variable) for variable in variables}) != len(variables):
		raise ValueError("variables must not contain duplicate SAT variable IDs")
	if first_auxiliary <= max((abs(variable) for variable in variables), default=0):
		raise ValueError("first_auxiliary must be greater than every input variable")

	# There is no full window, so the Sequence constraint is vacuously true.
	if len(variables) < window_size:
		return first_auxiliary

	if upper_bound < 0:
		clauses.append([])
		return first_auxiliary
	if upper_bound >= window_size:
		return first_auxiliary
	if upper_bound == 0:
		clauses.extend([[-variable] for variable in variables])
		return first_auxiliary

	pool = _VariablePool(first_auxiliary)
	blocks = _build_at_most_blocks(
		variables, window_size, upper_bound, pool, clauses
	)
	for block_number in range(len(blocks) - 1):
		_glue_at_most(
			blocks[block_number],
			blocks[block_number + 1],
			window_size,
			upper_bound,
			clauses,
		)

	return pool.first_new_var()


def encode_sequence_at_least(
	variables: list[int],
	window_size: int,
	lower_bound: int,
	first_auxiliary: int,
	clauses: list[list[int]],
) -> int:
	"""Encode sum(window) >= lower_bound for every full sliding window."""
	if window_size <= 0:
		raise ValueError("window_size must be positive")
	if any(variable == 0 for variable in variables):
		raise ValueError("variables must contain nonzero SAT literals")
	if len({abs(variable) for variable in variables}) != len(variables):
		raise ValueError("variables must not contain duplicate SAT variable IDs")
	if first_auxiliary <= max((abs(variable) for variable in variables), default=0):
		raise ValueError("first_auxiliary must be greater than every input variable")

	# There is no full window, so the Sequence constraint is vacuously true.
	if len(variables) < window_size:
		return first_auxiliary

	if lower_bound <= 0:
		return first_auxiliary
	if lower_bound > window_size:
		clauses.append([])
		return first_auxiliary
	if lower_bound == window_size:
		clauses.extend([[variable] for variable in variables])
		return first_auxiliary

	pool = _VariablePool(first_auxiliary)
	blocks = _build_at_least_blocks(
		variables, window_size, lower_bound, pool, clauses
	)
	for block_number in range(len(blocks) - 1):
		_glue_at_least(
			blocks[block_number],
			blocks[block_number + 1],
			window_size,
			lower_bound,
			clauses,
		)

	return pool.first_new_var()


def encode_sequence_range(
	variables: list[int],
	window_size: int,
	lower_bound: int,
	upper_bound: int,
	first_auxiliary: int,
	clauses: list[list[int]],
) -> int:
	"""Encode lower_bound <= sum(window) <= upper_bound using shared counters."""
	if window_size <= 0:
		raise ValueError("window_size must be positive")
	if any(variable == 0 for variable in variables):
		raise ValueError("variables must contain nonzero SAT literals")
	if len({abs(variable) for variable in variables}) != len(variables):
		raise ValueError("variables must not contain duplicate SAT variable IDs")
	if first_auxiliary <= max((abs(variable) for variable in variables), default=0):
		raise ValueError("first_auxiliary must be greater than every input variable")

	# There is no full window, so the Sequence constraint is vacuously true.
	if len(variables) < window_size:
		return first_auxiliary

	if lower_bound > upper_bound or upper_bound < 0 or lower_bound > window_size:
		clauses.append([])
		return first_auxiliary

	# Reduce boundary cases to the only nontrivial side.
	if lower_bound <= 0:
		return encode_sequence_at_most(
			variables,
			window_size,
			upper_bound,
			first_auxiliary,
			clauses,
		)
	if upper_bound >= window_size:
		return encode_sequence_at_least(
			variables,
			window_size,
			lower_bound,
			first_auxiliary,
			clauses,
		)

	pool = _VariablePool(first_auxiliary)
	blocks = _build_range_blocks(
		variables,
		window_size,
		lower_bound,
		upper_bound,
		pool,
		clauses,
	)
	for block_number in range(len(blocks) - 1):
		left_block = blocks[block_number]
		right_block = blocks[block_number + 1]
		_glue_at_most(
			left_block,
			right_block,
			window_size,
			upper_bound,
			clauses,
		)
		_glue_at_least(
			left_block,
			right_block,
			window_size,
			lower_bound,
			clauses,
		)

	return pool.first_new_var()
