"""BASE-03 §8 신기능 자료 가용성 집계 — 순수 함수(합성 시험 가능). 환자 식별자는 메모리 안에서만 쓰고, 출력은 항목별 '있음/없음' 환자 수뿐.

분석 단위: Ext-PE DEV 환자(해시 분할 is_dev — TEST 행은 읽자마자 버리고 세지 않음). 기준 시각 T = 환자의 첫 ED 방문 도착(라벨 무관 선택).
지표(사전 등록 PREREG_B03_AVAIL.md 와 같은 정의 — 결과를 본 뒤 바꾸지 않음):
  scr_any                    크레아티닌(50912·52546) 수치가 한 번이라도
  scr_index_24h              도착~도착+24h 채취 + 가용(storetime ≤ 채취+?: 가용 시각 = storetime) 결과 1개 이상 → 지표 크레아티닌 = 그중 첫 값
  aki_delta_evaluable        지표 크레아티닌 기준 앞뒤 48시간 안에 다른 크레아티닌(AKI 정의 1 비교 가능)
  aki_ratio_7d_baseline      지표 이전 7일 안 크레아티닌(AKI 정의 2, 측정 기저치)
  aki_ratio_older_baseline_only  7일 안은 없고 7~365일 전만
  aki_no_prior_scr           지표 이전 크레아티닌 없음
  aki_scr_criterion_evaluable    delta_evaluable 또는 ratio_7d_baseline
  aki_uo_criterion_evaluable     항상 0 — 소변량 원천(icu outputevents) 로컬 없음(집계하지 않고 원천 없음으로 표시)
  ckd_egfr_chronicity_evaluable  지표 이전 크레아티닌이 90일 이상 간격으로 2개 이상(지표 포함)
  egfr_reported_numeric      eGFR 보고 itemid(50920·52026·53161·53180) 수치 1개 이상(아무 때)
  uacr_any / uacr_chronicity_evaluable(90일 간격 2개 이상)
  urinalysis_any             요 혈(51466)·요 단백(51492)·비중(51498) 중 하나
  electrolytes_index_24h     도착~+24h 나트륨·칼륨·중탄산·BUN 모두
  ref_scr_48h / ref_scr_7d / ref_scr_90_365d   지표 이후 크레아티닌(참조 기준 구성 가능성 — 판단 시점 이후 값)
  krt_dx_code_before_T       투석 관련 진단 코드(ICD-10 Z99.2·N18.6, ICD-9 V45.11·585.6) 이 T 이전 입원에 — 청구 코드, 시행 시각 아님
"""
from __future__ import annotations

from collections import Counter
from datetime import timedelta

SCR_ITEMS = {"50912", "52546"}
EGFR_ITEMS = {"50920", "52026", "53161", "53180"}
UACR_ITEMS = {"51070"}
UA_ITEMS = {"51466", "51492", "51498"}
LYTE_ITEMS = {"Na": {"50983"}, "K": {"50971"}, "HCO3": {"50882"}, "BUN": {"51006"}}
ALL_ITEMS = SCR_ITEMS | EGFR_ITEMS | UACR_ITEMS | UA_ITEMS | set().union(*LYTE_ITEMS.values())
KRT_CODES = {("Z992", "10"), ("N186", "10"), ("V4511", "9"), ("5856", "9")}
FEATURES = ("scr_any", "scr_index_24h", "aki_delta_evaluable", "aki_ratio_7d_baseline", "aki_ratio_older_baseline_only", "aki_no_prior_scr",
            "aki_scr_criterion_evaluable", "ckd_egfr_chronicity_evaluable", "egfr_reported_numeric", "uacr_any", "uacr_chronicity_evaluable",
            "urinalysis_any", "electrolytes_index_24h", "ref_scr_48h", "ref_scr_7d", "ref_scr_90_365d", "krt_dx_code_before_T")


def _num(v):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x


def subject_flags(T, labs: list, adm_codes: list) -> dict:
    """T: 첫 ED 도착(datetime). labs: [(itemid, charttime, storetime, valuenum)] (그 환자 것만). adm_codes: [(dischtime, [(code, ver)])]."""
    f = dict.fromkeys(FEATURES, False)
    scr = sorted((c, s) for i, c, s, v in labs if i in SCR_ITEMS and c and _num(v) is not None)
    f["scr_any"] = bool(scr)
    idx = [(c, s) for c, s in scr if T <= c <= T + timedelta(hours=24) and s is not None and s <= T + timedelta(hours=24)]
    if idx:
        f["scr_index_24h"] = True
        t0 = idx[0][0]
        others = [c for c, _ in scr if c != t0]
        f["aki_delta_evaluable"] = any(abs((c - t0).total_seconds()) <= 48 * 3600 for c in others)
        prior = [c for c in others if c < t0]
        f["aki_ratio_7d_baseline"] = any(t0 - c <= timedelta(days=7) for c in prior)
        f["aki_ratio_older_baseline_only"] = bool(prior) and not f["aki_ratio_7d_baseline"] and any(timedelta(days=7) < t0 - c <= timedelta(days=365) for c in prior)
        f["aki_no_prior_scr"] = not prior
        f["aki_scr_criterion_evaluable"] = f["aki_delta_evaluable"] or f["aki_ratio_7d_baseline"]
        f["ckd_egfr_chronicity_evaluable"] = any(t0 - c >= timedelta(days=90) for c in prior)
        after = [c for c in others if c > t0]
        f["ref_scr_48h"] = any(c - t0 <= timedelta(hours=48) for c in after)
        f["ref_scr_7d"] = any(c - t0 <= timedelta(days=7) for c in after)
        f["ref_scr_90_365d"] = any(timedelta(days=90) <= c - t0 <= timedelta(days=365) for c in after)
    f["egfr_reported_numeric"] = any(i in EGFR_ITEMS and _num(v) is not None for i, c, s, v in labs)
    ua = sorted(c for i, c, s, v in labs if i in UACR_ITEMS and c and _num(v) is not None)
    f["uacr_any"] = bool(ua)
    f["uacr_chronicity_evaluable"] = len(ua) >= 2 and (ua[-1] - ua[0]) >= timedelta(days=90)
    f["urinalysis_any"] = any(i in UA_ITEMS for i, c, s, v in labs)
    win = [(i, c) for i, c, s, v in labs if c and T <= c <= T + timedelta(hours=24)]
    f["electrolytes_index_24h"] = all(any(i in its for i, _c in win) for its in LYTE_ITEMS.values())
    f["krt_dx_code_before_T"] = any(dt is not None and dt <= T and any((c, v) in KRT_CODES for c, v in codes) for dt, codes in adm_codes)
    return f


def aggregate(flags: list) -> dict:
    """환자별 flags 목록 → 'feature:YES'·'feature:NO' 개수(공개 전 가림은 public_avail 이 한다)."""
    c = Counter()
    for f in flags:
        for k in FEATURES:
            c[f"{k}:{'YES' if f[k] else 'NO'}"] += 1
    c["cohort:dev_subjects_with_ed_visit"] = len(flags)
    return dict(c)
