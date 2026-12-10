"""R2 보고서(숫자는 결과 파일에서 계산, 합성 전용)."""
import glob, json, statistics
from pathlib import Path
H = Path(__file__).resolve().parent
P = H / "outputs/perf_20261127_1000"
S = {(d["group"], d["size"], d["struct"], d["change"]): d for d in json.load(open(P / "summary.json"))}
mem = json.load(open(P / "memory.json"))
pa = json.load(open(sorted(glob.glob(str(H / "outputs/phase_a_*_v2/phase_a.json")))[-1]))
dv3 = json.load(open(sorted(glob.glob(str(H.parent / "exp_do04_r1/outputs/dry_v3_*/dry_run_v3.json")))[-1]))
rows = [json.loads(l) for l in open(P / "rows.jsonl")]
L = []
w = L.append
f = lambda x, n=3: "TO" if x is None else (f"{x:.{n}f}" if isinstance(x, float) else str(x))  # noqa: E731


def g(key, m, k="upd_s"):
    d = S.get(key, {}).get(m)
    return None if d is None else ("TIMEOUT" if d["timeout"] else d[k])


w("# EXP-DO-04B-TEMPORAL-R2 결과 보고서\n")
w("합성 자료만 사용(추상 규칙 그래프는 의학 지식 아님). 단일 에이전트 자체 검증(독립 검증 아님). 실제 환자 데이터 미접근, RG·current·승인 파일 무변경, 커밋 없음. 계산 성능은 합성 그래프 결과이며 임상 성능이 아니다. 최초 실패와 수정 후 결과를 구분해 적는다.\n")
# 질문
gain = []
for key, d in S.items():
    if key[3] == "T-A" and "PERF-B4" in d and "PERF-B1" in d and not d["PERF-B1"]["timeout"]:
        gain.append((d["rules"], d["PERF-B1"]["upd_s"] / d["PERF-B4"]["upd_s"], key))
gain.sort()
over = []
for key, d in S.items():
    if "PERF-B4" in d and "PERF-B1" in d and d["PERF-B4"].get("recompute_per_selected", 0) > 0.9:
        over.append(((d["PERF-B4"]["upd_s"] - d["PERF-B1"]["upd_s"]) / d["PERF-B1"]["upd_s"], key))
