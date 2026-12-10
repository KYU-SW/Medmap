"""EXP-02 공개 보고서(한국어) 생성 — 숫자는 공개 집계 JSON 에서만 가져온다(손으로 쓰지 않음).

입력 : outputs/inventory_*/inventory_public.json · outputs/extract_*/extract_public.json · outputs/timeline_*/timeline_public.json
출력 : outputs/report_<시각>/{EXP02_REPORT_ko.md, clinical_applicability.csv}
"""
from __future__ import annotations

import argparse
import csv
import json
from datetime import datetime
from pathlib import Path

import mimic_adapter  # noqa: F401  (엔진 경로 추가)
from knowledge_discriminators import relations

DISEASES = ["DX:Pulmonary embolism", "DX:Pericarditis", "DX:Myocarditis", "DX:Tuberculosis"]
KO = {"DX:Pulmonary embolism": "폐색전증", "DX:Pericarditis": "심낭염", "DX:Myocarditis": "심근염", "DX:Tuberculosis": "결핵"}
SRC_KO = {"triage_vital": "초기 활력징후", "triage_chiefcomplaint": "초기 주증상", "lab": "혈액검사",
          "ecg_machine": "ECG 기계 판독", "radiology_report": "영상 판독"}


def num(v):
    return v if isinstance(v, int) else (10 ** 9 if v is None else 0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--inventory", required=True)
    ap.add_argument("--extract", required=True)
    ap.add_argument("--timeline", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    inv = json.loads(Path(a.inventory, "inventory_public.json").read_text(encoding="utf-8"))
    ext = json.loads(Path(a.extract, "extract_public.json").read_text(encoding="utf-8"))
    tl = json.loads(Path(a.timeline, "timeline_public.json").read_text(encoding="utf-8"))
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=False)
    B = tl["by_cohort_disease"]
    L = ["# EXP-02 실제 의료기록 그래프 연결 가능성 — 결과 보고(공개 집계)", "",
         f"- 생성 {datetime.now():%Y-%m-%d %H:%M} · 입력 {Path(a.inventory).name} / {Path(a.extract).name} / {Path(a.timeline).name}",
         "- 탐색 단계(EXPLORATORY). 성능·진단 정확도·오진 탐지 주장 없음. 환자 단위 결과는 로컬 봉인 폴더에만 있음(세션 비열람).",
         "- 10 미만 칸은 '<10'.", ""]
    # 1 파일
    L += ["## 1. 사용 가능한 MIMIC 파일", "", "| 파일 | 존재 | 바이트 |", "|---|---|---|"]
    for p, v in inv["files"]["files"].items():
        L.append(f"| `{Path(p).name}` | {'있음' if v['exists'] else '없음'} | {v['bytes']} |")
    L += ["", "없는 자료: " + " · ".join(f"{k}" for k in inv["files"]["absent"]), "",
          f"- ED 체류 {inv['ed']['edstays_rows']:,} · triage {inv['ed']['triage_rows']:,}(시각 열 없음={not inv['ed']['triage_has_time_column']}) · "
          f"vitalsign {inv['ed']['vitalsign_rows']:,} · ECG 기계 판독 {inv['ecg']['machine_measurements_rows']:,}(ED 체류 연결 {inv['ecg']['ecg_ext_with_ed_stay']:,}) · "
          f"영상 판독 상세 {inv['radiology']['radiology_detail_rows']:,} · 심장질환 확장 퇴원요약 {inv['cardiac_ext']['heart_diagnoses_rows']:,}(note_type {list(inv['cardiac_ext']['note_type_vocab'])})", ""]
    # 2 질환별 환자 수
    L += ["## 2. 질환별 연결 가능한 환자(ED 체류) 수", "",
          "코호트 = ED 퇴실 진단 코드(사후 정보, 선택용). '연결 가능' = T2 까지 그래프 노드 양성 근거 ≥1.", "",
          "| 질환 | ED 진단 체류 | 1순위 진단 | 그래프 양성 근거 T0 | T1 | T2 | 입원 퇴원진단(ECG 연결, 참고) |", "|---|---|---|---|---|---|---|"]
    for d in DISEASES:
        s = B[d]["stays_with_positive_in_graph"]
        L.append(f"| {KO[d]} | {B[d]['n_stays']} | {inv['ed']['ed_dx_stays_by_disease_primary_seq1'][d]} | {s['T0']} | {s['T1']} | {s['T2']} | "
                 f"{inv['ecg']['ecg_ext_ed_stays_by_hosp_discharge_dx'][d]} |")
    # 3 정보원
    L += ["", "## 3. 환자별 사용 가능한 검사·증상 정보(체류 수, ED 퇴실까지 확인 가능)", "",
          "| 질환 | " + " | ".join(SRC_KO.values()) + " | 결과 대기(T1) | 퇴실 후 확인(미래) |", "|---" * 8 + "|"]
    for d in DISEASES:
        s, e = B[d]["stays_with_source"], B[d]["stays_with_event"]
        L.append(f"| {KO[d]} | " + " | ".join(str(s.get(k, 0)) for k in SRC_KO) +
                 f" | {e.get('lab_pending_at_T1', 0)} | {e.get('any_future_record', 0)} |")
    L += ["", "영상 검사 분류(체류 수):", "", "| 질환 | 흉부 CTA | 흉부 CT | 흉부 X선 | 정맥 초음파 | 기타 |", "|---|---|---|---|---|---|"]
    for d in DISEASES:
        e = B[d]["stays_with_event"]
        L.append(f"| {KO[d]} | {e.get('exam_CTA_CHEST', 0)} | {e.get('exam_CT_CHEST', 0)} | {e.get('exam_CXR', 0)} | "
                 f"{e.get('exam_VENOUS_DUP', 0)} | {e.get('exam_OTHER', 0)} |")
    # 4 관계 수
    gc = tl["graph_counts"]
    L += ["", "## 4. 실제 그래프에 연결할 수 있는 관계 수", "",
          f"그래프 {tl['graph']}: 노드 {gc['nodes_by_kind']} · 간선 {gc['edges_by_rel_class']}", "",
          "| 질환 코호트 | T2 에 판단된 경로(상태≠판단 보류) 종류 | 그중 10 체류 이상 |", "|---|---|---|"]
    for d in DISEASES:
        p = B[d]["paths_evaluated_at_T2"]
        L.append(f"| {KO[d]} | {p['distinct_paths_any']} | {p['distinct_paths_ge10_stays']} |")
    L += ["", "그래프 노드는 있으나 질환 간선 없음(T2 양성 체류 수) / 그래프 밖:", ""]
    for d in DISEASES:
        L.append(f"- {KO[d]}: {B[d]['positive_without_disease_edge_T2'] or '없음'} / {B[d]['positive_out_of_graph_T2'] or '없음'}")
    # 5 시점별 추론
    L += ["", "## 5. 시점별 그래프 추론 결과", "",
          "규칙 상태 어휘: SATISFIED(규칙 충족) · NOT_SATISFIED(규칙 미충족 — 질환 배제 아님) · UNKNOWN(정보 부족) · "
          "DISABLED(적용 조건 명시적 불충족) · BODY_SATISFIED_GATE_UNKNOWN(본문 충족, 적용 조건 미확인 — SATISFIED 아님).", ""]
    for d in DISEASES:
        L += [f"### {KO[d]} 코호트", "", "| 시점 | " + " | ".join(KO[x] + " 뒷받침 경로≥1" for x in DISEASES) + " |",
              "|---" * 5 + "|"]
        for k in ("T0", "T1", "T2"):
            s = B[d]["stays_with_supporting_path_by_disease"][k]
            L.append(f"| {k} | " + " | ".join(str(s[x]) for x in DISEASES) + " |")
        L += ["", "규칙(T0 → T2): " + "; ".join(f"{r.replace('RULE:', '')} {B[d]['rule_states']['T0'][r]} → {B[d]['rule_states']['T2'][r]}"
                                              for r in sorted(B[d]["rule_states"]["T2"])), "",
              "경로 상태 전이 상위 8(체류 수):", ""]
        for t in B[d]["transitions"][:8]:
            L.append(f"- {t['step']} `{t['path_id']}` {t['before']} → {t['after']}: {t['n']}")
        L.append("")
    # 6 누출
    L += ["## 6. 미래 정보 누출 검사", "", "| 질환 | 증분≠전체 재계산(누출 포함) | 미래 기록 제외 건수(시점 합) | 진단 노드가 근거로 들어감 |",
          "|---|---|---|---|"]
    for d in DISEASES:
        c = B[d]["checks_total"]
        L.append(f"| {KO[d]} | {c['leak_or_incremental_mismatch']} | {c['future_records_excluded']} | {c['dx_node_in_evidence']} |")
    L += ["", "방법: 퇴실 후 결과까지 모두 넣은 기록부로 각 시점 전체 재계산 → 시점별 증분 세션 결과와 JSON 비교. "
          "검사기 자체는 '누출된 추론을 넣으면 불일치로 잡는지' 테스트로 확인(test_v3_checker_catches_leak).", ""]
    # 7 판정 사유
    L += ["## 7. 확인할 수 없는 정보", "", "검사·영상 판정 사유(폐색전증 코호트, 기록 수):", ""]
    for k, v in B["DX:Pulmonary embolism"]["lab_radiology_status_reason_records"].items():
        if "UNCERTAIN" in k:
            L.append(f"- {k}: {v}")
    L += ["", f"영상 문장 판정 분포(전체): {tl['radiology_mentions_by_node_status']}", ""]
    # 8 WD
    L += ["## 8. 현재 working diagnosis 기록", "", f"- {tl['working_diagnosis_records']}",
          "- 대체 신호(입력 미사용): 흉부 CTA 의뢰 사유(INDICATION)에 PE 언급이 있는 체류 수 — " +
          ", ".join(f"{KO[d]} {B[d]['stays_with_event'].get('cta_indication_mentions_pe', 0)}" for d in DISEASES), ""]
    (out / "EXP02_REPORT_ko.md").write_text("\n".join(L), encoding="utf-8")
    with open(out / "clinical_applicability.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "disease", "relation_type", "graph_status", "evidence_class", "quote_check",
                    "official_guideline_check", "clinical_use"])
        for r in relations():
            w.writerow([r["id"], r["disease"], r["relation_type"], r["status"], r["evidence_class"], r["quote_check"],
                        "미대조(2025 ESC 심근·심낭염 / AHA·ACC PE / WHO TB 원문 로컬 없음)", "EXCLUDED — 연구용 구조 시험만"])
    print("DONE", out)


if __name__ == "__main__":
    main()
