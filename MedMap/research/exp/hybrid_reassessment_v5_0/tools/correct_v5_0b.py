"""v5-0B 정정: 기존 후보 JSON·교차 매트릭스를 읽어 필드를 '추가'하고, 확인된 오류 값만 바꾼다. 원본은 archive_v5_0_original/ 에 먼저 보관.
모든 값 변경은 change_log 에 이전 값·새 값·근거로 남긴다. 후보 ID·개수·기존 필드는 보존. 엔진 등록 없음."""
import csv
import json
import shutil
from pathlib import Path

H = Path(__file__).resolve().parents[1]
K = H / "knowledge"
ARC = K / "archive_v5_0_original"
for f in ("v5_0_evidence_candidates.json", "v5_0_cross_disease_matrix.csv", "v5_0_validation.json"):
    if not (ARC / f).exists():                                   # 최초 1회만 보관(재실행해도 원본 유지)
        ARC.mkdir(exist_ok=True)
        shutil.copy2(K / f, ARC / f)
J = json.loads((ARC / "v5_0_evidence_candidates.json").read_text(encoding="utf-8"))   # 항상 원본에서 다시 적용(재현 가능)
LOG = []


def setv(obj, oid, field, new, why):
    old = obj.get(field, "<없던 필드>")
    if old != new:
        LOG.append({"target": oid, "field": field, "before": old, "after": new, "reason": why})
        obj[field] = new


