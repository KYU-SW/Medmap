"""REPORT.md 생성 — 숫자는 outputs/coverage89.json · outputs/combo89_v4/score_combo89.json 에서 읽는다(손으로 쓰지 않음)."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
cov = json.loads((HERE / "outputs/coverage89.json").read_text(encoding="utf-8"))
sc = json.loads((HERE / "outputs/combo89_v4/score_combo89.json").read_text(encoding="utf-8"))
tr = json.loads((HERE / "outputs/combo89_train_seed7_v4/score_combo89.json").read_text(encoding="utf-8"))
tab = (HERE / "outputs/combo89_v4/tables_combo89.md").read_text(encoding="utf-8").split("\n", 2)[2]
f, i, e, c, r = cov["friend_app_names"], cov["interpreter_findings"], cov["engine_observations"], cov["concepts"], cov["relations"]
d = cov["ddxplus_evidences"]
s = lambda k: sc[k]
pt_v, pa_v, pt_f, pa_f = s("PAIR_TARGET|vocab"), s("PAIR_ANY|vocab"), s("PAIR_TARGET|full"), s("PAIR_ANY|full")
pt_c = s("PAIR_TARGET|common")
def sec45():
    kv = json.loads((HERE / "outputs/kb_verify89.json").read_text(encoding="utf-8"))
    fr = json.loads((HERE / "outputs/fragility_result.json").read_text(encoding="utf-8"))
    sm, stt = kv["summary"], kv["stats"]
    v2 = [i for i in kv["issues"] if i["check"] == "V2"]
    rows = "\n".join(f"| {i['disease']} | {i['criteria']} {i['criteria_label']} | {i['refuting']} {i['refuting_label']} | {', '.join(i['witness_true'])} |" for i in v2)
    other = "\n".join(f"- {i['check']} {i['disease']} {i.get('group', '')} {i.get('path', '')}: {i['msg']} ({', '.join(i.get('leaves') or [i.get('literal', '')])})" for i in kv["issues"] if i["check"] != "V2")
    tot = {"MET": [0, 0], "NOT_MET": [0, 0]}
    frows = []
    chk = fail = 0
    for k, v in fr.items():
        if "skipped" in v:
            frows.append(f"| {k} | 건너뜀({v['skipped']}) | | | | |")
            continue
        m1, mt, n1, nt = v["MET"].get("1", 0), sum(v["MET"].values()), v["NOT_MET"].get("1", 0), sum(v["NOT_MET"].values())
        tot["MET"][0] += m1; tot["MET"][1] += mt; tot["NOT_MET"][0] += n1; tot["NOT_MET"][1] += nt
        chk += v["independent_checks"]; fail += v["independent_failures"]
        frows.append(f"| {k} | {v['n_leaves']} | {v['n_states']} | {m1}/{mt} | {n1}/{nt} | {json.dumps(v['MET'], ensure_ascii=False)} |")
    return f"""
## 4. 판단 지식 자동 검증기 — `tools/kb_verify89.py` → `outputs/kb_verify89.json`

검사 대상: 진단 기준 경로 {stt.get('paths_criteria')} · 기각 경로 {stt.get('paths_refuting')} · 중증도·안전 경로 {stt.get('paths_severity')} · 진단×기각 쌍 {stt.get('pairs_criteria_refuting')}. 조건 배정 전수(정확), 수치 범위·같은 검사 범주 배타·정의상 배타 코드(`knowledge/exclusive_codes89.yaml`) 반영.

| 검사 | 건수 |
|---|---|
""" + "\n".join(f"| {k} | {v} |" for k, v in sm.items()) + f"""

V2 진단 기준과 기각 조합이 동시에 참이 되는 상태(지식 작성자 검토 대상 — 자동 수정 안 함):

| 질환 | 진단 기준 경로 | 기각 경로 | 동시에 참인 예시(참 조건) |
|---|---|---|---|
{rows}

그 밖:
{other}

