"""4단계: 시간·중복·정정·출처·순서 처리를 하나씩 바꾼 통제 비교(비학습, 결정적 집계). EXP-MAI-004 (1차 심사 지적 반영본).

대상: ED 체류 중 hadm_id 있는 체류. 사건: ED 도착 후 72시간 이내 검사·영상 판독(1단계 봉인 추출).
시점 t: EDX(ED 퇴실), 도착+6/12/24/48시간.
상태(저장 시각 기준 '기록상 가용' 상태. 의료진 열람·판단 아님, 의학 해석 없음):
  S_lab(체류,t) = 가시 검사 중 항목별 최신 결과가 flag='abnormal' 인 항목 집합
  S_pe(체류,t)  = 가시 Ext-PE CTPA 원본 판독의 전문가 라벨 중 최대 등급(POS>EQUIV>CHRONIC>NEG>NONE, 표시용 순서)
조건(한 번에 하나만 바꿈)
  FULL   : 체류 연결 = 환자 + ED 도착 후 72시간 창(행의 hadm_id 가 다른 입원이면 제외), 가용 시각 = storetime(결측 행은 '가용 시각 모름'으로 제외)
  A1'    : 가용 시각 = charttime (storetime 있는 행만 — FULL 과 같은 행 집합)  ← 주 추정치
  A1null : A1' + storetime 결측 행도 채취 시각에 보이는 것으로 취급(민감도 분석)
  A2     : (검체, 항목)당 2행 이상인 반복 행을 따로 셈 — S_lab 은 집합이라 구조적으로 영향 0(판정 대상 아님), 반복 행 수만 보고
  A4     : 체류 연결을 hadm_id 일치만으로(시간 창 출처 연결 제거) — ED 단계 행 대부분이 hadm_id 없음
  A5     : 항목별 '최신' 대신 순서 없는 '하나라도 이상'
  A1'∧A5 : 둘 다
출력: 공개 = 집계(1~9 는 전부 '<10'), 봉인 = 체류 단위 표.
"""
from __future__ import annotations

import csv
import math
import sys
import time

import numpy as np
import polars as pl

from pilot_common import HOSP, OUT, SEALED, dump

EXP02 = str(OUT.parents[1] / "exp02_mimic_graph")
TP = ("EDX", "6h", "12h", "24h", "48h")
SEED, NBOOT = 20261111, 2000
NPART = 8          # 메모리 절감용 체류 묶음 수(결과에 영향 없음)
PE_CLASS = {"acute": "POS", "subsegmental": "POS", "chronic": "CHRONIC", "equivocal": "EQUIV", "negative": "NEG"}
PE_RANK = {"POS": 4, "EQUIV": 3, "CHRONIC": 2, "NEG": 1}
PRED_CLASS = {"PRED_ACUTE_POS": "POS", "PRED_CHRONIC_OR_PERSISTENT": "CHRONIC", "PRED_UNCERTAIN": "UNCERTAIN", "PRED_NEGATIVE": "NEG", "PRED_NO_MENTION": "NO_MENTION"}
DEFINITE = ["POS", "NEG", "CHRONIC"]
FLAGS = ("d_a1", "d_a1null", "d_a1_items", "d_a5", "d_a15", "d_a4")
KEEP_INT_KEYS = {"seed", "n_boot", "n_bootstrap"}


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def mask_small(o, key=None):
    """공개 출력 전 전수 가림: 정수 1~9 는 '<10'(설정값 키 제외)."""
    if isinstance(o, dict):
        return {k: mask_small(v, k) for k, v in o.items()}
    if isinstance(o, list):
        return [mask_small(v, key) for v in o]
    if isinstance(o, bool):
        return o
    if isinstance(o, (int, np.integer)) and key not in KEEP_INT_KEYS and 0 < abs(int(o)) < 10:
        return "<10"
    return o


def small(k, n) -> bool:
    """분자 또는 보수(n−k)가 1~9 면 비율·구간으로 건수를 되계산할 수 있으므로 가린다."""
    k, n = int(k), int(n)
    return 0 < k < 10 or 0 < n - k < 10


def pc(k, n, nd=2):
    k, n = int(k), int(n)
    if n == 0:
        return None
    return "<10건" if small(k, n) else round(100.0 * k / n, nd)


def wilson(k, n):
    if n == 0:
        return None
    if small(k, n):
        return "<10건"
    z, p = 1.96, k / n
    c, h = (p + z * z / (2 * n)) / (1 + z * z / n), z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return [round(100 * (c - h), 1), round(100 * (c + h), 1)]


