"""보고서(숫자는 결과 파일에서 계산, 합성 전용)."""
import glob, json
from pathlib import Path
H = Path(__file__).resolve().parent
D = H / "outputs/run_20261126_1320"
s = json.load(open(D / "summary.json")); r2 = json.load(open(D / "r2_fix_regression.json")); inj = json.load(open(D / "r4_injection.json"))
mem = json.load(open(D / "r5_memory.json")); rep = json.load(open(sorted(glob.glob(str(H / "outputs/repro_before_*/repro_t0t1.json")))[-1]))
dv2 = json.load(open(sorted(glob.glob(str(H.parent / "exp_do04_r1/outputs/dry_v2_*/dry_run_v2.json")))[-1]))
r1, r3 = s["r1"], s["r3"]
P = []
w = P.append
w("# EXP-DO-04B-TEMPORAL 결과 보고서\n\n합성 자료만 사용. 단일 에이전트의 자체 검증(독립 검증 아님). 실제 환자 데이터 미접근, RG·current 무변경, 커밋 없음. 계산 성능은 합성 그래프 기준이며 임상 성능이 아니다.\n")
w("## 1. 질문 답\n")
w("| 질문 | 답 |\n|---|---|")
w(f"| 실패 원인(코드) | ① `record_fix.py:128` 개념 내용 해시에 `as_of` 포함 ② `engine_fix.py:108` `as_of` 가 바뀌면 모든 개념을 변경으로 처리하고 그 개념의 성분 캐시를 삭제 ③ `md04b/incremental.py:46` 성분 캐시 키에 `record.as_of`. 재현: 의료정보 동일·시점만 +60/+120/+600분 → 매번 재계산 {rep[1]['recomputed_rules']}/{rep[1]['selected']}, 재사용 0 |")
w("| 시간 변경과 의미 변경 구분 | 판단 시점은 '어떤 사건이 유효한가'(가용·정정·철회)와 시간 조건 파생 사건의 상태에만 쓰고, 성분 캐시 키는 T 를 뺀 **유효 의미 서명**(유효 사건 전 필드 + 사실 상태)과 지식 해시·정책·범위(환자·방문·매핑·가설)·성분 규칙으로 구성 |")
st = r3["static"]["TEMP-B3"]
w(f"| 새 정보 없는 시간 변경 재사용 | 무작위 'static' {r3['static']['steps']}단계: 재계산 {st['recompute_per_total']:.3f}(전 단계 재계산 0 = {st['steps_zero_recompute']}/{r3['static']['steps']}). 기존 FIX 증분은 선택 대비 {r3['static']['B1_recompute_per_selected']:.2f}. 04-R1 합성 dry-run T0→T1: 재사용 {dv2['reuse']['T1:reused_rules']}/{dv2['reuse']['T1:selected']} 규칙(이전 0) |")
w("| 일부 정보 변경 재계산(보유 대비 / 선택 대비) | " + ", ".join(f"{p} {v['TEMP-B3']['recompute_per_total']:.3f}/{v['TEMP-B3']['recompute_per_selected']:.3f}" for p, v in r3.items()) + " (기존 FIX 증분은 모든 프로필에서 선택 대비 1.000) |")
w("| 시간 조건 만료·지속 기간 | 반례 S09(만료 경계 직전·경계·직후)·S10(지속 48시간) 기대 일치, 결함 F8(만료 무시)·F1(경계 무효화 제거) 검출 |")
w(f"| 이전 시간 누수 재발 | 없음. FIX 캐시 반례 {len(r2['cache_cases'])}개 차이 0, S35 일치, F2(미래 차단 제거)·F4(철회 시점 제거) 검출 |")
w("| 설명 정보 유지 | 근거 시점·출처·파생 부모는 캐시하지 않고 매 단계 새로 생성. 출처만 바뀐 S18·근거 사건만 바뀐 S17 에서 전체 재계산과 evidence 일치 |")
w(f"| 전체 재계산과 의미 일치 | 반례 {r1['steps']}단계·무작위 {sum(v['steps'] for v in r3.values())}단계(초기 단계 제외) 모든 방식 차이 0, 사례 {len(r2['cases91'])}개 0 |")
w("| 처리시간 | 단계당 중앙값(ms) B0 / FIX 증분 / TEMP-B3: " + ", ".join(f"{p} {v['B0_median_ms']:.2f}/{v['B1_median_ms']:.2f}/{v['TEMP-B3']['median_ms']:.2f}" for p, v in r3.items()) + ". 1 ms 안팎이라 차이가 작고 실행 순서에 따른 변동이 있음. 04-R1 dry-run 은 증분 " + f"{dv2['time']['B5_temporal_inc']['median_ms']:.2f} ms 로 B6s {dv2['time']['B4_B6s']['median_ms']:.2f} ms 보다 느림 — 시간 이득은 확인되지 않음(SUPPORTED_EXPLORATORY 아님) |")
w("| 단순 방식 대 시간 작업 목록 | 작업 목록(B4)은 서명 계산을 크게 줄였지만(예: static " + f"{r3['static']['TEMP-B3']['signature_calls']}→{r3['static']['TEMP-B4']['signature_calls']}) 시간은 B3 와 같은 수준 → **TEMP-B3 채택**(단순 서명 + 지원하지 않는 시간 연산 보수 재평가). B5(의미 계층 서명) 는 출처·근거 id 변경에서만 이득, 무작위에서 차이 없음 → 채택 안 함 |")
w("| STEP 3 실행기 추가 해결 | `run_04r1_v2.py`(v1 무수정): 시각 없는 기록 = 미확인(dry-run " + f"{dv2['time_uncertain'].get('TIME_UNCERTAIN', 0)}건), 중요 불일치 C·D·E·F 즉시 중단, 승인 파일 JSON 구조·허용·금지 범위·사전 등록·고정 파일·실행기 SHA256 검사, TEMP 증분 연결. 실데이터는 여전히 BLOCKED |")
w("| 미해결 | §6 |\n")
w("## 2. 비교군과 핵심 수치\n")
w("| 프로필 | 단계 | FIX 증분 선택 대비 | B2 | B3 | B4 | B5 | B4 서명 계산 없이 재사용한 성분 | 최대 캐시 |\n|---|---|---|---|---|---|---|---|---|")
for p, v in r3.items():
    w(f"| {p} | {v['steps']} | {v['B1_recompute_per_selected']:.3f} | " + " | ".join(f"{v[m]['recompute_per_selected']:.3f}" for m in ("TEMP-B2", "TEMP-B3", "TEMP-B4", "TEMP-B5")) +
      f" | {v['TEMP-B4']['comp_reused_without_signature']} | {v['TEMP-B3']['max_cache_entries']} |")
