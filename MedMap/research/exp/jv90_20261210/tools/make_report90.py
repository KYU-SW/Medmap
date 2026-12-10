"""outputs/same_budget90.json → REPORT.md (숫자는 모두 결과 파일에서)."""
import json
from pathlib import Path
H = Path(__file__).resolve().parents[1]
d = json.loads((H / "outputs/same_budget90.json").read_text())
KO = {"MM:PNEUMONIA": "폐렴", "MM:HEART_FAILURE": "심부전", "MM:MYOCARDIAL_INFARCTION": "심근경색", "MM:COPD_EXACERBATION": "COPD 악화", "MM:PE": "폐색전증"}
pct = lambda x: f"{x*100:.1f}%"
def verdict(ci):
    return "MedMap 우위" if ci[0] > 0 else ("MedMap 열세" if ci[1] < 0 else "차이 확인 안 됨")
L = ["# 90회차 같은 경고량 비교 — MIMIC-IV 응급실 평가 분할(사후 추가 비교)", "",
     "조건 고정: [`docs/PREREG_SAME_BUDGET90.md`](docs/PREREG_SAME_BUDGET90.md) · 코드: [`tools/same_budget90.py`](tools/same_budget90.py) · 결과: [`outputs/same_budget90.json`](outputs/same_budget90.json)", "",
     "평가 분할 결과는 87회차에 이미 공개된 상태에서 기준선만 새로 붙인 **사후 비교**다. MedMap 출력·경고 정의는 바꾸지 않았다. 정답 = 퇴원 진단에 응급실 진단과 같은 질환이 있는지(대리 지표, '당시 판단 부적절'과 다름).", "",
     f"점검: 평가 분할 입력 코드 재구성 불일치 {d['eval_input_code_mismatch']} · 정답 불일치(87회차 대비) {d['eval_label_mismatch_vs_87']} · 특징 생성 오류 {d['feat_errors']}/{d['n_feat_rows']}", "",
     "## 1. 질환별 — 같은 경고 수에서 '퇴원 진단과 달라진 판단' 탐지율", "",
     "| 응급실 진단 | 평가 체류(달라짐) | 경고 수 | MedMap | 로지스틱 회귀(개발 분할 학습) | 무작위 기대 | 차이 MedMap−회귀 95% 구간 | 판정 |", "|---|---|---|---|---|---|---|---|"]
for k, v in d["per_disease"].items():
    m, l = v["medmap"], v["lr"]
    L.append(f"| {KO[k]} | {v['eval_n']}({m['n_not']}) | {v['budget_k']} | {pct(m['detect_rate'])} ({m['detect']}/{m['n_not']}) | {pct(l['detect_rate'])} ({l['detect']}/{l['n_not']}) | {pct(v['random_expected_detect_rate'])} | [{v['diff_detect_medmap_minus_lr_95ci'][0]}, {v['diff_detect_medmap_minus_lr_95ci'][1]}] | {verdict(v['diff_detect_medmap_minus_lr_95ci'])} |")
s = d["all_stratified_budget"]
L.append(f"| **전체(질환별 경고 수 합)** | {s['medmap']['n_not']+s['medmap']['n_conf']}({s['medmap']['n_not']}) | {s['medmap']['alerts']} | {pct(s['medmap']['detect_rate'])} ({s['medmap']['detect']}) | {pct(s['lr']['detect_rate'])} ({s['lr']['detect']}) | — | [{s['diff_detect_medmap_minus_lr_95ci'][0]}, {s['diff_detect_medmap_minus_lr_95ci'][1]}] | {verdict(s['diff_detect_medmap_minus_lr_95ci'])} |")
a = d["all_single_budget"]
L += ["", "경고 수가 같으므로 탐지 수가 많을수록 불필요 경고(퇴원 진단과 같은 판단에 낸 경고)는 그만큼 적다.", "",
      f"## 2. 전체 — 경고 수 하나({a['budget_K']}건)로 질환 구분 없이", "",
      "| 방법 | 탐지율 | 불필요 경고율 |", "|---|---|---|",
      f"| MedMap | {pct(a['medmap']['detect_rate'])} | {pct(a['medmap']['unnecessary_rate'])} |",
      f"| 로지스틱 회귀(질환 포함 통합) | {pct(a['lr_pooled']['detect_rate'])} | {pct(a['lr_pooled']['unnecessary_rate'])} |",
      f"| 응급실 진단 종류만 보고 경고(개발 분할 비율 순) | {pct(a['disease_only_rule']['expected_detect_rate'])} | {pct(a['disease_only_rule']['expected_unnecessary_rate'])} |",
      f"| 무작위 | {pct(a['random_expected_detect_rate'])} | — |", "",
      f"차이 MedMap − 통합 회귀 95% 구간 [{a['diff_detect_medmap_minus_lr_pooled_95ci'][0]}, {a['diff_detect_medmap_minus_lr_pooled_95ci'][1]}] → {verdict(a['diff_detect_medmap_minus_lr_pooled_95ci'])}.", "",
      "## 3. 결론", "",
      "- 같은 경고량에서 MedMap 은 **어느 질환에서도 단순 통계 모델보다 낫다는 근거가 없다**. 질환 구분 없이 보면 통합 회귀·'진단 종류만' 규칙보다 **낮다**.",
      "- 87회차 README 의 전체 숫자(달라진 판단 경고 53.8% vs 같은 판단 26.6%)는 상당 부분이 질환 구성(폐렴은 원래 퇴원 진단이 달라지는 비율이 높음) 때문이다.",
      "- 같은 질환 안에서 무작위보다 높았던 곳: 폐렴·심근경색(87회차 질환 안 경고율 차이 95% 구간도 0 초과). 심부전·COPD 악화·폐색전증은 무작위 수준이거나 표본이 작다(폐색전증 달라짐 6건).",
      "- 회귀 모델은 경고 이유를 주지 않고, MedMap 은 지침 조건 단위 이유를 준다 — 이것은 이 비교가 재지 않은 차이이며, 탐지 성능 우위의 근거가 아니다.",
      "- 기준선 설정(C=1.0, 20 체류 이상 특징)은 실행 전에 고정했고 조정하지 않았다."]
