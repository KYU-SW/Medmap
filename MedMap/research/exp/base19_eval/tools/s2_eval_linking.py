"""BASE-19 S2 평가 B — 진단명 문자열 → 의료 개념 연결 정확도 (정답 = 기관이 붙인 진단 코드, 2026-12-04).

정답 쌍(로컬 집계만, 원문·ID 출력 없음):
  ER-REASON icd10_codes(diagnosisname ↔ value=ICD-10) · eICU diagnosis(diagnosisstring 마지막 구간 ↔ icd9code 의 ICD-9/ICD-10) ·
  MC-MED visits(Dx_name ↔ Dx_ICD10, split TRAIN 만 — VAL·TEST 미사용).
정답의 뜻: 그 진단명에 기관이 붙인 코드. '모든 의료 표현의 개념 정답'이 아님 — 진단명 ↔ 코드 연결 시험으로만 쓴다.
판정(코드 단위, 점 제거): 연결된 개념(동의 개념 포함)의 ICD 코드 중 EXACT(정답 코드와 같음) / SAME3(앞 3자리 같음) / WRONG / NO_LINK.
비교: B19(통합 사전: 전체 문자열 일치 → 없으면 추출기 첫 질환 개념) · D1(BASE-16 d1 사전: UMLS 문자열 토큰 완전 일치).
가중치: 고유 (이름, 코드) 쌍 기준과 행 빈도 가중 둘 다.
출력: outputs/s2/linking_eval.json
"""
from __future__ import annotations

import json
import re
import sqlite3
import sys
from collections import Counter
from pathlib import Path

import polars as pl

HERE = Path(__file__).resolve().parents[1]
EXP = HERE.parent
sys.path.insert(0, str(HERE / "tools"))
sys.path.insert(0, str(EXP / "base19_engine" / "extract"))
import b19_guard as G  # noqa: E402

KB = Path.home() / "medmap_ext_data" / "cache" / "b19_kb" / "kb.sqlite"
TOK = re.compile(r"[a-z0-9]+")
ICD10 = re.compile(r"^[A-Z]\d")


def nc(c):
    return str(c or "").replace(".", "").strip().upper()


def pairs():
    out = []  # (dataset, name, code_system, code, weight)
    er = pl.read_csv(__import__("os").path.expanduser("~/medmap_ext_data/downloads_mirror/er-reason-1.1.0/icd10_codes.csv"), infer_schema=False)
    vc = er.group_by(["diagnosisname", "value"]).len()
    for nm, code, n in vc.iter_rows():
        if nm and code:
            out.append(("ER_REASON", nm, "ICD10CM", nc(code), n))
    ei = pl.scan_csv(Path.home() / "medmap_ext_data/eicu_crd_2.0/diagnosis.csv.gz", infer_schema=False).select(
        ["diagnosisstring", "icd9code"]).group_by(["diagnosisstring", "icd9code"]).len().collect()
    for ds, codes, n in ei.iter_rows():
        if not ds or not codes:
            continue
        name = ds.split("|")[-1]
        for c in str(codes).split(","):
            c = nc(c)
            if c:
                out.append(("EICU", name, "ICD10CM" if ICD10.match(c) else "ICD9CM", c, n))
    mm = pl.read_csv(__import__("os").path.expanduser("~/medmap_ext_data/downloads_mirror/mc-med/visits.csv"), columns=["CSN", "Dx_name", "Dx_ICD10"], infer_schema=False)
    allowed = {k for k, v in G.mcmed_split().items() if v == "TRAIN"}
    mm = mm.filter(pl.col("CSN").cast(pl.Int64, strict=False).is_in(list(allowed)))
    for nm, code, n in mm.group_by(["Dx_name", "Dx_ICD10"]).len().iter_rows():
        if nm and code:
            for c in str(code).split(","):
                if nc(c):
                    out.append(("MCMED_TRAIN", nm, "ICD10CM", nc(c), n))
    return out


def main():
    import extractor_b19 as E
    con = sqlite3.connect(f"file:{KB}?mode=ro", uri=True)

    def codes_of(cids, sysn):
        cs = set()
        for c in cids:
            ids = {c} | set(E._linked(c))
            q = ",".join("?" * len(ids))
            for (code,) in con.execute(f"SELECT code FROM source_id WHERE sys=? AND cid IN ({q})", [sysn, *ids]):
                cs.add(nc(code))
        return cs
    lex, names = E.lexicon()

    def link_b19(name):
        n = " ".join(TOK.findall(name.lower()))
        s = lex.get(n)
        if s:
            ds = [x for x in s if x[1] == "disease"] or list(s)
            ch, st, _ = E.resolve_sense(ds, name, None, set(), name)
            if ch:
                return [c[0] for c in ch]
        evs = [e for e in E.extract(name, "x", "n") if e.concept_type in ("disease", "finding") and e.assertion_status != "ABSENT" and e.sense_status != "AMBIGUOUS"]
        evs.sort(key=lambda e: -(e.span[1] - e.span[0]))
        return [evs[0].concept_id] if evs else []
    sys.path.insert(0, str(EXP / "base17_eval" / "tools"))
    import d2_judge as J  # noqa: E402
    V = J.V()

    def link_d1(name):
        c = V["lex"].get(tuple(J.D1.TOK.findall(name.lower())))
        return sorted(c) if c else []

    def judge(cands_codes, gold):
        if not cands_codes:
            return "NO_LINK"
        if gold in cands_codes:
            return "EXACT"
        if any(c[:3] == gold[:3] for c in cands_codes):
            return "SAME3"
        return "WRONG"
    P = pairs()
    res = {"doc": __doc__.split("출력:")[0].strip(), "datasets": {}}
    for dsn in ("ER_REASON", "EICU", "MCMED_TRAIN"):
        sub = [p for p in P if p[0] == dsn]
        r = {"n_unique_pairs": len(sub), "n_rows": int(sum(p[4] for p in sub))}
        for meth, fn in (("B19", link_b19), ("D1", link_d1)):
            cu, cw = Counter(), Counter()
            cache = {}
            for _, name, sysn, gold, w in sub:
                k = (name, sysn)
                if k not in cache:
                    cids = fn(name)
                    cache[k] = codes_of(cids, sysn) if cids else set()
                j = judge(cache[k], gold)
                cu[j] += 1
                cw[j] += w
            r[meth] = {"unique": {k: round(v / max(len(sub), 1), 4) for k, v in cu.items()},
                       "row_weighted": {k: round(v / max(r["n_rows"], 1), 4) for k, v in cw.items()}}
        res["datasets"][dsn] = r
        print(dsn, json.dumps(r, ensure_ascii=False), flush=True)
    (HERE / "outputs" / "s2").mkdir(parents=True, exist_ok=True)
    (HERE / "outputs" / "s2" / "linking_eval.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
