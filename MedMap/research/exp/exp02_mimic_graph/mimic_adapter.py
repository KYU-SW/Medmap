"""EXP-02 MIMIC 기록 → EXP-01b EvidenceRecord(시점 보존) 변환. 순수 함수(입력 dict/DataFrame, 파일 접근 없음).

시간 의미(사전 고정, 2026-10-30)
  observed_at = 임상 발생 시각, recorded_at = 결과 확인 가능 시각(누출 판단 기준).
  triage : 시각 열 없음 → observed=recorded=ED intime(근사, 표시함)
  lab    : observed=charttime(채취), recorded=storetime(결과). storetime 없으면 사용하지 않음(시점 불명).
  ECG    : observed=recorded=ecg_time(기계 판독 즉시, 기기 시계 — 시각 불확실 표시). 의사 판독 시각은 자료에 없음.
  영상   : observed=charttime(검사), recorded=storetime(판독). storetime 없으면 사용하지 않음.
시점: T0 = intime(초기 정보), T1 = min(intime+3h, outtime), T2 = outtime(ED 퇴실). 퇴실 후 확인 결과는 '미래'.
상태: 양성·음성·불확실만 만든다. 기록이 없으면 레코드를 만들지 않는다(= NOT_RECORDED, 음성 아님).
      채취했으나 결과 전(charttime ≤ T < storetime)은 '결과 대기'로 따로 센다(음성 아님).
진단 코드(ED diagnosis)는 이 모듈에 들어오지 않는다.
"""
from __future__ import annotations

import math
import os
import re
import sys
from pathlib import Path

ENGINE = Path(os.environ.get("EXP02_ENGINE") or Path(__file__).resolve().parents[1] / "exp01b_graph_engine")
if str(ENGINE) not in sys.path:
    sys.path.insert(0, str(ENGINE))

from graph_engine import EvidenceRecord, Status  # noqa: E402

HOUR = 3600.0
T1_HOURS = 3.0

# ── triage 활력징후 → HPO(운영 임계치: 지식원 규칙이 아니라 '소견 존재' 판정용, 출처 표시) ──
# (열, 노드, 비교, 임계치, 단위, 유효 범위, 출처)
VITALS = [
    ("temperature", "HP:0001945", ">=", 100.4, "°F", (90.0, 110.0), "발열 ≥38.0°C(=100.4°F) 일반 정의 — 운영 임계치"),
    ("heartrate", "HP:0001649", ">", 100.0, "bpm", (20.0, 250.0), "성인 빈맥 >100/분 일반 정의 — 운영 임계치"),
    ("resprate", "HP:0002789", ">", 20.0, "/min", (4.0, 70.0), "성인 빈호흡 >20/분 일반 정의 — 운영 임계치"),
    ("o2sat", "HP:0012418", "<", 90.0, "%", (50.0, 100.0), "SpO2 <90% 를 저산소혈증 대리 — 운영 임계치(동맥혈 아님)"),
    ("sbp", "HP:0002615", "<", 90.0, "mmHg", (40.0, 300.0), "수축기 <90 mmHg 저혈압 일반 정의 — 운영 임계치"),
]

# ── triage 주증상(간호 자유문) 키워드 → HPO. 양성만. 언급 없음 = 미기록 ──
CC_MAP = [
    ("HP:0100749", r"chest pain|\bCP\b|chest pressure|chest tightness"),
    ("HP:0002094", r"\bSOB\b|short(ness)? of breath|dyspnea|\bDOE\b|difficulty breathing"),
    ("HP:0012735", r"cough"),
    ("HP:0001945", r"fever|febrile"),
    ("HP:0002105", r"hemoptysis|coughing (up )?blood"),
    ("HP:0001279", r"syncope|syncopal"),
    ("HP:0002027", r"abd(ominal)? pain"),
    ("HP:0003418", r"back pain"),
    ("HP:0000969", r"(leg|lower extremity|\bLE\b) swelling|edema"),
    ("HP:0012378", r"fatigue"),
    ("HP:0001824", r"weight loss"),
    ("HP:0030166", r"night sweats"),
    ("HP:0002014", r"diarrhea"),
]
CC_NEG_PREFIX = re.compile(r"\b(no|denies|without)\s+\w*\s*$", re.I)

