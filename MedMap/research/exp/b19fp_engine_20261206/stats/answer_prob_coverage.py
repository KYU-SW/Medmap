"""BASE-19 A — 질문·검사 답변별 확률 계산 가능 범위 (ADD-1 1-3, 2026-12-05, 79회차).

ADD-1 1-3: 질문 q 가 수치 모드(정보이득·MEDMAP 점수)로 계산되려면 가설 집합의 '모든' 가설(+ 후보 밖 h_other)에 대해 답 a 의 절대 확률 P(a|h) 가 있어야 한다.
이 도구는 지식·자체 통계 표에서 '어떤 질문 종류가 어느 범위의 질환에 대해 절대 확률을 갖는가'를 센다(집계 표만, 제한 자료 원문 없음).
  검사 상태(시행·가용 조건부)  lab_lik2: 분모 n_avail ≥ 30 · 판정 가능 ≥ 30 · 환자 ≥ 10 인 (질환, 검사) — 환자군·판단 시점별
     h_other: 같은 환자군 ALL 행이 있으면 'ALL − 후보' 로 계산 가능
  증상 있음/없음              지식 빈도(HPO 주석 %·DisMech 빈도 구간) — 다른 모집단·질환 전 경과 기준(ADD-2 호환성 확인 전 = 참고)
  주호소 기록                 cc_lik: '주호소에 기록될 확률'(발생 확률 아님) → 답 확률로 쓰지 않음(수치 모드 불가로 분류)
  노트 증상 긍정/부정 S_C(f|d) 미구축 → 불가
대상 질환 집합 = 각 검사 환자군에서 분모 30 방문·10 환자 기준을 넘은 질환 개념(질환 기록 빈도 표 기준).
출력: base19_eval/outputs/s3_answer_cov/answer_prob_coverage.json
"""
from __future__ import annotations

import json
import sqlite3
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
sys.path.insert(0, str(EXP / "base19_engine"))
sys.path.insert(0, str(EXP / "base19_engine" / "extract"))
import knowledge_b19 as K  # noqa: E402

DB = Path.home() / "medmap_ext_data" / "cache" / "b19_stats" / "prior.sqlite"
OUTD = EXP / "base19_eval" / "outputs" / "s3_answer_cov"


def q(vals, ps=(0.25, 0.5, 0.75)):
    v = sorted(vals)
    return {str(p): (v[int(p * (len(v) - 1))] if v else None) for p in ps}


def main():
    t0 = time.time()
    OUTD.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    res = {"lab": {}, "symptom_kb": {}, "cc": {"usable_as_answer_probability": False, "reason": "기록될 확률(발생 확률 아님)"},
           "note_symptom_S": {"usable": False, "reason": "미구축"}}
    import os
    LT = os.environ.get("B19_LAB_TABLE", "lab_lik3")
    cohorts = [r[0] for r in db.execute(f"SELECT DISTINCT cohort FROM {LT}")]
    all_dis = set()
    for c in cohorts:
        dis = [r[0] for r in db.execute(f"SELECT DISTINCT cid FROM {LT} WHERE cohort=? AND cid!='ALL'", (c,))]
        all_dis |= set(dis)
        est = {}
        for cid, n in db.execute(f"SELECT cid, COUNT(*) FROM {LT} WHERE cohort=? AND cid!='ALL' AND n_avail>=30 AND n_pat_avail>=10 "
                                 "AND n_high+n_low+n_abn_other+n_norm>=30 GROUP BY cid", (c,)):
            est[cid] = n
        groups_all = db.execute(f"SELECT COUNT(DISTINCT lgid) FROM {LT} WHERE cohort=? AND cid='ALL'", (c,)).fetchone()[0]
        per_g = [n for (n,) in db.execute(f"SELECT COUNT(*) FROM {LT} WHERE cohort=? AND cid!='ALL' AND n_avail>=30 AND n_pat_avail>=10 "
                                          "AND n_high+n_low+n_abn_other+n_norm>=30 GROUP BY lgid", (c,))]
        res["lab"][c] = {"diseases_ge_min_sample": len(dis), "diseases_with_any_estimable_test": len(est),
                         "share_diseases_with_any_estimable_test": round(len(est) / len(dis), 4) if dis else None,
                         "estimable_tests_per_disease_q": q([est.get(d, 0) for d in dis]),
                         "lab_groups_present": groups_all, "lab_groups_with_any_estimable_disease": len(per_g),
                         "estimable_diseases_per_group_q": q(per_g), "h_other_computable": True}
    # 지식 빈도(증상): 위 질환들 중 빈도 관계(PHENO_FREQ) 가 있는 질환과 그 수
    nf = []
    for d in all_dis:
        prof = K.disease_profile(d)
        nf.append(sum(1 for rels in prof.values() if any(r["kind"] == "PHENO_FREQ" for r in rels)))
    res["symptom_kb"] = {"diseases_evaluated(union of lab cohorts)": len(all_dis), "diseases_with_any_freq_finding": sum(1 for x in nf if x > 0),
                         "share": round(sum(1 for x in nf if x > 0) / len(nf), 4) if nf else None, "freq_findings_per_disease_q": q(nf),
                         "note": "다른 모집단(증례 중심)·질환 전 경과 기준 — 기록 빈도와 결합 전 호환성 확인 필요(ADD-2)"}
    # 79회차: S_C(증상 기록 조건부 긍정률) — 질환별 (있음+없음) ≥ 30 인 증상 수
    try:
        sc = {}
        for cid, n in db.execute("SELECT cid, COUNT(*) FROM (SELECT cid, fcid FROM sc_lik WHERE cid!='ALL' GROUP BY cid, fcid HAVING SUM(n_pos)+SUM(n_neg) >= 30) GROUP BY cid"):
            sc[cid] = n
        dl = sorted(all_dis)
        res["symptom_sc"] = {"diseases_evaluated": len(dl), "diseases_with_any_sc_symptom": sum(1 for d in dl if sc.get(d, 0) > 0),
                             "share": round(sum(1 for d in dl if sc.get(d, 0) > 0) / len(dl), 4) if dl else None,
                             "sc_symptoms_per_disease_q": q([sc.get(d, 0) for d in dl]),
                             "note": "기록 조건부 긍정률(현병력·ROS) — 질문 답변 확률 자체 아님, 같은 출처끼리만 수치 비교"}
    except Exception as e:  # noqa: BLE001
        res["symptom_sc"] = {"error": type(e).__name__}
    res["sec"] = round(time.time() - t0)
    (OUTD / "answer_prob_coverage.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
