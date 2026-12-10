"""Independent bitmask candidate for the exhaustive minimum-path oracle."""
import itertools

from .mds import Logic


def brute_force(lg, want, max_unknown=10):
    """Match mds.brute_force while using bit masks for completion lookup."""
    unknowns = lg.unknowns()
    if len(unknowns) > max_unknown:
        return None
    literals = [{"T": 0, "F": 0} for _ in unknowns]
    feasible = wanted = 0
    for index, values in enumerate(itertools.product("TF", repeat=len(unknowns))):
        assignment = dict(zip(unknowns, values))
        if not lg.consistent(assignment):
            continue
        bit = 1 << index
        feasible |= bit
        if lg.eval(assign=assignment) == want:
            wanted |= bit
        for masks, value in zip(literals, values):
            masks[value] |= bit
    sufficient = []
    for values in itertools.product("TF-", repeat=len(unknowns)):
        partial = {name: value for name, value in zip(unknowns, values) if value != "-"}
        if not lg.consistent(partial):
            continue
        completions = feasible
        for masks, value in zip(literals, values):
            if value != "-":
                completions &= masks[value]
        if completions and not (completions & ~wanted):
            sufficient.append(partial)
    return Logic._minimal(sufficient)
