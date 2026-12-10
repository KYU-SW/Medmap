"""BASE-10B §1·§7 MIMIC-IV Demo 전체 환자 개발 노출·중복 감사(정답 파일 미열람). 결과 outputs/exposure_audit_b10b.json(환자 번호 대신 해시·집계만).
노출 원천: ① 보호 환자(EXCLUSION_REGISTRY — RENAL07·pyAKI 노출, 입력 제외) ② pyAKI 공개 자료(MIMIC Demo ICU 체류 — BASE-07B·08 개발) ③ BASE-10A 평가(전체 입원 결과 확인 → BASE-10B 에서는 개발 자료)
중복: 같은 환자 여러 입원(이전 입원 검사가 다음 입원 입력에 들어감 — 판단 시점 이전 자료라 허용, 군집 붓스트랩으로 처리), 같은 검사·같은 시각·같은 값 중복 행, 같은 시각 다른 값(충돌)."""
from __future__ import annotations

import csv
import gzip
import hashlib
import json
import os
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "tools"))
import eval_mimic_demo_b10b as EV  # noqa: E402


def _h(s):
    return hashlib.sha256(("B10B-AUDIT|" + str(s)).encode()).hexdigest()[:12]


def main():
    import pandas as pd
    ad = pd.read_csv(EV.DATA / "admissions.csv.gz")
    subs = set(ad.subject_id)
    prot = EV.protected_subjects(subs)
    pyaki = set()
    pd_dir = Path(os.environ.get("PYAKI_DATA", str(Path.home() / "medmap_b07b_data" / "pyaki_data")))
    icu = Path(os.environ.get("MIMIC_DEMO_ICU", str(Path.home() / "medmap_b07b_data" / "mimic_demo_icu"))) / "icustays.csv.gz"
    pyaki_status = "UNKNOWN(자료 없음 — 패키지 환경)"
    if pd_dir.exists() and icu.exists():
        x = next(pd_dir.rglob("*.xlsx"))
        stays = set(pd.read_excel(x)["stay_id"].astype(int))
        with gzip.open(icu, "rt") as f:
            pyaki = {int(r["subject_id"]) for r in csv.DictReader(f) if int(r["stay_id"]) in stays}
        pyaki_status = "CHECKED"
    lab = pd.read_csv(EV.DATA / "labevents.csv.gz", usecols=["subject_id", "itemid", "charttime", "storetime", "valuenum"])
    lab = lab[lab.itemid.isin(EV.LABMAP) & lab.valuenum.notna()]
    dup_same = int(lab.duplicated(["subject_id", "itemid", "charttime", "valuenum"]).sum())
    g = lab.groupby(["subject_id", "itemid", "charttime"]).valuenum.nunique()
    conflict = int((g > 1).sum())
    nadm = Counter(ad.subject_id)
    evaluated = subs - prot
    out = {
        "n_subjects": len(subs), "n_admissions": int(len(ad)),
        "protected_excluded_from_input": {"n": len(prot), "hashes": sorted(_h(s) for s in prot)},
        "pyaki_icu_dev_exposed": {"status": pyaki_status, "n_subjects": len(pyaki), "n_also_protected": len(pyaki & prot),
                                  "note": "pyAKI 공개 자료(12체류)는 MIMIC Demo ICU 원천 — BASE-07B·08 AKI 개발에 사용. 이 환자들의 다른 질환 입원도 같은 환자"},
        "base10a_evaluated_results_seen": {"n_subjects": len(evaluated), "n_admissions": int(ad.subject_id.isin(evaluated).sum()),
                                           "status_in_b10b": "DEVELOPMENT(BASE-10A 결과를 본 뒤 BASE-10B 원인 분석·수정에 사용 — 독립 시험 아님)"},
        "independent_test_subjects_remaining": 0,
        "same_patient_multiple_admissions": {"n_subjects_gt1": sum(1 for v in nadm.values() if v > 1), "max_admissions": max(nadm.values()),
                                             "handling": "입원 단위 평가 · 입력 = 판단 시점 이전 자료만(이전 입원 검사 포함, 이후 입원 제외) · CI 환자 군집 붓스트랩"},
        "lab_rows_duplicate_same_value": dup_same, "lab_same_time_conflicting_values": conflict,
        "lab_rows_storetime_missing": int(lab.storetime.isna().sum()),
        "public_case_overlap": {"ddxplus": "합성 자료 — 실제 환자 중복 없음", "medcasereasoning": "미사용"},
        "conclusion": "MIMIC Demo 100명 전원이 개발에 노출(보호 3 · pyAKI · BASE-10A 결과 확인) → BASE-10B 의 MIMIC 결과는 개발 자료 성능. 독립 임상 성능 미확인."}
    (HERE / "outputs").mkdir(exist_ok=True)
    (HERE / "outputs" / "exposure_audit_b10b.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in out.items() if k != "protected_excluded_from_input"}, ensure_ascii=False)[:900])


if __name__ == "__main__":
    main()
