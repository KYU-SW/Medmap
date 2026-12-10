"""BASE-19 A — 자체 통계 모델 2 v2: 검사 주문·가용·결과 분포, 전체 검사 · 판단 시점 여러 개 · 환자 단위 5분할 (2026-12-05, 79회차).

사용자 지시(2026-12-05) 반영 — 기존 결과는 보존(prior.sqlite lab_lik 의 MCMED_ED·MIMIC4_INPT(상위 150) 행 무변경, 새 표 lab_lik2·lab_lik2_fold 에만 씀):
  1) 검사 상위 N 제한 없음: 자료에 있는 모든 검사 항목. 제외는 사유별로 따로 센다
     (NO_GROUP 공통 검사 개념 연결 불가 · NO_STORETIME/NO_RESULT_TIME 결과 가용 시각 불명 · PENDING τ 시점 대기 ·
      NO_REF 수치는 있으나 기준범위·이상 표지 없음(단위·기준 해석 불가) · QUAL_UNRECOGNIZED 정성 결과 해석 규칙 없음 ·
      표본 부족 = 분모 30 방문·10 환자(승인 기준) 미달 — 표에는 저장하되 엔진이 쓰지 않음).
  2) 판단 시점 τ 여러 개(입원 24h = 기존 비교 기준 보존):
     MIMIC-IV 입원 MIMIC4_INPT_T06/T24/T48(입원 + 6·24·48시간) · MIMIC4_INPT_EDOUT(응급실 퇴실 시각, 응급실 경유 입원만)
     MC-MED 응급실 MCMED_ED_A2H/A4H(도착 + 2·4시간) · MCMED_ED_DISPO(퇴실 결정 = 기존 기준).
     입력은 τ 이전 결과만(가용 시각 = MIMIC storetime, MC-MED Result_time). 질환 라벨 = 퇴원/방문 진단 코드(라벨에만).
  3) 환자 단위 5분할(fold = md5('B19K|'+환자)) 별 집계를 lab_lik2_fold 에 저장 → k 를 개발 자료 안 분할 검증 로그 우도로 선택(k_select_dev.py).
  4) 정성 결과(수치 없음)는 '결과 있음'으로 보고 labs_b19.qualitative 로 정상/이상을 대칭으로 판정, 해석 못 하면 UNKNOWN
     (v1 은 수치 없는 결과를 '대기'로 셌음 — 결함 수정, v1 결과는 보존).
  MIMIC 입원 연결: hadm_id 행 + hadm_id 없는 같은 환자 행 중 응급실 등록 ~ τ 사이(입원 전 응급실 검사).
결과(방문당 첫 가용 결과, 가용 시각 순) 상태: ABNORMAL_HIGH/LOW/ABNORMAL/NORMAL/UNKNOWN, 주문만 = ORDERED. 주문 없음·대기는 정상 아님.
실행: tools/safe_run.py 경유(제한 자료). 출력 숫자만 outputs/s3_lab_full/lablik_v2_<cohort>.json.
사용: python build_lablik_v2.py mimic | mcmed
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import sys
import time
from collections import defaultdict
from pathlib import Path

import polars as pl

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
sys.path.insert(0, str(EXP / "base19_eval" / "tools"))
sys.path.insert(0, str(EXP / "base19_engine" / "extract"))
import b19_guard as G  # noqa: E402
import labs_b19 as LB  # noqa: E402

KB = Path.home() / "medmap_ext_data" / "cache" / "b19_kb" / "kb.sqlite"
OUT = Path.home() / "medmap_ext_data" / "cache" / "b19_stats" / "prior.sqlite"
H = Path.home() / "medmap_ext_data" / "mimic4" / "mimiciv_3.1" / "hosp"
LABPQ = Path.home() / "medmap_ext_data" / "cache" / "b19_conv" / "mimic4_labevents_dev.parquet"
MC = Path(__import__("os").path.expanduser("~/medmap_ext_data/downloads_mirror/mc-med"))
REPD = EXP / "base19_eval" / "outputs" / "s3_lab_full"
HIER = ("SNOMEDCT_US", "MSH", "ICD10CM", "NCI")
MIN_VIS, MIN_PAT = 30, 10
STATES = ("ABNORMAL_HIGH", "ABNORMAL_LOW", "ABNORMAL", "NORMAL", "UNKNOWN")
NCHUNK = 8


def fold_of(pid) -> int:
    return int(hashlib.md5(f"B19K|{pid}".encode()).hexdigest()[:8], 16) % 5


class Concepts:
    def __init__(self, kb):
        self.code2cui = defaultdict(set)
        for cid, sysn, code in kb.execute("SELECT cid, sys, code FROM source_id WHERE sys IN ('ICD9CM','ICD10CM')"):
            self.code2cui[(sysn, code.replace(".", "").upper())].add(cid)
        self.par = defaultdict(set)
        for c, p in kb.execute(f"SELECT child, parent FROM uhier WHERE sab IN ({','.join('?' * len(HIER))})", HIER):
            self.par[c].add(p)
        self.cache = {}

    def __call__(self, sysn, code):   # build_prior/build_lablik 와 같은 규칙(가장 긴 접두 일치 → 상위 3단계)
        k = (sysn, str(code).replace(".", "").strip().upper())
        if k not in self.cache:
            cs = self.code2cui.get(k, set())
            for L in range(len(k[1]) - 1, 2, -1):
                if cs:
                    break
                cs = self.code2cui.get((sysn, k[1][:L]), set())
            out, fr = set(cs), set(cs)
            for _ in range(3):
                fr = {p for x in fr for p in self.par.get(x, ())} - out
                out |= fr
            self.cache[k] = frozenset(out)
        return self.cache[k]


# 표준 정성 결과 용어(검사 보고 관용어) — 정상·이상 양쪽을 같이 둬서 한쪽만 판정되는 편향을 막는다. 애매한 것(TRACE·FEW·색·혼탁 등)은 넣지 않음(UNKNOWN).
QUAL_NORMAL = {"NEG", "NEGATIVE", "NONE", "NONE SEEN", "NOT SEEN", "NOT DETECTED", "NONREACTIVE", "NON-REACTIVE", "NON REACTIVE",
               "NO GROWTH", "ABSENT", "NOT PRESENT", "NORMAL", "WNL", "UNDETECTABLE", "NONE DETECTED", "NEGATIVE FOR"}
QUAL_ABN = {"POS", "POSITIVE", "DETECTED", "REACTIVE", "PRESENT", "1+", "2+", "3+", "4+", "SMALL", "MOD", "MODERATE", "LARGE",
            "ABNORMAL", "HIGH", "LOW"}
CMP_RX = r"^\s*([<>]=?)\s*([0-9]*\.?[0-9]+)\s*$"


def qual_map(values):
    """수치 없는 결과 문자열 → 상태. 1) 비교 기호 수치('<0.3')는 수치 판정으로 넘기려고 'CMP' 표시 2) 표준 용어 3) labs_b19.qualitative 4) UNKNOWN."""
    import re
    m = {}
    for v in values:
        if v is None:
            continue
        t = " ".join(str(v).strip().upper().rstrip(".").split())
        if re.match(CMP_RX, t):
            m[v] = "CMP"
        elif t in QUAL_NORMAL:
            m[v] = "NORMAL"
        elif t in QUAL_ABN:
            m[v] = "ABNORMAL_HIGH" if t == "HIGH" else ("ABNORMAL_LOW" if t == "LOW" else "ABNORMAL")
        else:
            q = LB.qualitative(str(v).strip())
            m[v] = q if q else "UNKNOWN"
    return m


def cmp_value(col):
    """'<0.3' → 0.3 의 바로 아래, '>1000' → 바로 위(검출 한계 밖 수치를 기준범위로 판정)."""
    sign = pl.col(col).str.extract(CMP_RX, 1)
    num = pl.col(col).str.extract(CMP_RX, 2).cast(pl.Float64, strict=False)
    return pl.when(sign.str.starts_with("<")).then(num * 0.999999).when(sign.str.starts_with(">")).then(num * 1.000001).otherwise(None)


def state_expr():
    """labs_b19.interpret 와 같은 판정(수치) — 벡터화. flag 는 MIMIC 'abnormal' / MC-MED 표지."""
    v, lo, hi = pl.col("v"), pl.col("lo"), pl.col("hi")
    ab = pl.col("flag_ab")
    return (pl.when(ab & lo.is_not_null() & (v < lo)).then(pl.lit("ABNORMAL_LOW"))
            .when(pl.col("flag_h")).then(pl.lit("ABNORMAL_HIGH"))
            .when(pl.col("flag_l")).then(pl.lit("ABNORMAL_LOW"))
            .when(ab & hi.is_not_null() & (v > hi)).then(pl.lit("ABNORMAL_HIGH"))
            .when(ab).then(pl.lit("ABNORMAL"))
            .when(lo.is_not_null() & hi.is_not_null() & (v < lo)).then(pl.lit("ABNORMAL_LOW"))
            .when(lo.is_not_null() & hi.is_not_null() & (v > hi)).then(pl.lit("ABNORMAL_HIGH"))
            .when(lo.is_not_null() & hi.is_not_null()).then(pl.lit("NORMAL"))
            .otherwise(pl.lit("UNKNOWN")))


def ensure_tables(db):
    db.execute("CREATE TABLE IF NOT EXISTS lab_lik2(cohort TEXT, cid TEXT, lgid TEXT, n_vis_d INT, n_pat_d INT, n_ord INT, n_pat_ord INT, "
               "n_avail INT, n_pat_avail INT, n_high INT, n_low INT, n_abn_other INT, n_norm INT, n_unk INT)")
    db.execute("CREATE TABLE IF NOT EXISTS lab_lik2_fold(cohort TEXT, cid TEXT, lgid TEXT, fold INT, n_vis_d INT, n_ord INT, "
               "n_avail INT, n_high INT, n_low INT, n_abn_other INT, n_norm INT, n_unk INT)")
    db.execute("CREATE INDEX IF NOT EXISTS i_ll2 ON lab_lik2(cid, lgid, cohort)")
    db.execute("CREATE INDEX IF NOT EXISTS i_ll2f ON lab_lik2_fold(cohort, lgid, cid)")


SUMS = [pl.len().alias("n_ord"), (pl.col("st") != "ORDERED").sum().alias("n_avail"),
        (pl.col("st") == "ABNORMAL_HIGH").sum().alias("n_high"), (pl.col("st") == "ABNORMAL_LOW").sum().alias("n_low"),
        (pl.col("st") == "ABNORMAL").sum().alias("n_abn_other"), (pl.col("st") == "NORMAL").sum().alias("n_norm"),
        (pl.col("st") == "UNKNOWN").sum().alias("n_unk")]
SC = ["n_ord", "n_avail", "n_high", "n_low", "n_abn_other", "n_norm", "n_unk"]


def aggregate_write(db, cohort, vs, vd, st, rep):
    """vs(vid,pid,fold) · vd(vid,cid) · st(vid,lgid,st) → lab_lik2·lab_lik2_fold. 질환 분모 30 방문·10 환자 미달은 저장 안 함(v1 과 같음)."""
    db.execute("DELETE FROM lab_lik2 WHERE cohort=?", (cohort,))
    db.execute("DELETE FROM lab_lik2_fold WHERE cohort=?", (cohort,))
    dstat = vd.join(vs, on="vid").group_by("cid").agg([pl.len().alias("n_vis_d"), pl.col("pid").n_unique().alias("n_pat_d")])
    keep = dstat.filter((pl.col("n_vis_d") >= MIN_VIS) & (pl.col("n_pat_d") >= MIN_PAT))
    vdk = vd.join(keep.select("cid"), on="cid")
    dfold = vdk.join(vs, on="vid").group_by(["cid", "fold"]).agg(pl.len().alias("n_vis_d"))
    afold = vs.group_by("fold").agg(pl.len().alias("n_vis_d")).with_columns(pl.lit("ALL").alias("cid"))
    N, NP = vs.height, vs["pid"].n_unique()
    rep.update({"visits": N, "patients": NP, "disease_concepts": dstat.height, "disease_concepts_kept": keep.height,
                "disease_concepts_dropped_min_sample": dstat.height - keep.height})
    stv = st.join(vs, on="vid")
    gsize = stv.group_by("lgid").agg(pl.len().alias("n")).sort("n", descending=True)
    chunks, cur, acc = [], [], 0
    for g, n in gsize.iter_rows():
        cur.append(g)
        acc += n
        if acc >= 120_000:
            chunks.append(cur)
            cur, acc = [], 0
    if cur:
        chunks.append(cur)
    nrow = nfold = 0
    for ch in chunks:
        s = stv.filter(pl.col("lgid").is_in(ch))
        j = s.join(vdk, on="vid")
        tot = j.group_by(["cid", "lgid"]).agg(SUMS + [pl.col("pid").n_unique().alias("n_pat_ord"),
                                                      pl.col("pid").filter(pl.col("st") != "ORDERED").n_unique().alias("n_pat_avail")])
        tot = tot.join(keep, on="cid")
        fo = j.group_by(["cid", "lgid", "fold"]).agg(SUMS).join(dfold, on=["cid", "fold"])
        at = s.group_by("lgid").agg(SUMS + [pl.col("pid").n_unique().alias("n_pat_ord"),
                                            pl.col("pid").filter(pl.col("st") != "ORDERED").n_unique().alias("n_pat_avail")])
        at = at.with_columns([pl.lit("ALL").alias("cid"), pl.lit(N).alias("n_vis_d"), pl.lit(NP).alias("n_pat_d")])
        af = s.group_by(["lgid", "fold"]).agg(SUMS).with_columns(pl.lit("ALL").alias("cid")).join(afold, on=["cid", "fold"])
        cols = ["cid", "lgid", "n_vis_d", "n_pat_d", "n_ord", "n_pat_ord", "n_avail", "n_pat_avail", "n_high", "n_low", "n_abn_other", "n_norm", "n_unk"]
        fcols = ["cid", "lgid", "fold", "n_vis_d"] + SC
        rows = [(cohort, *r) for r in pl.concat([tot.select(cols), at.select(cols)], how="vertical_relaxed").iter_rows()]
        frows = [(cohort, *r) for r in pl.concat([fo.select(fcols), af.select(fcols)], how="vertical_relaxed").iter_rows()]
        db.executemany(f"INSERT INTO lab_lik2 VALUES({','.join('?' * 14)})", rows)
        db.executemany(f"INSERT INTO lab_lik2_fold VALUES({','.join('?' * 12)})", frows)
        db.commit()
        nrow += len(rows)
        nfold += len(frows)
    est = db.execute("SELECT COUNT(*), COUNT(DISTINCT lgid), COUNT(DISTINCT cid) FROM lab_lik2 WHERE cohort=? AND cid!='ALL' AND n_avail>=? AND n_pat_avail>=? "
                     "AND n_high+n_low+n_abn_other+n_norm>=?", (cohort, MIN_VIS, MIN_PAT, MIN_VIS)).fetchone()
    allg = db.execute("SELECT COUNT(DISTINCT lgid) FROM lab_lik2 WHERE cohort=? AND cid='ALL'", (cohort,)).fetchone()[0]
    st_all = st.group_by("st").agg(pl.len().alias("n"))
    rep.update({"rows": nrow, "fold_rows": nfold, "lab_groups_present": allg, "lab_groups_with_estimable_row": est[1],
                "lab_groups_sample_insufficient_everywhere": allg - est[1], "estimable_rows": est[0], "estimable_diseases": est[2],
                "visit_group_states": {k: int(n) for k, n in st_all.iter_rows()}})


def first_state(df):
    """df(vid,lgid,t_avail,avail,st) → 방문·검사 그룹당 첫 가용 결과 상태(가용 시각 순), 가용 결과 없으면 ORDERED."""
    a = df.filter(pl.col("avail")).group_by(["vid", "lgid"]).agg(pl.col("st").sort_by(["t_avail", "st"]).first())
    o = df.select(["vid", "lgid"]).unique().join(a, on=["vid", "lgid"], how="left").with_columns(pl.col("st").fill_null("ORDERED"))
    return o


def run_mimic(db, kb, conc):
    adm = pl.read_csv(H / "admissions.csv.gz", columns=["subject_id", "hadm_id", "admittime", "edregtime", "edouttime"], infer_schema=False)
    adm = adm.with_columns([pl.col("subject_id").cast(pl.Int64), pl.col("hadm_id").cast(pl.Int64)])
    allowed = {s for s in adm["subject_id"].unique().to_list() if G.mimic4_allowed(int(s))}
    adm = adm.filter(pl.col("subject_id").is_in(list(allowed)))
    adm = adm.with_columns([pl.col(c).str.to_datetime(strict=False) for c in ("admittime", "edregtime", "edouttime")])
    hadms = set(adm["hadm_id"].to_list())
    dx = pl.read_csv(H / "diagnoses_icd.csv.gz", columns=["hadm_id", "icd_code", "icd_version"], infer_schema=False)
    vids, cids = [], []
    for h, code, ver in dx.iter_rows():
        h = int(h)
        if h in hadms:
            for c in conc("ICD9CM" if ver == "9" else "ICD10CM", code):
                vids.append(h)
                cids.append(c)
    del dx
    vd = pl.DataFrame({"vid": vids, "cid": cids}).unique()
    del vids, cids
    item2g = {}
    for (code,) in kb.execute("SELECT DISTINCT code FROM lab_name WHERE dataset='MIMIC4'"):
        g = LB.lgid_of("MIMIC4", code)
        if g:
            item2g[int(code)] = g
    taus = {"MIMIC4_INPT_T06": pl.col("admittime") + pl.duration(hours=6), "MIMIC4_INPT_T24": pl.col("admittime") + pl.duration(hours=24),
            "MIMIC4_INPT_T48": pl.col("admittime") + pl.duration(hours=48), "MIMIC4_INPT_EDOUT": pl.col("edouttime")}
    qmap = None
    for cohort, texpr in taus.items():
        t0 = time.time()
        a = adm.with_columns(texpr.alias("tau")).filter(pl.col("tau").is_not_null())
        a = a.with_columns(pl.coalesce([pl.min_horizontal("edregtime", "admittime"), pl.col("admittime")]).alias("t_start"))
        vs = a.select([pl.col("hadm_id").alias("vid"), pl.col("subject_id").cast(pl.Utf8).alias("pid")])
        vs = vs.with_columns(pl.col("pid").map_elements(fold_of, return_dtype=pl.Int8).alias("fold"))
        reasons = defaultdict(int)
        parts = []
        for c in range(NCHUNK):
            lf = pl.scan_parquet(LABPQ).filter((pl.col("subject_id") % NCHUNK) == c)
            lk = a.select(["subject_id", "hadm_id", "tau", "t_start"]).filter((pl.col("subject_id") % NCHUNK) == c).lazy()
            withh = lf.filter(pl.col("hadm_id").is_not_null()).join(lk.select(["hadm_id", "tau"]), on="hadm_id")
            noh = (lf.filter(pl.col("hadm_id").is_null()).drop("hadm_id").join(lk, on="subject_id")
                   .filter((pl.col("charttime") >= pl.col("t_start")) & (pl.col("charttime") <= pl.col("tau"))).drop("t_start"))
            ev = pl.concat([withh.select(sorted(withh.collect_schema().names())), noh.select(sorted(withh.collect_schema().names()))])
            ev = ev.filter(pl.col("charttime") <= pl.col("tau")).collect(engine="streaming")
            reasons["rows_charted_before_tau"] += ev.height
            ev = ev.with_columns(pl.col("itemid").replace_strict(item2g, default=None, return_dtype=pl.Utf8).alias("lgid"))
            reasons["NO_GROUP_rows"] += ev.filter(pl.col("lgid").is_null()).height
            ev = ev.filter(pl.col("lgid").is_not_null())
            if qmap is None:
                qmap = {}
            newv = [v for v in ev.filter(pl.col("valuenum").is_null())["value"].unique().to_list() if v is not None and v not in qmap]
            qmap.update(qual_map(newv))
            # 79회차 결함 수정: 공백뿐인 value(수치 없음)는 결과 아님(전체 571만 행) — 첫 결과 자리를 차지해 뒤의 실제 결과를 가리던 문제
            has_res = pl.col("valuenum").is_not_null() | (pl.col("value").fill_null("").str.strip_chars() != "")
            ev = ev.with_columns([
                pl.col("storetime").alias("t_avail"),
                (pl.col("storetime").is_not_null() & (pl.col("storetime") <= pl.col("tau")) & has_res).alias("avail"),
                pl.col("valuenum").alias("v"), pl.col("ref_range_lower").alias("lo"), pl.col("ref_range_upper").alias("hi"),
                (pl.col("flag").fill_null("").str.to_lowercase() == "abnormal").alias("flag_ab"),
                pl.lit(False).alias("flag_h"), pl.lit(False).alias("flag_l")])
            reasons["NO_STORETIME_rows"] += ev.filter(pl.col("storetime").is_null()).height
            reasons["PENDING_rows"] += ev.filter(pl.col("storetime").is_not_null() & (pl.col("storetime") > pl.col("tau"))).height
            reasons["NO_RESULT_VALUE_rows"] += ev.filter(~has_res).height
            ev = ev.with_columns(pl.col("v").fill_null(cmp_value("value")).alias("v"))
            ev = ev.with_columns(pl.when(pl.col("v").is_not_null()).then(state_expr())
                                 .otherwise(pl.col("value").replace_strict(qmap, default="UNKNOWN", return_dtype=pl.Utf8)).alias("st"))
            ev = ev.with_columns(pl.when(pl.col("st") == "CMP").then(pl.lit("UNKNOWN")).otherwise(pl.col("st")).alias("st"))
            av = ev.filter(pl.col("avail"))
            reasons["avail_comparator_numeric_rows"] += av.filter(pl.col("valuenum").is_null() & pl.col("v").is_not_null()).height
            reasons["avail_numeric_rows"] += av.filter(pl.col("v").is_not_null()).height
            reasons["NO_REF_numeric_rows"] += av.filter(pl.col("v").is_not_null() & (pl.col("st") == "UNKNOWN")).height
            reasons["avail_qualitative_rows"] += av.filter(pl.col("v").is_null()).height
            reasons["QUAL_UNRECOGNIZED_rows"] += av.filter(pl.col("v").is_null() & (pl.col("st") == "UNKNOWN")).height
            reasons["QUAL_UNRECOGNIZED_distinct_strings"] = len([1 for x in qmap.values() if x == "UNKNOWN"])
            reasons["QUAL_MASKED_underscore_rows"] += av.filter(pl.col("v").is_null() & pl.col("value").str.contains(r"^\s*_+\s*$")).height
            reasons["QUAL_NUM_RANGE_rows"] += av.filter(pl.col("v").is_null() & pl.col("value").str.contains(r"^\s*\d+(\.\d+)?\s*-\s*\d+(\.\d+)?\s*$")).height
            parts.append(first_state(ev.select([pl.col("hadm_id").alias("vid"), "lgid", "t_avail", "avail", "st"])))
            del ev, av
        st = pl.concat(parts)
        rep = {"cohort": cohort, "tau": cohort.split("_")[-1], "reasons": dict(reasons), "visits_tau_missing": adm.height - a.height,
               "lab_groups_in_kb_for_dataset": len(set(item2g.values())), "itemids_mapped": len(item2g)}
        aggregate_write(db, cohort, vs, vd.join(vs.select("vid"), on="vid"), st, rep)
        rep["sec"] = round(time.time() - t0)
        (REPD / f"lablik_v2_{cohort}.json").write_text(json.dumps(rep, indent=1))
        print(cohort, "done", rep["sec"], flush=True)


def run_mcmed(db, kb, conc):
    tr = {k for k, v in G.mcmed_split().items() if v == "TRAIN"}
    vis = pl.read_csv(MC / "visits.csv", columns=["MRN", "CSN", "Dx_ICD10", "Arrival_time", "Dispo_time"], infer_schema=False)
    vis = vis.with_columns(pl.col("CSN").cast(pl.Int64, strict=False)).filter(pl.col("CSN").is_in(list(tr)))
    vids, cids = [], []
    for csn, dx in vis.select(["CSN", "Dx_ICD10"]).iter_rows():
        for code in str(dx or "").split(","):
            if code.strip():
                for c in conc("ICD10CM", code):
                    vids.append(csn)
                    cids.append(c)
    vd = pl.DataFrame({"vid": vids, "cid": cids}, schema={"vid": pl.Int64, "cid": pl.Utf8}).unique()
    vis = vis.with_columns([pl.col("Arrival_time").str.to_datetime(strict=False), pl.col("Dispo_time").str.to_datetime(strict=False)])
    gmap = {}
    for (name,) in kb.execute("SELECT DISTINCT code FROM lab_name WHERE dataset='MCMED'"):
        g = LB.lgid_of("MCMED", name)
        if g:
            gmap[name] = g
    lf = pl.scan_csv(MC / "labs.csv", infer_schema=False).select(["CSN", "Component_name", "Result_time", "Component_value", "Component_abnormal",
                                                                    "Component_nml_low", "Component_nml_high", "Order_time"])
    lf = lf.with_columns(pl.col("CSN").cast(pl.Int64, strict=False)).filter(pl.col("CSN").is_in(list(tr)))
    labs = lf.collect(engine="streaming")
    labs = labs.with_columns([pl.col("Result_time").str.to_datetime(strict=False), pl.col("Order_time").str.to_datetime(strict=False),
                              pl.col("Component_name").replace_strict(gmap, default=None, return_dtype=pl.Utf8).alias("lgid"),
                              pl.col("Component_value").cast(pl.Float64, strict=False).alias("v"),
                              pl.col("Component_nml_low").cast(pl.Float64, strict=False).alias("lo"),
                              pl.col("Component_nml_high").cast(pl.Float64, strict=False).alias("hi")])
    fl = pl.col("Component_abnormal").fill_null("").str.strip_chars().str.to_lowercase()
    labs = labs.with_columns([fl.is_in(["abnormal", "a", "y", "yes", "true", "1"]).alias("flag_ab"),
                              fl.is_in(["h", "high", "hh"]).alias("flag_h"), fl.is_in(["l", "low", "ll"]).alias("flag_l")])
    qv = [v for v in labs.filter(pl.col("v").is_null())["Component_value"].unique().to_list() if v is not None]
    qmap = qual_map(qv)
    taus = {"MCMED_ED_A2H": pl.col("Arrival_time") + pl.duration(hours=2), "MCMED_ED_A4H": pl.col("Arrival_time") + pl.duration(hours=4),
            "MCMED_ED_DISPO": pl.col("Dispo_time")}
    for cohort, texpr in taus.items():
        t0 = time.time()
        a = vis.with_columns(texpr.alias("tau")).filter(pl.col("tau").is_not_null())
        vs = a.select([pl.col("CSN").alias("vid"), pl.col("MRN").cast(pl.Utf8).alias("pid")])
        vs = vs.with_columns(pl.col("pid").map_elements(fold_of, return_dtype=pl.Int8).alias("fold"))
        ev = labs.join(a.select([pl.col("CSN"), "tau"]), on="CSN")
        # 주문 시각이 τ 이후인 행은 τ 시점에 존재하지 않음(주문 시각 없으면 결과 시각으로 판단)
        ev = ev.filter(pl.coalesce(["Order_time", "Result_time"]) <= pl.col("tau"))
        reasons = {"rows_ordered_before_tau": ev.height, "NO_GROUP_rows": ev.filter(pl.col("lgid").is_null()).height}
        ev = ev.filter(pl.col("lgid").is_not_null())
        has_res = pl.col("Component_value").fill_null("").str.strip_chars() != ""
        ev = ev.with_columns([pl.col("Result_time").alias("t_avail"),
                              (pl.col("Result_time").is_not_null() & (pl.col("Result_time") <= pl.col("tau")) & has_res).alias("avail")])
        reasons["NO_RESULT_TIME_rows"] = ev.filter(pl.col("Result_time").is_null()).height
        reasons["PENDING_rows"] = ev.filter(pl.col("Result_time").is_not_null() & (pl.col("Result_time") > pl.col("tau"))).height
        reasons["NO_RESULT_VALUE_rows"] = ev.filter(~has_res).height
        raw_num = pl.col("Component_value").cast(pl.Float64, strict=False)
        ev = ev.with_columns(pl.col("v").fill_null(cmp_value("Component_value")).alias("v"))
        ev = ev.with_columns(pl.when(pl.col("v").is_not_null()).then(state_expr())
                             .otherwise(pl.col("Component_value").replace_strict(qmap, default="UNKNOWN", return_dtype=pl.Utf8)).alias("st"))
        ev = ev.with_columns(pl.when(pl.col("st") == "CMP").then(pl.lit("UNKNOWN")).otherwise(pl.col("st")).alias("st"))
        av = ev.filter(pl.col("avail"))
        reasons["avail_comparator_numeric_rows"] = av.filter(raw_num.is_null() & pl.col("v").is_not_null()).height
        reasons["avail_numeric_rows"] = av.filter(pl.col("v").is_not_null()).height
        reasons["NO_REF_numeric_rows"] = av.filter(pl.col("v").is_not_null() & (pl.col("st") == "UNKNOWN")).height
        reasons["avail_qualitative_rows"] = av.filter(pl.col("v").is_null()).height
        reasons["QUAL_UNRECOGNIZED_rows"] = av.filter(pl.col("v").is_null() & (pl.col("st") == "UNKNOWN")).height
        st = first_state(ev.select([pl.col("CSN").alias("vid"), "lgid", "t_avail", "avail", "st"]))
        rep = {"cohort": cohort, "reasons": reasons, "visits_tau_missing": vis.height - a.height, "lab_groups_in_kb_for_dataset": len(set(gmap.values())), "names_mapped": len(gmap)}
        aggregate_write(db, cohort, vs, vd.join(vs.select("vid"), on="vid"), st, rep)
        rep["sec"] = round(time.time() - t0)
        (REPD / f"lablik_v2_{cohort}.json").write_text(json.dumps(rep, indent=1))
        print(cohort, "done", rep["sec"], flush=True)


def main():
    which = sys.argv[1]
    REPD.mkdir(parents=True, exist_ok=True)
    kb = sqlite3.connect(f"file:{KB}?mode=ro", uri=True)
    conc = Concepts(kb)
    db = sqlite3.connect(OUT)
    ensure_tables(db)
    {"mimic": run_mimic, "mcmed": run_mcmed}[which](db, kb, conc)


if __name__ == "__main__":
    main()