cold = [((d["PERF-B4"]["t0_s"] - d["PERF-B1"]["t0_s"]) / d["PERF-B1"]["t0_s"], key) for key, d in S.items() if "PERF-B4" in d and "PERF-B1" in d]
mo = max(over)
mc = max(cold)
big = [x for x in over if S[x[1]]["rules"] >= 900]
bigc = [x for x in cold if S[x[1]]["rules"] >= 900]
mob, mcb = max(big), max(bigc)
abs_small = max(S[k]["PERF-B4"]["upd_s"] - S[k]["PERF-B1"]["upd_s"] for _, k in over if S[k]["rules"] < 900)
ta = [(k, d) for k, d in S.items() if k[3] == "T-A" and "PERF-B3" in d]
red = [1 - (d["PERF-B4"]["stages_ms"]["t_worklist"] + d["PERF-B4"]["stages_ms"]["t_signature"]) / max(1e-9, d["PERF-B3"]["stages_ms"]["t_worklist"] + d["PERF-B3"]["stages_ms"]["t_signature"]) for k, d in ta]
tot = [1 - d["PERF-B4"]["upd_s"] / d["PERF-B3"]["upd_s"] for k, d in ta]
corr_t = [x["id"] for x in pa["corr_temp"] if not x["ok"]]
aud = [r["TEMP-B4"]["audit"] for r in pa["scenarios_r2"] if r["TEMP-B4"]["audit"]]
mix = pa["mixing"]
w("## 1. 질문 답\n\n| 질문 | 답 |\n|---|---|")
w(f"| 남은 오류가 실제로 있었나 | 있음(정상 코드). TEMP-B3 기록 계층에서 정정 반례 {len(pa['corr_temp'])}개 중 {len(corr_t)}개 실패 {corr_t}: K04e 여러 단계 정정의 입력 순서 의존(원 기록 부활), K05 정정 기록이 철회되면 원 기록 부활, K08 같은 사건 id 제자리 수정 전 판을 '기록 없음'으로 처리. R2 기록 계층에서 수정 → 0 실패. 추가로 R2 개선판(PERF-B4) 1차 코드의 오류(로그 단계 None 길이)를 전체 재계산 복귀가 가려 의미 차이 0 으로 보였던 것을 발견·수정(복귀 0 을 통과 조건에 추가). 성능 생성기의 hash() 사용으로 프로세스마다 입력이 달라지는 재현성 결함 발견·수정(이번 성능 결과는 수정 전 생성기 — 한 실행 안에서는 모든 방법이 같은 입력) |")
w("| F3 단독 미검출 이유 | 코드상 중복 검사. 정정 기록은 대체 단계 전에 '판단 시점 이후 사건 제외'·'시각 불명'으로 걸러지므로 `correction_known` 에 도달하는 정정은 항상 가용 시점 ≤ T. 단독 제거 시 결과 변화 0, 미래 차단과 함께 제거하면 미래 차단만 제거한 경우와 같은 실패. 검사는 유지(억지 수정 안 함) |")
w(f"| 환자·방문 결함이 판단·귀속에 영향? | 없음. 범위 키 제거(F6)·범위 키 + 서명의 환자 id 까지 제거(F6b) 모두 6 사례(같은 id 다른 상태·같은 내용·두 방문·매핑 변형·H0/H1·출처만 다름)에서 판단 차이 0, 다른 환자 근거 0. 재사용만 일어남(정책 위반) — 서명이 유효 기록 내용 전체를 담고 근거 설명은 매 단계 현재 기록에서 다시 만들기 때문 |")
w(f"| 어떤 규모에서 빨라지나 | 정보가 바뀌지 않은 성분이 있을 때(시간만 변경·시간 조건 만료·작은 성분만 변경). 시간만 변경 시 B6s 대비 B4 배율: " + ", ".join(f"{r}규칙 {x:.1f}배" for r, x, k in gain if k[0] == 'SIZE') + " |")
w(f"| 어떤 규모에서 느려지나 | 변경이 거대 연결 성분에 닿을 때 모든 규모에서 이득 없음(1% 추가도 재계산 99%). 이때 B4 의 추가 비용 최대: 500규칙 이하 {100 * mo[0]:.1f}%({mo[1][1]} {mo[1][2]} {mo[1][3]}, 절대 {1000 * abs_small:.1f} ms 이하), 첫 시점 {100 * mc[0]:.1f}%; 약 1,000규칙 이상 갱신 {100 * mob[0]:.1f}%({mob[1][1]} {mob[1][2]} {mob[1][3]}), 첫 시점 {100 * mcb[0]:.1f}%. 99규칙 실제 지식(04-R1 합성 실행)에서는 증분 {dv3['time']['B5_adopted_inc']['median_ms']:.2f} ms 대 B6s {dv3['time']['B4_B6s']['median_ms']:.2f} ms |")
w("| 가장 큰 병목 | 재계산이 필요한 성분의 논증 계산(build_af) — B6s 의 거의 전부. 증분 관리 비용 중에서는 B3 모드에서 쓰지 않는 전체 사건 내용 해시와 의미 서명 정규화 |")
w(f"| 병목 해결 | 거대 성분 논증 자체는 이번 범위에서 줄이지 않음(새 알고리즘 미추가). 관리 비용: B3 모드의 불필요한 전체 사건 해시·시점 목록 생략 + 사건 내용 해시 메모(형 포함 키) |")
w(f"| 캐시 관리 비용 감소 | 시간만 변경 구성에서 (작업 목록 + 서명) 시간 감소 중앙값 {100 * statistics.median(red):.0f}%, 단계 전체 시간 감소 중앙값 {100 * statistics.median(tot):.0f}%(B3→B4) |")
w(f"| 전체 처리시간 개선 | 정보 변화가 없는 성분이 대부분인 단계에서만 큼(3,202규칙 {g(('SIZE','S3000','B','T-A'),'PERF-B1'):.2f}초→{g(('SIZE','S3000','B','T-A'),'PERF-B4'):.3f}초, 6,402규칙 {g(('SIZE','S6000','B','T-A'),'PERF-B1'):.1f}초→{g(('SIZE','S6000','B','T-A'),'PERF-B4'):.3f}초, 10,002규칙 {g(('SIZE','S10000','B','T-A'),'PERF-B1'):.0f}초→{g(('SIZE','S10000','B','T-A'),'PERF-B4'):.3f}초). 변경이 거대 성분에 닿으면 개선 없음(반복 1~3회라 작은 차이는 확정 아님) |")
w("| 연결 밀도의 영향 | 구조 A(독립)는 5% 변경에서 재계산 0.81(선택 대비), B·C·D·E·F 는 0.99 이상 — 무작위 그래프는 공유 원자 때문에 거대 성분 하나가 선택의 대부분을 차지. 조밀할수록(C·D) B6s 자체가 느리고 증분 이득은 변화 없는 단계에만 |")
w("| 정보 변경 비율과 재계산 비율 | 비례하지 않음: 1% 추가 → 0.99, 5% → 0.99, 25%·50% → 1.00(구조 B). 결정 요인은 변경 위치가 거대 성분에 닿는지. 시간 조건 만료(T-G)는 0.002·0.001 |")
w(f"| 적응형 방식 필요? | 불필요(구현 안 함). 근거: 증분(B4)이 B6s 보다 느린 경우의 최대 손실은 약 1,000규칙 이상에서 {100 * mob[0]:.1f}%(첫 시점 {100 * mcb[0]:.1f}%), 500규칙 이하에서 {100 * mo[0]:.1f}%(절대 {1000 * abs_small:.1f} ms 이하). 반복 1~3회라 변동과 구분이 확정되지 않는다. 적응형이 아낄 수 있는 몫이 이 정도이고, 성분 변경 여부를 알려면 어차피 서명 계산이 필요하며 B6s 로 돌리면 다음 단계 캐시가 비게 된다 |")
w(f"| 최종 채택 | **C. 관리 비용을 개선한 TEMP-B3(PERF-B4) + R2 기록 계층**. 적용 조건: 시점이 바뀌는 반복 판단에서 정보 변화가 없는 연결 성분이 있을 때 이득. 거대 단일 성분이 매번 바뀌는 환경에서는 B6s 와 비슷한 비용(약 1,000규칙 이상 최대 +{100 * mob[0]:.1f}%). 기존 캐싱·의존성 기반 증분 갱신의 공학적 조합이며 새 알고리즘이 아님. 진단 성능 개선과 무관 |")
w("| STEP 3 실행기 준비 | §5 표 6. v3 실행기 합성 전체 경로 완료(전체=부분=증분 160/160, FLAT 결론·행동 160/160 같음, L0~L5e 집계, 단계 시간·메모리) |")
w("| 실제 환자 실행 전 필수 조건 | ① RG 실험 등록과 rg-gate 심사 에이전트 호출을 사용자가 허락해 RUN·lock 획득(프로젝트 자체 정책) ② EXP-DO-04-R1 승인 JSON(허용·금지 범위, 사전 등록·고정 파일·실행기 SHA256) ③ 고정 파일 갱신(R2·v3 포함) ④ 데이터 이용 조건 원문 재확인(로컬 사본 없음 — 확인 필요) |\n")
# 표 1
w("## 표 1. 오류·안전성 검증\n\n| 항목 | 최초 결과 | 수정 후 / 판정 |\n|---|---|---|")
w(f"| 정정 반례 17개(TEMP-B3 기록) | 실패 {corr_t} | R2 실패 0 |")
w("| F3 정정 시점 검사 | 단독 제거 결과 변화 0, F2+F3 = F2 | 중복 검사로 판명, 유지 |")
w("| 환자·방문(F6·F6b, 6 사례) | 판단 차이 0, 다른 환자 근거 0, 재사용만 발생 | 의미 혼입 없음 — 범위 키는 재사용 정책 장치 |")
w(f"| TEMP 35반례 R2 재실행(77단계) | B4 1차 코드: 매 단계 전체 재계산 복귀(오류 은폐) | B3·B4 의미 차이 0, 복귀 0, 성분 단위 신선 재계산 대조 불일치(오래된 재사용) {sum(x['stale'] for x in aud)} |")
w(f"| FIX 회귀(캐시 반례 17·사례 91) | — | 차이 0 |")
w(f"| 성분 재사용 분류(B4, 77단계) | — | 서명 변화로 재계산 필요 {sum(x['must_recompute'] for x in aud)}, 재사용 가능 {sum(x['may_reuse'] for x in aud)} |")
w("| S20·S22 사전 기대 오류(보존) | 재계산 PARTIAL 기대, 실제 0 | 코드 설명: S20 지지 근거 전부 철회 → 규칙이 선택(select_closure)에서 빠져 재계산 대상 성분 없음, 결론은 매 단계 다시 하는 지연 판정에서 미평가→미확인/적용 불가로 계산. S22 단계 2: 충돌 규칙(y1·y2) 선택 해제 → do:b 성분이 단계 0 과 같은 규칙·서명 → 캐시 적중. 분류: '재계산이 필요하지 않음 / 안전 재사용' |")
w("| 대규모 비교(발화 규칙) | B6s 자체가 B0 와 발화 규칙 집합이 다른 단계 7구성(대량 변경). 증분은 B6s 와 동일 | 기준선 차이: 충돌·미확인 입력의 FIRED_CONFLICT 규칙을 B6s 정적 선택이 고르지 않음. 판단·결론·경고·행동 동일. 04B 비교기는 발화 집합을 비교하지 않아 이번에 처음 드러남 — 04B 코드 미수정, 후속 과제 |")
w("| T-I·T-K 변화 유형 | 생성기가 조건을 만들지 못함(유휴 모듈 없음 / 거대 성분 밖 후보 0) | NOT_EVALUABLE(실제로는 시간만 변경과 같음) |\n")
# 표 2
w("## 표 2. 그래프 규모별 처리시간(구조 B, 갱신 단계 중앙값 초 · 첫 시점은 t0)\n\n| 규칙 | 변화 | B0 | B6s | FIX 증분 | TEMP-B3 | B4(채택) | B6s t0 | B4 t0 | 반복 |\n|---|---|---|---|---|---|---|---|---|---|")
for s in ("S100", "S500", "S1000", "S3000", "S6000", "S10000"):
    for ch in ("T-A", "T-C", "T-F"):
        k = ("SIZE", s, "B", ch)
        if k not in S:
            continue
        d = S[k]
        rep = next(r["reps"] for r in rows if r["size"] == s and r["change"] == ch)
        w(f"| {d['rules']} | {ch} | {f(g(k,'PERF-B0'),4) if 'PERF-B0' in d else '미실행'} | {f(g(k,'PERF-B1'),4)} | {f(g(k,'PERF-B2'),4)} | {f(g(k,'PERF-B3'),4)} | {f(g(k,'PERF-B4'),4)} | {f(g(k,'PERF-B1','t0_s'),4)} | {f(g(k,'PERF-B4','t0_s'),4)} | {rep} |")
