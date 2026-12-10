"""Conservative adapter for the published MIMIC-IV-Ext-PE label definitions.

Source: https://physionet.org/content/mimic-iv-ext-pe/1.0.0/
The Negative category includes suboptimal imaging and reports without pulmonary
artery description; it cannot establish a normal diagnostic CTPA.
Acute establishes acute PE but does not explicitly provide anatomical extent.
Raw categories must be retained separately from criteria observations.
"""
from types import MappingProxyType

CTPA_MAP = MappingProxyType({
    "subsegmental": "ISOLATED_SUBSEGMENTAL_DEFECT",
    "equivocal": "NON_DIAGNOSTIC",
})


def interpret_label(label: str | None) -> dict:
    category = (label or "").strip().lower()
    return {
        "source_category": category,
        "criteria_value": CTPA_MAP.get(category),
        "acute_pe_label": True if category in {"acute", "subsegmental"} else None,
        "anatomical_extent": "SUBSEGMENTAL_ONLY" if category == "subsegmental" else "UNVERIFIED",
        "normal_diagnostic_ctpa": None,
        "requires_report_review": category not in CTPA_MAP,
        "source": "PhysioNet-MIMIC-IV-Ext-PE-1.0.0",
    }
