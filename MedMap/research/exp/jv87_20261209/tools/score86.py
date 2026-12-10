"""Strict case scoring with an independently supplied required-field schema.

Use score_case here for strict judgments. score85 is a historical scoped scorer.
"""
from collections.abc import Mapping

import score85


def _validate_items(value, name):
    if isinstance(value, Mapping):
        for item, metadata in value.items():
            if not isinstance(item, str) or not item:
                raise ValueError(f"{name}: item names must be nonempty strings")
            if not isinstance(metadata, Mapping):
                raise ValueError(f"{name}: item metadata must be a mapping")
    elif isinstance(value, (list, tuple, set, frozenset)):
        if any(not isinstance(item, str) or not item for item in value):
            raise ValueError(f"{name}: item names must be nonempty strings")
    else:
        raise ValueError(f"{name}: expected a mapping or collection of items")


def _validate_gold(gold, name):
    if gold is None:
        return
    if not isinstance(gold, Mapping):
        raise ValueError(f"{name}: gold must be a mapping or None")
    if not gold:
        raise ValueError(f"{name}: empty gold is not evaluable")
    unknown = set(gold) - {"must", "allowed", "forbidden", "complete", "not_evaluable", "reasons", "sources"}
    if unknown:
        raise ValueError(f"{name}: unknown gold keys: {sorted(unknown)}")
    if "complete" in gold and not isinstance(gold["complete"], bool):
        raise ValueError(f"{name}: complete must be boolean")
    if "not_evaluable" in gold and (not isinstance(gold["not_evaluable"], str) or not gold["not_evaluable"].strip()):
        raise ValueError(f"{name}: not_evaluable must be a string")
    for key in ("must", "allowed", "forbidden"):
        if key in gold:
            _validate_items(gold[key], f"{name}.{key}")
            if isinstance(gold[key], Mapping):
                raise ValueError(f"{name}.{key}: expected a collection")
    defined_items = set(gold.get("must", ())) | set(gold.get("allowed", ()))
    for key in ("reasons", "sources"):
        if key in gold and not isinstance(gold[key], Mapping):
            raise ValueError(f"{name}.{key}: expected a mapping")
        for item, expected in gold.get(key, {}).items():
            if not isinstance(item, str) or not item:
                raise ValueError(f"{name}.{key}: invalid item name")
            if item not in defined_items:
                raise ValueError(f"{name}.{key}: item must appear in must or allowed")
            if key == "reasons":
                if not isinstance(expected, (list, tuple, set, frozenset)) or not expected:
                    raise ValueError(f"{name}.reasons: expected nonempty reason collection")
                if any(not isinstance(reason, str) or not reason for reason in expected):
                    raise ValueError(f"{name}.reasons: invalid reason")
            elif not isinstance(expected, str) or not expected:
                raise ValueError(f"{name}.sources: invalid source")


def score_case(outputs, golds, required_fields, claim_errors=(), contract_violations=(), future_info_used=False):
    """Score against required fields supplied independently of outputs and golds."""
    if not isinstance(required_fields, (list, tuple, set, frozenset)) or not required_fields:
        raise ValueError("required_fields must be a nonempty collection")
    if any(not isinstance(field, str) or not field for field in required_fields):
        raise ValueError("required_fields must contain nonempty strings")
    if len(set(required_fields)) != len(required_fields):
        raise ValueError("required_fields must not contain duplicates")
    if not isinstance(outputs, Mapping) or not isinstance(golds, Mapping):
        raise ValueError("outputs and golds must be mappings")
    if any(not isinstance(key, str) or not key for key in list(outputs) + list(golds)):
        raise ValueError("field names must be nonempty strings")
    if not isinstance(claim_errors, (list, tuple)) or not isinstance(contract_violations, (list, tuple)):
        raise ValueError("hard errors must be lists or tuples")
    if not isinstance(future_info_used, bool):
        raise ValueError("future_info_used must be boolean")
    for field, value in outputs.items():
        _validate_items(value, f"outputs.{field}")
    for field, gold in golds.items():
        _validate_gold(gold, f"golds.{field}")

    normalized_outputs = {field: ({item: dict(metadata) for item, metadata in value.items()}
                                  if isinstance(value, Mapping) else value)
                          for field, value in outputs.items()}
    normalized_golds = {field: (dict(gold) if gold is not None else None)
                        for field, gold in golds.items()}
    result = score85.score_case(normalized_outputs, normalized_golds, claim_errors, contract_violations, future_info_used)
    missing = []
    for field in required_fields:
        if field not in outputs:
            missing.append(("MISSING_OUTPUT_FIELD", field))
        if field not in golds or golds[field] is None:
            missing.append(("MISSING_GOLD_FIELD", field))
    result["hard_errors"].extend(missing)
    if missing:
        result["case"] = "FAIL"
    elif result["case"] == "FULL_PASS":
        incomplete = any(
            not isinstance(golds[field], Mapping)
            or golds[field].get("complete") is not True
            or not any(key in golds[field] for key in ("must", "allowed", "forbidden"))
            for field in golds
        )
        unverified = any(field.get("unverified_extra") for field in result["fields"].values())
        if incomplete or unverified:
            result["case"] = "EVALUATED_PASS"
    return result