(H / "REPORT.md").write_text("\n".join(L) + "\n")
print("REPORT written", len(L))

# --- 2차(PREREG_HYBRID90) ---
A = H / "outputs/hybrid90_alt.json"
Y = H / "outputs/hybrid90_hybrid.json"
if A.exists() and Y.exists():
    a, y = json.loads(A.read_text()), json.loads(Y.read_text())
    M = ["", "## 4. 2차 — 결합·대안 질환(조건 고정: [`docs/PREREG_HYBRID90.md`](docs/PREREG_HYBRID90.md), 1차 결과를 본 뒤 세운 가설)", "",
         "### H1 결합: 통계 모델에 MedMap 판정(단계·기준 상태·반박·경고·대안 수 등)을 더하면 같은 경고량에서 더 잡는가", "",
         f"개발 분할 전체 4,778 체류에 MedMap 을 87회차와 같은 코드로 실행 — 정답 있는 {y['dev_n']} 체류로 학습(누락·오류 {y['dev_medmap_missing_or_error']}).", "",
         "| 응급실 진단 | 경고 수 | 달라짐 | MedMap | 회귀 | 회귀+MedMap | 결합−회귀 95% | 판정 |", "|---|---|---|---|---|---|---|---|"]
    for k, v in y["per_disease"].items():
        M.append(f"| {KO.get(k, '전체(통합, 예산 하나)')} | {v['budget_k']} | {v['n_not']} | {v['medmap_detect']} | {v['lr_detect']} | {v['hybrid_detect']} | [{v['hybrid_minus_lr_95ci'][0]}, {v['hybrid_minus_lr_95ci'][1]}] | {'추가 정보' if v['hybrid_minus_lr_95ci'][0] > 0 else ('해로움' if v['hybrid_minus_lr_95ci'][1] < 0 else '확인 안 됨')} |")
    s2 = y["stratified_sum"]
    M += [f"| 질환별 합 | 677 | {s2['n_not']} | {s2['medmap']} | {s2['lr']} | {s2['hybrid']} | [{s2['hybrid_minus_lr_95ci'][0]}, {s2['hybrid_minus_lr_95ci'][1]}] | {'추가 정보' if s2['hybrid_minus_lr_95ci'][0] > 0 else ('해로움' if s2['hybrid_minus_lr_95ci'][1] < 0 else '확인 안 됨')} |", "",
          "→ MedMap 판정을 더해도 탐지가 늘지 않았다. **MedMap 판정이 통계 모델에 없는 정보를 준다는 근거 없음.**", "",
          "### H2 대안 질환: 경고를 내면서 실제 퇴원 질환을 대안으로 제시했는가", "",
          f"대상 = 퇴원 진단이 응급실 진단과 다르고 5질환 중 다른 질환이 있는 {a['n_need']} 체류. 경고 수 {a['budget_K']}(같음). MedMap 경고 체류의 대안 목록 길이 평균 {a['medmap_list_len_when_alert']['mean']}(분포 {a['medmap_list_len_when_alert']['dist']}) → 기준선 대안 개수 m={a['m_main']}.", "",
          "| 방법 | 성공 | 성공률 | MedMap−기준선 95% |", "|---|---|---|---|",
          f"| MedMap(경고 + 대안·동반 목록) | {a['medmap']['success']}/{a['n_need']} | {pct(a['medmap']['rate'])} | — |"]
    for key in sorted(k for k in a if k.startswith("baseline_m")):
        b = a[key]
        M.append(f"| 회귀 경고 + 대안 확률 상위 {key[len('baseline_m'):]}개 | {b['success']}/{a['n_need']} | {pct(b['rate'])} | [{b['diff_medmap_minus_baseline_95ci'][0]}, {b['diff_medmap_minus_baseline_95ci'][1]}] |")
    M += ["", "→ 대안 1개만 제시하는 회귀보다 낮다(**MedMap 열세**). MedMap 은 경고 체류 중 대안 목록이 빈 경우가 많다.", "",
          "## 5. 종합", "",
          "- 실제 응급실 자료에서 '퇴원 진단과 달라진 판단' 탐지·대안 제시 모두 단순 통계 모델을 넘지 못했고, MedMap 판정을 통계 모델에 더해도 늘지 않았다.",
          "- 해석 한계: 정답이 '퇴원 진단과 다름'(대리 지표)이다. MedMap 의 목적(지침 근거 충분성 검토)과 이 정답이 다를 수 있으나, 그것을 보여 준 자료는 없다.",
          "- 세 비교 모두 이미 본 평가 분할의 사후 비교다. 결과를 본 뒤 기준선·조건을 바꾸지 않았다."]
    (H / "REPORT.md").write_text((H / "REPORT.md").read_text() + "\n".join(M) + "\n")
    print("REPORT 2차 추가")