w("\nB0 는 1,100규칙 이하에서만 실행. 3,000규칙 이상은 반복 1회(변동 범위 없음). seed 0·1 중앙값(6,000·10,000 은 seed 0).\n")
# 표 3
w("## 표 3. 연결 구조·정보 변경 비율별 재계산량(B4, 선택 규칙 대비)\n\n| 그룹 | 구조 | 변화 | 규칙 | 사건 변경 비율 | 재계산/선택 | 재계산/보유 | 재계산 성분/전체 성분 |\n|---|---|---|---|---|---|---|---|")
for k, d in sorted(S.items()):
    if k[0] in ("STRUCT", "CHANGE") or (k[0] == "SIZE" and k[1] == "S1000"):
        b = d["PERF-B4"]
        w(f"| {k[0]} | {k[2]} | {k[3]} | {d['rules']} | {f(b['changed_event_ratio'])} | {f(b['recompute_per_selected'])} | {f(b['recompute_per_total'])} | {b['comps'][0]}/{b['comps'][1]} |")
# 표 4
w("\n## 표 4. 방식 비교\n\n| 방식 | 정확성(B6s·B0 대비) | 시간만 변경 | 거대 성분 변경 | 첫 시점 | 메모리(1,000규칙 5% 변경, KiB) | 판정 |\n|---|---|---|---|---|---|---|")
w(f"| B6s | 기준(B0 와 발화 집합 차이 7구성, 판단 동일) | 전부 재계산 | 기준 | 기준 | {mem['PERF-B1']} | 비교 기준 |")
w(f"| FIX 증분 | B6s 와 동일 | 전부 재계산 | B6s 와 같은 수준 | 같은 수준 | {mem['PERF-B2']} | 시간 변화에 무효 |")
w(f"| TEMP-B3 | B6s 와 동일 | 재계산 0 | B6s 와 같은 수준 | 같은 수준 | {mem['PERF-B3']} | 유효 |")
w(f"| B4(관리 비용 개선) | B6s 와 동일 | 재계산 0, B3 보다 관리 시간 감소 | 최대 +{100*mob[0]:.1f}%(≥1,000규칙) / +{100*mo[0]:.1f}%(≤500) | 최대 +{100*mcb[0]:.1f}% / +{100*mc[0]:.1f}% | {mem['PERF-B4']} | **채택** |")
w("| 적응형 | 미구현 | — | — | — | — | 아낄 수 있는 몫이 측정 변동 수준이라 불필요 |")
# 표 5
w("\n## 표 5. 단계별 처리 병목(갱신 단계 중앙값 ms)\n\n| 구성 | B6s 선택 | B6s 단순 추론 | B6s 논증 | B6s 출력 | B4 선택 | B4 작업 목록 | B4 서명 | B4 성분 루프(재계산 포함) | B4 병합·출력 | B4 안전 정책·설명 | 기록 해석(공통) |\n|---|---|---|---|---|---|---|---|---|---|---|---|")
for k in (("SIZE", "S1000", "B", "T-A"), ("SIZE", "S1000", "B", "T-C"), ("SIZE", "S3000", "B", "T-A"), ("SIZE", "S3000", "B", "T-C"), ("SIZE", "S6000", "B", "T-A"), ("SIZE", "S6000", "B", "T-C")):
    d = S[k]
    b, s4 = d.get("B6s_stage_ms", {}), d["PERF-B4"]["stages_ms"]
    w(f"| {d['rules']} {k[3]} | {b.get('select',0):.1f} | {b.get('simple',0):.1f} | {b.get('argument',0):.1f} | {b.get('output',0):.1f} | {s4['t_select']:.1f} | {s4['t_worklist']:.2f} | {s4['t_signature']:.1f} | {s4['t_component_loop']:.1f} | {s4['t_merge_output']:.1f} | {s4['t_safety_output']:.1f} | {d['interpret_ms']:.1f} |")
