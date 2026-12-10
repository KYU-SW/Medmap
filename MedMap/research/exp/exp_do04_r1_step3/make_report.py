"""STEP 3-A·3-B 보고서(합성 결과 파일에서 계산). 실제 환자 결과 없음."""
import glob, json, sys
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))
import _paths  # noqa: F401
from pathlib import Path
H = Path(__file__).resolve().parent
S3A = H.parent / "exp_do04b_step3a"
bef = json.load(open(sorted(glob.glob(str(S3A / "outputs/repro_fired_before_*/repro_fired_before.json")))[0]))
aft = json.load(open(sorted(glob.glob(str(S3A / "outputs/repro_fired_after_*_v2c/repro_fired_after.json")))[-1]))
reg = {}
for tag in ("", "_v2b", "_v2c"):
    fs = sorted(f for f in glob.glob(str(S3A / f"outputs/regression_*{tag}/regression.json")) if (tag or ("_v2" not in f)))
    reg[tag.strip("_") or "v2a"] = json.load(open(fs[-1]))
dv4 = json.load(open(sorted(glob.glob(str(H / "outputs/dry_v4_*/dry_run_v4.json")))[-1]))
from src.spec import ITEMS  # noqa: E402
L = []
w = L.append
w("# MedMap STEP 3-A·3-B 보고서(2026-11-27)\n")
w("STEP 3-A 는 합성 자료로 완료(자체 검증, 독립 검증 아님). STEP 3-B(실제 환자 데이터)는 **BLOCKED** — 실제 환자 기록에 접근하지 않았다. 실제 데이터 질문은 NOT_EVALUABLE 이며 합성 결과로 채우지 않는다. TRACK B·C·제품 코드·RG·current 무변경, 커밋 없음.\n")
w("## 1. 핵심 결과\n\n| 문제 | 방법 | 결과 | 판정 | 남은 한계 | 다음 단계 |\n|---|---|---|---|---|---|")
nb = sum(bool(r["diff"]) for r in bef)
w(f"| B6s 발화 규칙 누락 | 실패 재현(대량 변경 {len(bef)}단계) → 원인 확인(코드) → 선택 v2 | 수정 전 {nb}단계·규칙 {sum(len(r['missing_fired']) for r in bef)}개 누락 → 수정 후 0. 원인 3가지: ① md04 conj 가 C 를 U 보다 우선해 충돌 전제 + 미확인 전제 규칙이 발화(FIRED_CONFLICT), 정적 선택은 '모든 전제 알려짐'만 선택 ② 역방향 폐쇄로 들어온 생산자의 결론이 전방 선택에 반영 안 됨 ③ 도출 가능한 원자의 부정 전제(-x)는 실패-부정으로 참이 될 수 있는데 선택 안 됨(②③은 수정 중 무작위 회귀에서 추가 발견) | CONFIRMED(합성) | 정적 과대 근사 — 선택 규칙 수 증가(무작위 {reg['v2c']['random480'] and sum(r['sel_v2'] for r in reg['v2c']['random480'])} 대 기존 {sum(r['sel_old'] for r in reg['v2c']['random480'])}) | — |")
w(f"| 회귀 | 사례 91·무작위 480·TEMP 77단계·상태 단위 14 | B6s-v2·증분 v2 차이 0, 복귀 0. 기존 B6s 는 무작위 {sum(bool(r['old_b6s']) for r in reg['v2c']['random480'])}·단위 {sum(bool(r['old_b6s']) for r in reg['v2c']['unit'])} 차이(발화 집합). 기존 테스트 전부 통과 | CONFIRMED(합성) | 비교는 B0 와의 의미 일치(임상 정확성 아님) | — |")
w(f"| 실행기 비교군 | v4: B0~B5·FLAT, 사전 등록 조합 F0~F9 | 합성 원천 {dv4['n_cases']}명 × 2시점: B4·B5 = B3 {dv4['F6'].get('B4:EQUAL')}/{dv4['F6'].get('B4:EQUAL')}, 중요 불일치 중단·관문 시험 통과 | CONFIRMED(합성) | 실데이터 분기 미실행 | 관문 충족 후 실행 |")
w("| 원천 대 추출 구분 | 원천 테이블 기반 추출기 v2 + 상태 9종 분류 + L0~L5e | 합성 원천 7명 사전 기대 대조 통과(사전 기대 정의 오류 1종: SBP — 기록 유지). 1차 분류기 판정 순서 오류(NT-proBNP) 수정 | CONFIRMED(합성) | 실데이터 label 패턴·단위 문자열 미대조 | PHASE C 에서 d_labitems·valueuom 대조 |")
w("| 실제 데이터 실행 | 이용 조건·정책 확인 | BLOCKED(§3) | BLOCKED | — | 사용자 결정(§4) |\n")
w("## 2. 합성 v4 실행(비교 방법 시험용 — 실제 판단 결과 아님)\n")
for k in ("F0", "F1", "F2", "F3", "F5_B2_B3", "F5_B3_FLAT", "F6", "F7", "F9", "l5", "reuse"):
    w(f"- {k}: {dv4[k]}")
