"""BASE-07B 결함 수정 ⑦ — 소변량 확인이 모든 환자에게 권고되는 문제(info_select_b06.candidates 무수정, 후보 후처리).

원인(코드 확인, info_select_b06.py:108-119):
 (1) AKI 가설이 있고 소변량 기준이 미확인이면 무조건 '진단 목적' 소변량 후보 — 크레아티닌만으로 이미 AKI 충족이어도 진단 목적 후보가 중복으로 붙음.
 (2) BASE-07A 는 모든 환자에게 연구용 AKI 가설을 배정 + 응급실 자료에 소변량 원천 없음 → 150명 전원 후보(설계 요인 — 엔진 결함 아님).
수정: (1) AKI CRITERIA_MET 인 가설의 '진단 목적' 소변량 필요는 제거(병기 감시·더 높은 병기 목적은 지침 Rec 2.3.2·Table 2 근거로 유지).
      (2) 자료 원천이 계약상 없으면(setting_has_uo_source=False) 후보에 '이 환경 기록 원천 없음 — 측정 시작 여부는 임상 판단' 표시(순위·등급 변경 없음).
확률·비용·가중치 없음. 판단 변화 평가(BASE-06)는 그대로."""
from __future__ import annotations

import copy


def apply(cands: dict, v: dict, setting_has_uo_source: bool = True) -> dict:
    out = copy.deepcopy(cands)
    met = {b["hypothesis_id"] for b in v.get("reviews", []) if b["concept"] == "MM:AKI" and b["existence"]["status"] == "CRITERIA_MET"}
    c = out.get("URINE_OUTPUT")
    if c:
        c["needs"] = [n for n in c["needs"] if not (n["purpose"] == "DIAGNOSIS" and n["wd"] in met)]
        if not c["needs"]:
            out.pop("URINE_OUTPUT")
        elif not setting_has_uo_source:
            c["data_source_note"] = "이 진료 환경 자료에 소변량 기록 원천 없음 — 측정 시작 여부는 임상 판단(권고 강도 변경 없음)"
    return out