해석(그대로): PE 는 서로 다른 영상 결과가 엇갈릴 때(CTPA 결손 + 관류 스캔 정상 등) 어느 쪽을 따를지 지식에 순서가 없음. 심부전 '나트륨이뇨펩타이드 정상'이 'BNP 또는 NT-proBNP 중 하나라도 낮음'으로 정의돼 두 검사가 엇갈리면 상승·정상이 동시에 참. COPD 는 기관지확장제 전 ≥0.7·후 <0.7 이 논리상 가능(생리적으로 드묾 — 지식에 순서 제약 없음).
검증기 자체 확인: 결함을 일부러 넣은 합성 지식 변이 시험 11개 통과(`tests/test_kb_verify89.py` — 수치 모순·범주 배타·부정 충돌·동시 충족·출처 없는 안전 규칙·정의 안 된 이름·배타 묶음 유무). 1차 실행의 오탐 2종(검사 참고범위 이름 패턴·급성/비급성 맥락 배타)은 코드 근거를 확인해 고침. Rome 합성 이름(`rome_moderate_criteria_met`)은 2차 확인에서 서비스 경로에 생성 코드가 없음을 확인 → COPD 악화 중증도 안전 규칙 S1 이 실제로 발동하지 않았음(V4). **3차에서 수정**: GOLD 2026 원본 PDF 그림(Figure 4.2, 인쇄 p.43 = pdf p.46, 원본 해시 일치)을 직접 대조해 5항목 중 3개 이상 기준(호흡곤란 VAS ≥5 · 호흡수 ≥24 · 심박수 ≥95 · 안정 시 SaO2 <92% 그리고/또는 평소 대비 >3% 감소 · CRP ≥10 mg/L)을 점수형 파생 규칙 `COPD_EXAC_ROME_MODERATE`로 연결 — 3개 이상 확정이면 있음, 2개 이하 확정이면 없음(경증), 그 밖은 만들지 않음(산소포화도 92% 이상은 감소폭을 모르면 모름). 함께 찾은 구멍: 공개 코어가 중증도(severity) 규칙을 평가하지 않았음 → 수정(PE 혈역학 불안정 경고도 이제 공개판에 나옴). 수정 후 검증기 V4 0건.

## 4-2. 89회차 3차 추가(사용자 요청 — 상충 설명·환자 증상 답 반영·안전 규칙 수정)

- **상충 설명**(`demo/medmap_demo/vcore/conflict.py`, 공개·전체판 판단 검증 화면): 진단 기준과 기각이 함께 충족되면 양쪽 경로(지침 위치·권고 등급), 둘을 가르는 관찰(관찰마다 다른 값을 가정해 다시 계산 — 예: PE 에서 임상 확률 '중간'이 진단 쪽 '중간·높음'과 기각 쪽 '낮음·중간'을 동시에 만족, '높음'이면 진단 쪽만·'낮음'이면 기각 쪽만, D-dimer '음성 아님'이면 진단 쪽만), 확인 검사(지식 info_items 의 resolves 가 가르는 관찰과 겹치는 것)를 보인다. 확률·우선순위를 만들지 않음 — 판단은 의사.
- **환자 증상 답 → 판단**(`consult/session.js reportFindings`, `ShareView.jsx`): 검사 설명 화면의 구별 대상 질환 증상마다 '요즘 있음·평소에도 있던 증상·없음'. 환자용 문구 11개 → 개념 대응은 사람이 정함('A 또는 B' 3개는 엔진에 넣지 않음). 의사 화면 소견에 들어가 엔진 재계산(브라우저에서 검토 7→8회 확인), 진료 중 대화로 확인한 소견이 우선. 점검 중 고친 것: 빠르게 연달아 고르면 앞 선택이 사라지던 문제, 환자 앱에 전송 결과가 안 보이던 문제.
- **안전 규칙 수정**: 위 4절 참조(Rome 파생 규칙 `COPD_EXAC_ROME_MODERATE` + 공개 코어 중증도 규칙 평가). 전체판에서도 중등도 → 경고, 경증 → 없음 확인. 발화 해석 평가 DEV 20/20·HOLDOUT 10/10·ADV 9/9·ADV2 6/6(관측 50/50·21/21·8/8·5/5) 유지.