SRC = {"FULL_TEXT": "SOURCE_VERIFIED", "PARTIAL_BODY_TEXT": "SOURCE_PARTIAL", "ABSTRACT_ONLY": "ABSTRACT_ONLY", "LOCAL_READ_ONLY": "SOURCE_NOT_VERIFIED"}
# 후보별 재검증 판정: (해석, 구현 후보 상태, 그룹, 오해석 위험, 이유)
D = {
    "PE5-01": ("INTERPRETATION_REVIEW_REQUIRED", "NEEDS_CONTEXT_EXTRACTION", "B", "MEDIUM", "Table 4 정의 일부(세 번째 항목) 미확인. 안정성 미확인 시 처리 원문 없음"),
    "PE5-02": ("INTERPRETATION_REVIEW_REQUIRED", "DO_NOT_IMPLEMENT", "C", "HIGH", "근거가 흐름도 각주뿐(그림 미확인). '확인'은 고위험 PE 재관류 결정 맥락으로 진단·치료 범주 혼재. 'CTPA 불가' 조건은 연구자 추정"),
    "PE5-03": ("INTERPRETATION_REVIEW_REQUIRED", "NEEDS_CONTEXT_EXTRACTION", "B", "MEDIUM", "'limited use' 가 적용 제외인지 주의인지 원문만으로 결정 불가"),
    "PE5-04": ("INTERPRETATION_REVIEW_REQUIRED", "NEEDS_SCHEMA_EXTENSION", "B", "MEDIUM", "임신 경로 조건 상세 미확인"),
    "PE5-05": ("INTERPRETATION_SUPPORTED", "DO_NOT_IMPLEMENT", "C", "LOW", "초록상 중증도·예후 분류(진단 아님)는 지지되나 범주 정의 원문 미확인"),
    "PE5-06": ("INTERPRETATION_UNSUPPORTED", "DO_NOT_IMPLEMENT", "C", "HIGH", "재발 PE 진단 기준 원문 없음. 방향 관계 근거 없음(현행 UNCERTAIN 유지 근거 기록용)"),
    "PE5-07": ("INTERPRETATION_SUPPORTED", "STRUCTURALLY_READY", "A", "LOW", "비방향 분류(추적 관련)로서 원문 지지. '과거 확진 반증 아님'은 별도 해석"),
    "PE5-08": ("INTERPRETATION_SUPPORTED", "STRUCTURALLY_READY", "A", "LOW", "UDMI Table 2: 급성 PE 는 급성 심근손상 원인 → 트로포닌은 PE 방향 근거 아님(가드)"),
    "ACS5-01": ("INTERPRETATION_SUPPORTED", "NEEDS_CONTEXT_EXTRACTION", "B", "MEDIUM", "정의는 원문 그대로. 연속값·성별 99백분위 추출 필요. 대상은 MI 아닌 '급성 손상'"),
    "ACS5-02": ("INTERPRETATION_SUPPORTED", "STRUCTURALLY_READY", "A", "LOW", "§5 'No single criterion', Box 6, Table 2 직접 지지(방향 금지 가드)"),
    "ACS5-03": ("INTERPRETATION_REVIEW_REQUIRED", "NEEDS_SCHEMA_EXTENSION", "B", "HIGH", "'likely'를 SUPPORT 로 옮기는 등급 해석, 허혈 증상 기준(§12) 미독"),
    "ACS5-04": ("INTERPRETATION_SUPPORTED", "NEEDS_CONCEPT_EXTRACTION", "B", "MEDIUM", "Box 3 'confirmed' 직접 지지. 영상·조영 판독 개념 추출 필요"),
    "ACS5-05": ("INTERPRETATION_REVIEW_REQUIRED", "NEEDS_CLINICAL_REVIEW", "B", "HIGH", "'강한 임상 의심' 규칙화 불가, PE 등과 동시 진단 판단 필요"),
    "ACS5-06": ("INTERPRETATION_SUPPORTED", "DO_NOT_IMPLEMENT", "C", "LOW", "정의는 지지되나 시술 맥락이 v5 범위 밖"),
    "ACS5-07": ("INTERPRETATION_SUPPORTED", "NEEDS_CONTEXT_EXTRACTION", "B", "MEDIUM", "정의 지지. 급성 MI WEAKEN 으로 쓰면 안 됨(§14.1.4 늦은 내원 유사)"),
    "ACS5-08": ("INTERPRETATION_REVIEW_REQUIRED", "NEEDS_CONTEXT_EXTRACTION", "B", "MEDIUM", "원문은 'considered'(고려). SUPPORT 강도 해석 필요"),
    "ACS5-09": ("INTERPRETATION_REVIEW_REQUIRED", "NEEDS_CLINICAL_REVIEW", "B", "HIGH", "MI 에 급성 손상 필수는 지지. 그러나 '충분한 연속 측정'의 시간 기준 원문 수치 없음"),
    "ACS5-10": ("SOURCE_CONFLICT", "DO_NOT_IMPLEMENT", "C", "HIGH", "ESC 2023 은 rule-out NPV>99%, UDMI5 §14.1.5 는 알고리즘 임계값이 위험 분류용이며 진단 정의가 아니라고 명시 → 진단 WEAKEN 해석 충돌"),
    "ACS5-11": ("INTERPRETATION_SUPPORTED", "STRUCTURALLY_READY", "A", "LOW", "UDMI5 §14.1.5 직접 지지(rule-in ≠ MI, 가드)"),
    "ACS5-12": ("INTERPRETATION_SUPPORTED", "NEEDS_CONCEPT_EXTRACTION", "B", "MEDIUM", "§13 'working diagnosis of STEMI requires' 직접 지지. 대상은 작업 진단. ECG 측정값 추출 필요"),
    "ACS5-13": ("INTERPRETATION_REVIEW_REQUIRED", "NEEDS_SCHEMA_EXTENSION", "B", "MEDIUM", "'suggest' 수준, 에피소드 구분 필요"),
    "ACS5-14": ("INTERPRETATION_SUPPORTED", "NEEDS_SCHEMA_EXTENSION", "B", "LOW", "작업 진단(최종 아님) 직접 지지, 비방향"),
    "ACS5-15": ("INTERPRETATION_UNSUPPORTED", "DO_NOT_IMPLEMENT", "C", "HIGH", "본문 미확인(초록만), 정정 공지 3건 내용도 미확인"),
    "PERI5-01": ("INTERPRETATION_REVIEW_REQUIRED", "NEEDS_SCHEMA_EXTENSION", "B", "MEDIUM", "Table 4 문구 재확인. 지침 '확정' 등급 ≠ MedMap SUPPORT 자동 등치. k-of-n·UNKNOWN 의미 필요"),
    "PERI5-02": ("INTERPRETATION_REVIEW_REQUIRED", "NEEDS_SCHEMA_EXTENSION", "B", "MEDIUM", "'가능' 등급은 나머지 기준이 모두 평가된 경우에만 확정 가능"),
    "PERI5-03": ("INTERPRETATION_UNSUPPORTED", "DO_NOT_IMPLEMENT", "C", "HIGH", "지침 분류 'Unlikely/rejected'를 MedMap WEAKEN 으로 바꿀 원문 근거 없음. 기준 미기록·미평가와 음성 확인 구분 필요"),
    "PERI5-04": ("INTERPRETATION_SUPPORTED", "NEEDS_CONCEPT_EXTRACTION", "B", "LOW", "Table 4 추가 기준(구성요소)"),
    "PERI5-05": ("INTERPRETATION_SUPPORTED", "NEEDS_CONCEPT_EXTRACTION", "B", "MEDIUM", "Table 4 추가 기준. 각주 c: ECG 변화 시 심근염도 고려"),
    "PERI5-06": ("INTERPRETATION_SUPPORTED", "NEEDS_CONCEPT_EXTRACTION", "B", "LOW", "Table 4 추가 기준"),
    "PERI5-07": ("INTERPRETATION_SUPPORTED", "NEEDS_CONCEPT_EXTRACTION", "B", "MEDIUM", "Table 4 추가 기준. '새로운·악화' 판정 필요"),
    "PERI5-08": ("INTERPRETATION_SUPPORTED", "NEEDS_CONCEPT_EXTRACTION", "B", "LOW", "Table 4 추가 기준(Imaging 행 두 번째 항목)"),
    "PERI5-09": ("INTERPRETATION_SUPPORTED", "STRUCTURALLY_READY", "A", "LOW", "§5.5.2 정상 TTE 40–50% → WEAKEN 금지 가드"),
    "PERI5-10": ("INTERPRETATION_SUPPORTED", "NEEDS_SCHEMA_EXTENSION", "B", "LOW", "Table 4 재확인: 트로포닌은 심근염 열의 기준, 심낭염 열에는 없음"),
    "PERI5-11": ("INTERPRETATION_SUPPORTED", "NEEDS_SCHEMA_EXTENSION", "B", "LOW", "경과 정의 직접 지지(비방향)"),
    "PERI5-12": ("INTERPRETATION_SUPPORTED", "STRUCTURALLY_READY", "A", "LOW", "§5.11 직접 지지(감별, 비방향)"),
    "PERI5-13": ("SOURCE_CONFLICT", "DO_NOT_IMPLEMENT", "C", "HIGH", "내부 2of4 규칙이 2025 ESC Table 4 와 구조 불일치"),
    "PERI5-14": ("INTERPRETATION_SUPPORTED", "DO_NOT_IMPLEMENT", "C", "MEDIUM", "비방향은 맞지만 고위험 인자 목록(Table 7 이미지) 미확인"),
}
assert set(D) == {c["candidate_id"] for c in J["candidates"]} and len(D) == 37

