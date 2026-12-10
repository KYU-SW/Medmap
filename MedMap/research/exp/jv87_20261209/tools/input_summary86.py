"""Pure aggregation of legacy partial checks, with gold-derived denominators."""


def expected_checks(gold, policy="T2", problems_available=True):
    """Mirror eval84.score_case applicability, without running the engine."""
    result = set()
    if "states_req" in gold or "states_forb" in gold:
        result.add("STATE")
    for key, check in (("alt_req", "ALT"), ("alt_forb", "ALT_NOISE"),
                       ("comorb_req", "COMORB"), ("role_forb", "ROLE"),
                       ("cand_req", "CAND"), ("q_req", "Q_REQ"),
                       ("q_method", "Q_METHOD"), ("q_first", "Q_FIRST"),
                       ("t_status", "T_STATUS"), ("t_forb_active", "T_FORB")):
        if key in gold:
            result.add(check)
    for key, check in (("q_none_new", "Q_NONE"), ("t_none_active", "T_NONE")):
        if gold.get(key):
            result.add(check)
    if policy != "T0":
        if "problems_req" in gold and problems_available:
            result.add("PROB_REQ")
        if "problems_forb" in gold:
            result.add("PROB_FORB")
    return result


def summarize(rows, cases, mode):
    """Use fixture index; absent/failed cases count only for their own expected checks.

    problems_available is not known for failed runs: expected checks use the standard
    T2 plan contract. A successful missing PROB_REQ is recorded as a mismatch.
    """
    if len(rows) != len(cases):
        raise ValueError("Each fixture requires exactly one case row")
    stats = {}
    mismatches = []
    for index, (row, case) in enumerate(zip(rows, cases)):
        if row.get("index") != index or row.get("name") != case["name"]:
            raise ValueError("Case order or identity mismatch")
        expected = expected_checks(case["gold"])
        result = row.get(mode)
        if not isinstance(result, dict):
            raise ValueError("Missing mode result")
        status = result.get("status")
        if status not in ("ok", "error"):
            raise ValueError("Invalid mode status")
        checks = result.get("checks", {})
        if not isinstance(checks, dict) or any(type(v) is not bool for v in checks.values()):
            raise ValueError("Invalid check results")
        actual = set(checks)
        if status == "ok" and actual != expected:
            mismatches.append({"index": index, "name": case["name"],
                               "missing": sorted(expected - actual), "unexpected": sorted(actual - expected)})
        if status == "error" and actual:
            raise ValueError("Error result must not contain partial checks")
        for key in expected:
            stat = stats.setdefault(key, {"n_expected": 0, "n_evaluated": 0, "n_error": 0,
                                          "n_not_evaluated": 0, "n_pass": 0})
            stat["n_expected"] += 1
            if status == "error":
                stat["n_error"] += 1
            elif key not in checks:
                stat["n_not_evaluated"] += 1
            else:
                stat["n_evaluated"] += 1
                stat["n_pass"] += int(checks[key])
    return {"mode": mode, "n_cases": len(cases), "checks": dict(sorted(stats.items())),
            "mismatches": mismatches}
