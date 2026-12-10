"""EXP-MAI-010 보고서 01~05 생성. 수치는 공개 JSON(outputs/rc1_<RUN>/rc1_public.json)에서만 읽는다(봉인 파일 미사용, 손으로 옮기지 않음).
사용: python make_reports.py <RUN_ID>
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAIN = ROOT.parents[1]


def latest_verify():
    d = MAIN / ".research-guardian" / "audits" / "EXP-MAI-010" / "verify"
    fs = sorted(d.glob("*.md")) if d.exists() else []
    return (re.match(r"\d{8}_\d{6}_(.+)\.md", fs[-1].name).group(1), fs[-1].relative_to(MAIN)) if fs else ("미실행", None)


def main(run: str):
    J = json.loads((ROOT / "outputs" / f"rc1_{run}" / "rc1_public.json").read_text(encoding="utf-8"))
    by = {r["id"]: r for r in J["sensitivity"]}
    H = J["hypotheses"]
    hk = {k.split(" ")[0]: k for k in H}
    dec = J["logit_decomposition(부호·구간)"]
    fd = J["fold_R1_to_R2(보조)"]
    jit = J["jitter_scale(의미·표면 보존 변형 |ΔP|)"]
    des = J[[k for k in J if k.startswith("designated")][0]]
    h4 = J["h4_baseline(집계)"]
    ut = (ROOT / "logs" / "unittest_20261116_02.log").read_text(encoding="utf-8")
    n_tests = re.search(r"Ran (\d+) tests", ut).group(1)
    ver_v, ver_f = latest_verify()
    r1, r2 = by["R1"], by["R2"]
    d_inc = r2["p_increase"] - r1["p_increase"]
    d_m2 = r2["probs"]["-2"] - r1["probs"]["-2"]
    empty = by["EMPTY"]
    empty_txt = f"{empty['argmax']:+d}" if "argmax" in empty else "가림"
    n1, n2 = by["N1"], by["N2"]
    f1_same = by["F1"]["probs"] == r2["probs"]
    n_r2only = re.search(r"다른 집합\) (\d+)개", H[hk['H2']]['note']).group(1)
    nd = lambda a, b: abs((by[b]['p_increase'] - by[b]['p_decrease']) - (by[a]['p_increase'] - by[a]['p_decrease']))  # noqa: E731
    head = (f"> EXP-MAI-010 · RUN_ID {run} · 공개 집계 `outputs/rc1_{run}/rc1_public.json` 에서 생성(make_reports.py). {J['label']}. "
            "'증가 쪽'은 사전 지정 언어적 참조 방향이며 임상 정답이 아니다. 사후 설계 읽기 전용 분석.\n\n")

    def ptab(ids):
        rows = ["| id | 역할 | 변경 | argmax | P(−2) | P(증가) | P(감소) | P(0) | 1·2위 차 | Δ(P증가−P감소) vs 기준 | argmax 변경 |", "|---|---|---|---|---|---|---|---|---|---|---|"]
        for i in ids:
            r = by[i]
            if "argmax" not in r:
                rows.append(f"| {i} | {r['role']} | {r['change']} | 가림 | | | | | | | |")
                continue
            dv = r.get("delta_vs_ref") or {}
            rows.append(f"| {i} | {r['role']} | {r['change']} | {r['argmax']:+d} | {r['probs']['-2']:.4f} | {r['p_increase']:.4f} | {r['p_decrease']:.4f} | "
                        f"{r['p_no_change']:.4f} | {r['top1_minus_top2_prob']:.4f} | {dv.get('inc_minus_dec', '—') if dv else '—'} | {dv.get('argmax_changed', '—') if dv else '—'} |")
        return "\n".join(rows)

    docs = {}
    chk = J["implementation_checks"]
    docs["01_INPUT_PATH_AUDIT.md"] = head + f"""# 01. 실제 모델 입력 및 점수 선택 경로

경로: CT 판독 정정 → 유효 버전 선택(replay) → `used.content` → `DModel.predict()` → 열별 TF-IDF(후보·근거) → 다항 로지스틱 → 다섯 점수 확률 → 최대 확률 점수(동점이면 더 음수).