def grade(c: dict, touch_pct) -> dict:
    """4단계 판정 자동 산출(사전 고정 규칙). c = {pct, ci95, stays_changed, den}, touch_pct = 그 처리가 건드리는 사건·체류 비율(%)."""
    lo, hi = c["ci95"]
    if lo >= 1.0 and c["stays_changed"] >= 1000:
        g = "A(실제 자료에서 처리 영향 관찰)"
    elif isinstance(touch_pct, (int, float)) and touch_pct >= 1.0 and hi < 1.0:
        g = "B(사건은 영향받지만 상태 변화 미미)"
    else:
        g = "판정 보류(구간이 1% 기준을 걸치거나 건드리는 사건 1% 미만)"
    if small(c["stays_changed"], c["den"]):
        return {"grade": g, "pct": "<10건", "ci95": "<10건", "stays_changed": c["stays_changed"], "touch_pct": touch_pct, "also": "E(임상 정답 없음 — 사건 처리 일관성까지만)"}
    return {"grade": g, "pct": c["pct"], "ci95": [lo, hi], "stays_changed": c["stays_changed"], "touch_pct": touch_pct, "also": "E(임상 정답 없음 — 사건 처리 일관성까지만)"}


def t_expr(tp: str) -> pl.Expr:
    return pl.col("outtime") if tp == "EDX" else pl.col("intime") + pl.duration(hours=int(tp[:-1]))


def lab_state(vis: pl.DataFrame, s: str) -> pl.DataFrame:
    """가시 행 → 체류별 (최신 기준 이상 항목 집합, 순서 없는 '하나라도 이상' 집합, 가시 항목 집합, 반복 측정 여부)."""
    per_item = vis.sort("charttime", "storetime", "labevent_id").group_by("stay_id", "itemid").agg(
        pl.col("abn").last().alias("last"), pl.col("abn").any().alias("any"), pl.len().alias("n"))
    return per_item.sort("itemid").group_by("stay_id").agg(
        pl.col("itemid").filter(pl.col("last")).cast(pl.String).str.join(",").alias(f"abn_last_{s}"),
        pl.col("itemid").filter(pl.col("any")).cast(pl.String).str.join(",").alias(f"abn_any_{s}"),
        pl.col("itemid").cast(pl.String).str.join(",").alias(f"items_{s}"),
        (pl.col("n") > 1).any().alias(f"repeat_{s}"))


def prep_labs(L: pl.DataFrame) -> pl.DataFrame:
    """열: labevent_id, subject_id, hadm_id(행 자체), specimen_id, itemid, charttime, storetime, flag, stay_id, ed_hadm_id, intime, outtime."""
    L = L.filter(pl.col("ed_hadm_id").is_not_null()).with_columns(
        pl.col("labevent_id").cast(pl.Int64), pl.col("itemid").cast(pl.Int32), pl.col("specimen_id").cast(pl.Int64, strict=False),
        abn=(pl.col("flag").fill_null("") == "abnormal"), row_hadm=pl.col("hadm_id").cast(pl.Float64, strict=False).cast(pl.Int64)).drop("flag", "hadm_id")
    return L.with_columns(hadm_ok=(pl.col("row_hadm") == pl.col("ed_hadm_id")).fill_null(False),
                          other_hadm=(pl.col("row_hadm").is_not_null() & (pl.col("row_hadm") != pl.col("ed_hadm_id"))))


def lab_stay_table(L: pl.DataFrame, tp: str) -> pl.DataFrame:
    """시점 tp 의 체류 단위 표(조건별 상태 차이 플래그). L = prep_labs 결과."""
    t = t_expr(tp)
    charted = L.filter(pl.col("charttime") <= t)
    done = charted.filter(~pl.col("other_hadm"))                                  # FULL 출처 규칙: 다른 입원 번호가 붙은 행 제외
    st = done.filter(pl.col("storetime").is_not_null())                           # storetime 있는 행(FULL·A1' 공통 행 집합)
    full = st.filter(pl.col("storetime") <= t)
    base = done.group_by("stay_id").agg(pl.col("subject_id").first(), pl.len().alias("n_done"), pl.col("storetime").is_not_null().sum().alias("n_with_st"),
                                        (pl.col("storetime") > t).sum().alias("n_future"), pl.col("storetime").is_null().sum().alias("n_null"))
    excl = charted.group_by("stay_id").agg(pl.col("other_hadm").sum().alias("n_other_hadm"))
    fcnt = full.group_by("stay_id").agg(pl.len().alias("n_rows"), pl.col("specimen_id").drop_nulls().n_unique().alias("n_spec"),
                                        pl.col("specimen_id").is_null().sum().alias("n_spec_null"), (~pl.col("hadm_ok")).sum().alias("n_not_hadm_linked"))
    dup = full.group_by("stay_id", "specimen_id", "itemid").len().filter(pl.col("len") > 1).group_by("stay_id").agg((pl.col("len") - 1).sum().alias("n_dup_rows"))
    j = base
    for df in (excl, fcnt, dup, lab_state(full, "full"), lab_state(st, "a1"), lab_state(done, "a1null"), lab_state(full.filter(pl.col("hadm_ok")), "a4")):
        j = j.join(df, on="stay_id", how="left")
    E = lambda c: pl.col(c).fill_null("")  # noqa: E731  # 가시 결과 없음 = 이상 항목 집합 비어 있음
    j = j.with_columns(pl.col("n_rows", "n_spec", "n_spec_null", "n_not_hadm_linked", "n_dup_rows", "n_other_hadm").fill_null(0))
    return j.with_columns(
        d_a1=(E("abn_last_full") != E("abn_last_a1")), d_a1null=(E("abn_last_full") != E("abn_last_a1null")), d_a1_items=(E("items_full") != E("items_a1")),
        d_a5=(E("abn_last_full") != E("abn_any_full")), d_a15=(E("abn_last_full") != E("abn_any_a1")), d_a4=(E("abn_last_full") != E("abn_last_a4")),
        d_a4_items=(E("items_full") != E("items_a4")), no_visible_full=pl.col("items_full").is_null(), repeat=pl.col("repeat_full").fill_null(False))