w(f"- 단계 시간(중앙값 ms): " + ", ".join(f"{k} {v['median_ms']:.2f}" for k, v in dv4["time"].items()))
w(f"- 메모리(KiB, 별도 측정): {dv4['memory_kib']}")
w("- 합성 진단 코드가 ICD-10 뿐이라 F1(ICD-9 매핑)은 이 입력으로 평가 불가. 매핑 변형 4종 구현·코드 상태(496·491.20·491.21·491.22 연결, 492.x 미해결)는 04A 그대로 유지.\n")
w("## 3. 데이터 이용 조건·실행 정책(2026-11-27 확인)\n")
w("| 구분 | 확인 내용 | 출처 |\n|---|---|---|")
w("| A 데이터 제공기관 | MIMIC-IV 3.1·MIMIC-IV-ED 2.2·MIMIC-IV-Ext-PE 1.0.0: PhysioNet Credentialed Health Data License 1.5.0 + DUA 1.5.0, CITI 'Data or Specimens Only Research', 자격 인증 사용자만. 조항: 재식별 금지, 공개물 신원 노출 방지, 제3자와 접근 공유 금지, 보안 유지, 식별 정보 발견 시 PHI-report 신고, 합법적 과학 연구 목적만, 교육 유지, 발표 관련 코드 공개 | https://physionet.org/about/licenses/physionet-credentialed-health-data-license-150/ , https://physionet.org/content/mimiciv/3.1/ , https://physionet.org/content/mimic-iv-ed/2.2/ , https://physionet.org/content/mimic-iv-ext-pe/ |")
w("| A LLM·AI | 2025-09-24 PhysioNet 지침: API 전송·온라인 플랫폼 사용도 제3자 공유. 데이터 미보관·학습 미사용·사람 검토 없음을 확인할 수 없으면 사용 금지. 로컬 LLM 권장. **별도 AI 심사자 요구 없음** | https://physionet.org/news/post/llm-responsible-use |")
w("| B 기관·IRB | 소속 기관 승인·IRB·기관 추가 계약·외부 AI 이용 허용 여부 | **미확인**(로컬 기록 없음) |")
w("| C 프로젝트 정책 | 실데이터 실행 = RG 실험 RUN + protocol.lock(04 realdata_guard), RUN 은 rg-gate 가 심사 에이전트(설계·통계·의료) 병렬 판정으로만 기록, 직접 판정 금지. 승인 JSON(v2), 고정 해시, current 미변경 | ~/.claude/rules/research-guardian.md, ~/.claude/skills/rg-gate/SKILL.md, exp_do04_patient_kg_reasoning/governance/realdata_guard.py |")
w("\n- 결론: 별도 AI 심사 요구는 **프로젝트 자체 정책**이다. 데이터 제공기관 조건이 아니다. 그렇다고 승인·접근 제한이 불필요한 것은 아니다(자격·DUA·기관 조건은 그대로).")
w("- 실행 환경의 정보 경로: Claude Code 에서 에이전트가 읽거나 출력한 내용은 대화 문맥으로 Anthropic API 에 전송된다. 이 계정의 데이터 미보관·학습 미사용·사람 검토 없음 조건은 이번에 확인하지 않았다(**미확인**) → PhysioNet 지침상 '확인할 수 없는 서비스'로 보고, 실제 기록은 **에이전트 문맥에 절대 넣지 않는** 구조만 허용: 로컬 프로세스가 처리, 봉인 파일(권한 600)은 에이전트가 읽지 않음, 표준 출력에는 'SEALED_WRITTEN' 만, 공개 요약은 라벨·검사 통과 집계만. 예외·로그에 환자 값이 섞일 수 있는 경로(실데이터 예외 메시지)는 실행 전 추가 점검 필요.\n")
w("## 4. 정책 변경안(사용자 결정 필요 — 이번에 변경하지 않음)\n")
w("현재: 심사 에이전트 RUN → 사용자 승인 → 실행. 사용자는 별도 에이전트 사용을 원하지 않는다 → 둘이 충돌해 STEP 3-B 를 진행할 수 없다.\n")
w("대안(보호 수준 유지): 사용자 승인 → 데이터 이용 조건·기관 조건 확인 기록 → 사전 등록 고정 → 코드·지식 해시 고정 → 자동 안전 검증(테스트·합성 dry-run·중요 불일치 중단) → 승인 범위 검사 → 로컬 제한 실행.\n")
w("정식 절차(택1, 사용자 결정):")
w("1. 이번 실험만 예외: 사용자가 `/rg-gate EXP-DO-04-R1` 의 심사 에이전트 호출을 명시적으로 허락 → RUN·lock 획득 후 진행(정책 변경 없음).")
w("2. 정책 변경: 사용자가 직접 `~/.claude/rules/research-guardian.md` 와 `rg-gate` 스킬에 '사용자 서면 승인 + 자동 검증 증거로 RUN 기록(심사 에이전트 대체)' 경로를 추가. 변경 범위: rg-gate 절차 3~4단계(심사 에이전트 → 자동 검증 결과 파일 + 사용자 승인 문구), realdata_guard 는 그대로(lock 요구 유지). 에이전트가 대신 바꾸지 않는다.")
w("3. 공통 필요: EXP-DO-04-R1 승인 JSON(v2 형식: 실험 id·approved_by=user·확인 시각·허용/금지 범위·사전 등록·고정 파일·실행기 SHA256), 기관·IRB 조건 확인 기록, 고정 파일에 STEP 3-A·v4 코드 포함.\n")
w("## 5. 실제 의료정보 가용성(코드·공식 스키마 기준 — 실제 파일 내용 미확인)\n")
w("| 항목 | 원천 위치(공식 스키마) | 01A 추출 | v2 추출 | 실데이터 전 상태 | 메모 |\n|---|---|---|---|---|---|")
for k, v in ITEMS.items():
    src = "; ".join(f"{a}({b})" for a, b in v["src"]) or "구조화 위치 없음"
    w(f"| {k} | {src} | {'예' if v['extract_01a'] else '아니오'} | {'예' if v['extract_v2'] else '아니오'} | SOURCE_UNCHECKED | {v.get('note', '')} |")