## 재현
| 문장 | 저장 대비 최대 확률 차 | 저장 점수 | 재현 점수 |
|---|---|---|---|
""" + "\n".join(f"| {k} | {v['max_abs_diff']:.6f} | {v['stored_score']:+d} | {v['score_now']:+d} |" for k, v in J["reproduction"].items()) + f"""

저장 결과 파일 sha256 `{J['stored_results_file_sha256']}`. 모델: {J['model']['fold0']}. 겹 1~4 상태: {J['model']['other_folds_status']}.

## 점검 항목({sum(v is True for v in chk.values())}/{len(chk)} 참)
| 항목 | 결과 |
|---|---|
""" + "\n".join(f"| {k} | {v} |" for k, v in chk.items()) + f"""

판정 {hk['H7']}: **{H[hk['H7']]['verdict']}** — {H[hk['H7']]['note']}.

- 두 문장은 실제로 다르게 전달됐고, 후보 이름은 같으며, 근거 특징 벡터는 다르고 후보 블록은 같다. 이전 문장이 남는 캐시 경로는 없다(코드 검토). 클래스 순서와 최대 확률 선택이 실제 `predict` 와 일치한다.
- 입력 경로·변환·점수 선택에서 구현 오류는 발견되지 않았다(점검 항목 한정).
"""

    docs["02_FEATURE_AND_WEIGHT_ANALYSIS.md"] = head + f"""# 02. 특징 활성화와 영향(공개 가능한 기술 요약)

공개 범위: 부호·크기 구간(작음 <0.1, 중간 0.1~0.5, 큼 ≥0.5 로짓)만. 특징별 기여값·특징 이름·정확 로짓은 봉인(`~/medmap_model_root_cause_sealed/rc1_{run}/`, 600).

## 1위 대 2위 로짓 차 분해(1위·2위 클래스 기준, '+'는 1위 쪽)
| 입력 | 1위 | 2위 | 절편 | 후보 이름 | 근거 문장 | 합 |
|---|---|---|---|---|---|---|
""" + "\n".join(f"| {k} | {v['margin_top_vs_runner_up']['top']:+d} | {v['margin_top_vs_runner_up']['runner_up']:+d} | {v['margin_top_vs_runner_up']['intercept']} | {v['margin_top_vs_runner_up']['candidate']} | {v['margin_top_vs_runner_up']['evidence']} | {v['margin_top_vs_runner_up']['total']} |"
                     for k, v in dec.items()) + f"""

## 증가−감소 로짓 대비 C(+ 는 증가 쪽)
| 입력 | 절편 | 후보 이름 | 근거 문장 |
|---|---|---|---|
""" + "\n".join(f"| {k} | {v[[x for x in v if x.startswith('contrast')][0]]['intercept']} | {v[[x for x in v if x.startswith('contrast')][0]]['candidate']} | {v[[x for x in v if x.startswith('contrast')][0]]['evidence']} |" for k, v in dec.items()) + f"""

## 지정 표현(정책 예외: 8개 일반 표현의 엄격 표현 가능 여부·기여 방향 구간만)
| 표현 | 기준 문장 | 학습 어휘로 표현 가능(엄격) | 그 문장에서 증가−감소 기여 |
|---|---|---|---|
""" + "\n".join(f"| {e} | {v['host']} | {v['representable(엄격)']} | {v['direction_bucket_in_host']} |" for e, v in des.items()) + f"""

엄격 정의: 2단어 이하는 그 n-gram 자체, 3단어 이상은 구성 bigram 모두가 어휘에 있어야 '표현 가능'. 'acute pulmonary embolism'(3단어)은 TF-IDF 1~2gram 이라 구성 bigram 으로만 표현된다.

