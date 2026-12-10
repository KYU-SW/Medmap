"""Project legacy synthetic gold and raw T2 policy output into strict scoped scoring."""
import score86

REQUIRED_FIELDS = (
    "fact_verification", "medical_direction", "sufficiency", "alternatives_comorbidity",
    "discrimination", "questions", "question_reasons", "tests", "test_reasons",
    "followup_update", "sources", "legacy_states",
)
ACTIVE = ("CURRENT_REVIEW", "CONDITIONAL")


def _names(test):
    return " ".join(test.get("names") or [test.get("name") or test.get("id") or test.get("key") or ""]) + " " + " ".join(test.get("keys") or [str(test.get("key") or "")])


def project(raw, plan, gold):
    """Project only constraints explicitly represented in cases84 gold.

    Predicates follow legacy eval84 semantics; they are partial constraints, not clinical gold.
    No clinical direction, reason, source, or overall sufficiency gold is inferred.
    """
    outputs = {field: [] for field in REQUIRED_FIELDS}
    golds = {field: {"not_evaluable": "No independently defined gold for this function"} for field in REQUIRED_FIELDS}

    def add(field, key, condition):
        if "not_evaluable" in golds[field]:
            golds[field] = {"must": [], "complete": False}
        golds[field]["must"].append(key)
        if condition:
            outputs[field].append(key)

    states = set(raw["states"])
    for key in ("states_req", "states_forb"):
        for value in gold.get(key, []):
            add("legacy_states", key + ":" + value, (value in states) == (key == "states_req"))
    alternatives = {a["disease"]: a["role"] for a in raw["alternatives"] + raw["comorbidity"]}
    ab = {d for d, role in alternatives.items() if role in ("A_ALTERNATIVE", "B_COMORBIDITY_REVIEW")}
    all_candidates = set(alternatives) | {a["disease"] for a in raw.get("_alts_full") or []}
    for key, values in (("alt_req", gold.get("alt_req", [])), ("alt_forb", gold.get("alt_forb", [])),
                        ("comorb_req", gold.get("comorb_req", [])), ("cand_req", gold.get("cand_req", []))):
        for value in values:
            condition = {"alt_req": value in ab, "alt_forb": value not in ab,
                         "comorb_req": alternatives.get(value) == "B_COMORBIDITY_REVIEW",
                         "cand_req": value in all_candidates}[key]
            add("alternatives_comorbidity", key + ":" + value, condition)
    for disease, role in gold.get("role_forb", {}).items():
        add("alternatives_comorbidity", "role_forb:" + disease + ":" + role, alternatives.get(disease) != role)
    questions = plan["questions"]
    qkeys = [str(q.get("key") or q.get("leaf") or q.get("item") or "") for q in questions]
    for value in gold.get("q_req", []):
        add("questions", "q_req:" + value, any(value in key for key in qkeys))
    for value, method in gold.get("q_method", {}).items():
        add("questions", "q_method:" + value + ":" + method,
            any(value in str(q.get("key")) and q.get("method_q") == method for q in questions))
    if gold.get("q_none_new"):
        add("questions", "q_none_new", not any(q.get("method_q") == "Q1" for q in questions))
    if "q_first" in gold:
        add("questions", "q_first:" + gold["q_first"], bool(questions) and gold["q_first"] in str(questions[0].get("key")))
    tests = plan["tests"]
    for value, statuses in gold.get("t_status", {}).items():
        add("tests", "t_status:" + value, any(value in _names(t) and t["test_status"] in statuses for t in tests))
    for value in gold.get("t_forb_active", []):
        add("tests", "t_forb_active:" + value, not any(t["test_status"] in ACTIVE and value in _names(t) for t in tests))
    if gold.get("t_none_active"):
        add("tests", "t_none_active", not any(t["test_status"] in ACTIVE and t.get("kind", "NEW_TEST_REVIEW") == "NEW_TEST_REVIEW" for t in tests))
    # Problem IDs are policy workflow constraints; neither rationale nor clinical sufficiency gold.
    if plan.get("policy") != "T0":
        pids = {p["id"] for p in plan.get("problems") or []}
        if plan.get("problems") is not None:
            for value in gold.get("problems_req", []):
                add("questions", "problems_req:" + value, value in pids)
        for value in gold.get("problems_forb", []):
            add("questions", "problems_forb:" + value, value not in pids)
    return outputs, golds


def score_policy(raw, plan, gold, *, claim_errors=(), contract_violations=(), future_info_used=False):
    outputs, golds = project(raw, plan, gold)
    return score86.score_case(outputs, golds, REQUIRED_FIELDS, claim_errors=claim_errors,
                              contract_violations=contract_violations, future_info_used=future_info_used)