## 5. 판정 취약성 — `demo/medmap_demo/vcore/fragility.py` (공개 코어 판단 검증 화면에 표시)

정의: 진단 기준 판정(충족·불충족)이 바뀌려면 기록된 사실이 최소 몇 개 틀려야 하는가(정확 계산, 수치 모순 상태 제외, 확률 없음). 평가: 질환마다 진단 기준 조건이 모두 확인된 일관된 배정 전부(균등 열거 — 임상 분포 아님).

| 질환 | 조건 수 | 상태 수 | 충족 중 사실 1개로 바뀜 | 불충족 중 1개로 바뀜 | 충족 분포 |
|---|---|---|---|---|---|
""" + "\n".join(frows) + f"""

- 합계: 충족 {tot['MET'][0]}/{tot['MET'][1]} · 불충족 {tot['NOT_MET'][0]}/{tot['NOT_MET'][1]} 이 사실 하나에 기댐. 지침 진단 기준이 대부분 'A 그리고 B' 연결이라 생기는 구조 — 분포 자체는 성과가 아니고, 사례마다 **어느 사실이 판정을 떠받치는지** 보여 주는 것이 용도.
- 독립 확인: 찾은 뒤집기 조합 {chk}건을 단순 재귀 평가로 다시 계산 — 판정이 안 바뀐 경우·더 작은 조합으로 바뀐 경우 {fail}건.
"""


L = f"""# 89회차 — 증상 어휘 통합 · 역할형 증상 관계 · 복합질환 최소 설명 (2026-12-10)

> `tools/make_report89.py` 가 결과 파일에서 생성. 연구용 — 임상 성능 아님. 자료는 합성(DDXPlus validate, 개발 자료 — 공식 test 봉인 유지).
> 기여 대상(연구 규칙 §2): 1번 판단 검증 — 기존·주 질환에 가려진 추가 질환 발견(동반 질환 검토).

## 1. 증상 어휘 통합(한 코드 체계) — `knowledge/symptom_concepts89.yaml` → `outputs/vocab89.json`

| 어휘 | 전체 | 개념 연결 | 비고 |
|---|---|---|---|
| 팀원 환자 앱 이름(friendSymptoms) | {f['total']} | {f['mapped']} | 그중 판단 엔진 관찰 코드로 들어가는 이름 {f['to_engine_code']} |
| DDXPlus 증거(증상) | {d['symptom']} | {d['symptom_mapped']} | 연결 안 된 {len(d['symptom_attribute_unmapped'])}개 = 통증 위치·양상·발진 색 같은 속성 질문 |
| DDXPlus 증거(선행요인) | {d['antecedent']} | {d['antecedent_curated'] + d['antecedent_auto']} | 수작업 의미 연결 {d['antecedent_curated']}, 나머지 {d['antecedent_auto']}개는 이름 그대로 위험 요인 개념(엔진 미반영) |
| DDXPlus 한국어 이름으로 찾기(환자 앱 추출기 경로) | 증상 {cov['ddxplus_names_resolvable']['symptom_total_named']} · 선행요인 {cov['ddxplus_names_resolvable']['antecedent_total_named']} | 증상 {cov['ddxplus_names_resolvable']['symptom']} · 선행요인 {cov['ddxplus_names_resolvable']['antecedent']} | 증상 1개 차이 = 두 개념에 걸친 이름(코막힘·맑은 콧물)은 일부러 별칭 등록 안 함. 위치 없는 '통증'은 환자 원문의 부위(가슴·머리·배·허리·목)가 하나일 때만 해석 |
| 발화 해석기 FINDINGS | {i['total']} | {i['linked']} | 연결 안 된 {len(i['unlinked'])}개 = 검사·영상·의사 판단 소견(환자 자기보고 아님) |
| 판단 엔진 관찰 코드 | {e['total']} | {e['linked']} | {', '.join(e['linked_codes'])} |