# 출처 정보 보강(추가 필드 + 확인 기록)
S = J["sources"]
setv(S["ACC2025_ACS"], "source:ACC2025_ACS", "correction_notice",
     "정정 공지 3건 존재(Circulation 10.1161/CIR.0000000000001328 2025-03-31, 10.1161/CIR.0000000000001346 2025-06-23, 10.1161/CIR.0000000000001397 2025-11-10). 내용 미확인", "Europe PMC 검색으로 존재 확인")
setv(S["AHA2026_PE"], "source:AHA2026_PE", "correction_notice", "정정 공지 1건 존재(Circulation 10.1161/CIR.0000000000001462 2026-07-13). 내용 미확인", "Europe PMC 검색으로 존재 확인")
setv(S["AHA2026_PE"], "source:AHA2026_PE", "published", S["AHA2026_PE"]["published"] + "; Circulation 판 10.1161/CIR.0000000000001415(PMID 41712677)", "동시 게재본 확인")
for sid, note in (("ACC2025_ACS", "2026-11-06 재시도: jacc.org 지침 허브·DOI, AHA 소개 페이지 모두 403"),
                  ("AHA2026_PE", "2026-11-06 재시도: jacc.org 지침 허브·DOI, ahajournals ePDF(CIR.0000000000001415) 모두 403"),
                  ("ESC2025_MYOPERI", "2026-11-06 Table 4 를 8234483 페이지에서 텍스트로 재확인(심낭염·심근염 열 구분, 각주 a~d 포함)"),
                  ("UDMI5_2026", "2026-11-06 JACC 판은 403, Global Heart 판으로 대조 유지. §4 'The previous numerical classification ... has been replaced' 확인")):
    setv(S[sid], f"source:{sid}", "v5_0b_access_check", note, "v5-0B 재확인")
