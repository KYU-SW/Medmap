"""v5-2B-0 보고서·보존 검증: knowledge/*.json 에서 수치를 읽어 docs/V5_2B_P0_REPORT.md 를 만들고, 기존 v1~v5-2A.2 파일 체크섬·git 상태를 기준선과 비교한다."""
import csv
import hashlib
import json
import subprocess
from collections import Counter
from pathlib import Path

H = Path(__file__).resolve().parents[1]
ROOT = H.parents[1]
K = H / "knowledge"


def preservation():
    base = {}
    for line in (K / "v5_2b_p0_baseline_sha256.txt").read_text().splitlines():
        h, f = line.split(None, 1)
        base[f.strip()] = h
    changed = [f for f, h in base.items() if (ROOT / f).exists() and hashlib.sha256((ROOT / f).read_bytes()).hexdigest() != h]
    missing = [f for f in base if not (ROOT / f).exists()]
    now = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True).stdout.splitlines()
    before = (K / "v5_2b_p0_baseline_git_status.txt").read_text().splitlines()
    return {"files_checked": len(base), "changed": changed, "missing": missing, "git_added": sorted(set(now) - set(before)), "git_disappeared": sorted(set(before) - set(now))}


def main():
    rv = json.loads((K / "v5_2b_p0_relation_review.json").read_text())
    beh = json.loads((K / "v5_2b_p0_pe_code_behavior.json").read_text())
    mx = list(csv.DictReader(open(K / "v5_2b_p0_condition_matrix.csv", encoding="utf-8")))
    pv = preservation()
    s = rv["summary"]
    rel = rv["relations"]
    val = {"structure_validation": rv["validation"], "preservation": pv, "active_direction_relations": 0, "v5_0b_engine_active": rv["validation"]["v5_0b_engine_active"],
           "v5_0b_candidates": rv["validation"]["v5_0b_candidates"], "clinical_performance": "NOT_EVALUATED", "clinician_review": "PENDING"}
    (K / "v5_2b_p0_validation.json").write_text(json.dumps(val, ensure_ascii=False, indent=1), encoding="utf-8")
    acc = Counter(q["access"].split("(")[0] for q in rv["quotes"].values())
    L = ["# MedMap v5-2B-0 보고서 — 임상 근거 규칙 검증", "",
         "자동 생성(tools/make_v5_2b_p0_report.py). 수치는 knowledge/*.json·csv 에서 계산. 엔진 활성화 없음, 임상 성능 NOT_EVALUATED, 전문의 검토 PENDING.", "",
         "## 1. 원문 확인 수준", "",
         "| 출처 | 이번 확인 방법 | 수준 |", "|---|---|---|",
         "| UDMI5 2026 | Global Heart 공식 동시 게재본 로컬 전문 재열람(sha256 cf34fa00…) | SOURCE_TEXT_VERIFIED |",
         "| ESC 2019 PE | OUP 본문 WebFetch(요약 모델 경유 발췌, 전체 362,935자 4구간) — Table 6·권고표는 이미지/미수신 | SOURCE_PARTIAL |",
         "| ESC 2025 심낭염 | OUP 본문 WebFetch 2구간 — 권고표 이미지, 영상 계수 규칙 문구 없음 | SOURCE_PARTIAL |",
         "| ESC 2023 ACS | 이번 재조회 안 함(v5-0B 발췌 유지) | SOURCE_PARTIAL(v5-0B) |",
         "| ACC/AHA 2025 ACS · AHA/ACC 2026 PE | 직접 요청 403, Europe PMC 공개 전문 없음 — 반복 시도 안 함 | ABSTRACT_ONLY(미비교) |", "",
         f"- 인용 발췌 {len(rv['quotes'])}건: 접근 경로별 {dict(acc)}", "",
         "## 2. 결과 요약", "",
         f"- 관계 후보 {s['relations']}개(PE 기존 8 + PE 신규·정정 2 + ACS·MI 7 + 심낭염 5)",
         f"- 검토 상태: {s['by_review_state']}", f"- 출처 수준: {s['by_source_access']}",
         f"- 조건 진리표 {s['matrix_rows']}행, 원문 기준 후보 판단이 현 v4 실측과 다른 칸 {s['matrix_differs_from_v4']}개",
         f"- 위험 반례 {s['counterexamples']}개, 기대값 근거 {s['counterexample_basis']}",
         f"- 구조 검증 {rv['validation']['status']} (오류 {len(rv['validation']['errors'])}) · v5-0B 후보 {val['v5_0b_candidates']}개 활성 {val['v5_0b_engine_active']} · 신규 활성 0", "",
         "## 3. 관계별 판정", "", "| ID | 질환 | 소견 | v4 방향 | 제안 방향 | 상태 | 출처 수준 |", "|---|---|---|---|---|---|---|"]
    L += [f"| {r['candidate_id']} | {r['disease_id']} | {r['finding_id']} | {r.get('v4_direction', '')} | {r['proposed_direction']} | {r['review_state']} | {r['source_access_level']} |" for r in rel]
    L += ["", "## 4. 현 v4 와 원문 의미가 다른 칸(조건 진리표)", "", "| 시나리오 | 관계 | 원문 기준 후보 | v4 실측 | 근거 수준 |", "|---|---|---|---|---|"]
    L += [f"| {m['scenario']} | {m['relation']} | {m['candidate_outcome']} | {m['v4_current_behavior(실측)']} | {m['expectation_basis']} |" for m in mx if m["difference"] == "DIFFERS"]
    L += ["", "## 5. 핵심 결론", "",
          "- **PE:** CTPA·D-dimer 관계의 기본 조건(분절 이상, 낮음·중간 배제, 높음 예외, 확률 평가 선행)은 원문과 부합. 문제는 (1) 혈역학 미기록 통과(성급), (2) 경로 내 확률 충돌·2단계 분류·YEARS 범주 요구(과잉 보류), (3) 시간에 따른 재평가 정책 원문 부재, (4) 근위부 DVT 의 치료 → 진단 변환(의미 충돌), (5) v5-0B PE5-01 의 폐쇄성 쇼크 조건 OR(원문 AND).",
          "- **ACS·MI:** 급성 심근손상(상태)만 연구용. MI likely 는 ECG·Q파 경로만 구조화 가능, 증상 경로는 §12 에 조작적 정의가 없어 보류. MI 배제는 §14.1.3(단일 매우 낮은 값으로 안전 배제)과 §14.1.5(경로 임계값은 위험 분류용) 사이 긴장 → 전문의. 속발성 MI 는 가설 제기 규칙이지 방향 근거 아님.",
          "- **심낭염:** 확정 기준 '>1 additional criterion' 확인(v5-1 의 2개 이상과 일치). 등급 → 방향 변환을 지지하는 문구 없음 → 분류로만 유지. 기준 민감도가 낮고(마찰음 ≤1/3 등) CMR 은 불분명한 경우에만 → '추가 기준 0개' 를 WEAKEN 으로 쓰면 안 됨. 임상 양상은 원문상 '대개 흉막성·체위성 흉통' — v5-1 흉통 일반 허용은 넓음.",
          "- **다질환:** 트로포닌은 ACS·MI 에서 구성요소, PE 에서 예후, 심낭염에서 하위형 — 공통 소견이라도 의미가 다르며 한 질환의 지지를 다른 질환 약화로 쓰지 않음(표는 relation_review.json shared_findings).", "",
          "## 6. 보존", "",
          f"- 기존 v1~v5-2A.2 파일 {pv['files_checked']}개 체크섬: 변경 {len(pv['changed'])} · 누락 {len(pv['missing'])}",
          f"- git: 추가 {pv['git_added']} · 사라짐 {pv['git_disappeared']}",
          f"- v4 동작 탐색은 v4 추론기를 읽기 전용으로 호출(시나리오 {len(beh['results'])}개 × 검사 3종), 결과는 이 디렉터리에만 저장", "",
          "## 7. 한계", "",
          "- ESC 발췌는 요약 모델 경유 — 문구 단위 원문 대조 재확인 필요(특히 Table 4 'AND').",
          "- ESC 2019 Table 6·권고표, ESC 2025 권고표·Figure 7, 미국 지침 2종 미확인.",
          "- 조건 진리표의 '후보' 칸은 연구자 해석 포함 — 의학 정답 아님. 전문의 답변 없음.",
          "- 실측은 합성 문장 템플릿 1종 기준(추출기 표현 범위에 의존).", ""]
    (H / "docs" / "V5_2B_P0_REPORT.md").write_text("\n".join(L), encoding="utf-8")
    print(json.dumps({"preservation": {k: (len(v) if isinstance(v, list) else v) for k, v in pv.items()}, "validation": rv["validation"]["status"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