- 증상 개념 {c['symptom']}개 중 HPO 코드 연결 {c['with_hpo']}개(이름·정확 동의어 일치). 엔진 코드가 붙은 개념 {c['with_engine']}개 — 의미가 같은 것만 연결(추정 연결 없음).
- 88회차 결함 수정: '숨이 참'(문진 DDXPlus 이름) → SX:DYSPNEA → MM:CC_DYSPNEA. 상담 화면 `previsitFindings` 가 이름 정확 일치 대신 통합 어휘로 해석, 같은 소견의 다른 이름은 한 줄로 묶음.
- 상위 개념 함의는 '있음'일 때만(예: '조금만 움직여도 숨이 참' → 호흡곤란). 없음은 전파하지 않음.
- '가슴 답답함' 불일치 정리(2차): 발화 해석기(답답함 = 흉통)와 상담 화면(엔진 미반영)이 달랐음 → 2021 AHA/ACC 흉통 지침(가슴의 pain·pressure·tightness·discomfort = 흉통)에 따라 '있음'이면 흉통 '있음'으로 함의. 직접 엔진 코드는 두지 않아 환자가 흉통을 따로 '없음'으로 기록하면 그쪽이 우선.
- 89회차 점검에서 고친 것: ① 환자 앱 추출기가 '가슴이 아파'를 위치 없는 '통증'(E_55 없이 E_53)으로 보내 흉통이 엔진에 안 들어가던 구멍 → 원문 부위로 해석 ② 선행요인 101개 이름 미등록(1차 보고의 '113 연결'은 개념 기준이었고 이름 찾기는 12개뿐이었음) ③ 환자 기록 건강 지도 문구에 '진단 기준' 표현(환자 기록 원칙 위반 — 기존 시험이 잡음) ④ 함의 소견이 '말씀하신 증상'에 중복.
- 시나리오 회귀: 기존 합성 사전 입력 2종의 엔진 입력은 수정 전과 동일. 환자 앱 이름 105개 × 변화 4종 중 엔진 입력이 달라진 것은 '체중 감소'·'야간 호흡곤란'(새로 연결)뿐.
- 실제 브라우저 확인(8781): 환자 앱 웹판에서 '야간 호흡곤란·두근거림·체중 감소' 기록 → 진료 전 기록 보내기 → 의사 화면 → 진료 시작 시 엔진 요청 관찰 = MM:HX_COPD_DIAGNOSED·MM:WEIGHT_LOSS·MM:CC_DYSPNEA(수정 전 이름 표에는 세 이름 모두 없음 → 엔진 입력 0개였을 것).

## 2. 역할형 증상 관계 — `outputs/relations89.json`

| 출처:역할 | 관계 수 |
|---|---|
""" + "\n".join(f"| {k} | {v} |" for k, v in r["by_source_role"].items()) + f"""

- 역할: 나타날 수 있음(MAY_PRESENT, DDXPlus) · 위험 요인(RISK_FACTOR, DDXPlus) · 진단 기준 안의 관찰(CRITERION_FINDING — 지침 진단 기준 논리식에 실제로 들어간 것만) · 지침상 나타날 수 있는 소견(GUIDELINE_COMPATIBLE) · 지침상 위험 요인(GUIDELINE_RISK) — 뒤의 셋은 지식 YAML 역할 칸의 지침 인용 그대로. DDXPlus·HPO 관계는 진단 기준에 넣지 않음. 확률·가중치 없음.
- DDXPlus 49질환 중 판단 엔진 10질환과 대응 7개(같음 5 · 한 형태 1(급성 폐부종→심부전) · 넓음 1(빈혈→철결핍성 빈혈)). 외부 관계 없는 엔진 질환: {', '.join(cov['mm_diseases_without_external_relation'])}.
- HPO: 주석이 희귀질환 중심 — 10질환 중 2개(제2형 당뇨병·폐암 감수성)만 주석이 있고 내용이 검사·병리 소견이라 증상 관계 0건(사용한 주석 행 {r['hpo_annotation_rows_used']}). HPO 는 증상 코드 체계로만 씀.