## 읽기
- 근거 없음 입력의 최대 확률 점수는 {empty_txt} — 절편+후보만으로는 −2 가 아니다({hk['H5']} {H[hk['H5']]['verdict']}; 판정 근거는 R2 1·2위 차에서 절편+후보 몫 ≤0, 즉 절편이 2위 +1 쪽 — rc_rules 우선순위). 근거 없음 입력이 학습 분포 안인지는 확인되지 않았다.
- R1·R2 모두 −2 가 1위인데, 1위 대 2위(+1) 차에서 후보 이름과 근거 문장 몫이 −2 쪽, 절편은 +1 쪽이다(위 표).
- {H[hk['H2']]['note']}
- 단어별 기여 순위·특징 이름은 학습 어휘 파생이라 공개하지 않는다.
"""

    neg_ids = ["R1", "A1", "A2", "A3", "A4"]
    docs["03_SENTENCE_SENSITIVITY.md"] = head + f"""# 03. 합성 문장 변화별 실제 모델 반응(fold0, 재학습 없음)

합성 문장 {len(J['sensitivity'])}개(사전 고정, 비독립 변형 세트). 정답 없음 — 기술 민감도.

## 기준·부정·내용·대조
{ptab(['R1', 'R2', 'EMPTY'] + neg_ids[1:] + ['B1', 'B2', 'C1', 'C2', 'C3', 'D1', 'E1', 'E2', 'K3', 'F1', 'F2'])}

## 불변 점검(의미·표면 보존)·질병명 짝
{ptab(['D2', 'G1', 'G2', 'H1', 'H2', 'H3', 'N1', 'N2', 'N3', 'N4'])}

- 의미·표면 보존 변형의 흔들림 |ΔP|: 최대 {jit['max']}, 중앙값 {jit['median']}(n={jit['n']}). R1→R2 의 ΔP(증가) {d_inc:+.4f}·ΔP(−2) {d_m2:+.4f} 는 이 최대값보다 크다.
- 'filling defect' → 'thrombus'(F1): 확률이 R2 와 {'완전히 같음 — 두 표현 모두 이 모델 입력에서 기여하지 않음' if f1_same else '다름'}.
- 질병명 구절 추가(N1→N2): argmax {n1['argmax']:+d} → {n2['argmax']:+d}, Δ(P증가−P감소) {n2['delta_vs_ref']['inc_minus_dec']:+.4f}.
- 기대 점수·중앙값 점수(탐색, 선택 근거 아님): R1 {r1['expected_score(탐색, 선택 근거 아님)']} / {r1['median_score(탐색, 선택 근거 아님)']}, R2 {r2['expected_score(탐색, 선택 근거 아님)']} / {r2['median_score(탐색, 선택 근거 아님)']}. 다른 출력 규칙이 의학적으로 더 정확하다는 뜻이 아니다.

## 겹 0~4(보조, 선택·교체 없음, 학습 자료 80% 공유 — 독립 반복 아님)
| 겹 | ΔP(증가) R1→R2 | ΔP(−2) R1→R2 | argmax R1 | argmax R2 |
|---|---|---|---|---|
""" + "\n".join(f"| {f} | {v['d_p_increase']:+.4f} | {v['d_p_minus2']:+.4f} | {v['argmax_R1']:+d} | {v['argmax_R2']:+d} |" for f, v in fd.items()) + "\n"

    cat = {}
    for k, v in H.items():
        cat.setdefault(v["category"], []).append((k, v))
    hyp_rows = "\n".join(f"| {k} | **{v['verdict']}** | {v['category']} | {v['note']} |" for k, v in H.items())
    docs["04_ROOT_CAUSE_DECISION.md"] = head + f"""# 04. 원인 판정

판정은 사전 고정 규칙(src/rc_rules.py, 임계값은 관습적 값, H6 0.10·H1 0.15 는 R1/R2 저장 확률을 본 뒤 정함)에 따른다. 판정은 비배타이고 순위·'N개 지지' 집계를 하지 않는다. 인과를 확정하지 않는다.

| 가설 | 판정 | 범주 | 근거 |
|---|---|---|---|
{hyp_rows}