for sid, s in S.items():
    setv(s, f"source:{sid}", "source_access_status", SRC[s["access_level"]], "v5-0B 출처 수준 표기 통일")

for c in J["candidates"]:
    cid = c["candidate_id"]
    interp, impl, grp, risk, why = D[cid]
    acc = SRC[S[c["source_id"]]["access_level"]]
    setv(c, cid, "source_access_status", acc, "v5-0B 출처 수준")
    setv(c, cid, "interpretation_verdict", interp, "v5-0B 해석 검증")
    setv(c, cid, "implementation_candidate_status", impl, "v5-0B 구현 후보 상태")
    setv(c, cid, "v5_0b_group", grp, "v5-0B 그룹")
    setv(c, cid, "v5_0b_group_reason", why, "v5-0B 그룹 사유")
    setv(c, cid, "misinterpretation_risk", risk, "v5-0B 오해석 위험")
    setv(c, cid, "clinical_review_required", True, "전 후보 임상 검증 전")
    setv(c, cid, "engine_active", False, "엔진 비활성 유지")

# ---- 확인된 오류·불완전 값만 정정 ----
P = {c["candidate_id"]: c for c in J["candidates"]}
FOOT_B = "Table 4 footnote b 'Clinical presentations include chest pain or infarct-like symptoms, arrhythmias, heart failure, aborted sudden cardiac death' (IMPS 공통 각주)"
for cid, grade in (("PERI5-01", "DEFINITE"), ("PERI5-02", "POSSIBLE"), ("PERI5-03", "UNLIKELY_REJECTED")):
    setv(P[cid], cid, "guideline_grade", grade, "지침 진단 등급을 MedMap 방향과 분리해 기록")
    setv(P[cid], cid, "source_locator", P[cid]["source_locator"] + "; " + FOOT_B, "Table 4 재확인: 임상 양상 정의 각주 추가")
setv(P["PERI5-03"], "PERI5-03", "direction_candidate", "REVIEW_REQUIRED",
     "지침 분류 'Unlikely/rejected'를 MedMap WEAKEN 으로 자동 변환하지 않음(사용자 지시·원문에 방향 개념 없음). 등급 값은 guideline_grade 에 보존")
setv(P["PERI5-03"], "PERI5-03", "interpretation",
     "지침 등급(가능성 낮음/배제)일 뿐 MedMap 약화 관계가 아님. 추가 기준 5개가 모두 '평가됐고 음성'일 때만 이 등급이 성립하며, 기록에 없음(UNKNOWN)은 0개로 세지 않음",
     "v5-0B 해석 정정")
for cid in ("PERI5-01", "PERI5-02"):
    setv(P[cid], cid, "interpretation", P[cid]["interpretation"].replace("'임상 양상'의 정확한 정의 문구는 이번 발췌에서 확인 못 함(흉통으로 단정 금지). ", "")
         + " / v5-0B: 임상 양상 정의는 Table 4 각주 b(IMPS 공통). 심낭염 특이 서술(§4)은 미독. 지침 등급 ≠ MedMap SUPPORT 자동 등치", "Table 4 각주 b 확인 반영")