w("\n04-R1 합성 실행(99규칙 실제 출처 지식) 단계 중앙값 ms: " + ", ".join(f"{k} {v['median_ms']:.2f}" for k, v in dv3["time"].items()) + f". 메모리(KiB) {dv3['memory_kib']}.\n")
# 표 6
w("## 표 6. STEP 3 준비\n\n| 항목 | 상태 |\n|---|---|")
for a, b in (("R1-FLAT 비교군", "완료(합성): 같은 지식 규칙을 한 모듈에 — 결론·최종 행동 160/160 같음"), ("L0~L4 집계", "완료(합성): 개념 15종 단계별 계수"),
             ("L5d·L5e", f"완료(합성, 사전 고정 3사례·T1): {dv3['l5']}"), ("단계별 시간·메모리", "완료(합성)"), ("중요 불일치 즉시 중단", "완료(v2·v3, 시험 있음)"),
             ("증분 연결", f"완료: 채택안 {dv3['adopted']}. T0→T1 재사용 {dv3['reuse']['T1:reused']}/{dv3['reuse']['T1:selected']}"),
             ("승인·접근 차단", "v2 관문(테스트 거부·플래그·RG RUN·lock·FREEZE·승인 JSON 구조·허용/금지 범위·해시) 그대로. 시험: 승인 누락·문자열만·해시 불일치·범위 누락·잘못된 실험 id 각각 데이터 접근 전 거부"),
             ("D-dimer 단위·FEU/DDU·검사법·VTE 기준", "01A 로더: 수치·단위·flag·참고범위(범주 판정에만)만 추출. FEU/DDU·검사법·배제 기준 추출 안 함 → 해석 미확인 유지. 원천 존재 여부 확인 필요"),
             ("검사 전 임상 확률·Wells/Geneva", "추출기 없음. 원천 존재 확인 필요"), ("eGFR·반복 eGFR·크레아티닌·CRP", "01A 로더 추출 안 함(EXTRACTION_MISSING). 원천 존재 확인 필요"),
             ("호흡수·심박수·SpO2·수축기 혈압·체온", "ED vitalsign 에서 추출(01A). SaO2 는 없음 — SpO2 로 대체하지 않음"), ("BNP·트로포닌", "검사 이름 매칭으로 추출(수치·단위·flag)"),
             ("기존 COPD 진단", "ICD 코드(02B·03A-R1 매핑, MAP 변형 4종)"), ("실제 COPD 악화 가설(H2)", "원천 확인 전 NOT_AVAILABLE"),
             ("실데이터 분기", "미실행(BLOCKED). 고정 파일에 R2·v3 미포함 — 실행 전 갱신 필요"),
             ("AI 심사자 요구의 출처", "프로젝트 자체 정책(~/.claude/rules/research-guardian.md, rg-gate 스킬, 04 realdata_guard). 데이터 제공기관 이용 조건 원문은 로컬에 없어 확인 필요. 정책 변경 안 함")):
    w(f"| {a} | {b} |")
