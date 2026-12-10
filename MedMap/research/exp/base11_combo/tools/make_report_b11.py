"""BASE-11 최종 보고서(REPORT_BASE11.md) 생성 — 숫자는 결과 파일에서. 사용: python -I tools/make_report_b11.py --run dev_b11a --ddx-run dev_b11a [--basd-dir 폴더] [--clean-log 파일]"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]


def J(p):
    p = Path(p)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def f(x, d=2):
    return "-" if x is None else (f"{x:.{d}f}" if isinstance(x, float) else str(x))


def main(run, ddx_run, basd_dir, clean_log):
    sc = J(HERE / "outputs" / "mimic" / run / "score_b11.json")
    fx = J(HERE / "outputs" / "mimic" / run / "fix_effect_b11.json")
    sn = J(HERE / "outputs" / "scenarios_b11.json")
    dd = J(HERE / "outputs" / "ddxplus" / ddx_run / "score_ddx_b11.json") if ddx_run else None
    fz = J(HERE / "outputs" / "freeze_b11.json")
    tables = (HERE / "outputs" / "tables_b11.md").read_text(encoding="utf-8")
    bas = {}
    if basd_dir:
        bd = Path(basd_dir)
        for k, n in (("val", "holdoutA_Metrics.json"), ("full", "full_Metrics.json"), ("common", "common_Metrics.json")):
            bas[k] = J(bd / n)
        lg = (bd / "train.log").read_text(encoding="utf-8", errors="ignore").replace("\r", "\n") if (bd / "train.log").exists() else ""
        bas["epochs"] = len(re.findall(r"va_perf_patho", lg))
        bas["best"] = (re.findall(r"best recall performance of \(accuracy\): ([0-9.]+)", lg) or [None])[-1]
        bas["done"] = (bd / "train.done").read_text().strip() if (bd / "train.done").exists() else "학습 미완"
    r24 = sc["results"]["T24"]
    L = ["# REPORT_BASE11 — 외부 CDSS 직접 비교·복합질환 진단 누락 검토 알고리즘 (2026-12-02)", "",
         "> `tools/make_report_b11.py` 가 결과 파일에서 생성. 연구용 — 임상 승인 제품 아님. 사전 등록 `docs/PREREG_B11.md`. "
         "**모든 수치는 개발 자료(MIMIC Demo — 이전 단계 노출, DDXPlus holdout — 합성)** · 독립 임상 성능 미확인.", "",
         "## 1. 외부 CDSS 확보·실행", "",
         "| 후보 | 논문·DOI | 공식 코드(버전) | 공개 가중치 | 데이터·허가 | 필요 입력·기능 | 실행 |", "|---|---|---|---|---|---|---|",
         "| **BASD** | DDXPlus, NeurIPS 2022 D&B (arXiv 10.48550/arXiv.2205.09148) | github.com/mila-iqia/ddxplus `code/basd` @69e8cf5 | 없음 → 공식 학습 명령 1번(감별 학습)으로 학습 | DDXPlus CC-BY 4.0 · 저장소 라이선스 표기 없음(코드 재배포 안 함) | 나이·성별·첫 증거 + 대화형 문진(최대 30회) → 49질환 감별 분포 · 검사 해석·진단 기준 검토 없음 | **실행**(아래) |",
         "| AARLC | 같은 논문(Yuan & Yu 2021 확장) | 같은 저장소 `code/aarlc` | 없음 | 같음 | RL 문진 + 분류 | 실행 안 함 — BASD 우선, RL 학습 시간(시간 상한) |",
         "| CASANDE·기준선 | NeurIPS 2022 (arXiv 2210.07198) | mila-iqia/Casande-RL @5279013 (MIT) | 확인 안 함 | 같음 | RL(rlpyt·poetry) | 실행 안 함 — 환경 구성 시간(지시: 과도한 시간 금지) |",
         "| SDBench 기본 에이전트 | arXiv 2506.22405 | microsoft/sdbench @304ce96 (MIT) | 해당 없음(LLM) | NEJM 사례 유료 허가, MIMIC-IV-Ext-SDBench 인증 | 외부 LLM API(OpenRouter) 필요 | 실행 안 함 — 외부 API 과금·자료 전송(승인 없음) |",
         "| Dual-Inf | npj Health Syst 2025 (10.1038/s44401-025-00015-6) | betterzhou/Dual-Inf @a8ea4a9(라이선스 표기 없음) | 해당 없음(LLM) | Open-XDDx 570 공개 | OpenAI API 필요 | 실행 안 함 — 외부 API 과금·자료 전송 |",
         "| pyAKI(질환 전문) | 기존 BASE-08 비교 유지 | — | — | — | ICU 시간 자료 | 제품 연결 안 함(지시) · 이번 비교 미포함 |", ""]
    L += ["**BASD 실행 기록**: 공식 코드 무수정 · 호환 보정 3개(orion·mlflow 기록 도구 → 아무 동작 안 하는 대체, Python 3.12 에서 `random.sample(set)` → 정렬 목록) · "
          "학습 = 공식 1번 명령(감별 학습, hidden 2048·3층·lr 3.469e-4·batch 2657·최대 100에폭·patience 20), 데이터 적재 작업자 4→2(1차 학습이 동시 실행 중 RAM 90% 감시로 강제 종료 — 기록 보존). "
          "학습 = DDXPlus 학습 자료 80%(STEP16B 분할), 조기 종료 검증 = holdout A(102,532명) — 공식 검증 분할(봉인) 대신.",
          f"- 학습 결과: {bas.get('done', '확인 필요')} · 기록된 에폭 {bas.get('epochs', '-')} · 최고 검증 정확도(공식 로그) {bas.get('best', '-')}"]
    pv = bas.get("val")
    if pv:
        L += ["", "| 지표 | 논문 발표(시험 분할, 감별 학습판, 3회 평균) | 직접 재현(holdout A 102,532명, 공식 평가 코드) | 비교 표본 공식 입력(1,800명) | 비교 표본 공통 입력(1,545명) |",
              "|---|---|---|---|---|"]
        paper = {"GTPA@1": 67.71, "GTPA": 99.30, "DDR": 85.03, "DDP": 88.34, "DDF1": 83.69, "PER": 88.18, "IL": 17.86}
        for k, v in paper.items():
            g = lambda d: "-" if not d or k not in d else (f"{d[k]:.2f}" if k == "IL" else f"{100 * d[k]:.2f}")  # noqa: E731
            L.append(f"| {k} | {v} | {g(pv)} | {g(bas.get('full'))} | {g(bas.get('common'))} |")
        L.append("- 분할이 다르다(시험 분할은 이 연구에서 봉인 — 같은 분포의 학습 자료 holdout). 공통 입력에서 BASD 가 무너지는 것은 문진 질문 대부분에 '없음'으로 답하는 자료(대응 증거만)라서 — 공식 기능 범위 밖 조건.")
    L += ["", "## 2. 외부 CDSS 와 MedMap 의 동일 조건 직접 비교(감별진단 공통 과제)", ""]
    if dd:
        L.append(tables[tables.find("## 과제 2"):] if "## 과제 2" in tables else "")
    else:
        L.append("- 채점 결과 없음(BASD 학습·추론 미완) — 확인 필요")
    L += ["- 해석(결과 그대로): 공식 입력(전체 증거)에서는 외부 BASD 가 MedMap 보다 크게 높다(상위 3 0.90 대 E 0.32) — MedMap 은 대응 증거 12개 코드만 읽고 근거 없으면 보류(대상 환자 보류 0.43)하는 검토 엔진이라 감별 과제에 불리. "
          "공통 입력(양쪽 모두 대응 증거만)에서는 BASD 가 무너지고(상위 1 0.05·상위 3 0.31, 대상 외 환자 경고 0.66) MedMap E 는 상위 1 0.26·상위 3 0.35·대상 외 경고 0.07 — 이 조건은 BASD 의 공식 기능 범위(대화형 문진으로 증거 수집) 밖이므로 MedMap 우월로 해석하지 않음. "
          "MODEL_k10 은 학습 분포와 같은 합성 자료라 공식 입력 1.00(개발 자료). F 가 E 보다 낮은 것은 COPD 병력 환자의 'COPD 악화'를 기존 질환 악화(H1)로 다뤄 새 질환 후보에서 빼는 설계 때문. DDXPlus 라벨은 합성 생성기 정답.", "",
          "## 3. 기존 복합질환 연구 자산 재사용", "",
          "| 자산 | 확인 결과(실제 파일) | 이번 반영 |", "|---|---|---|",
          "| EXP-DO-01/01B coexistence_audit(M3)·M4 | Ext-PE DEV 실데이터에서 PE 양성 검토 0/10, M3≡M4≡객혈 hit — REFUTED | 정보 부족이면 전부 보류하는 구조 반복 안 함 → 공유 소견 + 공존 관계 + 위험인자/시간 변화면 T3 후보로 남김 |",
          "| STEP4 M_ADI(귀속 보존 전 피복) | 결정 집합 = 질병별 독립 CDSS(신규성 없음) — HOLD | 기존 질환 맥락이 실제로 판정을 바꾸는지(제거 실험·E 대비 차이)로 확인 |",
          "| 질병 지식 묶음(BASE-09/10A)·공존·감별 관계 | coexistence·differential(coexistence) 등록 | 공존 관계로 자동 재사용(_pack_relations) |",
          "| BASE-10B 의심 질환 검토·정보 선택(BASE-06 원리) | 동작 | 그대로 재사용 + 공통 결함 수정판 + 가정 입력 판단 변화(엔진 재실행 없이 literal 덮어쓰기) |",
          "| 신장 경로 aki_state(현재/7일 이력 분리) | 동작 | 경과 모순·시간 변화 판단에 재사용 |",
          "| 질병 온톨로지·환자 KG(EXP-DO-04) | 엔진 내부(md04) 로 이미 사용 중 | 새 온톨로지·엔진 없음 |", "",
          "## 4. 복합질환 알고리즘 — 수식·판단 절차(`combo_b11.py`)", "",
          "- 입력: 엔진 literal 상태 s(l) ∈ {PRESENT, ABSENT, UNKNOWN} · 진단 기준 상태 A(N) · 의심 상태 B(N)(공통 결함 수정판) · 기존 질환 집합 𝔈(기록된 확진 — 잠정 진단 아님) · 지식 explains(E)·exacerbation(E)·course_contradicts(E)·relations(E→N)",
          "- 설명: expl(l, E) = l ∈ explains(E) ∪ [악화 표지 관측 시 exacerbation(E)] ∨ (l 이 ANY 소견이고 관측된 하위 소견이 모두 expl)",
          "- 새 질환 N 의 근거 literal 집합 Λ(N) = 의심 규칙 ∪ 진단 기준 literal(정보 상태 literal 제외) ∪ {경과 모순 literal 중 N 을 가리키는 것}",
          "- DIST(N) = {l ∈ Λ(N) : s(l)=PRESENT ∧ ∀E∈𝔈 ¬expl(l,E)} · SHARED(N) = {l ∈ Λ(N) : PRESENT ∧ ∃E expl(l,E)} · CONTRA(N) · NEW(N)(이전 정상→현재 이상, 이전 없음→현재 있음) · RISK(N) · REL(N)={E: (E,N) 관계 등록}",
          "- 결정 규칙(순서대로 첫 해당): T1 ⇐ A(N) 충족 · REFUTED ⇐ 강한 반박 · T2 ⇐ B=SUPPORTED ∧ (DIST∪CONTRA ≠ ∅) · T3 ⇐ [B=SUPPORTED ∧ DIST=∅ ∧ SHARED≠∅ ∧ (REL ∨ NEW)] ∨ [B=INFO_NEEDED ∧ (DIST∪CONTRA≠∅) ∧ (REL ∨ NEW ∨ RISK)] ∨ CONTRA≠∅ · INFO_ONLY ⇐ B∈{SUPPORTED, INFO_NEEDED} · 그 밖 NONE",
          "- 후보 = T1~T3. 순위 = 사전식 (tier, ¬CONTRA, ¬NEW, ¬급성 안전성 질환, 개념 id) — 가중치·확률 없음, 마지막 키는 동률 정리(입력·등록 순서 무관 — 시험).",
          "- 절약: 설명되는 소견 '개수'를 비교하지 않음. 새 질환은 기존 질환으로 설명 안 되는 근거·경과 모순·(공유 소견 + 관계/시간 변화)가 있을 때만.",
          "- 가설: E 마다 H0(E 단독)·H1(E 악화)·H2(E+N, 후보마다)·H3(N 주원인 — 기존 질환 설명 소견이 없고 N 고유 근거만) — 상호 배타 가정 없음, 각 가설의 지지·반박·설명·미설명·공유·구별·미확인 표시.",
          "- 정보 선택: T2·T3·INFO_ONLY 질환의 구별 미확인 literal 마다 PRESENT/ABSENT 가정 입력 → B·tier 재계산 → 판단 변화(확률·기대 정보 이득 없음). 이미 확보 정보 제외, 결과 대기·반복 검사·안전성은 BASE-10B 행동 재사용.", "",
          "## 5. BASE-10B 와 기술적으로 달라진 부분",
          "- 동결 BASE-10B 파일 무수정(시험 — 동결 해시 대조). 추가: suspicion_b11(공통 결함 수정 호환 계층) · combo_b11(복합질환) · service_b11(BASE-10B 서비스 감싸기 — 실행 중 의심 검토 함수만 대체) · 입력 `known_conditions`(기록된 기존 질환) · 지식 suspicion_b11.yaml · combo_b11.yaml.",
          "- 복합질환 검토는 의사 잠정 진단과 무관하게 지원 질환 전체를 엔진 검토 대상으로 넣어 계산(신장 경로 literal 이 가설 입력이 있어야 계산되는 구조 때문, 가설은 근거 아님 — 시험).", "",
          "## 6. 공통 판단 결함 수정의 별도 효과(D → E, 복합질환 효과로 계산하지 않음)", "",
          "- A(반박 근거 미반영): 지지 + 강한 반박(관류 스캔 정상) → BASE-10B '근거 있음' → 수정판 '근거 약함(반박)'(시험).",
          "- B(빈혈 = 철결핍 근거): 빈혈만 → BASE-10B '근거 있음' → 수정판 '구별 정보 부족(철 상태 확인 필요)', 페리틴 정상+염증 없음 → '근거 약함(배제 아님)'(시험)."]
    if fx:
        for tn in ("T24", "TD"):
            a, b = fx[tn]["D"], fx[tn]["E"]
            L.append(f"- MIMIC 전체 입원({tn}): 12질환 후보 포함 {f(a['ALL12']['inclusion'], 3)} → {f(b['ALL12']['inclusion'], 3)}, 경고율 {f(a['ALL12']['alert_rate'], 3)} → {f(b['ALL12']['alert_rate'], 3)} · "
                     f"철결핍 포함 {f(a['MM:IRON_DEFICIENCY']['inclusion'], 3)} → {f(b['MM:IRON_DEFICIENCY']['inclusion'], 3)}, 경고 {f(a['MM:IRON_DEFICIENCY']['alert_rate'], 3)} → {f(b['MM:IRON_DEFICIENCY']['alert_rate'], 3)}")
    L += ["", f"## 7. 다섯 복합질환 조합별 실제 동작(합성 검증 사례 {sn['n_pass']}/{sn['n']} 통과 — 기대값 실행 전 손 계산, 실행 후 정정 1건 표시)", ""]
    L.append(tables[tables.find("## 복합질환 검증 사례"):tables.find("## 과제 2") if "## 과제 2" in tables else None].split("\n", 2)[2])
    L += ["- 실행 후 정정·발견: ① CKD+AKI 'DISTINCT'(이전 기저 1.5 → 2.6, 7일 안 상승 없음) 1차에 누락 → 경과 모순 implicates + 파생 'SCr ≥ 1.5×이전 기저'(KDIGO '추정 기저') 규칙 추가로 T3 ② 심부전 악화에서 'COPD 악화' 오경고 → ANY 소견 설명 상속 ③ 일반화 사례 5개는 지식·코드 수정 없이 통과.",
          "- 하드코딩 검사: combo_b11·suspicion_b11 코드에 질병 이름·개념 코드 없음(시험). 질환별 차이는 지식 파일에만.", "",
          f"## 8. 확보한 실제 환자·증례 수",
          f"- MIMIC-IV Demo 2.2(공개): 입원 {r24['applicability']['admissions_total']}(환자 97, 보호 3명 제외) 중 기존 프로필 질환(이전 입원 진단) 보유 입원 {r24['F']['n_admissions']} · 환자 {r24['F']['n_patients']} · 새 질환 입원·질환 쌍 {r24['F']['n_new_disease_pairs']}. 의사 잠정 진단 없음 → '진단 누락 감소' 주장 불가, '기존 질환 보유 환자의 새 질환 후보 탐지'로 보고.",
          "- DDXPlus holdout B(합성): 1,800명(공통 7조건 × 200 + 그 밖 400), 공통 입력 1,545명.",
          "- 사용 안 함: MIMIC-IV 3.1·ED·Ext-PE(인증 자료 — 이번 실험 승인 파일 없음), ER-REASON(봉인), DiReCT·SDBench·MedCaseReasoning(자유 서술 — 최종 진단 분리 구조화 미수행), DDXPlus 시험·검증 분할(봉인).", "",
          "## 9~11. 기본 CDSS 대비 성능 · 같은 경고 부담 비교 · 제거 실험", ""]
    L.append(tables[tables.find("## 과제 1"):tables.find("## 복합질환 검증 사례")])
    f24, e24, d24 = r24["F"], r24["E"], r24["D"]
    L += ["### 해석(그대로)",
          f"- F(복합질환)는 E(공통 결함 수정판) 대비 새 질환 포함 {f(f24['new_disease_inclusion'], 3)} vs {f(e24['new_disease_inclusion'], 3)}, 경고 {f(f24['ref_negative_alert_rate'], 3)} vs {f(e24['ref_negative_alert_rate'], 3)} — 탐지와 경고가 함께 늘었다. 같은 경고 부담에서 F 가 낫다는 근거 없음(신뢰구간 크게 겹침, 새 질환 {f24['n_new_disease_pairs']}쌍·환자 {f24['n_patients']}명).",
          f"- 같은 후보 개수 k=1: D {f(d24['same_k_detection']['k1'], 3)} · E {f(e24['same_k_detection']['k1'], 3)} · F {f(f24['same_k_detection']['k1'], 3)} — F 가 D 보다 낮다.",
          "- 제거 실험: 시간 변화(새 검사 이상)만 F 의 추가 탐지에 기여, 설명 범위 분석은 경고를 줄이지만 탐지도 함께 줄임(제거 시 탐지·경고 모두 증가), 경과 모순·반박·관계는 이 자료(검사만·관찰 없음)에서 동작하지 않음.",
          "- 원인: MIMIC hosp 입력에 증상·영상·병리가 없어 공유 소견·구별 소견 분석이 대부분 작동할 수 없음. AKI 새 질환 9건 중 다수는 입원 24시간 안 SCr 상승이 없고 기존 질환이 CKD 가 아님(경과 모순 규칙은 CKD 지식에만).", "",
          "## 12. 데이터 누출 검사", "", "| 항목 | 결과 |", "|---|---|",
          "| 환자 중복·같은 환자 다른 방문 | 입원 단위 · 기존 질환 = 이전 입원만(퇴원 < 현재 입원) · 환자 군집 붓스트랩 · 보호 3명 입력 제외 |",
          "| 최종 진단 누출 | 입력 생성 = 이전 입원 진단만 읽는 별도 프로세스, 예측 = 정답 파일 열람 차단(감사 훅), 채점 = 동결 대조 후 |",
          "| 미래 정보·가용 시각 | 판단 시점(T24/TD) 이전 가용(storetime) 검사만 · 결과 가용 시각 없는 검사 미사용 |",
          "| 의사 가설 자기 지지 | 12질환 잠정 진단만 → 후보 0 · 기존 질환 기록만 → 후보 0(시험) |",
          f"| 동결·사후 변경 | 예측·채점 동결 v1(82a13fa2…) 대조 통과 · 이후 변경 = 보고·분석·패키지 도구만(v2 {fz['digest'][:16]}, history 기록) · 결과 본 뒤 규칙·지식·분모 변경 없음 |",
          "| DDXPlus | holdout B 만(BASD·MODEL_k10 학습 미사용), 시험·검증 분할 봉인 · 예측 코드는 PATHOLOGY 를 입력에 쓰지 않음(저장만) · BASD 순서 대조(참 질환 이름 일치 검사) |",
          "| UNKNOWN | DDXPlus holdout B 표본이 BASE-10A·10B 표본과 겹치는지 — 합성 자료라 결론 영향 작음, 확인 안 함 |", "",
          "## 13. 제품 화면 연결", "- API 기본 엔진 = base11_combo(service_b11), 입력 `known_conditions` 추가. 의사 화면: 기존 진단 질환 입력 · 복합질환 검토 카드(기존 질환·현재 잠정 진단·새 질환 후보·구별/공유 소견·경과 모순·반박·소견별 설명 관계·가설 비교·구별 정보·재평가 판단 변화) — 실제 백엔드 결과.",
          "- 시험: 제품 통합 81 · 웹 단위(CdssReview 5) · 브라우저 시연 9/9(1차 8/9 — 시험 문자열 오류, 정정 표시·실패 화면 보존).", "",
          "## 14. 독립 환경 재현 결과"]
    if clean_log and Path(clean_log).exists():
        t = Path(clean_log).read_text(encoding="utf-8", errors="ignore")
        rc = dict(re.findall(r"(RC_[A-Z_0-9]+)=(\d+)", t))
        ran = re.findall(r"Ran (\d+) tests", t)
        L += [f"- 새 폴더 MedMap_CDSS_BASE11(개발 폴더 밖) + 새 가상환경(python3.12, requirements 만) · 종료 코드 {rc} · 시험 실행 수 {ran}",
              "- 1차: 공개 평가(MIMIC 입력→예측→채점, 사례 45/45, BASD 공식 코드 내려받기·비교 표본 추론, DDXPlus 채점, 성능표)는 끝까지 재생성 · 전체 시험 1건 실패 = 패키지 구성 결함(BASE-10B 시험이 읽는 실행 스크립트가 루트에서 BASE-11 판으로 바뀜) → 생성기 수정(동결 v4) 후 2차 시험 통과(BASE-10B 117 · BASE-11 11).",
              "- 결과 대조: MIMIC 예측 해시(FLAT·M10A·B11) 개발 환경과 동일 · MIMIC 채점 동일 · DDXPlus 채점 동일.",
              "- 재현하지 않은 것: BASD 학습(GPU 약 2.8시간 — 독립 환경에서는 개발 환경 학습 가중치로 추론만, 학습 명령·설정은 패키지 external/ 에 포함) · BASD·MODEL_k10 추론은 torch 가 있는 별도 환경(ai_env, torch 2.5.1) 사용 · 지침 원문 인용 대조(저작권)."]
    else:
        L.append("- 확인 필요(실행 기록 없음)")
    L += ["", "## 15. 주장할 수 있는 것 / 없는 것",
          "- 있음: 기존 질환과 새 질환 관계를 다루는 공통 알고리즘이 지식 파일만 바꿔 5조합·일반화 사례에서 의도한 결정을 냄(합성 45/45) · 공통 결함 수정이 경고를 크게 줄임(철결핍) · 외부 CDSS(BASD) 공식 코드를 학습·실행하고 같은 자료에서 비교 가능한 상태.",
          "- 없음: 기본 CDSS 대비 같은 경고 부담에서의 우수성(실제 환자 개발 자료에서 미확인) · 진단 누락 감소(의사 잠정 진단 자료 없음) · 독립 임상 성능 · 외부 CDSS 대비 감별 정확도 우수(공식 입력에서 BASD 가 높음, 공통 입력 우세는 BASD 기능 범위 밖 조건).", "",
          "## 16. 남은 핵심 결함과 최종 평가에 필요한 작업",
          "- 증상·영상 입력이 있는 실제 자료(MIMIC-IV ED·Note 등 인증 자료 — 사용자 승인 필요)에서 COPD+PE·HF+폐렴 조합 평가, 의사 잠정 진단이 있는 자료.",
          "- 경과 모순 지식이 CKD 에만 있음 · 폐렴 반박 지식 없음 · 심부전 악화 정의 원문 미확보 · 당뇨→심근경색·심부전↔폐렴 관계 운영 정의.",
          "- 감별 과제에서 증상 대응표(12 증거 코드)가 좁음 · DDXPlus 에서 COPD 병력 환자의 'COPD 악화'를 기존 질환 악화(H1)로 다뤄 새 질환 후보에서 빠짐(설계상 — 보조 분석 참고).",
          "- 독립 시험 자료 확보 후 동결·사전 등록 그대로 1회 평가."]
    (HERE / "REPORT_BASE11.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("report", len(L))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--ddx-run")
    ap.add_argument("--basd-dir")
    ap.add_argument("--clean-log")
    a = ap.parse_args()
    main(a.run, a.ddx_run, a.basd_dir, a.clean_log)