def run_labs(sealed_out) -> dict:
    cols = ["labevent_id", "subject_id", "hadm_id", "specimen_id", "itemid", "charttime", "storetime", "flag", "stay_id", "ed_hadm_id", "intime", "outtime"]
    L = prep_labs(pl.scan_parquet(SEALED / "labs_ed72h.parquet").select(cols).filter(pl.col("ed_hadm_id").is_not_null()).collect())
    log("labs admitted rows", L.height)
    res = {"rows_admitted": L.height, "stays": L["stay_id"].n_unique(), "subjects": L["subject_id"].n_unique(),
           "rows_after_ed_exit_without_hadm_id(FULL 에 남음 — 다른 진료 혼입 가능분)": int(L.filter((pl.col("charttime") > pl.col("outtime")) & pl.col("row_hadm").is_null()).height),
           "rows_excluded_other_admission(FULL 출처 규칙)": int(L["other_hadm"].sum()), "rows_storetime_null": int(L["storetime"].null_count())}
    wide, item_break = None, None
    for tp in TP:
        j = pl.concat([lab_stay_table(L.filter(pl.col("stay_id") % NPART == k), tp) for k in range(NPART)])   # 체류는 서로 독립 → 묶음별 계산 후 이어 붙임(메모리 절감, 결과 동일)
        n = j.height
        sc1, sc2, sc4 = j.filter(pl.col("n_future") == 0), j.filter(~pl.col("repeat")), j.filter(pl.col("n_not_hadm_linked") == 0)
        rep = j.filter(pl.col("repeat"))
        fut = j.filter(pl.col("n_future") > 0)
        S = lambda c, d=j: int(d[c].sum())  # noqa: E731
        r = {"denominator_stays(t 까지 채취 검사 ≥1)": n, "subjects": j["subject_id"].n_unique(), "stays_with_storetime_row": int((j["n_with_st"] > 0).sum()),
             "stays_only_storetime_null_rows(분모에 포함, FULL·A1' 모두 빈 상태)": int((j["n_with_st"] == 0).sum()),
             "events_done": S("n_done"), "events_future(채취됨·저장 전)": S("n_future"), "events_storetime_null": S("n_null"),
             "pct_events_future": pc(S("n_future"), S("n_done")), "pct_events_storetime_null": pc(S("n_null"), S("n_done")),
             "stays_with_future_event": fut.height, "pct_stays_with_future_event": pc(fut.height, n),
             "stays_with_null_storetime_event": int((j["n_null"] > 0).sum()), "stays_no_visible_result_under_FULL": S("no_visible_full"),
             "A1_state_changed": S("d_a1"), "A1_pct": pc(S("d_a1"), n),
             "A1_among_stays_with_future_event": {"n": S("d_a1", fut), "den": fut.height, "pct": pc(S("d_a1", fut), fut.height)},
             "A1_visible_item_set_changed": S("d_a1_items"), "A1_items_pct": pc(S("d_a1_items"), n),
             "A1null_state_changed(민감도: 결측 행 포함)": S("d_a1null"), "A1null_pct": pc(S("d_a1null"), n),
             "A5_state_changed": S("d_a5"), "A5_pct": pc(S("d_a5"), n),
             "A5_among_stays_with_repeat": {"n": S("d_a5", rep), "den": rep.height, "pct": pc(S("d_a5", rep), rep.height)},
             "A1andA5_state_changed": S("d_a15"), "A1andA5_pct": pc(S("d_a15"), n),
             "A1_or_A5_union": int((j["d_a1"] | j["d_a5"]).sum()),
             "A1andA5_minus_union(기술 수치, 구간 없음)": S("d_a15") - int((j["d_a1"] | j["d_a5"]).sum()),
             "A2_duplicate_rows((검체,항목) 2행 이상의 초과분)": S("n_dup_rows"), "A2_stays_with_duplicate": int((j["n_dup_rows"] > 0).sum()),
             "A2_S_lab_effect": "구조적 0 — 판정 대상 아님(S_lab 은 항목 집합)",
             "panel_rows_per_specimen(중복 아님, 패널 구조)": round(S("n_rows") / max(1, S("n_spec")), 2), "rows_specimen_id_null": S("n_spec_null"),
             "A4_state_changed(hadm_id 일치만으로 연결)": S("d_a4"), "A4_pct": pc(S("d_a4"), n), "A4_visible_item_set_changed": S("d_a4_items"),
             "A4_items_pct": pc(S("d_a4_items"), n), "A4_visible_rows_without_hadm_link": S("n_not_hadm_linked"),
             "A4_pct_visible_rows_without_hadm_link": pc(S("n_not_hadm_linked"), S("n_rows")), "rows_other_admission_excluded": S("n_other_hadm"),
             "consistency_checks(정의상 0 이어야 함 — join·결측 처리 결함 검출용)": {
                 "SC1 저장 전 결과 없는 체류의 A1 변화": S("d_a1", sc1), "SC1_den": sc1.height, "SC2 반복 측정 없는 체류의 A5 변화": S("d_a5", sc2), "SC2_den": sc2.height,
                 "SC4 가시 행이 전부 hadm 일치인 체류의 A4 변화": S("d_a4", sc4), "SC4_den": sc4.height}}
        r["_touch_a1"] = round(100 * S("n_future") / max(1, S("n_done")), 3)       # A1': 저장 전 사건 / 채취 사건
        r["_touch_a4"] = round(100 * S("n_not_hadm_linked") / max(1, S("n_rows")), 3)  # A4: hadm 미연결 가시 행 / 가시 행
        r["_touch_a5"] = round(100 * rep.height / max(1, n), 3)                     # A5: 반복 측정 있는 체류 / 분모 체류
        res[tp] = r
        j.select("stay_id", "subject_id", "n_done", "n_future", "n_null", "n_rows", "n_spec", "n_dup_rows", "n_not_hadm_linked", *FLAGS).write_parquet(sealed_out / f"lab_stay_{tp}.parquet")
        sub = j.group_by("subject_id").agg(pl.len().alias(f"den_{tp}"), *[pl.col(c).sum().alias(f"{c}_{tp}") for c in FLAGS])
        wide = sub if wide is None else wide.join(sub, on="subject_id", how="full", coalesce=True)
        if tp == "6h":                                                            # 항목별 분해(체류×항목)
            t, ibs = t_expr(tp), []
            for k in range(NPART):
                st = L.filter((pl.col("stay_id") % NPART == k) & (pl.col("charttime") <= t) & ~pl.col("other_hadm") & pl.col("storetime").is_not_null())
                a = st.filter(pl.col("storetime") <= t).sort("charttime", "storetime", "labevent_id").group_by("stay_id", "itemid").agg(pl.col("abn").last().alias("f"))
                b = st.sort("charttime", "storetime", "labevent_id").group_by("stay_id", "itemid").agg(pl.col("abn").last().alias("a"))
                ibs.append(b.join(a, on=["stay_id", "itemid"], how="left").with_columns(
                    kind=pl.when(pl.col("f").is_null() & pl.col("a")).then(pl.lit("저장 전인데 이상 flag 로 보임")).when(pl.col("f").is_null()).then(pl.lit("저장 전인데 이상 flag 없음으로 보임"))
                    .when(pl.col("f") != pl.col("a")).then(pl.lit("이전 값 대신 새 값(이상 flag 여부 뒤바뀜)")).otherwise(pl.lit("same"))).filter(pl.col("kind") != "same").select("stay_id", "itemid", "kind"))
            item_break = pl.concat(ibs)
        log("labs", tp, "den", n, "A1'", r["A1_pct"], "A1null", r["A1null_pct"], "A5", r["A5_pct"], "A4", r["A4_pct"])
    names = pl.read_csv(HOSP / "d_labitems.csv.gz", infer_schema_length=0).select(pl.col("itemid").cast(pl.Int32), "label", "fluid")
    top = item_break.filter(pl.col("kind") != "저장 전인데 이상 flag 없음으로 보임").group_by("itemid").agg(pl.len().alias("n"), pl.col("stay_id").n_unique().alias("stays")).sort("n", descending=True).head(15).join(names, on="itemid", how="left").sort("n", descending=True)
    res["A1_6h_item_level"] = {"by_kind(체류×항목)": dict(item_break.group_by("kind").len().iter_rows()),
                               "top15_items(이상 flag 여부가 달라 보이는 항목)": [{"itemid": str(i), "label": lb, "fluid": fl, "n": n_, "stays": s} for i, n_, s, lb, fl in top.iter_rows()]}
    # 환자 단위 군집 부트스트랩(모든 시점·조건이 같은 재표집 가중치 공유)
    wide = wide.fill_null(0).sort("subject_id")
    n_sub = wide.height
    keys = [(c, tp) for tp in TP for c in FLAGS]
    NUM = np.stack([wide[f"{c}_{tp}"].to_numpy().astype(np.float64) for c, tp in keys], axis=1)
    DEN = np.stack([wide[f"den_{tp}"].to_numpy().astype(np.float64) for _, tp in keys], axis=1)
    rng = np.random.default_rng(SEED)
    B = np.empty((NBOOT, len(keys)))
    for s in range(0, NBOOT, 200):
        W = np.stack([np.bincount(rng.integers(0, n_sub, n_sub), minlength=n_sub) for _ in range(200)]).astype(np.float64)
        B[s:s + 200] = 100 * (W @ NUM) / (W @ DEN)
    ci = {f"{c}@{tp}": {"pct": round(100 * NUM[:, i].sum() / DEN[:, i].sum(), 3), "ci95": [round(float(np.percentile(B[:, i], 2.5)), 3), round(float(np.percentile(B[:, i], 97.5)), 3)],
                        "stays_changed": int(NUM[:, i].sum()), "den": int(DEN[:, i].sum())} for i, (c, tp) in enumerate(keys)}
    res["grades_6h"] = {c: grade(ci[f"{k}@6h"], touch) for c, k, touch in (
        ("A1'", "d_a1", res["6h"]["_touch_a1"]), ("A4", "d_a4", res["6h"]["_touch_a4"]), ("A5", "d_a5", res["6h"]["_touch_a5"]))}
    for v in ci.values():                                                           # 가림: 변화 체류(또는 보수)가 1~9 면 비율·구간도 가림
        if small(v["stays_changed"], v["den"]):
            v["pct"], v["ci95"] = "<10건", "<10건"
    h2, idx = {}, {k: i for i, k in enumerate(keys)}
    for a, b_ in (("6h", "12h"), ("12h", "24h"), ("24h", "48h")):
        d = B[:, idx[("d_a1", a)]] - B[:, idx[("d_a1", b_)]]
        h2[f"A1 {a} − {b_} (%p)"] = {"diff": round(float(100 * NUM[:, idx[("d_a1", a)]].sum() / DEN[:, idx[("d_a1", a)]].sum() - 100 * NUM[:, idx[("d_a1", b_)]].sum() / DEN[:, idx[("d_a1", b_)]].sum()), 3), "ci95": [round(float(np.percentile(d, 2.5)), 3), round(float(np.percentile(d, 97.5)), 3)]}
    res["bootstrap"] = {"unit": "subject_id", "n_subjects": n_sub, "n_boot": NBOOT, "seed": SEED, "primary": "d_a1@6h", "ci": ci, "H2_time_trend": h2,
                        "H2_rule": "인접 차이 3개의 95% 구간 하한이 모두 0 초과 → '추세 관찰', 아니면 '단조 추세 불확실'",
                        "H2_result": "추세 관찰" if all(v["ci95"][0] > 0 for v in h2.values()) else "단조 추세 불확실",
                        "note": "주 추정치(d_a1@6h) 외 모든 구간은 비보정 탐색 결과. 시점마다 분모 체류가 다름"}
    return res


