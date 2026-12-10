"""Independent cached exact-sufficiency candidate; does not patch the engine."""
import copy
import itertools
import weakref

_CACHE = weakref.WeakKeyDictionary()


def sufficient(lg, partial, want, reference=None):
    """Match Logic.sufficient, falling back when the candidate does not apply."""
    fallback = reference if reference is not None else lg.sufficient
    unknowns = lg.unknowns()
    if (len(unknowns) > lg.SEM_MAX or len(unknowns) > 14
            or not set(partial).issubset(unknowns)
            or any(value not in ("T", "F") for value in partial.values())):
        return fallback(partial, want)
    state = (lg.root, lg.leaves, lg.status, lg.groups, lg.known_values, lg.SEM_MAX)
    entry = _CACHE.get(lg)
    if entry is None or entry[0] != state:
        if len(unknowns) - len(partial) <= 3:
            return fallback(partial, want)
        masks = {name: {"T": 0, "F": 0} for name in unknowns}
        feasible = 0
        result_masks = {}
        for index, values in enumerate(itertools.product("TF", repeat=len(unknowns))):
            assignment = dict(zip(unknowns, values))
            if not lg.consistent(assignment):
                continue
            bit = 1 << index
            feasible |= bit
            result = lg.eval(assign=assignment)
            result_masks[result] = result_masks.get(result, 0) | bit
            for name, value in zip(unknowns, values):
                masks[name][value] |= bit
        entry = (copy.deepcopy(state), masks, feasible, result_masks)
        _CACHE[lg] = entry
    _, masks, completions, result_masks = entry
    for name, value in partial.items():
        completions &= masks[name][value]
    # Equality is deliberate: original compares each evaluated result to want.
    wanted = 0
    for result, mask in result_masks.items():
        if result == want:
            wanted |= mask
    return bool(completions) and not bool(completions & ~wanted)
