"""BASE-10A DDXPlus 같은 입력 비교(docs/PREREG_B10A.md §3 — 단, 시험·검증 자료는 STEP16B 영구 금지(봉인) → 학습 자료 holdout 20%(모델 학습 제외, STEP16B 분할 규칙)만 사용).
D 기존 DDXPlus 모델(제품 MODEL_k10, 환자 전체 양성 증거 입력) vs G MedMap BASE-10A(같은 증거 중 관찰 코드로 대응되는 것만 — 대응표 EVMAP 은 실행 전 고정).
과제가 다름: D = 49질환 확률 순위(상위 1·3 포함), G = 잠정 진단(대상 질환) 기준 검토(충족·보류). 정답 = DDXPlus 합성 생성기 라벨(임상 독립 정답 아님, 개발 자료).
결과: outputs/ddxplus/ddxplus_compare_b10a.json"""
from __future__ import annotations

import hashlib
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import os  # noqa: E402
PRODUCT = Path(os.environ.get("MEDMAP_PRODUCT_ROOT", str(Path.home() / "medmap")))      # 제품 저장소(medmap 패키지·STEP16B 모델) — 재현 패키지는 product/
sys.path.insert(0, str(PRODUCT))
TRAIN = Path(os.environ.get("DDXPLUS_DIR", str(PRODUCT / "data/ddxplus/en"))) / "release_train_patients"
TARGET = {"Pulmonary embolism": "폐색전증", "Pneumonia": "폐렴", "Acute COPD exacerbation / infection": "COPD 급성 악화", "Possible NSTEMI / STEMI": "급성 심근경색",
          "Pulmonary neoplasm": "폐암", "Anemia": "철결핍성 빈혈", "Acute pulmonary edema": "심부전"}
PARTIAL = {"Anemia": "빈혈 전체 ↔ 철결핍성 빈혈(부분 대응)", "Acute pulmonary edema": "급성 폐부종 ↔ 심부전(부분 대응)", "Possible NSTEMI / STEMI": "NSTEMI/STEMI 가능 ↔ 급성 심근경색"}
EVMAP = {"E_66": "MM:CC_DYSPNEA", "E_64": "MM:CC_DYSPNEA", "E_45": "MM:CC_HEMOPTYSIS", "E_201": "MM:CC_COUGH", "E_14": "MM:CC_CHEST_PAIN", "E_109": "MM:HX_VTE",
         "E_123": "MM:HX_COPD_DIAGNOSED", "E_31": "MM:HX_COPD_DIAGNOSED", "E_79": "MM:HX_RISK_EXPOSURE", "E_191": "MM:HX_RISK_EXPOSURE", "E_159": "MM:CC_SYNCOPE",
         "E_77": "MM:COUGH_SPUTUM_INCREASE"}
N_PER, N_OTHER, SEED = 100, 200, 20261201


def split_key(i, a, s, p, e):
    return hashlib.sha256(f"{i}|{a}|{s}|{p}|{e}".encode()).hexdigest()


def load_holdout():
    import pandas as pd
    df = pd.read_csv(TRAIN, usecols=["AGE", "SEX", "PATHOLOGY", "EVIDENCES", "INITIAL_EVIDENCE"])
    keys = [split_key(i, a, s, p, e) for i, (a, s, p, e) in enumerate(zip(df.AGE, df.SEX, df.PATHOLOGY, df.EVIDENCES))]
    df["holdout"] = [int(k[:8], 16) % 10 < 2 for k in keys]
    ho = df[df.holdout]
    rnd = random.Random(SEED)
    pick = []
    for t in TARGET:
        idx = list(ho.index[ho.PATHOLOGY == t])
        pick += rnd.sample(idx, min(N_PER, len(idx)))
    others = list(ho.index[~ho.PATHOLOGY.isin(TARGET)])
    pick += rnd.sample(others, N_OTHER)
    return ho.loc[pick], len(df), int(df.holdout.sum())