def run_rad(sealed_out) -> dict:
    R = pl.read_parquet(SEALED / "radiology_ed72h.parquet").filter(pl.col("ed_hadm_id").is_not_null())
    pairs = pl.read_parquet(SEALED / "addendum_pairs.parquet").select("child", "parent")
    pe = pl.read_parquet(SEALED / "ext_pe_labels.parquet").select("note_id", pl.col("Type_of_PE").str.to_lowercase().str.strip_chars().replace_strict(PE_CLASS, default="INVALID").alias("pe"))
    R = R.join(pe, on="note_id", how="left").join(pairs.select(pl.col("child").alias("note_id"), pl.lit(True).alias("has_parent")), on="note_id", how="left")
    R = R.with_columns(rank=pl.col("pe").replace_strict(PE_RANK, default=0).cast(pl.Int32))
    res = {"notes_admitted_ed72h": R.height, "note_type": dict(R["note_type"].value_counts().iter_rows()), "storetime_null": int(R["storetime"].null_count()),
           "ext_pe_reports_in_scope": int(R["pe"].is_not_null().sum()), "ext_pe_class_in_scope": dict(R.filter(pl.col("pe").is_not_null())["pe"].value_counts().iter_rows()),
           "ext_pe_label_INVALID(매핑 밖 값)": int((R["pe"] == "INVALID").sum()),
           "S_pe_rule": "체류 내 가시 CTPA 원본 판독 라벨의 최대 등급. 순서 POS>EQUIV>CHRONIC>NEG 는 표시용(급성을 배제하지 못한 상태를 만성 확정보다 위에 둠) — 의학적 판단 아님",
           "time_caveat": "추가 판독(AR)과 원본(RR)의 storetime 이 같음(1단계) — 추가 판독이 있는 원본의 최초 저장 시각이 덮였을 가능성. 영상 A1 결과에도 같은 단서"}
    for tp in TP:
        t = t_expr(tp)
        done = R.filter(pl.col("charttime") <= t)
        full = done.filter(pl.col("storetime").is_not_null() & (pl.col("storetime") <= t))
        g = lambda df, s: df.group_by("stay_id").agg((pl.col("note_type") == "RR").sum().alias(f"n_rr_{s}"), (pl.col("note_type") == "AR").sum().alias(f"n_ar_{s}"),  # noqa: E731
                                                     ((pl.col("note_type") == "AR") & pl.col("has_parent").is_null()).sum().alias(f"n_ar_orphan_{s}"),
                                                     pl.col("rank").max().alias(f"pe_{s}"), pl.col("pe").is_not_null().sum().alias(f"n_ctpa_{s}"))
        j = done.group_by("stay_id").agg(pl.col("subject_id").first(), (pl.col("storetime") > t).sum().alias("n_future")).join(g(full, "full"), on="stay_id", how="left").join(g(done, "a1"), on="stay_id", how="left")
        j = j.with_columns(pl.col("^n_.*$").fill_null(0), pl.col("^pe_.*$").fill_null(0))
        n = j.height
        pd_ = j.filter(pl.col("n_ctpa_a1") > 0)
        chg = int((pd_["pe_full"] != pd_["pe_a1"]).sum())
        res[tp] = {"denominator_stays(t 까지 촬영 영상 ≥1)": n, "stays_with_future_report": int((j["n_future"] > 0).sum()), "A1_doc_set_changed_pct": pc((j["n_future"] > 0).sum(), n),
                   "reports_done": int(j["n_rr_a1"].sum() + j["n_ar_a1"].sum()), "reports_future": int(j["n_future"].sum()),
                   "pct_reports_future": pc(j["n_future"].sum(), j["n_rr_a1"].sum() + j["n_ar_a1"].sum()),
                   "A2/A3a_stays_docs_gt_exam_events(추가 판독이 문서 수를 늘림)": int((j["n_ar_full"] > 0).sum()), "A2_rad_pct": pc((j["n_ar_full"] > 0).sum(), n),
                   "A4_AR_docs_source_unknown_if_parent_link_removed": int(j["n_ar_full"].sum()), "AR_without_parent_link": int(j["n_ar_orphan_full"].sum()),
                   "S_pe": {"stays_with_ctpa_done": pd_.height, "A1_state_changed": chg, "A1_pct": pc(chg, pd_.height), "A1_wilson95": wilson(chg, pd_.height),
                            "A1_POS_visible_before_stored": int(((pd_["pe_a1"] == 4) & (pd_["pe_full"] != 4)).sum()),
                            "A1_NEG_visible_before_stored": int(((pd_["pe_a1"] == 1) & (pd_["pe_full"] == 0)).sum())},
                   "consistency_check SC_rad 저장 전 판독 없는 체류의 문서 집합 변화(0 이어야 함)": int(j.filter(pl.col("n_future") == 0).filter((pl.col("n_rr_full") != pl.col("n_rr_a1")) | (pl.col("n_ar_full") != pl.col("n_ar_a1"))).height)}
        j.write_parquet(sealed_out / f"rad_stay_{tp}.parquet")
        log("rad", tp, n)
    return res