# ── 검사(itemid) → 노드. 판정 = 그 행의 검사실 참고범위 상한(같은 행의 단위) — 단위 변환 없음 ──
LAB_NODE = {51002: "HP:0410173", 52642: "HP:0410173", 51003: "HP:0410174", 50889: "HP:0011227",
            50915: "HP:0033106", 51196: "HP:0033106", 52551: "HP:0033106", 52073: "HP:0001880", 51199: "HP:0001880",
            51288: "HP:0003565", 50963: "LAB:NTproBNP_above_ref"}
HIV_ITEMS = {51653: "confirm", 51655: "confirm", 51714: "confirm", 53152: "confirm", 53153: "screen"}
EXTRA_HP_NODES = ("HP:0410174", "HP:0033106", "HP:0003565")    # HPO 용어는 있으나 질환 간선 없음(그래프에 노드만 추가)

# ── ECG 기계 판독 문구(어휘 집계로 확인한 표현) ──
ECG_ST_ELEV = re.compile(r"\bST elev", re.I)
ECG_ST_BORDER = re.compile(r"borderline ST elev", re.I)
ECG_PERI = re.compile(r"pericarditis|^extensive ST elevation", re.I)
ECG_AVB = re.compile(r"A-?V block", re.I)
ECG_FLUTTER = re.compile(r"flutter", re.I)
ECG_BORDER = re.compile(r"borderline", re.I)
ECG_VT = re.compile(r"ventricular tachycardia", re.I)

# ── 영상 ──
SEC_KEEP = ("FINDINGS", "IMPRESSION", "CONCLUSION", "CONCLUSIONS")
SEC_HEADER = re.compile(r"^\s*([A-Z][A-Z /&()-]{2,40}):", re.M)
RAD_TERMS = {
    # node: (패턴, 허용 검사 분류, 검사 시행 + 언급 없음일 때 상태)
    "CONCEPT:ctpa_filling_defect": (r"pulmonary (arterial |artery )?(embol\w*|thromb\w*)|filling defects?|\bPE\b",
                                    {"CTA_CHEST"}, Status.UNCERTAIN),
    "HP:0001698": (r"pericardial effusions?", {"CTA_CHEST", "CT_CHEST"}, None),
    "HP:0002716": (r"lymphadenopathy", {"CTA_CHEST", "CT_CHEST"}, None),
    "HP:0002625": (r"deep (vein|venous) thromb\w*|\bDVT\b|(non-?occlusive|occlusive) thromb\w*", {"VENOUS_DUP"},
                   Status.UNCERTAIN),
}
NEG_PRE = re.compile(r"\b(no|not|without|negative for|free of|absence of|absent|resolved|resolution of)\b", re.I)
PERSIST_PRE = re.compile(r"\bno (significant |interval |appreciable )?(change|increase|decrease|enlargement)\b|"
                         r"\bunchanged\b|\bstable\b|\bagain (seen|noted)\b", re.I)
NEG_POST = re.compile(r"^\W*(is|are|was|were)?\s*(not (seen|identified|present|demonstrated|visualized|evident)|absent|"
                      r"ruled out|resolved)", re.I)
UNC = re.compile(r"\b(possible|possibly|probable|probably|questionable|equivocal|suspicious|suspected|"
                 r"cannot be (excluded|ruled out|evaluated)|can ?not be excluded|may represent|could represent|likely|"
                 r"concern(ing)? for|indeterminate|versus|limited|suboptimal|non-?diagnostic|rule out|r/o)\b", re.I)
SCOPE_BREAK = re.compile(r"\b(but|however|although|though|while|whereas)\b", re.I)


def ts(x) -> float:
    return float(x.timestamp())


def timepoints(intime, outtime) -> tuple[float, float, float]:
    t0, t2 = ts(intime), ts(outtime)
    return t0, min(t0 + T1_HOURS * HOUR, t2), t2


