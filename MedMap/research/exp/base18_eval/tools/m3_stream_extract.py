"""BASE-18 트랙 1 — MIMIC-III NOTEEVENTS 의사 경과 기록 스트리밍 추출(로컬 결정적, 원문·ID 미출력, 2026-12-04).

BASE-17 e3_mimic3_notes_v2 의 추출 규칙(평가·계획 구역 4,000자, 사전 최장 일치, 앞 6토큰·뒤 3토큰 표현 상태)을 그대로 쓰고 실행 구조만 바꾼다:
  - 단일 프로세스(사전 중복 적재 없음). 사전 = d1 v2 사전에서 질환·소견 개념 항목만 뽑은 축소본(캐시) — 같은 항목·같은 CUI(동등성 검사로 확인).
  - 원문은 청크(20,000행)로 읽고 의사 기록만 처리 → 기록별 결과를 local_protected/m3_stream/part_<청크번호>.parquet 로 즉시 저장.
    청크 번호는 파일 순서로 결정적 → 중간 종료 시 이미 있는 part 는 건너뜀(이어하기). ROW_ID 로 중복 확인.
  - 복사 기록 판정용 5-gram 집합 대신 MinHash 64개(저장 가능, 메모리 작음) — 입원별 연결·시간 정렬은 집계 단계에서 part 전체로.
추가 추출(BASE-18): 같은 기록 안 의심 질환 ≥2 = 감별 목록, 평가·계획 구역 소견 개념(양성/음성) — 판단 근거·새 증상 후보.
사용: python m3_stream_extract.py check   (기존 방식과 표본 300건 동등성)
      python m3_stream_extract.py run     (전체, 이어하기)
"""
from __future__ import annotations

import hashlib
import json
import pickle
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parents[1]
B17T = HERE.parent / "base17_eval" / "tools"
sys.path.insert(0, str(HERE.parent / "base16_eval" / "tools"))
import d1_diagbench as D1  # noqa: E402

SRC = Path.home() / "medmap_ext_data" / "mimic3_1.4" / "NOTEEVENTS.csv.gz"
PART = HERE / "local_protected" / "m3_stream"
LEXC = Path.home() / "medmap_ext_data" / "cache" / "b18_notes_lex.pkl"
AP = re.compile(r"(assessment\s*(?:and|&)\s*plan|assessment/plan|\ba/p\b|impression\s*(?:and|&)\s*plan|impression)\s*:?", re.I)
RO = {"ruled", "unlikely", "negative", "no", "not", "without", "denies"}
RS = {"resolved", "resolving", "resolution"}
SU = {"possible", "possibly", "likely", "probable", "probably", "suspect", "suspected", "concern", "c", "r", "rule", "consider", "considering", "vs", "versus", "ddx", "differential", "query", "presumed", "presumptive"}
HI = {"h", "history", "hx", "pmh", "s", "prior", "known", "chronic", "baseline"}
RANK = {"ASSERTED": 4, "SUSPECTED": 3, "RULED_OUT": 2, "RESOLVED": 1, "HISTORY": 0}
CHUNK = 20000
NPERM = 64
_MP = np.random.default_rng(20261204).integers(1, 2**31 - 1, size=(NPERM, 2), dtype=np.int64)


def lex():
    if LEXC.exists():
        return pickle.loads(LEXC.read_bytes())
    V = D1.build_vocab()
    keep = V["dis"] | V["find"]
    L = {k: v & keep for k, v in V["lex"].items() if v & keep}
    out = {"lex": L, "dis": set(V["dis"]), "find": set(V["find"]), "maxlen": max(len(k) for k in L)}
    LEXC.write_bytes(pickle.dumps(out))
    return out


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


def extract(text, X):
    m = AP.search(text)
    seg = text[m.end(): m.end() + 4000] if m else ""
    con, fnd = {}, {}
    for clause in re.split(r"[.;\n]", seg.lower()):
        toks = D1.TOK.findall(clause)
        i = 0
        while i < len(toks):
            hit = None
            for L in range(min(X["maxlen"], len(toks) - i), 0, -1):
                c = X["lex"].get(tuple(toks[i:i + L]))
                if c:
                    hit = (c, L)
                    break
            if hit:
                sts = status(toks[max(0, i - 6):i])
                post = set(toks[i + hit[1]: i + hit[1] + 3])
                if post & RS:
                    sts = "RESOLVED"
                elif post & {"ruled", "unlikely", "excluded"}:
                    sts = "RULED_OUT"
                for c in hit[0]:
                    if c in X["dis"]:
                        if c not in con or RANK[sts] > RANK[con[c]]:
                            con[c] = sts
                    elif c in X["find"]:
                        neg = sts in ("RULED_OUT",)
                        fnd[c] = "NEG" if neg and fnd.get(c) != "POS" else "POS"
                i += hit[1]
            else:
                i += 1
    return bool(m), con, fnd