def correction_table(x: pl.DataFrame) -> dict:
    """x 열: gold, p_pred, c_pred(추출기 범주), time_distinct, in_scope. 사전 고정 규칙으로 후보 집계."""
    n = x.height
    definite = x.filter(pl.col("c_pred").is_in(DEFINITE))
    primary = definite.filter((pl.col("p_pred") == pl.col("gold")) & (pl.col("c_pred") != pl.col("p_pred")))     # 같은 추출기끼리 비교 + 원본 추출이 정답과 일치
    same_tool = definite.filter(pl.col("p_pred").is_in(DEFINITE) & (pl.col("c_pred") != pl.col("p_pred")))
    vs_gold = definite.filter(pl.col("c_pred") != pl.col("gold"))                                                 # 1차본 정의(병기): 추출기 오류 혼입
    posneg = primary.filter(((pl.col("p_pred") == "POS") & (pl.col("c_pred") == "NEG")) | ((pl.col("p_pred") != "POS") & (pl.col("c_pred") == "POS")))
    # 조건별 사건 상태(FULL 결합 규칙: 추가 판독 추출값이 확정 범주면 그것, 아니면 원본 전문가 라벨)
    y = x.with_columns(full=pl.when(pl.col("c_pred").is_in(DEFINITE)).then(pl.col("c_pred")).otherwise(pl.col("gold")), a3b=pl.col("gold"))
    y = y.with_columns(a3a=pl.when(pl.col("c_pred").is_in(DEFINITE) & (pl.col("c_pred").replace_strict(PE_RANK, default=0) > pl.col("gold").replace_strict(PE_RANK, default=0)))
                       .then(pl.col("c_pred")).otherwise(pl.col("gold")))
    return {"pairs": n, "parent_gold": dict(x["gold"].value_counts().iter_rows()),
            "parent_extractor_equals_gold_class": int((x["p_pred"] == x["gold"]).sum()), "pct_parent_extractor_equals_gold": pc((x["p_pred"] == x["gold"]).sum(), n),
            "addendum_pred": dict(x["c_pred"].value_counts().iter_rows()), "addendum_no_pe_mention": int((x["c_pred"] == "NO_MENTION").sum()),
            "pct_addendum_no_pe_mention": pc((x["c_pred"] == "NO_MENTION").sum(), n), "addendum_definite_pe_status(확인 가능 건수)": definite.height,
            "PRIMARY_candidates(원본 추출=정답 그리고 추가 판독 추출≠원본 추출)": primary.height, "primary_wilson95_pct_of_pairs": wilson(primary.height, n),
            "primary_pos_neg_flip": posneg.height, "same_tool_candidates(추가 판독 추출≠원본 추출)": same_tool.height,
            "vs_gold_candidates(추가 판독 추출≠원본 정답, 추출기 오류 혼입)": vs_gold.height,
            "events_FULL_ne_A3b(추가 판독 무시 시 상태 다름)": int((y["full"] != y["a3b"]).sum()), "events_FULL_ne_A3a(독립 문서 최대 등급 시 상태 다름)": int((y["full"] != y["a3a"]).sum()),
            "pairs_with_distinct_addendum_time": int(x["time_distinct"].sum()),
            "patients": x["subject"].n_unique() if "subject" in x.columns else None,
            "notes": "Wilson 구간은 쌍 독립 가정·추출기 오류 미보정. 원본 정답 EQUIV 는 추출 범주(UNCERTAIN)와 이름이 달라 PRIMARY 에서 구조적으로 제외됨"}