## 계산상 확인된 사실(이 모델·이 문장에 대한 계산)
- 구현: 점검 {sum(v is True for v in chk.values())}/{len(chk)} 항목 정상 — 입력·변환·점수 선택 구현 오류 발견 안 됨(점검 항목 한정).
- 모델은 R2 에서 증가 방향 확률을 {d_inc:+.4f} 올리고 P(−2)를 {d_m2:+.4f} 낮췄다(겹 0~4 모두 같은 방향). 그러나 R2 에서도 P(−2) {r2['probs']['-2']:.4f} 가 P(+1) {r2['probs']['1']:.4f} 보다 {r2['top1_minus_top2_prob']:.4f} 높아 최대 확률 점수는 −2 로 같았다 — 기지 결과의 기술(사후).
- R2 에서도 P(감소) {r2['p_decrease']:.4f} > P(증가) {r2['p_increase']:.4f} 이다. '점수가 바뀌었어야 한다'는 뜻이 아니다.
- 근거 없음 입력은 {empty_txt} 를 예측 — 절편+후보 사전 기울기만으로 −2 가 되지 않는다(H5 {H[hk['H5']]['verdict']}, 판정 근거: 절편+후보 몫 ≤0). 근거 없음 입력의 학습 분포 여부는 미확인.
- R2 의 1위(−2) 대 2위(+1) 로짓 차 분해: 후보 이름 몫과 근거 문장 몫이 −2 쪽, 절편은 +1 쪽(02 문서 표).
- R2 에만 있고 R1 에 없는 비질병명 특징 {n_r2only}개의 대비 기여 합은 {'증가 쪽' if H[hk['H2']]['verdict'] == 'CONTRADICTED' else '증가 쪽 아님'}(H2 {H[hk['H2']]['verdict']}) — 합으로는 R2 의 새 단어가 감소 쪽으로 작동하지 않았다(개별 표현 'segmental' 은 감소 쪽 작음, 02 문서).

## 합성 문장에서 관찰된 반응(설명 후보, 비배타 — 단일 짝 결과의 일반화 아님)
- 질병명 구절 추가 짝 N1→N2 에서 argmax 가 {n1['argmax']:+d} → {n2['argmax']:+d} 로 바뀌었다. 다른 짝 N3→N4 는 Δ {by['N4']['delta_vs_ref']['inc_minus_dec']:+.4f} 로 거의 변하지 않았다(H3b 기술 보고 — 판정 규칙 없음).
- 핵심 소견 표현 'filling defect' 는 학습 어휘에 없고(엄격 정의), 'thrombus' 로 바꾼 F1 은 출력이 {'R2 와 같았다' if f1_same else 'R2 와 달랐다'}. 'clot' 으로 바꾼 F2 는 R2 와 조금 달랐다.
- 부정 편집 반응은 판정 불확실(H1 {H[hk['H1']]['verdict']}): R1→A1('no' 제거) |Δ| {nd('R1','A1'):.4f}, A3→A1('not' 제거) {nd('A3','A1'):.4f}, A4→R2('no'·'not' 제거) {nd('A4','R2'):.4f} — 짝마다 크게 다르다.
- 어휘 포함률은 ER-REASON 길이 맞춘 기준선 분포 범위 안(H4 {H[hk['H4']]['verdict']}) — '표현 분포가 같다'는 뜻은 아님.

## 아직 확인되지 않은 것
- 질병명 구절이 이 모델에서 감소 쪽으로 기여한 이유(학습 자료의 어떤 구조 때문인지) — 학습 자료 행 단위 분석이 필요해 이번 범위 밖.
- 합성 28문장 밖의 일반화, fold0 외 시연 모델 교체 효과(하지 않음), 임상 타당성.
"""

    docs["05_NEXT_IMPLEMENTATION_PLAN.md"] = head + f"""# 05. 다음 구현 계획(설계만 — 이번에는 코드·모델·웹 변경 없음)