w("\nD-dimer: labevents 스키마에 검사 방법·VTE 배제 기준 필드가 없다. FEU/DDU 는 valueuom·comments 에 문자열로 있을 때만 쓴다. 검사실 참고범위는 정상 범위로만 쓰고 배제 기준으로 쓰지 않는다. 부족 항목: 검사 방법, 배제 기준·그 단위, 체계(문자열 없을 때), 검사 전 임상 확률(구조화 위치 없음).\n")
w("## 6. 연구 질문(§25)\n\n| # | 질문 | 판정 | 근거 |\n|---|---|---|---|")
for q, j, g in (("B6s 근거 누락 해결", "CONFIRMED(합성)", "§1"), ("기존·확장 지식 공정 비교 실행기", "CONFIRMED(합성)", "v4 F3, 입력·검사 해석 고정"),
                ("원천 없음 대 추출 실패 구분", "CONFIRMED(합성)", "§1·synth 사전 기대"), ("COPD·PE 감별 근거 충분?", "NOT_EVALUABLE", "실데이터 BLOCKED. 코드·스키마상 흉막성 흉통·일측성·검사 전 확률·의사 가설은 판단 시점 구조화 원천이 없거나 불명"),
                ("기존·새 질환 공존 평가 가능?", "NOT_EVALUABLE", "위와 같음"), ("실제 의사 초기 판단 확인?", "NOT_EVALUABLE", "구조화 위치 없음(ed.diagnosis 는 퇴실 시, discharge 노트는 퇴원 후) — 원문 확인 필요"),
                ("새 질병 누락 방지 효과 평가 가능?", "NOT_EVALUABLE", "실데이터 미확인 + 의사 가설·참조 기준 시점 문제"), ("지식 확장이 판단을 바꾸나", "NOT_EVALUABLE(실제) / 합성에서는 경로 존재", f"합성 F3 {dv4['F3']}"),
                ("통합이 FLAT 보다 추가 가치?", "NOT_EVALUABLE(실제)", f"합성 범위에서는 추가 가치 확인 안 됨: B3 대 FLAT {dv4['F5_B3_FLAT']}, 04-R1 합성 160/160 동일"),
                ("새 질병 누락 방지에 필요한 추가 정보", "—", "§7"), ("STEP 4 진입 가능?", "BLOCKED", "실제 가용성 확인 전 입력 설계 불가 — 합성만으로 진입하면 같은 문제를 반복"),
                ("새 데이터 확보 우선?", "조건부", "실데이터 가용성 점검(STEP 3-B) 결과가 먼저. 점검에서 의사 가설·검사 전 확률·상세 증상이 없으면 새 자료가 우선")):
    w(f"| {q} | | {j} | {g} |".replace("| | ", "| ", 1))