def run_correction(sealed_out) -> dict:
    """A3: Ext-PE 원본 판독(전문가 라벨) + 연결된 추가 판독(AR). 추가 판독 본문의 상태 = 동결 추출기 v3b 출력(추가 판독 본문에는 미검증) → 미검증 후보 수로만 보고."""
    sys.path.insert(0, EXP02)
    import ext_pe_eval_v3 as V3                                            # 기존 동결 코드(읽기 전용 import)
    pairs = pl.read_parquet(SEALED / "addendum_pairs.parquet")
    pe = pl.read_parquet(SEALED / "ext_pe_labels.parquet").select("note_id", pl.col("Type_of_PE").str.to_lowercase().str.strip_chars().replace_strict(PE_CLASS, default="INVALID").alias("gold"))
    tx = pl.read_parquet(SEALED / "radiology_text_subset.parquet", columns=["note_id", "text"])
    scope = set(pl.read_parquet(SEALED / "radiology_ed72h.parquet").filter(pl.col("ed_hadm_id").is_not_null())["note_id"].to_list())
    d = pairs.join(pe, left_on="parent", right_on="note_id").join(tx.rename({"text": "p_text"}), left_on="parent", right_on="note_id").join(tx.rename({"text": "c_text"}), left_on="child", right_on="note_id")
    rows = []
    for r in d.iter_rows(named=True):
        pp, _ = V3.predict_variant(r["p_text"], "v3b")
        cp, _ = V3.predict_variant(r["c_text"], "v3b")
        rows.append({"parent": r["parent"], "child": r["child"], "gold": r["gold"], "p_pred": PRED_CLASS[pp], "c_pred": PRED_CLASS[cp],
                     "time_distinct": r["c_storetime"] != r["p_storetime"], "in_scope": r["parent"] in scope, "subject": r["c_subject_id"],
                     "parent_mentions_addendum": "addendum" in (r["p_text"] or "").lower()})
    x = pl.DataFrame(rows)
    x.write_parquet(sealed_out / "correction_pe_pairs.parquet")
    allp = correction_table(x)
    return {"label": "UNVERIFIED_CANDIDATE — 추출기 v3b 는 원본 판독 본문으로만 검증됨. 추가 판독 본문 정확도 미검증, 사람 검토 없음. '정정으로 PE 상태가 바뀐 비율'이 아니라 '미검증 후보 수'",
            "population": "Ext-PE 원본 판독 중 추가 판독이 연결된 전체 쌍(ED 72시간·입원 범위로 제한하지 않음). 범위 안 쌍은 별도 표",
            "all_pairs": allp, "in_ed72h_admitted_scope(소표본 — 비율 해석 금지)": correction_table(x.filter(pl.col("in_scope"))),
            "parent_text_already_mentions_addendum": int(x["parent_mentions_addendum"].sum()),
            "parent_mention_caveat": "원본 본문이 이미 추가 판독을 언급하면 Ext-PE 정답에 그 내용이 반영됐을 수 있음",
            "temporal_reconstruction": "NOT_EVALUABLE — 추가 판독의 charttime·storetime 이 원본과 전부 같음. 정정 전 상태가 언제까지 유효했는지 복원 불가. 시점별 S_pe 의 A3 효과는 계산하지 않음",
            "criterion": "PRIMARY 후보 < 30 → PE 한정 정정 분석 포기(실행 가능성 기준, 통계적 근거 아님)", "criterion_met(PRIMARY ≥ 30)": bool(allp["PRIMARY_candidates(원본 추출=정답 그리고 추가 판독 추출≠원본 추출)"] >= 30)}


