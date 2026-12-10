"""87회차: 코호트 환자의 흉부 영상 판독(MIMIC-IV-Note radiology) → 범주 소견(로컬 규칙, 원문은 이 스크립트만 읽음).
출력: local_protected/rad87.parquet(note_id·subject_id·charttime·storetime·modality·범주들 — 원문 없음), 화면 = 집계만.
규칙(결과 보기 전 고정): 문장 단위 · 부정 단서가 용어 앞 6단어 안 = 부정 · 불확실 단서 = 불확실. IMPRESSION 우선, 없으면 FINDINGS, 둘 다 없으면 전체.
modality: CXR = exam_name 이 CHEST( 로 시작·CHEST PORT·PORT CHEST · CTPA = CTA CHEST* · CT_CHEST = CT CHEST*(비혈관조영).
범주:
  cxr_infiltrate: NEW_INFILTRATE(경화·침윤·폐렴 양성) / NO_INFILTRATE(명시 부정 또는 'lungs are clear') / INDETERMINATE(불확실 단서) / None(언급 없음)
  congestion: PRESENT(폐부종·혈관 울혈·흉수) / ABSENT(명시 부정) / None
  mass: PRESENT(종괴·결절 의심 문구) / None
  ctpa: SEGMENTAL_OR_PROXIMAL_FILLING_DEFECT / ISOLATED_SUBSEGMENTAL_DEFECT / NORMAL(색전 부정) / NON_DIAGNOSTIC(평가 제한) / None
"""
import json, re, sys
from pathlib import Path
import polars as pl
H = Path(__file__).resolve().parents[1]
NOTE = Path.home() / "medmap_ext_data/mimic4/mimic-iv-note_2.2/note"
NEG = re.compile(r"\b(no|not|without|negative for|free of|resolved|resolution of|no evidence of|no signs of|absence of|rather than|clear of|ruled out|exclude[sd]?)\b")
UNC = re.compile(r"\b(possible|possibly|may represent|could represent|cannot be excluded|can not be excluded|not excluded|questionable|equivocal|suspicious for|concerning for|may reflect|vs\.?|versus|likely|probable|difficult to exclude)\b")
INF = re.compile(r"\b(consolidation|consolidations|infiltrate|infiltrates|pneumonia|airspace (?:disease|opacit\w+)|opacit(?:y|ies))\b")
CONG = re.compile(r"\b(pulmonary (?:edema|oedema)|interstitial edema|vascular congestion|pulmonary venous (?:congestion|hypertension)|pleural effusions?|cephalization|kerley)\b")
MASS = re.compile(r"\b(mass|nodule|nodules|neoplasm|malignan\w+)\b")
PE = re.compile(r"\b(pulmonary embol\w+|filling defects?|embolus|emboli|clot)\b")
SUBSEG = re.compile(r"\bsub-?segmental\b")
PROX = re.compile(r"\b(segmental|lobar|main|saddle|central|proximal|interlobar)\b")
LIMIT = re.compile(r"\b(limited|suboptimal|non-?diagnostic|motion artifact|poor(?:ly)? opacif\w+|bolus timing|cannot be (?:adequately )?(?:assessed|evaluated))\b")
CLEAR = re.compile(r"\blungs? (?:are|is) (?:otherwise )?clear\b|\bno acute cardiopulmonary (?:process|abnormality)\b")


def section(t):
    u = t
    m = re.search(r"IMPRESSION:(.*)$", u, re.S | re.I)
    if m and m.group(1).strip():
        return m.group(1)
    m = re.search(r"FINDINGS:(.*?)(?:IMPRESSION:|$)", u, re.S | re.I)
    return m.group(1) if m else u


def sents(t):
    return [s.strip().lower() for s in re.split(r"(?<=[.;])\s+|\n\s*\n|\n(?=\s*\d+\.)", t) if s.strip()]


def status(sent, term_rx):
    """문장 안 용어 상태: POS / NEG / UNC / None."""
    out = None
    for m in term_rx.finditer(sent):
        pre = " ".join(sent[:m.start()].split()[-6:])
        if NEG.search(pre):
            st = "NEG"
        elif UNC.search(sent):
            st = "UNC"
        else:
            st = "POS"
        if st == "POS":
            return "POS"
        out = out or st
        if st == "UNC":
            out = "UNC"
    return out


def agg(states):
    s = [x for x in states if x]
    if "POS" in s:
        return "POS"
    if "UNC" in s:
        return "UNC"
    if "NEG" in s:
        return "NEG"
    return None