## 가장 먼저 개선할 기술: 출력 표시 — 단일 점수 대신 '버전 간 확률 변화'를 함께 보여주기
- 근거: 모델은 R1→R2 에서 증가 방향 확률을 {d_inc:+.4f} 움직였지만(표면 흔들림 최대 {jit['max']} 보다 큼, 다섯 겹 같은 방향), 최대 확률 점수만 보면 변화가 보이지 않았다. 재학습 없이 표시만 바꾸는 가장 작은 범위다.
- 범위(시연 엔진 `exp/medmap_final_demo/` 의 새 버전으로, 기존 파일 수정은 사용자 승인 후):
  1. `assess.diff()` 에 같은 계보 버전 간 다섯 점수 확률 차와 증가·감소 방향 합 차를 추가(점수 선택 규칙은 그대로 argmax).
  2. 화면 판단 카드에 '이전 버전 대비 증가 방향 확률 Δ' 표시와 '최대 확률 점수는 그대로' 문구.
  3. 표시 기준(예: |Δ| 가 의미·표면 보존 변형 흔들림 최대보다 클 때만 '변화 있음')은 새 실험에서 사전 등록 — 임상 의미 주장 없음.
- 하지 않을 것: 기대 점수·중앙값으로 최종 점수를 바꾸기(의학적으로 더 정확하다는 근거 없음).

## 다음 후보: 모델 입력에서 질병명 중복 신호 다루기(재학습 필요 — 별도 승인)
- 관찰: R2 에서 후보 이름 몫과 근거 문장 몫이 −2 쪽으로 기여, N1→N2 짝에서 질병명 구절 추가로 argmax 변경(단일 짝), 소견 표현 'filling defect' 는 학습 어휘에 없음('segmental' 은 있음).
- 후보 방법(설계만): 근거 문장 안의 후보 질병명 토큰 가림 입력 변형, 소견 표현 사전 연결(의료 개념 정규화). 둘 다 재학습·새 실험 번호·환자 단위 교차검증(EXP-MAI-006 과 같은 겹) 필요.

## 기존 웹 통합 시 고려할 인터페이스(조사만)
- 기존 `medmap-web`(React/Vite)은 개발 서버 proxy 로 `/v1`·`/health` 를 FastAPI(`medmap/api.py`, 127.0.0.1:8000; 라우터 `api_doctor.py`·`api_handoff.py`·`api_stt_stream.py`)에 넘긴다. 클라이언트는 `src/api/client.js`·`doctorClient.js`.
- 시연 엔진은 별도 표준 라이브러리 서버(`exp/medmap_final_demo/src/server.py`, 127.0.0.1:8765, `/api/case`·`/api/replay`·`/api/counterfactual`·`/api/compare`)라 아직 통합돼 있지 않다.
- 통합안: FastAPI 라우터 `/v1/evidence/replay`·`/v1/evidence/counterfactual` 이 `medmap_demo.replay/assess` 를 감싸고, React 의사 화면에 근거 추적 패널을 추가. 노출 정책(도착 기록 메타데이터·사용 근거 문장만)과 MODEL_UNAVAILABLE 처리를 그대로 옮긴다. 별도 작업.

## 효과 검증 방법(개선 후)
1. 단위 테스트: 버전 간 확률 Δ 계산이 assess 출력과 일치, 보류 근거에는 Δ 없음, argmax 규칙 불변.
2. 합성 문장 쌍(이번 28문장 + 새 사전 등록 쌍)에서 '변화 있음' 표시가 의미·표면 보존 변형에서는 꺼지고 R1→R2 같은 내용 변경에서는 켜지는지(사전 등록 기준).
3. 모델 개선(재학습)을 하면: EXP-MAI-006 과 같은 환자 겹에서 정확 일치·MAE 와 이번 문장 세트 반응을 함께 비교(새 실험 번호, rg-gate).

## 독립 검증 상태
RG 사후 검증: {ver_v}{f' (`{ver_f}`)' if ver_f else ''}. 1회차 실행(20261116_01)은 구현 오류로 출력 전 실패 → 2줄 수정 후 20261116_02(logs/FAILURE_LOG.md). 자동 테스트 {n_tests}개(수정 후 재실행 logs/unittest_20261116_02.log), 판정 규칙 변이 검사(logs/mutation_check_rules.log).
"""
    for k, v in docs.items():
        (ROOT / k).write_text(v, encoding="utf-8")
    print("wrote", list(docs))


if __name__ == "__main__":
    main(sys.argv[1])