setv(P["PERI5-10"], "PERI5-10", "source_locator", P["PERI5-10"]["source_locator"] + "; Table 4: 'Troponin elevation' 은 Myocarditis 열 Biomarkers 행(심낭염 열은 'C-reactive protein elevation')",
     "Table 4 재확인으로 심근염·심낭염 열 구분 명시")
setv(P["PERI5-05"], "PERI5-05", "notes", "Table 4 footnote c 'If ECG changes always consider/exclude myocarditis.'", "각주 c 추가")
setv(P["PE5-02"], "PE5-02", "notes", P["PE5-02"]["notes"] + " / v5-0B: 그룹 C(현재 사용 금지)", "위험 후보 재분류")
setv(P["ACS5-10"], "ACS5-10", "notes", P["ACS5-10"]["notes"] + " / v5-0B: UDMI5 §14.1.5 와 목적 충돌 → 그룹 C", "위험 후보 재분류")
setv(P["ACS5-15"], "ACS5-15", "notes", P["ACS5-15"]["notes"] + " / 정정 공지 3건 존재(내용 미확인)", "정정 공지 확인")
J["schema_version"] = "v5-0B-candidates-2"
J["v5_0b"] = {"review_date": "2026-11-06", "base": "knowledge/archive_v5_0_original/v5_0_evidence_candidates.json", "added_fields": ["source_access_status", "interpretation_verdict",
              "implementation_candidate_status", "v5_0b_group", "v5_0b_group_reason", "misinterpretation_risk", "clinical_review_required", "engine_active", "guideline_grade"],
              "status_axes_note": "출처 수준·해석 판정·구현 후보 상태는 서로 독립. 그룹 A 도 엔진 등록 아님", "change_log": LOG}
(K / "v5_0_evidence_candidates.json").write_text(json.dumps(J, ensure_ascii=False, indent=1), encoding="utf-8")

# ---- 교차 매트릭스: 확인된 칸만 갱신 + 열 추가 ----
rows = list(csv.DictReader(open(ARC / "v5_0_cross_disease_matrix.csv", encoding="utf-8")))
for r in rows:
    r["v5_0b_status"], r["v5_0b_change"] = r["review_status"], ""
    key = (r["finding"], r["disease"])
    if key == ("chest pain", "ACUTE_PERICARDITIS"):
        for f, v in (("relation_type", "CRITERION_COMPONENT"), ("direction_candidate", "CRITERION_COMPONENT"),
                     ("meaning_in_disease", "임상 양상(Table 4 전제 조건)에 흉통이 포함(각주 b, IMPS 공통). 단독 방향 근거 아님. 심낭염 흉통 특성은 §3.3.2 '85–90%, sharp and pleuritic'"),
                     ("source_locator", "Table 4 footnote b; §3.3.2")):
            if r[f] != v:                                        # 실제로 달라진 값만 기록
                LOG.append({"target": f"matrix:{key}", "field": f, "before": r[f], "after": v, "reason": "Table 4 각주 b 확인"})
            r[f] = v
        r["v5_0b_change"] = "Table 4 각주 b 로 갱신"
    if key == ("cardiac troponin elevation", "ACUTE_PERICARDITIS"):
        v = r["meaning_in_disease"] + " / Table 4: 트로포닌은 심근염 열 기준, 심낭염 열 아님"
        LOG.append({"target": f"matrix:{key}", "field": "meaning_in_disease", "before": r["meaning_in_disease"], "after": v, "reason": "Table 4 열 구분 재확인"})
        r["meaning_in_disease"], r["v5_0b_change"] = v, "Table 4 열 구분 명시"
with open(K / "v5_0_cross_disease_matrix.csv", "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)
J["v5_0b"]["change_log"] = LOG
(K / "v5_0_evidence_candidates.json").write_text(json.dumps(J, ensure_ascii=False, indent=1), encoding="utf-8")
from collections import Counter  # noqa: E402
print("changes", len(LOG), Counter(x["field"] for x in LOG).most_common(6))
print({g: sorted(c["candidate_id"] for c in J["candidates"] if c["v5_0b_group"] == g) for g in "ABC"})