w("\n재계산 비율은 같은 입력(같은 seed·시점)에서 방식끼리만 비교한다. 04B 의 7%(같은 시점 기록 갱신)·04 의 97.8% 와는 입력·분모·시간 조건이 달라 직접 비교하지 않는다.\n")
w(f"메모리(tracemalloc 별도 실행, KiB): {mem}\n")
w("## 3. 결함 주입\n\n| 결함 | 검출 | 근거 |\n|---|---|---|")
for k, v in inj.items():
    w(f"| {k} | {'검출' if v['detected'] else '**미검출**'} | 의미 차이 {v['scenario_diff']}·기대 실패 {v['scenario_expect_fail']}·재사용 기대 위반 {v['scenario_reuse_fail']}·무작위 차이 {v['random_diff']} {v['cases']} |")
w("\n- F3 미검출: 미래 정정 사건은 '판단 시점 이후 사건 제외'에서 먼저 빠지므로 정정 시점 검사는 같은 경우를 중복으로 막는다. 단독 제거만으로는 결과가 바뀌지 않음(검사 자체는 유지).")
w("- F6·F9: 의미 차이는 없고 재사용 기대(범위·지식 변경 시 재사용 0) 위반으로만 검출. 같은 내용이면 결과가 같아 의미상 드러나지 않음. F9 는 바뀐 규칙이 선택에서 빠져 결과 차이가 가려짐.\n")
w("## 4. 반례·회귀\n")
w(f"- 필수 반례 35항목(사례 {len({x['case'] for x in json.load(open(D / 'r1_scenarios.json'))})}개·{r1['steps']}단계): 모든 방식 의미 차이 0, 고정 기대 실패 0, FIX 증분(B1)도 의미는 일치(재계산만 전부).")
w(f"- 사전 재사용 기대 오류 2건(기대를 고치지 않고 기록): {r1['TEMP-B3']['reuse_expect_fail']} — S20 은 지지 근거가 모두 철회돼 규칙이 선택에서 빠져 재계산할 것이 없었고, S22 단계 2 는 충돌 해소 뒤 성분이 단계 0 과 같아 이전 캐시를 재사용. 둘 다 전체 재계산과 일치.")
w("- 시간 정책 변경(FIX 대비): 시각 없는 기록을 가용으로 보지 않음, 시각 없는 철회는 미확인. 기존 사례 91개에서 TEMP-B0 대 FIX-B0 차이 " + str(sum(bool(r['TEMP_B0_vs_FIX_B0']) for r in r2['cases91'])) + ".\n")
w("## 5. 실패한 시도·사후 수정\n")
w("- 반례 실행기 1차: 시간대 없는 시각 사례(S13)를 md04 PatientRecord 로 감싸 비교 오류 → 원 기록을 단순 객체로 전달(엔진 코드 변화 없음).")
w("- timecond 1차: 파생 사건 가용 시점 계산 수정 중 앵커 함수가 빠져 실행 오류 → 복구.\n")
w("## 6. 남은 한계\n")
w("- 시간 조건은 추상 합성 2종뿐. 실제 임상 시간 기준은 구현 안 함(만들지 않음).")
w("- 철회·정정 지시는 그 사건 개념 단위로만 무효화. 지문 계산·작업 목록 비용은 현재 규모에서 측정 오차 수준이라 큰 그래프에서 다시 측정 필요.")
w("- 판단 시점 역행은 상태 폐기 후 전체 계산(지원 안 함).")
w("- 실제 환자 검증 BLOCKED(RG 관문). 04-R1 v2 실데이터 분기는 실행된 적 없음.")
(H / "REPORT_04B_TEMPORAL.md").write_text("\n".join(P) + "\n", encoding="utf-8")