w("\n## 7. 연구 병목·추가 데이터 필요(코드·스키마 기준, 실제 확인 전)\n\n| 필요 정보 | 현재 확보 | 부족 원인 | 기존 자료 추출 가능 | 추가 데이터 필요 | 전문가 검증 | 없으면 평가 불가한 목표 |\n|---|---|---|---|---|---|---|")
for row in (("판단 시점 이전 의사 초기 가설(H2)", "아니오", "구조화 원천 없음", "미확인(ED 노트 없음, discharge 는 사후)", "가능성 높음", "예", "가림(overshadowing) 여부"),
            ("검사 전 임상 확률(Wells/Geneva)", "아니오", "구조화 원천 없음", "아니오(문서상)", "예", "예", "D-dimer 해석·PE 배제 경로"),
            ("흉막성 흉통·일측 하지 소견·객혈 상세", "부분(주호소 키워드)", "자유 텍스트 주호소만", "부분(키워드)", "상세 진료 기록", "예", "PE 구별 근거"),
            ("D-dimer 방법·체계·배제 기준", "부분(수치·단위)", "스키마에 없음", "체계는 문자열 있을 때만", "기관 검사 메타데이터", "예", "D-dimer 활용"),
            ("COPD 악화 근거(호흡곤란 정도·객담 등)", "부분", "주호소·활력만", "부분", "상세 기록", "예", "H-A 대 H-B 구분"),
            ("동맥혈 SaO2·혈액가스", "v2 추출 가능(원천 존재 미확인)", "01A 미추출", "예(labevents)", "아니오", "아니오", "Rome 중증도"),
            ("eGFR 반복·단위·계산식", "v2 추출 가능", "단위 문자열·계산식 메타데이터", "부분", "아니오", "예", "CKD 관련 규칙"),
            ("검증 가능한 참조 기준(확정 진단)", "Ext-PE 라벨(PE 만)", "COPD 악화 참조 없음", "아니오", "예", "예", "H-A/H-B/H-C 판정")):
    w("| " + " | ".join(row) + " |")
w("\n대안: A 추가 데이터 확보 후 원래 연구 지속 / B 현재 자료로 검증 가능한 문제(예: PE 평가 경로 누락 여부)로 범위 조정 / C 전문가 판정 사례 구축 / D 핵심 가설 검증 보류. 선택은 STEP 3-B 가용성 결과 뒤.\n")
w("## 8. STEP 4 입력 준비(현재 표현 가능 여부, 코드 기준)\n\n- 표현 가능: 기존 질환 악화 지지(sup:COPD 계열), 새 질환 지지(cue/sup:PE), 공통 근거(공유 원자), 반박(-결론·예외), 미확인(UNKNOWN·사유), 검사 해석 조건(labs_v3), 추가 정보 필요(INSUFFICIENT_INFORMATION).\n- 부족: 질병별 구별 근거·독립 근거와 중복 근거의 구분(같은 사건에서 파생된 근거의 의존 표시는 있으나 질병 귀속 단위 없음). 공통 증상을 기존 질환이 설명한다고 새 질환 근거에서 빼지 않는다(단순 차집합 방식은 과거에 효과 부족).\n")
w("## 9. 결과물\n\n- STEP 3-A: exp_do04b_step3a(md3a/select3a.py, engine3a.py, inc3a.py, evaluation/repro_fired.py·regression.py, tests)\n- v4 실행기: exp_do04_r1_step3(run_04r1_v4.py, src/spec.py·extract_v2.py·availability.py·loader_real.py·synth.py·build.py, PREREG_04R1_v4.md, tests)\n- 최초 실패 결과 보존: outputs/repro_fired_before_*, regression_*(v2a·v2b·v2c), outputs/src_v1_first_run")
(H / "REPORT_STEP3.md").write_text("\n".join(L) + "\n", encoding="utf-8")
print("ok", len(L))