def _num(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(v) else v


def triage_records(pid: str, row: dict, t0: float) -> list:
    """triage 1행 → 활력징후(양성·음성·불확실) + 주증상 키워드(양성만). 같은 시각 상충은 양성 우선(양성 기록을 나중에 추가)."""
    neg, pos = [], []
    k = 0
    for col, node, op, thr, unit, (lo, hi), src in VITALS:
        v = _num(row.get(col))
        if v is None:
            continue                                        # 미측정 = 미기록(레코드 없음)
        k += 1
        if not lo <= v <= hi:
            st = Status.UNCERTAIN                           # 단위 혼입·입력 오류 의심 → 변환하지 않음
        else:
            ok = {">=": v >= thr, ">": v > thr, "<": v < thr}[op]
            st = Status.POSITIVE if ok else Status.NEGATIVE
        rec = EvidenceRecord(node, st, f"{pid}-triage-vitals", t0, t0, "triage_vital", value=str(v),
                             provenance=f"triage.{col} {op}{thr}{unit} · {src} · 시각=intime 근사",
                             evidence_id=f"{pid}-tv-{col}", unit=unit)
        (pos if st == Status.POSITIVE else neg).append(rec)
    cc = row.get("chiefcomplaint")
    if isinstance(cc, str) and cc.strip():
        for node, pat in CC_MAP:
            m = re.search(pat, cc, re.I)
            if not m or CC_NEG_PREFIX.search(cc[:m.start()]):
                continue
            if any(r.node_id == node for r in pos):
                continue
            pos.append(EvidenceRecord(node, Status.POSITIVE, f"{pid}-triage-cc", t0, t0, "triage_chiefcomplaint",
                                      value=m.group(0), provenance="triage.chiefcomplaint 키워드(간호 자유문) · 시각=intime 근사",
                                      evidence_id=f"{pid}-cc-{node}"))
    return neg + pos


COMMENT_RESULT = re.compile(r"^\s*(<|>|LESS THAN|GREATER THAN)\s*(\d+(?:\.\d+)?)\*?\.?(\s|$)", re.I)


def comment_result(comments) -> str | None:
    """value 가 빈 행: comments 맨 앞의 결과 표기('<0.01.', 'GREATER THAN 300.')만 '<x'/'>x' 로 꺼낸다. 그 외(___ 등)는 None."""
    m = COMMENT_RESULT.match(str(comments or ""))
    if not m:
        return None
    sign = "<" if m.group(1).upper() in ("<", "LESS THAN") else ">"
    return f"{sign}{m.group(2)}"


def lab_status(value, valuenum, upper, comments=None) -> tuple[Status, str]:
    up = _num(upper)
    if up is None:
        return Status.UNCERTAIN, "참고범위 상한 없음"
    v = _num(valuenum)
    src = ""
    if v is None and (value is None or (isinstance(value, float) and math.isnan(value))):
        value = comment_result(comments)
        if value is None:
            return Status.UNCERTAIN, "결과값 없음(comments 결과 표기 없음·가림)"
        src = "comments 결과 표기 "
    if v is None:
        m = re.match(r"^\s*([<>])=?\s*([\d.]+)", str(value or ""))
        if not m:
            return Status.UNCERTAIN, f"수치 해석 불가"
        x = float(m.group(2))
        if m.group(1) == "<":
            return (Status.NEGATIVE, src + "측정 하한 미만 ≤ 상한") if x <= up else (Status.UNCERTAIN, src + "하한 표기가 상한 초과")
        return (Status.POSITIVE, src + "상한 초과 표기") if x >= up else (Status.UNCERTAIN, src + "상한 미만 '>' 표기")
    return (Status.POSITIVE, "참고범위 상한 초과") if v > up else (Status.NEGATIVE, "참고범위 상한 이하")


def hiv_status(kind: str, value) -> Status:
    s = str(value or "").upper()
    if re.search(r"NEG|NON-?REACTIVE|NOT DETECTED", s):
        return Status.NEGATIVE
    if kind == "confirm" and re.search(r"POS|DETECTED", s):
        return Status.POSITIVE
    return Status.UNCERTAIN


def lab_records(pid: str, rows, intime: float, outtime: float) -> tuple[list, list, dict]:
    """rows: dict 반복(labevents 행). 반환 (ED 퇴실까지 확인 가능한 기록, 퇴실 후 확인되는 기록(미래), 통계)."""
    now, future = [], []
    stat = {"no_storetime": 0, "outside_window": 0, "pending_rows": []}
    for r in rows:
        ct, stt = r.get("charttime"), r.get("storetime")
        if ct is None or not (intime <= ct <= outtime):
            stat["outside_window"] += 1
            continue
        if stt is None:
            stat["no_storetime"] += 1                        # 결과 확인 시점 불명 → 사용하지 않음(음성 아님)
            continue
        item = int(r["itemid"])
        if item in HIV_ITEMS:
            node, st, why = "CONCEPT:hiv_infection", hiv_status(HIV_ITEMS[item], r.get("value")), f"HIV {HIV_ITEMS[item]}"
        else:
            node = LAB_NODE[item]
            st, why = lab_status(r.get("value"), r.get("valuenum"), r.get("ref_range_upper"), r.get("comments"))
        rec = EvidenceRecord(node, st, f"{pid}-lab-{r['labevent_id']}", ct, stt, "lab", value=str(r.get("value")),
                             provenance=f"labevents itemid={item} · {why} · ref_upper={r.get('ref_range_upper')}",
                             evidence_id=f"{pid}-lab-{r['labevent_id']}", unit=r.get("valueuom"))
        (now if stt <= outtime else future).append(rec)
        stat["pending_rows"].append((ct, stt))
    return now, future, stat


def ecg_records(pid: str, study_id, ecg_time: float, statements: list) -> list:
    """기계 판독 문구 1건(같은 ECG) → 같은 source_id.
    v2(2026-10-30): 문구 '없음'은 음성이 아니다 — 기계 판독은 소견별 명시적 음성 문구를 내지 않으므로(범위 미확인)
    언급 없는 소견은 레코드를 만들지 않는다(= 미기록, UNKNOWN). 양성·경계(불확실)만 기록. PR 하강은 기계 문구에 없음."""
    st_list = [s.strip() for s in statements if isinstance(s, str) and s.strip()]
    src = f"{pid}-ecg-{study_id}"
    recs = []

    def add(node, status, why):
        recs.append(EvidenceRecord(node, status, src, ecg_time, ecg_time, "ecg_machine", value=why[:120],
                                   provenance=f"ECG 기계 자동 판독(의사 판독 아님) study={study_id} · 기기 시계",
                                   evidence_id=f"{src}-{node}"))

    st_e = [s for s in st_list if ECG_ST_ELEV.search(s)]
    if not st_e:
        pass                                                         # 언급 없음 = 미기록(음성 아님)
    elif all(ECG_ST_BORDER.search(s) for s in st_e):
        add("HP:0012251", Status.UNCERTAIN, "; ".join(st_e))
    else:
        add("HP:0012251", Status.POSITIVE, "; ".join(st_e))
    if st_e:
        # 심낭염 심전도 변화 = '광범위' ST 상승 또는 PR 하강(정의). 국소 ST 상승은 직접 기록(불확실)으로 IS_A 전파를 막는다.
        peri = [s for s in st_e if ECG_PERI.search(s)]
        add("CONCEPT:pericarditis_ecg_change", Status.POSITIVE if peri else Status.UNCERTAIN,
            "; ".join(peri) if peri else "국소/비광범위 ST 상승 — 광범위 여부 불명")
    avb = [s for s in st_list if ECG_AVB.search(s) and not ECG_FLUTTER.search(s)]
    if not avb:
        pass
    elif all(ECG_BORDER.search(s) for s in avb):
        add("HP:0001678", Status.UNCERTAIN, "; ".join(avb))
    else:
        add("HP:0001678", Status.POSITIVE, "; ".join(avb))
    vt = [s for s in st_list if ECG_VT.search(s)]
    if vt:
        add("HP:0004308", Status.POSITIVE, "; ".join(vt))
    return recs


def classify_exam(exam_name) -> str:
    e = str(exam_name or "").upper()
    if e.startswith("CTA CHEST"):
        return "CTA_CHEST"
    if e.startswith("CT CHEST"):
        return "CT_CHEST"
    if "VENOUS DUP" in e or "LOWER EXT VEINS" in e or "UPPER EXT VEINS" in e:
        return "VENOUS_DUP"
    if e.startswith("MR CARDIAC") or "CARDIAC MR" in e:
        return "MR_CARDIAC"
    if e.startswith("CHEST") or e.startswith("TRAUMA #3"):
        return "CXR"
    return "OTHER"


def report_sections(text: str) -> str | None:
    """FINDINGS·IMPRESSION·CONCLUSION 만 남긴다(INDICATION·HISTORY·TECHNIQUE 등 의뢰 사유 제외). 없으면 None."""
    if not isinstance(text, str):
        return None
    heads = list(SEC_HEADER.finditer(text))
    keep = []
    for i, h in enumerate(heads):
        end = heads[i + 1].start() if i + 1 < len(heads) else len(text)
        if h.group(1).strip().upper() in SEC_KEEP:
            keep.append(text[h.end():end])
    return "\n".join(keep) if keep else None


def indication_section(text: str) -> str:
    if not isinstance(text, str):
        return ""
    heads = list(SEC_HEADER.finditer(text))
    out = []
    for i, h in enumerate(heads):
        end = heads[i + 1].start() if i + 1 < len(heads) else len(text)
        if h.group(1).strip().upper() in ("INDICATION", "CLINICAL INDICATION", "HISTORY", "REASON FOR EXAM"):
            out.append(text[h.end():end])
    return "\n".join(out)


HISTORY_PRE = re.compile(r"\b(history of|h/o|prior|previous(ly)?|known|recent(ly)?|past)\b", re.I)
QUALITY = re.compile(r"\b(limited|suboptimal|non-?diagnostic|motion|artifact|bolus timing|poor(ly)? opacifi\w*|"
                     r"inadequate(ly)? opacifi\w*|technically)\b", re.I)
CANNOT_EXCL = re.compile(r"cannot be (excluded|ruled out)|can ?not (be )?(excluded|exclude|rule out)|not (be )?excluded", re.I)
PARTIAL_LEVEL = re.compile(r"\b(central|main|lobar|segmental|proximal|large|saddle)\b|to the (level of the )?(lobar|segmental)", re.I)
CHRONIC = re.compile(r"\bchronic\b", re.I)
# 유형 → (그래프 상태, 전문가 검토 권고)
CATEGORY = {
    "EXPLICIT_POSITIVE": (Status.POSITIVE, False), "PERSISTENT_POSITIVE": (Status.POSITIVE, False),
    "CHRONIC_POSITIVE": (Status.POSITIVE, True), "EXPLICIT_NEGATIVE": (Status.NEGATIVE, False),
    "PARTIAL_NEGATIVE": (Status.UNCERTAIN, True), "CANNOT_EXCLUDE": (Status.UNCERTAIN, False),
    "SUSPECTED": (Status.UNCERTAIN, False), "HISTORY_MENTION": (Status.UNCERTAIN, True),
    "QUALITY_LIMITED": (Status.UNCERTAIN, False), "INDICATION_ONLY": (None, False),
}


def sentence_category(sent: str, m: re.Match, node: str = "") -> str:
    """문장 안 한 언급의 유형(v2). 우선순위: 품질 제한 > 배제 불가 > 과거력 > 부분 범위 음성 > 의심 > 지속 > 음성 > 만성 > 양성."""
    pre = sent[:m.start()]
    br = list(SCOPE_BREAK.finditer(pre))
    if br:
        pre = pre[br[-1].end():]
    pre_win = " ".join(pre.split()[-8:])
    post = sent[m.end():]
    if QUALITY.search(sent):
        return "QUALITY_LIMITED"
    if CANNOT_EXCL.search(sent):
        return "CANNOT_EXCLUDE"
    if HISTORY_PRE.search(pre_win) and not PERSIST_PRE.search(pre_win):
        return "HISTORY_MENTION"
    negated = bool(NEG_PRE.search(pre_win) or NEG_POST.search(post))
    if negated and node == "CONCEPT:ctpa_filling_defect" and PARTIAL_LEVEL.search(sent) and \
            not re.search(r"subsegmental", sent, re.I):
        return "PARTIAL_NEGATIVE"
    if UNC.search(pre_win) or UNC.search(post[:80]):
        return "SUSPECTED"
    if PERSIST_PRE.search(pre_win):
        return "PERSISTENT_POSITIVE"
    if negated:
        return "EXPLICIT_NEGATIVE"
    if CHRONIC.search(sent):
        return "CHRONIC_POSITIVE"
    return "EXPLICIT_POSITIVE"


def sentence_status_v1(sent: str, m: re.Match) -> Status:
    pre = sent[:m.start()]
    br = list(SCOPE_BREAK.finditer(pre))
    if br:
        pre = pre[br[-1].end():]
    pre_win = " ".join(pre.split()[-8:])
    post = sent[m.end():]
    if UNC.search(pre_win) or UNC.search(post[:80]):
        return Status.UNCERTAIN
    if PERSIST_PRE.search(pre_win):
        return Status.POSITIVE
    if NEG_PRE.search(pre_win) or NEG_POST.search(post):
        return Status.NEGATIVE
    return Status.POSITIVE


def sentence_status(sent: str, m: re.Match, node: str = "") -> Status:
    return CATEGORY[sentence_category(sent, m, node)][0]


def split_sentences(body: str) -> list:
    return re.split(r"(?<=[.;])\s+|\n\s*\n|\n(?=\s*\d+\.)", body)


def mention_status(body: str, pattern: str, node: str = "") -> tuple[Status | None, list]:
    """문장별 판정 후 결합: 확실 양성 > 불확실 > 음성. 언급 없으면 None. found = [(상태, 문장, 유형)]."""
    found = []
    for sent in split_sentences(body):
        for m in re.finditer(pattern, sent, re.I):
            cat = sentence_category(sent, m, node)
            found.append((CATEGORY[cat][0], sent.strip(), cat))
    if not found:
        return None, []
    sts = [f[0] for f in found]
    for want in (Status.POSITIVE, Status.UNCERTAIN, Status.NEGATIVE):
        if want in sts:
            return want, found
    return None, found


def radiology_records(pid: str, note_id, exam_name, text, charttime: float, storetime: float | None) -> tuple[list, list]:
    """판독 1건 → 기록 목록, 문장 검토용 (노드, 상태, 문장). storetime 없으면 기록 없음."""
    cls = classify_exam(exam_name)
    recs, review = [], []
    if storetime is None:
        return recs, review
    body = report_sections(text)
    src = f"{pid}-rad-{note_id}"
    for node, (pat, exams, absent) in RAD_TERMS.items():
        if cls not in exams:
            continue
        st, found = (mention_status(body, pat, node) if body else (None, []))
        for s, sent, cat in found:
            review.append((node, s.value, cls, sent, cat))
        if st is None:
            st = absent
            ind_only = bool(re.search(pat, indication_section(text), re.I))
            why = ("의뢰 사유에만 등장(INDICATION_ONLY) — 양성 아님" if ind_only else
                   "검사 시행·해당 언급 없음") if body else "FINDINGS/IMPRESSION 절 없음"
        else:
            cats = sorted({f[2] for f in found})
            why = f"판독문 FINDINGS/IMPRESSION 문장 {len(found)}개 유형={'/'.join(cats)}"
        if st is None:
            continue
        recs.append(EvidenceRecord(node, st, src, charttime, storetime, "radiology_report", value=cls,
                                   provenance=f"radiology note={note_id} exam={exam_name} · {why} · 규칙 기반 v2(사람 검토 전 — 미검증)",
                                   evidence_id=f"{src}-{node}"))
    return recs, review