w("\n## 시간 조건 감사(코드 기준)\n\n| 조건 | 구현 | 시험 |\n|---|---|---|")
for a, b, c in (("기록 가용 시점", "실제 구현(record_t·record_r2)", "S03·S04·S31"), ("작성 시점", "실제 구현(가용 시점에 포함)", "FIX C03·K03"), ("정정 시점", "실제 구현(정정 기록 가용·corrected_at·제자리 수정)", "S05·K01~K08"),
                ("철회 시점", "실제 구현(retracted_at, 시각 불명 = 미확인)", "S07·S20·K05"), ("검사 유효기간", "합성 시험에서만(VALID_WITHIN_LAST, 의학 기준 아님)", "S09·T-G"),
                ("지속 기간", "합성 시험에서만(DURATION_SINCE_FIRST) + eGFR 달력 3개월(관측 간격, 출처 있음)", "S10·S02"), ("복합 시간 조건", "미구현", "—"),
                ("판단 시점 역행", "증분 상태 폐기 후 전체 계산", "S30")):
    w(f"| {a} | {b} | {c} |")
w("\n## 남은 한계\n\n- 거대 연결 성분이 바뀌는 단계의 논증 비용은 줄이지 않았다(새 알고리즘 미추가).\n- B6s 의 FIRED_CONFLICT 규칙 선택 차이(판단 영향 없음)는 04B 코드 수정이 필요한 후속 과제.\n- 큰 구성은 반복 1회 측정, 성능 결과는 수정 전 생성기(프로세스마다 입력 다름 — 비교는 같은 실행 안에서 공정).\n- 실제 임상 시간 기준 미구현. 실데이터 BLOCKED.")
(H / "REPORT_04B_TEMPORAL_R2.md").write_text("\n".join(L) + "\n", encoding="utf-8")
print("ok", len(L))
