"""EXP-02 v2(해석 정확도 개선·PE 연구 준비) 공개 보고서 — 숫자는 공개 JSON 에서만(손으로 쓰지 않음)."""
from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path


def J(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def main():
    ap = argparse.ArgumentParser()
    for k in ("tl_v1", "tl_v2", "review", "targeted", "extract_v2", "pe_groups", "out"):
        ap.add_argument(f"--{k}", required=True)
    a = ap.parse_args()
    v1 = J(Path(a.tl_v1) / "timeline_public.json")["by_cohort_disease"]
    t2 = J(Path(a.tl_v2) / "timeline_public.json")
    v2 = t2["by_cohort_disease"]
    rv = J(Path(a.review) / "review_v2_public.json")
    tg = J(Path(a.targeted) / "review_targeted_public.json")
    ex = J(Path(a.extract_v2) / "extract_v2_public.json")
    pg = J(Path(a.pe_groups) / "pe_groups_public.json")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=False)
    L = ["# EXP-02 v2 — 실제 의료기록 해석 정확도 개선·폐색전증 연구 준비(공개 집계)", "",
         f"- 생성 {datetime.now():%Y-%m-%d %H:%M} · 탐색 단계 · 성능·진단 정확도 주장 없음 · 환자 단위는 봉인 폴더만 · '<10' 가림", ""]
    L += ["## 1. 영상 판독 처리 — 유형 분류(v2)", "",
          "v1 은 양성/음성/불확실 3분류만, v2 는 유형을 먼저 정하고 상태로 변환(우선순위: 품질 제한 > 배제 불가 > 과거력 > 부분 범위 음성 > 의심 > 지속 > 음성 > 만성 > 양성).",
          "", "| 유형 | 그래프 상태 | 전문가 검토 권고 |", "|---|---|---|"]
    from mimic_adapter import CATEGORY
    for c, (st, ex_) in CATEGORY.items():
        L.append(f"| {c} | {st.value if st else '(언급 없음 처리 — CTA·정맥 초음파는 UNCERTAIN, 그 외 미기록)'} | {'예' if ex_ else ''} |")
    L += ["", "확장 코호트 전체 판독 문장 유형 분포(노드|유형: 문장 수):", ""]
    for k, v in t2["radiology_mentions_by_node_category"].items():
        L.append(f"- {k}: {v}")
    L += ["", "## 2. 80문장 수동 검토", "", f"- 상태: **{rv['review_status']}**", f"- v1→v2 자동 판정 변화: {rv['v1_to_v2_status']}",
          f"- v2 유형: {rv['v2_category']}", f"- 언급 2개 이상 문장 {rv['rows_with_multiple_mentions']} — {rv['granularity_note']}",
          f"- 표본 한계: {rv['sample_note']}",
          f"- 추가 표적 검토(B-A, CTA 양성인데 PE 진단 코드 없음): 후보 판독 {tg['n_candidate_notes']} 중 {tg['n_rows']} 문장, 유형 {tg['v2_category']} — **{tg['review_status']}**",
          "- 혼동행렬: 사람 판정이 없어 계산하지 않음(review_tools.py score 가 REVIEW_PENDING 반환).", ""]
    L += ["## 3·4. ECG 음성 처리·트로포닌 해석(같은 4질환 코호트, v1 → v2, T2 노드 상태별 체류 수)", "",
          "| 코호트 | 노드|상태 | v1 | v2 |", "|---|---|---|---|"]
    for D in ("DX:Pulmonary embolism", "DX:Pericarditis", "DX:Myocarditis"):
        a_, b_ = v1[D]["node_status_counts"]["T2"], v2[D]["node_status_counts"]["T2"]
        for k in sorted(set(a_) | set(b_)):
            if any(x in k for x in ("HP:0012251", "HP:0001678", "HP:0004308", "HP:0410174", "HP:0033106")):
                L.append(f"| {D} | {k} | {a_.get(k, 0)} | {b_.get(k, 0)} |")
    L += ["", "트로포닌 T·D-dimer 판정 사유(v2, PE 코호트 기록 수):", ""]
    for k, v in v2["DX:Pulmonary embolism"]["lab_radiology_status_reason_records"].items():
        if k.startswith(("HP:0410174", "HP:0033106")):
            L.append(f"- {k}: {v}")
    L += ["", "트로포닌·D-dimer 노드는 PE 로 가는 간선이 없음(트로포닌 T·D-dimer = 질환 간선 없음, 트로포닌 I = 심근염만). "
          "D-dimer 음성을 배제에 쓰는 관계 없음(EXCLUSION_RULE NOT_APPLIED 유지).", ""]
    L += ["## 5·6. 시점별 갱신·미래 정보 누출(확장 코호트)", "", "| 묶음 | 체류 | 누출·증분 불일치 | 미래 기록 제외(시점 합) | 진단 노드 유입 | 그래프 양성 근거 T0/T1/T2 |",
          "|---|---|---|---|---|---|"]
    for D, s in v2.items():
        c, p = s["checks_total"], s["stays_with_positive_in_graph"]
        L.append(f"| {D} | {s['n_stays']} | {c['leak_or_incremental_mismatch']} | {c['future_records_excluded']} | {c['dx_node_in_evidence']} | "
                 f"{p['T0']}/{p['T1']}/{p['T2']} |")
    L += ["", "## 7. 폐색전증 비교 환자군(중첩 있음)", "", f"- 정의: {ex['group_definition']}", f"- 체류 수: {ex['stays']}",
          f"- 중첩: {ex['overlap']}", f"- ED 중 CTA 시행했으나 판독이 퇴실 후 확인: {ex['cta_report_after_ed_out_stays']} 체류", "",
          "| 하위군 | 시점 | 노드 | 상태 | 체류 |", "|---|---|---|---|---|"]
    for k, v in pg["status"].items():
        g, t, n, st = k.split("|")
        if t in ("T2", "after_ED"):
            L.append(f"| {g} | {t} | {n} | {st} | {v} |")
    L += ["", "## 8. 이후 평가 구성 제안(순환 방지)", "",
          "- 검사 전 판단(pre-test): T0~CTA 시행 전 근거만 입력 → 출력 = CTA 시행 필요·PE 우선순위. 참조 = CTA 판독(사람 검토 표본으로 추출 정확도 보정)·ED 진단 코드(사후, 불완전).",
          "- 검사 후 통합(post-test): CTA 판독을 입력에 넣는 단계는 정답과 같은 정보라 '성능' 평가 대상에서 제외 — 근거 통합의 정합성(상태 전이·충돌 표시)만 확인.",
          "- 대상: CTA 받은 체류만 쓰면 검사 선택 편향(의사가 의심한 사람만) — B·C 를 함께 보고, C-A-B(의심 의뢰, CTA·PE 진단 없음)는 결과 미확인으로 따로 둔다. PE 진단이 없는 체류를 '정상'으로 취급하지 않는다.",
          "- 참조 표준 불일치: B-A 중 CTA 양성 추출 체류가 있음 — 추출 위양성 vs 진단 코드 누락을 표적 검토(40문장)로 먼저 가른다.",
          "- working diagnosis 기록 없음 — 만들지 않음.", ""]
    (out / "EXP02_V2_REPORT_ko.md").write_text("\n".join(L), encoding="utf-8")
    print("DONE", out)


if __name__ == "__main__":
    main()