def main(run_id: str):
    out, sealed_out = OUT / f"s4_{run_id}", SEALED / f"s4_{run_id}"
    if out.exists() or sealed_out.exists():
        raise SystemExit(f"이미 있는 실행 식별자: {run_id} — 덮어쓰지 않음")
    out.mkdir(parents=True)
    sealed_out.mkdir(mode=0o700)
    import graph_change as GC
    labs = run_labs(sealed_out)
    dump(labs, sealed_out / "labs_result_unmasked.json")                            # 중간 저장(봉인) — 뒤 단계 실패 시 재사용
    rad = run_rad(sealed_out)
    cor = run_correction(sealed_out)
    res = {"run_id": run_id, "experiment": "EXP-MAI-004", "labs": labs, "radiology": rad, "correction_pe": cor, "kg_relation_status(지식 관계 사용 여부 — 실제 조회값)": GC.kg_relation_status(),
           "clinical_label": "없음 — 사건 처리 영향만(임상 성능 NOT_EVALUATED)", "masking": "정수 1~9 는 전부 '<10'"}
    dump(mask_small(res), out / "s4_ablation.json")
    ci = labs["bootstrap"]["ci"]
    lohi = lambda k: ci[k]["ci95"] if isinstance(ci[k]["ci95"], list) else ["<10건", "<10건"]  # noqa: E731
    with open(out / "s4_ablation_table.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["timepoint", "denominator_stays", "pct_stays_with_future_event", "A1_pct", "A1_ci95_lo", "A1_ci95_hi", "A1null_pct", "A5_pct", "A5_ci95_lo", "A5_ci95_hi", "A1andA5_pct",
                    "A4_hadm_only_pct", "A4_ci95_lo", "A4_ci95_hi", "A2_duplicate_rows", "panel_rows_per_specimen", "pct_events_future", "rad_A1_docset_pct", "S_pe_A1_pct"])
        for tp in TP:
            r = labs[tp]
            w.writerow(mask_small([tp, r["denominator_stays(t 까지 채취 검사 ≥1)"], r["pct_stays_with_future_event"], r["A1_pct"], *lohi(f"d_a1@{tp}"), r["A1null_pct"], r["A5_pct"],
                                   *lohi(f"d_a5@{tp}"), r["A1andA5_pct"], r["A4_pct"], *lohi(f"d_a4@{tp}"), r["A2_duplicate_rows((검체,항목) 2행 이상의 초과분)"],
                                   r["panel_rows_per_specimen(중복 아님, 패널 구조)"], r["pct_events_future"], rad[tp]["A1_doc_set_changed_pct"], rad[tp]["S_pe"]["A1_pct"]]))
    log("DONE", out)


if __name__ == "__main__":
    main(sys.argv[1])
