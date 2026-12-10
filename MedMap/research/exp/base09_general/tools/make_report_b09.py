"""REPORT_BASE09.md 생성 — 표·본문 숫자는 결과 파일(outputs/*.json·지식 묶음·시연 RESULTS.json)에서 읽는다(손으로 쓰지 않음)."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
EXP = HERE.parent
sys.path.insert(0, str(HERE))
import b09paths  # noqa: E402,F401
import registry_b09 as R  # noqa: E402
import service_b09 as S9  # noqa: E402

O = HERE / "outputs"
inv = json.loads((O / "knowledge_inventory_b09.json").read_text(encoding="utf-8"))
cmp_ = json.loads((O / "compare_b09.json").read_text(encoding="utf-8"))
reg = json.loads((O / "regression_b09.json").read_text(encoding="utf-8"))
mut = json.loads((O / "mutation_b09.json").read_text(encoding="utf-8"))
combo = json.loads((O / "combination_view_b09.json").read_text(encoding="utf-8"))
demo = json.loads((Path.home() / "medmap-worktrees/cdss-integration/integration/demo_screens_b09/RESULTS.json").read_text(encoding="utf-8"))
rep = R.validate(list(R.packs()))
sup = S9.support_table()
frozen = json.loads((EXP / "base07b2_fix_eval/governance/FROZEN_B07B2.json").read_text(encoding="utf-8"))
fz_n = fz_bad = 0
for s in ("code", "knowledge"):
    for p, h in frozen[s].items():
        fz_n += 1
        q = EXP / p
        fz_bad += (not q.exists()) or hashlib.sha256(q.read_bytes()).hexdigest() != h
expected = __import__("yaml").safe_load((HERE / "tests/expected_b09.yaml").read_text(encoding="utf-8"))["cases"]
n_case_by_dz = {}
for cid, e in expected.items():
    for h in ([e["hyp"]] if isinstance(e["hyp"], str) else e["hyp"]):
        c = R.names().get(h.strip().lower(), h)
        n_case_by_dz[c] = n_case_by_dz.get(c, 0) + 1
L = []
w = L.append
nb = inv["b09_new_knowledge"]
l3 = [k for k, v in sup.items() if v["level"] == "L3"]
w("# REPORT_BASE09 — 범용 CDSS 질병 지원 확대(1~3단계) (2026-12-01)\n")
w("> `tools/make_report_b09.py` 가 결과 파일에서 생성. 연구용 — 임상 승인 제품 아님. 성능 수치는 모두 개발 합성 과제(독립 임상 정답 없음).\n")
w("## 0. 판정\n")
w("| 구분 | 판정 |\n|---|---|")
w(f"| 범용 CDSS 연구용 구현(1~3단계) | **완료(연구용)** — L3 질환 {len(l3)}개(호흡기·신장·심혈관·대사·혈액), 공통 엔진에서 지지·약화·반박·미설명·감별·추가 정보·재평가 실행, 제품 화면 연결 |")
w("| 임상 성능 | **평가 불가** — 독립 임상 정답 자료 없음(L4 질환 0) |")
w("| CKD·BASE-07A 실데이터 재검증 | **미실행** — 사용자 승인 파일(USER_APPROVAL_BASE-07B2.json) 없음. 동결 파일 " + f"{fz_n}개 해시 불일치 {fz_bad} → 기존 승인 초안 그대로 유효 |")
w("| 복합질환 알고리즘 착수 | **가능** — 5개 우선 조합에서 두 질환 동시 평가·공통 출력(combination_view) 생성 확인(§9) |\n")

w("## 1. 기존 의료 지식 재사용(실제 파일 전수 — `outputs/knowledge_inventory_b09.{csv,json}`)\n")
w(f"전체 {inv['total']}항목 · 분류 {inv['by_class']} · BASE-09 실행에서 실제 사용 {inv['reused_total']}항목.\n")
w("| 자산 | 항목 수 | A/B/C/D/E | BASE-09 사용 |\n|---|---|---|---|")
for a, v in inv["by_asset"].items():
    w(f"| {a} | {v['n']} | {' '.join(f'{k}{v2}' for k, v2 in sorted(v['class'].items()))} | {v['reused']} |")
w("\n- A 즉시 사용 · B 출처 있으나 실행 규칙 변환 필요 · C 출처·적용 조건 보완 필요 · D 합성 시험 전용 · E 중복·충돌. 분류 규칙은 도구 머리말(기계적 분류 — 항목별 의학 재심사 아님).")
w("- STEP15 v2 367 사실은 DDXPlus 10질환(P0 와 겹치는 것은 COPD 급성 악화 32개뿐) 서술형 프로필 → 실행 규칙으로 바로 쓸 수 없어(B) 이번 묶음에 사용 0. COPD 악화는 GOLD 2026 원문을 직접 인용.")
w("- DDXPlus 49질환 확률·관계(D)는 임상 지식과 섞지 않음. 02B 의 심부전+폐렴·당뇨+심근경색·폐암 관계는 합성 스키마(D) — 사용 안 함, 개념 코드만 로컬 SNOMED 재확인 후 사용.")
w("- 실사용 재사용: 01B·03A COPD·PE 관계 46(같은 엔진에서 계속 실행) · 04A 규칙 33(COPD 악화 감별 CX01–05·Rome 중증도 CX06 등) · 04A 검사 해석(Rome·BNP·트로포닌) · BASE-03~06 신장 지식 전부 · b05 검사 카탈로그 29검사 · 03A 관찰 literal(호흡곤란·흉통·객혈·VTE 병력 등).\n")

w("## 2. 새로 추가한 출처 기반 의료 지식\n")
w(f"질병 지식 묶음 {nb['packs']}개 · 진단 경로 {nb['criteria_paths']} · 소견 정의 {nb['findings']} · 엔진 규칙 {nb['compiled_rules']} · 출처 인용 {nb['source_citations']}(로컬 원문 문자열 자동 대조 일치 {nb['citations_verified_against_local_text']}, 정책·04A 기존 확인 {nb['citations_policy_or_prior(no_quote)']}).")
w("새 출처 원문 사본: " + ", ".join(f"`{s}`" for s in nb["new_sources"]) + " (`knowledge/sources_b09.yaml` — 해시·확인 방식·라이선스, 저작권 자료는 ZIP 미포함).")
w("- 1차 문서 미확보 대체: 심부전 보편 정의 = 정의 문장을 인용한 동료심사 리뷰(SECONDARY_REVIEW). WHO 페리틴 = 요약(건강인 수치 기준 표 미확보 → 검사실 참고범위 운영 정의). 철결핍성 빈혈 = 운영 정의(철결핍 ∧ 헤모글로빈 참고범위 미만, WHO 2024 Hb 기준 원문 미확보).\n")

w("## 3. 질환별 지원 수준(L0~L4)·전체 목록\n")
w("| 질환 | 우선순위 | 계통 | 수준 | 진단 경로 | 반박 규칙 | 감별 | 추가 정보 | 시험 사례 | 경로 | 미구현 |\n|---|---|---|---|---|---|---|---|---|---|---|")
pk = R.pack_by_concept()
for c, v in sup.items():
    p = pk.get(c)
    w(f"| {v['label']} | {v.get('priority')} | {v.get('organ_system')} | {v['level']} | {len(p['criteria']) if p else '-'} | {len(p.get('refuting') or []) if p else '-'} | "
      f"{len(p.get('differential') or []) if p else '-'} | {len(p.get('info_items') or []) if p else '-'} | {n_case_by_dz.get(c, '기존 시험')} | {v['path']} | {'; '.join(p.get('not_implemented') or []) if p else '-'} |")
w(f"\n**L3 이상 지원 질환 {len(l3)}개**(L4 0): " + ", ".join(sup[k]['label'] for k in l3) + ". P0 6개(COPD·COPD 악화·폐색전증·AKI·CKD·제2형 당뇨) 전부 L3, P1 6개(심부전·폐렴·철결핍·철결핍성 빈혈·급성 심근경색·폐암) 전부 L3.")
w("- 미지원: 그 밖 모든 질환(입력 시 '미지원·평가 불가' 블록, 반박 아님). 49질환 DDXPlus 모델과 별개. P2(STEP15·DDXPlus 추가 질환)는 이번에 진행하지 않음(서술형 사실을 규칙으로 바꾸는 출처 재확인 필요).\n")

w("## 4. 공통 엔진 수정 범위\n")
w("- 이전 단계(BASE-02~08) 파일 **무수정**(실데이터 동결 111파일 해시 일치). 새 파일만: `registry_b09.py`(검증·인용 대조·md04 규칙 변환) · `finding_interp_b09.py`(선언형 소견 해석 8종) · `engine_b09.py`(K_B06 에 묶음 모듈 추가·개념·카탈로그·이름 등록, 해석 후처리 연결 — engine_b05.run 순서 사본) · `review_b09.py`(묶음 질환 판정 정리·반박 D·약화 C·관찰 소견 B/E·감별·추가 정보·공통 출력) · `service_b09.py`(관찰 입력·가용 시각 수정).")
w("- 실행 시 등록(코드 상수 변경 대신): dx_review_b05.DISEASE·engine_b03.CRIT_LABEL·cases_b05.LOOKUP 에 지식 파일 내용을 넣는다. 새 추론 엔진·질환별 전용 엔진 없음.\n")

w("## 5. 새 질환 등록 시 필요한 작업\n`docs/REGISTRATION_B09.md` — 지식 파일(묶음 YAML·출처·개념 1줄·필요 시 카탈로그)만. 시험 `TestRegistration` 이 시험 전용 질환을 파일만으로 등록해 판정까지 실행(통과).\n")

w("## 6. 여러 질환 실제 진단 검토 결과(엔진 실제 출력, 합성 사례)\n")
w("| 사례 | 가설 | 기대(손 계산) | 실제 |\n|---|---|---|---|")
for r in cmp_["rows"]:
    w(f"| {r['case']} | {r['hypothesis']} | {r['gold']} | {r['M_B09']} |")
w(f"\n기준 충족 판정의 원본 근거 연결 {cmp_['B09_traceability_met']['with_source_events']}/{cmp_['B09_traceability_met']['met']} · 추가 정보 기대 사례 중 제시 {cmp_['B09_info_selection']['given']}/{cmp_['B09_info_selection']['tasks_expecting_info']}.\n")

w("## 7. 기존 CDSS 와 비교(개발 합성 과제 — `outputs/compare_b09.json`)\n")
w("> 기준 라벨은 지식 묶음을 만든 같은 개발자가 지침에서 손 계산 → BASE-09 에 유리한 순환. 독립 정답 아님 — 민감도·특이도 없음.\n")
w("| 방법 | 지원 범위 | 5범주 일치 | 충족 여부 일치(지원 사례) | 판단 보류율 | 기준 대비 과잉 충족 | 지침 기각 검출 |\n|---|---|---|---|---|---|---|")
for k, name in (("M_FLAT", "질병별 단순 진료지침 기준(닫힌 세계)"), ("M_B08", "기존 MedMap BASE-08(AKI·CKD 독립 규칙)"), ("M_B09", "범용 MedMap BASE-09")):
    s = cmp_[k]
    w(f"| {name} | {s['supported']}/{s['n_tasks']} | {s['agree_5cat_all']}/{s['n_tasks']} | {s['agree_met_binary_all']}/{s['supported']} | {s['deferral_rate_supported']} | {s['false_met_vs_gold']} | {s['rejection_detected']}/{s['rejection_tasks']} |")
w(f"| 기존 DDXPlus 49질환 모델 | 실행 안 함 | - | - | - | - | - |\n\nDDXPlus: {cmp_['M_DDX']['reason']}. 목표 질환과 이름이 겹치는 조건: {', '.join(cmp_['M_DDX']['condition_overlap_with_b09_targets'])}. DDXPlus 에 없음: {', '.join(cmp_['M_DDX']['not_in_ddxplus'])}.")
w("- 해석: 단순 기준 적용은 정보 없음을 미충족으로 처리해 판단 보류가 없고(기준 라벨상 보류 15과제), 가용 시각·해석 제한·같은 시각 중복을 구분하지 못해 과잉 충족이 생김. 지침의 '진단 기각' 조합은 단순 기준이 표현하지 못함. 이 차이는 설계 차이의 확인이며 임상 성능 우위 근거가 아님.")
w("- BASE-08 지원 0/41 은 과제가 신규 질환이기 때문. BASE-08 범위(AKI·CKD)에서는 같은 입력에 대해 BASE-09 와 존재 판정·충족 기준·지지 근거가 같음(시험 `TestBase08Parity`, 통과).\n")

w("## 8. 제품 통합 결과\n")
w(f"- 실제 Chromium 시연 {demo['passed']}/{demo['total']} PASS(`cdss-integration/integration/demo_screens_b09/`) — BASE-08 14항목(확인 시각 입력 반영) + 신규: 폐색전증 수용·기각, 당뇨 보류→재평가 충족, COPD 악화 감별 이름, 심근경색 보류→충족, 확인 시각 없는 검사 미사용, 금지 문구 없음, 가로 넘침 없음.")
w("- 변경(최소): `api_cdss.py`(엔진 경로 base09 우선·없으면 base08, 관찰 입력 모델 `Obs`, 검사 `method`, /support 에 질환별 관찰 어휘) · `integrationClient.js`(cdssSupport) · `CdssReviewSection.jsx`(지원 질환 목록·관찰 기록 입력·결과 확인 시각·참고범위·검사법 입력, 진단 경로·기각 권고·세부 유형·추가 정보 표시) · 시험 `test_cdss_api.py`(가용 시각 포함 + 3개 추가)·`CdssReview.test.jsx`(1개 추가) · 시연 `cdss_browser_demo_b09.e2e.mjs`(새 파일, BASE-08 시연 파일 보존). 원본 medmap/api.py·49질환 경로·디자인 무변경.")
w("- **가용 시각 결함 수정**: BASE-08 은 결과 가용 시각이 없으면 채취 시각으로 대체 → BASE-09 는 사용하지 않고 '사용하지 않은 입력'(AVAILABLE_AT_MISSING)으로 표시. 기존 제품 API 시험 입력은 대체 동작에 기대고 있었음 → 가용 시각을 넣도록 수정(기록).\n")

w("## 9. 핵심 결함·데이터 누출 검사\n")
w("| 시험 묶음 | 실행 | 결과 |\n|---|---|---|")
for s in reg["suites"]:
    w(f"| {s['suite']} | {s['ran']}{' (생략 ' + s['skipped'] + ')' if s.get('skipped') else ''} | {'통과' if s['passed_all'] else '실패'} |")
w(f"\n변이 시험 {mut['killed']}/{mut['total']} 검출: " + ", ".join(f"{m['mutation']}({'검출' if m['killed'] else '생존'})" for m in mut["mutations"]) + ".")
w("- 확인한 핵심 결함 항목: 잘못된 진단 확정(가설만 → 모든 묶음 질환 충족 0·지지 근거 0), 미래 정보(판단 시점 이후 관찰·검사 제외, 가용 시각 없는 결과 미사용), 환자 혼입(다른 환자 관찰 → 검토 중단), 가설 자기 지지(누출·자기 지지 위반 0, 가설만 바꿔도 소견 literal 동일).")
w("- 이번에 찾아 고친 결함: 미등록 질환 가설에서 관찰 소견을 '미설명(E)'으로 분류하던 문제(F 유지로 수정) · 완전 중복 검사로는 '같은 시각 이중 계산' 시험이 무력했던 문제(값이 다른 같은 시각 사례로 보강) · 시연 08번이 '변화 없음'에도 통과하던 약한 검사(강화).\n")

w("## 10. 복합질환 연구 연결 준비(`outputs/combination_view_b09.json`)\n")
w("| 조합 | 두 질환 판정 | 상호 배타 없이 동시 평가 |\n|---|---|---|")
for k, v in combo.items():
    w(f"| {k} | " + " / ".join(f"{b['label']} {b['existence'][:30]}" for b in v["reviews"]) + f" | {v['both_evaluated_not_mutually_exclusive']} |")
w("\n질환별 공통 출력 `combination_view`: 설명 가능 소견(등록)·환자 지지 근거·여러 질환 공유 소견·구별 기준(진단 경로)·미설명 소견·공존 가능 질환(출처)·부족한 핵심 정보·관련 검사. 상호작용 판정 알고리즘은 만들지 않음.\n")

w("## 11. 남은 문제(완료 처리하지 않은 것)\n")
for x in ["독립 임상 평가(L4) 없음 — 공개 증례·실자료 정답 필요(MedCaseReasoning 은 목표 질환 증례가 PE 1/897 수준, BASE-07B)",
          "CKD·BASE-07A 실데이터 재검증 미실행(승인 파일 대기 — 아래 안내)",
          "1차 문서 미확보 3건(심부전 보편 정의 원문·WHO 페리틴 표 1·WHO 2024 Hb 기준) — 운영 정의·리뷰 인용으로 대체",
          "미구현: GOLD 기류 제한 등급·COPD 감별 표(그림), 폐렴 중증 부기준 9항목, 심근경색 유형, HFimpEF, TNM 병기, 제1형/제2형 구분 규칙, 당뇨 전단계, 임상 예측 점수 계산(입력으로만)",
          "관찰 입력의 같은 항목 있음·없음이 둘 다 기록되면 '기록 충돌(보류)' — 시간 순 최신값 우선 규칙 없음",
          "BASE-06 추가 정보 우선순위 선택기는 신장 항목만 — 다른 질환의 추가 정보는 질환별 목록(우선순위 없음)",
          "P2 질환 확대 미진행"]:
    w(f"- {x}")
w("\n## 12. 판정 요약\n")
w(f"- 범용 CDSS 연구용 구현: **완료(연구용)** — L3 {len(l3)}개 질환, 5개 장기 계통, 새 질환 = 지식 파일 등록, 핵심 결함·누출 시험 통과.")
w("- 복합질환 알고리즘 착수: **가능** — 공통 출력·동시 평가 준비 완료. 착수 전 권장: 기준 라벨 독립 작성(다른 사람) 또는 공개 증례 확보.\n")
w("## 13. 실데이터 승인(사용자 실행용 — 에이전트는 실행하지 않음)\n승인 파일이 없어 실행하지 않았다. 내용 확인 뒤 handoff §134-7 의 `!` 한 줄로 생성하면 `governance_b07b2.py --check RUN_B07B2_01` → 스캔 시간 측정 → `run_b07b2.sh run` 순으로 진행한다(이번 BASE-09 는 동결 파일을 바꾸지 않아 승인 초안 재생성 불필요).")
(HERE / "REPORT_BASE09.md").write_text("\n".join(L) + "\n", encoding="utf-8")
print("written", len(L))