## 3. 복합질환 최소 설명(가장 적은 질환 조합, 정확 계산) — 평가

방법: 관찰 증상 전부를 덮는 가장 작은 DDXPlus 질환 집합을 크기 1부터 전수(최소 피복 전부 나열). 선행 이론: Reggia 파시모니 피복 이론(새 알고리즘 아님).
비교: 같은 지식의 단일 질환 순위(설명 증상 수) · 제품 감별 모델(MODEL_k10) · BASE-11 복합질환 검토(F). 사례: 서로 다른 두 질환 환자 증거 합집합(정답 = 두 질환).

**결과 그대로**
- 같은 후보 개수(사례마다 최소 설명 합집합 크기만큼 모델 상위 허용): 통합 어휘 입력에서 최소 설명 {pt_v['cover_union_has_both_pct']}%(엔진 7질환 쌍)·{pa_v['cover_union_has_both_pct']}%(49질환 쌍) vs 제품 모델 {pt_v['model_at_cover_budget_pct']}%·{pa_v['model_at_cover_budget_pct']}%. 전체 증거 입력에서는 {pt_f['cover_union_has_both_pct']}% vs {pt_f['model_at_cover_budget_pct']}%(7질환 쌍), {pa_f['cover_union_has_both_pct']}% vs {pa_f['model_at_cover_budget_pct']}%(49질환 쌍).
- 엄격 기준(최소 설명이 하나뿐이고 정답 쌍)은 {pt_v['cover_pair_unique_pct']}%(통합 어휘, 7질환 쌍) — 제품 모델 상위 2 둘 다 {pt_v['model_top2_both_pct']}% 보다 낮음. **정답 쌍 하나를 집어내는 데는 못 이김.** 최소 설명은 보통 여러 개(중앙 {pt_v['n_covers_median']}) — 후보 묶음을 좁히는 용도.
- 판단 엔진 관찰 코드 12개만 쓰면(common) 관찰 증상 중앙 {pt_c['n_obs_median']}개로 모든 방법이 무너짐(최소 설명 합집합 {pt_c['cover_union_has_both_pct']}%, 모델 상위 u {pt_c['model_at_cover_budget_pct']}%). 통합 어휘 입력은 중앙 {pt_v['n_obs_median']}개 — 어휘 통합이 이 계산의 전제.
- BASE-11 복합질환 검토(F, common 입력)는 정답 두 질환 모두 후보 {s('PAIR_TARGET|common').get('b11f_has_all_truth_pct')}%. 과제가 다름(기존 확진 질환에 가려진 새 질환 단계 판정) — 이번 혼합 사례에는 기존 질환 기록이 없어 불리한 조건.
- 단일 질환 사례 오경고 0%(모든 입력) — **순환**: DDXPlus 환자는 그 질환 정의의 증상으로만 생성되므로 단일 질환으로 항상 덮임. 실제 환자 오경고율은 측정 안 됨.

