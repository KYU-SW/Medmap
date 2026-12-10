"""Two-level PE Wells score from explicitly sourced clinician-assessed inputs."""
from collections.abc import Mapping

SOURCE = "https://aaamedicines.org.uk/guidelines/cardiovascular-system/diagnosis-and-treatment-of-venous-thromboembolism/"
COMPONENTS = {
    "dvt_signs": (3.0, "Clinician-confirmed leg swelling and deep vein palpation pain."),
    "pe_most_likely": (3.0, "Clinician judges an alternative diagnosis less likely than PE."),
    "heart_rate_over_100": (1.5, "Heart rate was assessed as strictly greater than 100/min."),
    "immobilisation_or_surgery": (1.5, "Immobilisation over 3 days or surgery in the previous 4 weeks."),
    "previous_dvt_or_pe": (1.5, "Previous DVT or PE."),
    "haemoptysis": (1.0, "Haemoptysis."),
    "active_malignancy": (1.0, "Malignancy on treatment, treated within 6 months, or palliative."),
}
CONTEXT = ("adult", "nonpregnant", "community_presentation", "initial_suspected_assessment", "stable")


def assess(components, context):
    """Return sourced score bounds; a value is True, False, or None, never inferred.

    Entries are mappings with exactly value and provenance; omitted entries are unknown.
    Context uses the same form. Category requires all inputs and eligible context.
    """
    def validate(entries, allowed):
        if not isinstance(entries, Mapping):
            raise ValueError("inputs must be mappings")
        if set(entries) - set(allowed):
            raise ValueError("unknown input key")
        result = {}
        for key, entry in entries.items():
            if not isinstance(entry, Mapping) or set(entry) != {"value", "provenance"}:
                raise ValueError(f"{key}: value and provenance required")
            value, provenance = entry["value"], entry["provenance"]
            if value is not None and type(value) is not bool:
                raise ValueError(f"{key}: value must be bool or None")
            if not isinstance(provenance, str) or not provenance.strip():
                raise ValueError(f"{key}: non-empty provenance required")
            result[key] = value
        return result

    values = validate(components, COMPONENTS)
    contexts = validate(context, CONTEXT)
    missing = [key for key in COMPONENTS if values.get(key) is None]
    minimum = sum(weight for key, (weight, _) in COMPONENTS.items() if values.get(key) is True)
    maximum = minimum + sum(COMPONENTS[key][0] for key in missing)
    population = ("adult", "nonpregnant", "community_presentation", "initial_suspected_assessment")
    unknown_context = [key for key in population if contexts.get(key) is None]
    ineligible = [key for key in population if contexts.get(key) is False]
    applicability = "NOT_APPLICABLE" if ineligible else ("UNVERIFIED" if unknown_context else "APPLICABLE")
    safety_status = ("STABLE" if contexts.get("stable") is True else
                     "URGENT_CLINICIAN_REVIEW" if contexts.get("stable") is False else "UNVERIFIED")
    category = None
    if not missing and applicability == "APPLICABLE" and safety_status == "STABLE":
        category = "PE_LIKELY" if minimum > 4 else "PE_UNLIKELY"
    return {
        "applicability": applicability,
        "unknown_context": unknown_context,
        "ineligible_context": ineligible,
        "safety_status": safety_status,
        "safety_message": "문진 완료를 기다리지 말고 즉시 의료진 평가" if safety_status == "URGENT_CLINICIAN_REVIEW" else None,
        "input_provenance": {
            "components": {key: entry["provenance"] for key, entry in components.items()},
            "context": {key: entry["provenance"] for key, entry in context.items()},
        },
        "input_accuracy": "UNVERIFIED",
        "complete": not missing,
        "score": minimum if not missing else None,
        "possible_score_min": minimum,
        "possible_score_max": maximum,
        "category": category,
        "questions": [{"component": key, "why_needed": COMPONENTS[key][1], "source": SOURCE} for key in missing],
        "source": SOURCE,
    }