def classify(text, modality):
    ss = sents(section(text))
    r = {}
    if modality in ("CXR", "CT_CHEST", "CTPA"):
        inf = agg([status(s, INF) for s in ss])
        if inf is None and any(CLEAR.search(s) for s in ss):
            inf = "NEG"
        r["infiltrate"] = {"POS": "NEW_INFILTRATE", "NEG": "NO_INFILTRATE", "UNC": "INDETERMINATE"}.get(inf)
        cg = agg([status(s, CONG) for s in ss])
        r["congestion"] = {"POS": "PRESENT", "NEG": "ABSENT"}.get(cg)
        ms = agg([status(s, MASS) for s in ss])
        r["mass"] = "PRESENT" if ms == "POS" else None
    if modality == "CTPA":
        pe = [(status(s, PE), s) for s in ss]
        st = agg([p for p, _ in pe])
        lim = any(LIMIT.search(s) and PE.search(s) for s in ss) or any(LIMIT.search(s) for s in ss if "embol" in s or "evaluat" in s)
        if st == "POS":
            pos_s = [s for p, s in pe if p == "POS"]
            r["ctpa"] = "ISOLATED_SUBSEGMENTAL_DEFECT" if all(SUBSEG.search(s) and not PROX.search(SUBSEG.sub("", s)) for s in pos_s) else "SEGMENTAL_OR_PROXIMAL_FILLING_DEFECT"
        elif st == "NEG":
            r["ctpa"] = "NON_DIAGNOSTIC" if lim else "NORMAL"
        elif st == "UNC" or lim:
            r["ctpa"] = "NON_DIAGNOSTIC"
        else:
            r["ctpa"] = None
    return r


def modality(exam):
    e = (exam or "").upper()
    if e.startswith("CTA CHEST"):
        return "CTPA"
    if e.startswith("CT CHEST"):
        return "CT_CHEST"
    if e.startswith("CHEST (") or e.startswith("CHEST PORT") or "PORT CHEST" in e or e.startswith("CHEST SINGLE"):
        return "CXR"
    return None


def main():
    subj = set(pl.read_parquet(H / "local_protected/cohort87.parquet", columns=["subject_id"])["subject_id"].cast(pl.Utf8).unique().to_list())
    det = pl.read_csv(NOTE / "radiology_detail.csv.gz", infer_schema_length=0).filter(pl.col("field_name") == "exam_name")
    det = det.filter(pl.col("subject_id").is_in(list(subj))).group_by("note_id").agg(pl.col("field_value").first().alias("exam"))
    det = det.with_columns(pl.col("exam").map_elements(modality, return_dtype=pl.Utf8).alias("modality")).filter(pl.col("modality").is_not_null())
    keep = dict(zip(det["note_id"], det["modality"]))
    rows = []
    reader = pl.read_csv_batched(NOTE / "radiology.csv.gz", infer_schema_length=0, batch_size=20000)
    while True:
        bs = reader.next_batches(5)
        if not bs:
            break
        for b in bs:
            b = b.filter(pl.col("note_id").is_in(list(keep)))
            for r in b.iter_rows(named=True):
                m = keep[r["note_id"]]
                c = classify(r["text"] or "", m)
                rows.append({"note_id": r["note_id"], "subject_id": r["subject_id"], "hadm_id": r["hadm_id"], "charttime": r["charttime"], "storetime": r["storetime"],
                             "modality": m, **{k: c.get(k) for k in ("infiltrate", "congestion", "mass", "ctpa")}})
    df = pl.DataFrame(rows, infer_schema_length=None)
    df.write_parquet(H / "local_protected/rad87.parquet")
    rep = {"notes": df.height, "by_modality": df.group_by("modality").len().sort("modality").to_dicts()}
    for k in ("infiltrate", "congestion", "mass", "ctpa"):
        rep[k] = df.group_by(["modality", k]).len().sort(["modality", k]).to_dicts()
    # CTPA 규칙 검증: Ext-PE 사람 라벨(Type_of_PE)과 일치(공개 라벨 — 집계만)
    ext = pl.read_csv(Path.home() / "medmap_ext_data/mimic4_ext/MIMIC-IV-Ext-PE.csv", columns=["note_id", "Type_of_PE"], infer_schema_length=0)
    j = df.join(ext, on="note_id").filter(pl.col("modality") == "CTPA")
    rep["ctpa_vs_extpe"] = j.group_by(["Type_of_PE", "ctpa"]).len().sort(["Type_of_PE", "ctpa"]).to_dicts()
    (H / "outputs/real87/rad87_counts.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1))
    print(json.dumps(rep, ensure_ascii=False))


if __name__ == "__main__":
    main()
