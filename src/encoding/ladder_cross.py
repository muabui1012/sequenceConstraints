"""Ladder-Cross reuses the longest window’s counters for narrower windows."""

from src.encoding import ladder_sequence_shared_widths as original

__all__ = ["LadderCross", "build_shared_ladder"]


class LadderCross(original.SharedLadder):
    def __init__(self, variables, window_size, *, kind, first_auxiliary, clauses,
                 lower_bound=None, upper_bound=None, collect_statistics=False,
                 name="host"):
        super().__init__(variables, window_size, kind=kind,
            first_auxiliary=first_auxiliary, clauses=clauses,
            lower_bound=lower_bound, upper_bound=upper_bound,
            collect_statistics=collect_statistics, name=name)
        extra = self._append_host_postings(kind, lower_bound, upper_bound)
        if extra:
            # Re-account the one host span, including its new clauses, before
            # any add_sequence() call. The original collector recomputes used
            # IDs; no allocation or external/global state is modified.
            host = self._history.pop()
            components = dict(host.components)
            components.update(extra)
            self._record(host.name, host.kind, host.window_size,
                host.lower_bound, host.upper_bound, True, host.status,
                host.start_clause, host.first_auxiliary, host.inside_windows,
                host.cross_windows, components)

    def _append_host_postings(self, kind, lower, upper):
        mode, lower, upper = original._normalise(
            kind, self.window_size, lower, upper, len(self.variables))
        if (mode in ("true", "false") or mode == "amk" and upper == 0
                or mode == "alk" and lower == self.window_size):
            return {}
        counts = {}
        for block in self._blocks[1:-1]:
            width = len(block.inputs)
            counter = block.prefix.old
            if width != self.window_size or counter is None or counter.get_n() != width - 1:
                raise RuntimeError("Expected the original middle-block prefix counter")
            # Use actual old cells, NOT threshold(), which may simplify a
            # bound to TRUE by relying on the host whose redundant posting
            # we are adding. Never allocate or deepen any counter here.
            if mode in ("alk", "among"):
                self._clauses.append([counter.r(width - 1, lower), block.inputs[-1]])
                count = 1
                if lower > 1:
                    self._clauses.append([counter.r(width - 1, lower - 1)])
                    count += 1
                key = "host.redundant_alk_prefix_tail"
                counts[key] = counts.get(key, 0) + count
            if mode in ("amk", "among"):
                self._clauses.append([-block.inputs[-1], -counter.r(width - 1, upper)])
                key = "host.redundant_amk_tail"
                counts[key] = counts.get(key, 0) + 1
        return counts

    def report(self):
        return {**super().report(), "method": "ladder_cross",
            "posting_policy": "additional bound clauses on the longest window only",
            "query_encoding_unchanged": True}


def build_shared_ladder(variables, window_size, *, kind, first_auxiliary, clauses,
                        lower_bound=None, upper_bound=None,
                        collect_statistics=False, name="host"):
    """Create the shared counters and post the redundant host bounds."""
    return LadderCross(variables, window_size, kind=kind,
        first_auxiliary=first_auxiliary, clauses=clauses,
        lower_bound=lower_bound, upper_bound=upper_bound,
        collect_statistics=collect_statistics, name=name)