def to_state(row, catalog):
    from medmap.patient_state import PatientState, positive, value
    toks = json.loads(row.EVIDENCES.replace("'", '"'))
    vals = defaultdict(list)
    for t in toks:
        if "_@_" in t:
            e, v = t.split("_@_")
            vals[e].append(v)
        else:
            vals[t]
    answers = {}
    for e, vs in vals.items():
        a = value(*vs) if vs else positive()
        try:
            catalog.validate_answer(e, a)
            answers[e] = a
        except Exception:  # noqa: BLE001 — 제품 카탈로그가 받지 않는 문항(제외 문항 등)은 넣지 않음
            pass
    init = row.INITIAL_EVIDENCE if row.INITIAL_EVIDENCE in answers else None
    asked = tuple(([init] if init else []) + [e for e in answers if e != init])
    return PatientState(age=int(row.AGE), sex=row.SEX, initial_evidence=init, answers=answers, asked=asked), toks


def main():
    from medmap.diagnosis import DiagnosisEngine
    from medmap.evidence import EvidenceCatalog
    import service_b09 as S9
    sample, n_train, n_hold = load_holdout()
    cat = EvidenceCatalog()
    eng = DiagnosisEngine(cat, "k10")
    rows = []
    for r in sample.itertuples():
        st, toks = to_state(r, cat)
        try:
            dres = eng.diagnose(st)
            rank = [c for c, _ in dres.ranking]
        except Exception as ex:  # noqa: BLE001
            rank = [f"ERROR:{type(ex).__name__}"]
        obs = sorted({EVMAP[t.split("_@_")[0]] for t in toks if t.split("_@_")[0] in EVMAP})
        row = {"pathology": r.PATHOLOGY, "ddx_top1": rank[0], "ddx_top3": rank[:3], "mapped_obs": obs, "medmap": {}}
        hyps = list(TARGET.values()) if r.PATHOLOGY not in TARGET else [TARGET[r.PATHOLOGY]]
        for h in hyps:
            req = {"patient_id": "DDX", "as_of": "2150-03-10T10:00:00+00:00", "demographics": {"age": int(r.AGE), "sex": r.SEX},
                   "observations": [{"code": c, "at": "2150-03-10T09:00:00+00:00"} for c in obs], "working_diagnoses": [{"label": h, "entered_at": "2150-03-10T09:30:00+00:00"}]}
            case = S9.to_case(req)
            v, rr, blocked = S9._run(case)
            row["medmap"][h] = v["reviews"][0]["existence"]["status"] if v and v["reviews"] else "NONE"
        rows.append(row)
    res = {}
    for t, h in TARGET.items():
        pos = [x for x in rows if x["pathology"] == t]
        neg = [x for x in rows if x["pathology"] not in TARGET]
        mm = [x["medmap"].get(h, "") for x in pos]
        res[t] = {"medmap_hypothesis": h, "partial_mapping": PARTIAL.get(t), "n_target": len(pos),
                  "D_ddxplus_recall_top1": sum(x["ddx_top1"] == t for x in pos) / len(pos), "D_ddxplus_recall_top3": sum(t in x["ddx_top3"] for x in pos) / len(pos),
                  "D_ddxplus_false_top1_in_others": sum(x["ddx_top1"] == t for x in neg) / len(neg),
                  "G_medmap_met_rate_target": sum(s.startswith("CRITERIA_MET") for s in mm) / len(pos),
                  "G_medmap_deferral_rate_target": sum(s.startswith(("INSUFFICIENT", "OBSERVED")) for s in mm) / len(pos),
                  "G_medmap_met_rate_others": sum(x["medmap"].get(h, "").startswith("CRITERIA_MET") for x in neg) / len(neg),
                  "G_mapped_observation_rate_target": sum(bool(x["mapped_obs"]) for x in pos) / len(pos)}
    out = {"data": "DDXPlus release_train_patients holdout 20%(STEP16B 분할 규칙, 모델 학습 제외) — 시험·검증 자료는 봉인이라 미사용", "n_train_rows": n_train, "n_holdout": n_hold,
           "sample": {"per_target": N_PER, "others": N_OTHER, "seed": SEED}, "evidence_map": EVMAP,
           "note": "과제가 다름(질병 확률 순위 vs 지침 기준 검토) — 같은 입력에서 각 시스템이 낼 수 있는 결과를 나란히 보고, 우열 판정 안 함. DDXPlus 정답은 합성 라벨.",
           "per_condition": res}
    p = HERE / "outputs" / "ddxplus"
    p.mkdir(parents=True, exist_ok=True)
    (p / "ddxplus_compare_b10a.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    for t, v in res.items():
        print(t, {k: round(x, 3) if isinstance(x, float) else x for k, x in v.items() if k.startswith(("D_", "G_", "n_"))})


if __name__ == "__main__":
    main()