**2차 — 제품 화면과 같은 계산(COVER7C, 웹 `explain89.js` 와 사례 400건 대조 400/400 일치 · `outputs/combo89_v4`)**: 후보 = 판단 지식 7질환, 단위 = 관찰 개념, 판단 지식 질환은 DDXPlus 증상 + 진료 지침 진단 기준 안의 관찰, 위험 요인은 설명 대상 아님, 범위 밖 증상은 따로 알림.
- 정답 쌍을 하나로 맞힘: {pt_v['cover7c_pair_unique_pct']}% vs 같은 범위로 좁힌 모델 상위 2 {pt_v['model7_top2_both_pct']}%(통합 어휘 입력) — **비슷한 수준, 우위 주장 안 함**. 모든 증거를 받는 모델은 {pt_f['model7_top2_both_pct']}%로 훨씬 높음(제품 계산은 통합 어휘로 표현되는 개념만 씀 — 전체 증거 입력에서도 결과 같음).
- 1차(49질환 범위, 증거 단위) 정답 쌍 하나 {s('PAIR_TARGET|vocab')['cover_pair_unique_pct']}% → 범위를 좁혀 올라감.
- 범위 밖 질환 단일 환자 동반 질환 오경고 {s('SINGLE_ANY|vocab')['cover7c_flag_ge2_pct']}% → '범위 밖 증상이 있으면 범위 밖 원인 먼저' 규칙 후 {s('SINGLE_ANY|vocab')['cover7c_flag_after_scope_rule_pct']}%. 범위 안 단일 질환 오경고 {s('SINGLE_TARGET|vocab')['cover7c_flag_ge2_pct']}%. 규칙은 **결과를 본 뒤 정함(개발 자료)**. 합성 자료에서는 범위 안 질환 환자에게 범위 밖 증상이 생기지 않아 실제 동반 사례 경고가 줄지 않는 것은 구조상 당연 — 실제 환자에서는 우연한 다른 증상이 경고를 가릴 수 있음.
- 재확인(다른 자료 — DDXPlus train 분할, seed 7): 정답 쌍 하나 {tr['PAIR_TARGET|vocab']['cover7c_pair_unique_pct']}% vs 좁힌 모델 {tr['PAIR_TARGET|vocab']['model7_top2_both_pct']}% · 오경고 {tr['SINGLE_ANY|vocab']['cover7c_flag_ge2_pct']}% → 규칙 후 {tr['SINGLE_ANY|vocab']['cover7c_flag_after_scope_rule_pct']}%.
- 점검에서 고친 의미 오류(최종 점검): 엔진의 '질환별 관찰 목록'(지식이 읽는 입력 전체)을 '진단 기준 안의 관찰'로 잘못 불렀음 → 지식 YAML 의 역할 칸에서 그대로 만들도록 수정(진단 기준 논리식 안의 관찰 / compatible = 지침상 나타날 수 있는 소견 / risk_factors = 지침상 위험 요인, 각각 지침 인용 포함). 예: 폐색전증에서 호흡곤란·흉통·객혈은 진단 기준이 아니라 ESC §4.1 '의심 소견'. 합성 평가 수치는 그대로(v3 = v4) — 합성 환자에는 지침 관계로만 이어지는 증상이 거의 없어서.
- 점검에서 고친 버그: 위험 요인(흡연·COPD 과거력)까지 '설명할 증상'으로 넣어 단일 COPD 악화 환자에 폐종양이 끌려 나오던 문제(문서와 코드 불일치) — 웹·평가 모두 수정.
- 화면: 의사 화면 '증상 설명 조합'은 기본 '판단 지식 질환(7)', 'DDXPlus 49질환 전체'로 전환 가능. 같은 크기 조합 중 기존 질환·의사 판단 질환을 포함한 조합을 앞에(순서만). 지침 기준으로 설명한 증상은 '·지침 기준' 표시.

**한계(주장 금지)**: 최소 설명은 DDXPlus 생성기와 같은 질환 지식을 사용 → 합성 자료 위 결과는 상한 확인이며 모델보다 낫다는 근거가 아님. 실제 환자 자료로 측정 안 함. 흉통은 DDXPlus 에서 '통증 위치' 속성이라 증상 관계에 직접 없음(최소 설명 계산에서 빠짐 — 화면에 표시).

{tab}
""" + sec45()
(HERE / "REPORT.md").write_text(L, encoding="utf-8")
print("REPORT.md", len(L))