def minhash(text):
    toks = D1.TOK.findall(text.lower())
    if len(toks) < 5:
        return [0] * NPERM
    sh = np.array(sorted({int(hashlib.md5(" ".join(toks[k:k + 5]).encode()).hexdigest()[:8], 16) for k in range(len(toks) - 4)}), dtype=np.int64)
    return ((sh[None, :] * _MP[:, :1] + _MP[:, 1:]) % 2147483647).min(1).tolist()


def stream(limit_rows=None):
    cols = ["ROW_ID", "SUBJECT_ID", "HADM_ID", "CHARTDATE", "CHARTTIME", "STORETIME", "CATEGORY", "ISERROR", "TEXT"]
    for k, ch in enumerate(pd.read_csv(SRC, usecols=cols, chunksize=CHUNK, dtype=str)):
        yield k, ch
        if limit_rows and (k + 1) * CHUNK >= limit_rows:
            break


def run():
    PART.mkdir(parents=True, exist_ok=True)
    X = lex()
    cat_total = {}
    for k, ch in stream():
        for c, v in ch.CATEGORY.fillna("NA").value_counts().items():
            cat_total[c] = cat_total.get(c, 0) + int(v)
        f = PART / f"part_{k:04d}.parquet"
        if f.exists():
            continue
        ph = ch[(ch.CATEGORY == "Physician ") & (ch.ISERROR != "1") & ch.HADM_ID.notna()]
        rows = []
        for r in ph.itertuples():
            has_ap, con, fnd = extract(r.TEXT if isinstance(r.TEXT, str) else "", X)
            rows.append({"row_id": int(r.ROW_ID), "subject_id": r.SUBJECT_ID, "hadm_id": r.HADM_ID, "charttime": r.CHARTTIME if isinstance(r.CHARTTIME, str) else None,
                         "chartdate": r.CHARTDATE, "storetime": r.STORETIME if isinstance(r.STORETIME, str) else None, "has_ap": has_ap,
                         "concepts": json.dumps(con), "findings": json.dumps(fnd), "minhash": minhash(r.TEXT if isinstance(r.TEXT, str) else "")})
        tmp = f.with_suffix(".tmp")
        pd.DataFrame(rows, columns=["row_id", "subject_id", "hadm_id", "charttime", "chartdate", "storetime", "has_ap", "concepts", "findings", "minhash"]).to_parquet(tmp, index=False)
        tmp.rename(f)
        print("chunk", k, "physician", len(rows), flush=True)
    (PART / "category_counts.json").write_text(json.dumps(cat_total))
    (PART / "DONE").write_text("ok")
    print("ALL_DONE")


def check(n=300):
    """기존 v2 추출(d1 전체 사전)과 축소 사전 추출의 질환 개념·상태가 같은지 표본 n 건으로 확인(원문 미출력)."""
    sys.path.insert(0, str(B17T))
    import e3_mimic3_notes_v2 as OLD
    OLD._init()
    X = lex()
    got = []
    for k, ch in stream():
        ph = ch[(ch.CATEGORY == "Physician ") & (ch.ISERROR != "1") & ch.HADM_ID.notna()]
        for r in ph.itertuples():
            got.append(r)
            if len(got) >= n:
                break
        if len(got) >= n:
            break
    same = 0
    for r in got:
        t = r.TEXT if isinstance(r.TEXT, str) else ""
        old = OLD.proc([(r.HADM_ID, r.CHARTTIME, True, t)])[0]["concepts"]
        new = extract(t, X)[1]
        same += old == new
    res = {"n": len(got), "identical_disease_concepts_and_status": same}
    (HERE / "outputs" / "m3_equivalence_check.json").write_text(json.dumps(res))
    print(res)


if __name__ == "__main__":
    {"run": run, "check": check}[sys.argv[1]]()
