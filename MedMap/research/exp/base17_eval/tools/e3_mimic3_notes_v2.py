"""BASE-16 트랙 E — MIMIC-III NOTEEVENTS 의사 경과 기록에서 '중간 판단과 판단 변화' 추출 가능 범위 확인(로컬 결정적, 원문·ID 미출력, 2026-12-04).

핵심 기술 2(실시간 재검토)의 실제 의료진 자료 평가 가능 범위.
대상: CATEGORY = 'Physician '(의사 경과 기록), ISERROR 아님. 퇴원 요약은 입력으로 쓰지 않음(최종 진단 — 집계 대조용 개수만).
처리: 평가·계획 구역(assessment and plan / assessment & plan / a/p / impression) 뒤 4,000자 → d1 사전(UMLS 질환 개념) 최장 일치
      + 표현 상태(앞 6 토큰): RULED_OUT(ruled out, unlikely, no evidence of, negative for, no, not, without) · RESOLVED(resolved, resolving)
        · SUSPECTED(possible, likely, probable, suspect, concern, c/f, r/o, rule out, consider, ?, vs, versus, ddx, differential)
        · HISTORY(h/o, history of, hx, pmh, s/p, prior, known) · 그 밖 ASSERTED.
시각: CHARTTIME(없으면 CHARTDATE) 순서, STORETIME 가용률 보고. 복사 기록: 직전 기록과 5-gram 겹침(Jaccard) ≥0.8.
판단 변화(같은 입원 HADM, 같은 개념): SUSPECTED→ASSERTED(확인) · SUSPECTED→RULED_OUT(배제) · 이후 새로 ASSERTED(추가)
      · ASSERTED→RULED_OUT/RESOLVED(수정·해결). 개념 등장 ≠ 의사가 현재 진단했다 — 상태 표지로만 구분, 정확도 미검증(사람 판정 시트 별도).
출력: outputs/e3/mimic3_notes_summary.json(집계) · local_protected/mimic3_judgment_paths.parquet(입원별 경로)
      · local_protected/mimic3_label_sheet.csv(사용자 로컬 판정용 무작위 100 구간 — 세션에서 열지 않음, 외부 업로드 금지)
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from multiprocessing import Pool
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE.parent / "base16_eval" / "tools"))
import d1_diagbench as D1  # noqa: E402

SRC = Path.home() / "medmap_ext_data" / "mimic3_1.4" / "NOTEEVENTS.csv.gz"
LP = HERE / "local_protected"
OUT = HERE / "outputs" / "e3"   # BASE-17 폴더
AP = re.compile(r"(assessment\s*(?:and|&)\s*plan|assessment/plan|\ba/p\b|impression\s*(?:and|&)\s*plan|impression)\s*:?", re.I)
RO = {"ruled", "unlikely", "negative", "no", "not", "without", "denies"}
RS = {"resolved", "resolving", "resolution"}
SU = {"possible", "possibly", "likely", "probable", "probably", "suspect", "suspected", "concern", "c", "r", "rule", "consider", "considering", "vs", "versus", "ddx", "differential", "query", "presumed", "presumptive"}
HI = {"h", "history", "hx", "pmh", "s", "prior", "known", "chronic", "baseline"}
_V = None


def _init():
    global _V
    _V = D1.build_vocab()


def status(win):
    w = set(win)
    if w & RS:
        return "RESOLVED"
    if w & RO or ("evidence" in w and "no" in w):
        return "RULED_OUT"
    if w & SU or "?" in win:
        return "SUSPECTED"
    if w & HI:
        return "HISTORY"
    return "ASSERTED"


def proc(rows):
    out = []
    for hadm, t, st, text in rows:
        m = AP.search(text)
        seg = text[m.end(): m.end() + 4000] if m else ""
        con = {}
        for clause in re.split(r"[.;\n]", seg.lower()):
            toks = D1.TOK.findall(clause)
            i = 0
            while i < len(toks):
                hit = None
                for L in range(min(_V["maxlen"], len(toks) - i), 0, -1):
                    c = _V["lex"].get(tuple(toks[i:i + L]))
                    if c:
                        hit = (c, L)
                        break
                if hit:
                    sts = status(toks[max(0, i - 6):i])
                    post = set(toks[i + hit[1]: i + hit[1] + 3])          # 뒤 표지(… resolved / … ruled out / … unlikely)
                    if post & RS:
                        sts = "RESOLVED"
                    elif post & {"ruled", "unlikely", "excluded"}:
                        sts = "RULED_OUT"
                    for c in hit[0]:
                        if c in _V["dis"]:
                            prev = con.get(c)
                            # 한 기록 안 여러 언급: ASSERTED > SUSPECTED > 나머지
                            rank = {"ASSERTED": 4, "SUSPECTED": 3, "RULED_OUT": 2, "RESOLVED": 1, "HISTORY": 0}
                            if prev is None or rank[sts] > rank[prev]:
                                con[c] = sts
                    i += hit[1]
                else:
                    i += 1
        sh = {hash(" ".join(x)) for x in zip(*[D1.TOK.findall(text.lower())[k:] for k in range(5)])}
        out.append({"hadm": hadm, "t": t, "storetime_present": st, "has_ap": bool(m), "concepts": con, "sh": sh})
    return out


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    cols = ["SUBJECT_ID", "HADM_ID", "CHARTDATE", "CHARTTIME", "STORETIME", "CATEGORY", "ISERROR", "TEXT"]
    rows, n_cat = [], Counter()
    for ch in pd.read_csv(SRC, usecols=cols, chunksize=100000, dtype=str):
        n_cat.update(ch.CATEGORY.fillna("NA").tolist())
        ch = ch[(ch.CATEGORY == "Physician ") & (ch.ISERROR != "1") & ch.HADM_ID.notna()]
        t = ch.CHARTTIME.fillna(ch.CHARTDATE)
        rows += list(zip(ch.HADM_ID, t, ch.STORETIME.notna(), ch.TEXT.fillna("")))
    res = {"doc": __doc__.split("출력:")[0].strip(), "category_counts": {k: int(v) for k, v in n_cat.items()}, "physician_notes": len(rows)}
    chunks = [rows[i::24] for i in range(24)]
    with Pool(2, initializer=_init) as pool:          # v2: 작업자 2개(사전 2.3GB/프로세스 — v1 은 6개로 RAM 90% 초과 강제 종료)
        notes = [x for part in pool.map(proc, chunks) for x in part]
    by = defaultdict(list)
    for n in notes:
        by[n["hadm"]].append(n)
    trans = Counter()
    adm_with = Counter()
    paths = []
    copied = 0
    total_pairs = 0
    for hadm, ns in by.items():
        ns.sort(key=lambda x: str(x["t"]))
        seen = {}
        flags = set()
        for k, n in enumerate(ns):
            if k:
                a, b = ns[k - 1]["sh"], n["sh"]
                total_pairs += 1
                if a and b and len(a & b) / len(a | b) >= 0.8:
                    copied += 1
            for c, s in n["concepts"].items():
                p = seen.get(c)
                if p is None:
                    if k > 0 and s == "ASSERTED":
                        trans["NEW_ASSERTED_LATER"] += 1
                        flags.add("NEW_ASSERTED_LATER")
                    if s == "SUSPECTED":
                        flags.add("HAS_SUSPECTED")
                elif p != s:
                    key = f"{p}->{s}"
                    trans[key] += 1
                    if key in ("SUSPECTED->ASSERTED", "SUSPECTED->RULED_OUT", "ASSERTED->RULED_OUT", "ASSERTED->RESOLVED"):
                        flags.add(key)
                seen[c] = s
                paths.append({"hadm": hadm, "k": k, "cui": c, "status": s})
        for f in flags:
            adm_with[f] += 1
        adm_with["ADMISSIONS"] += 1
        if len(ns) >= 2:
            adm_with["ADMISSIONS_GE2_NOTES"] += 1
    res["admissions"] = {k: int(v) for k, v in adm_with.items()}
    res["transitions_concept_level"] = {k: int(v) for k, v in trans.most_common(30)}
    res["notes_with_AP_section"] = float(sum(n["has_ap"] for n in notes) / max(len(notes), 1))
    res["notes_storetime_present"] = float(sum(bool(n["storetime_present"]) for n in notes) / max(len(notes), 1))
    res["consecutive_notes_copied_ge0.8"] = float(copied / max(total_pairs, 1))
    res["status_counts"] = dict(Counter(s for n in notes for s in n["concepts"].values()))
    pd.DataFrame(paths).to_parquet(LP / "mimic3_judgment_paths.parquet", index=False)
    # 사용자 로컬 판정 시트(무작위 100 기록의 평가·계획 구간 + 추출 상태) — 세션에서 읽지 않음
    import random
    rnd = random.Random(20261204)
    pick = rnd.sample(range(len(rows)), min(100, len(rows)))
    sheet = []
    for i in pick:
        hadm, t, st, text = rows[i]
        m = AP.search(text)
        seg = text[m.end(): m.end() + 1500] if m else ""
        if _V is None:
            _init()
        con = proc([rows[i]])[0]["concepts"]
        sheet.append({"sheet_id": hashlib.sha256(f"S|{i}".encode()).hexdigest()[:10], "ap_segment": seg,
                      "extracted": json.dumps(con), "user_judgement(맞음/틀림/부분)": "", "note": ""})
    pd.DataFrame(sheet).to_csv(LP / "mimic3_label_sheet.csv", index=False, encoding="utf-8-sig")
    (OUT / "mimic3_notes_summary.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in res.items() if k not in ("doc", "category_counts")}, ensure_ascii=False)[:2500])


if __name__ == "__main__":
    main()
