"""17절 — 임상 전문가 독립 판정용 로컬 시트 생성(작성 = 양식 준비일 뿐, 전문가 정답 확보 아님).
독립성: 시스템 출력·알고리즘 판정·최종 진단을 시트에 넣지 않는다(판단 당시 확인 가능한 정보만). 평가자별 파일을 따로 만들어 의견 불일치를 보존한다.
의료진 판단이 실제 기록에 없으면 '모의 가설(SIMULATED_HYPOTHESIS)'로 표시.
사용:
  python -I tools/make_expert_sheet.py template                         → docs/EXPERT_SHEET_TEMPLATE.xlsx(빈 양식 + 작성 안내, 환자 자료 없음)
  python -I tools/safe_run.py expert_sheet -- python -I tools/make_expert_sheet.py mimic <N> <평가자수>
                                                                        → local_protected/expert_sheet_rater<k>.xlsx(제한 자료 — 로컬 전용, 세션·ZIP 제외)
     MIMIC-IV DEV2 새 분할(정렬 450번째부터 — 이번 회차 평가에 쓰지 않은 환자), 판단 시점까지 확인된 검사만, 이후 정보·진단 코드 미포함.
"""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

H = Path(__file__).resolve().parents[1]
RATER_COLS = [
    ("R01 판단의 합리성", ["합리적", "부분적으로 합리적", "부적절", "판단 불가"]),
    ("R02 인용 사실이 기록과 일치하는가", ["일치", "일부 일치", "불일치", "인용 없음", "판단 불가"]),
    ("R03 현재 판단 단계에 근거가 충분한가", ["충분", "부족", "판단 불가"]),
    ("R04 부족한 이유(복수 가능: 인용 사실 오류·핵심 조건 미확인·특이성 부족·확정 기준 미충족·배제 근거 부족·상충 관측·시점 불명·지식 부족·기타)", None),
    ("R05 혼동 가능한 대안 질환(자유 기재, 없으면 '없음')", None),
    ("R06 함께 검토할 동반 질환(자유 기재)", None),
    ("R07 필요한 질문·기록 확인(자유 기재, 없으면 '없음')", None),
    ("R08 추가 검사 필요 여부", ["현재 필요", "질문 결과에 따라", "기존·대기 결과 확인만", "불필요", "판단 불가"]),
    ("R09 검사 이름과 필요한 이유", None),
    ("R10 판단 보류가 적절한가(지식·정보 부족)", ["예", "아니오"]),
    ("R11 확신도", ["높음", "보통", "낮음"]),
    ("R12 의견·근거(자유 기재)", None),
]
INFO_COLS = ["사례 ID(해시)", "자료 출처", "판단 종류", "의료진 판단(질환)", "판단 단계", "의료진 제시 이유(기록상)", "판단 시점", "판단 시점까지 확인 가능한 정보"]
GUIDE = ["작성 안내(독립 판정용)",
         "1. 이 시트에는 시스템 출력·알고리즘 판정·최종 진단이 없습니다. 판단 당시 확인 가능한 정보만 보고 판정해 주세요.",
         "2. '판단 종류 = 모의 가설'은 실제 의료진 판단 기록이 없어 연구용으로 세운 가설입니다(실제 의료진 판단 아님).",
         "3. 평가자마다 파일이 따로 있습니다. 다른 평가자와 상의하지 말고 작성해 주세요(의견 불일치를 그대로 보존합니다).",
         "4. 모르는 항목은 '판단 불가'를 고르세요. 빈칸은 '미작성'으로 처리합니다.",
         "5. 이 파일은 제한 환자 자료를 포함할 수 있으므로 허가된 로컬 환경 밖으로 옮기지 마세요."]


def build(rows, out, rater):
    wb = Workbook()
    g = wb.active
    g.title = "안내"
    for i, t in enumerate(GUIDE, 1):
        g.cell(i, 1, t).font = Font(bold=(i == 1), size=12 if i == 1 else 11)
    g.cell(len(GUIDE) + 2, 1, f"평가자 번호: {rater}  ·  평가자 이름·소속은 연구 책임자에게만 따로 제출")
    g.column_dimensions["A"].width = 120
    ws = wb.create_sheet("판정")
    head = INFO_COLS + [c for c, _ in RATER_COLS]
    for j, h in enumerate(head, 1):
        c = ws.cell(1, j, h)
        c.font = Font(bold=True)
        c.alignment = Alignment(wrap_text=True, vertical="top")
        c.fill = PatternFill("solid", fgColor="EEEEEE" if j <= len(INFO_COLS) else "FFF7D6")
        ws.column_dimensions[c.column_letter].width = 40 if j == len(INFO_COLS) else 18
    for i, r in enumerate(rows, 2):
        for j, h in enumerate(INFO_COLS, 1):
            ws.cell(i, j, r.get(h, "")).alignment = Alignment(wrap_text=True, vertical="top")
    for k, (name, opts) in enumerate(RATER_COLS):
        if opts:
            col = ws.cell(1, len(INFO_COLS) + 1 + k).column_letter
            dv = DataValidation(type="list", formula1='"' + ",".join(opts) + '"', allow_blank=True)
            ws.add_data_validation(dv)
            dv.add(f"{col}2:{col}{max(2, len(rows) + 1)}")
    ws.freeze_panes = "C2"
    wb.save(out)


def template():
    rows = [{"사례 ID(해시)": "예시-0001", "자료 출처": "예시(합성)", "판단 종류": "모의 가설(SIMULATED_HYPOTHESIS)", "의료진 판단(질환)": "제2형 당뇨병",
             "판단 단계": "의심", "의료진 제시 이유(기록상)": "없음(기록 없음)", "판단 시점": "T0",
             "판단 시점까지 확인 가능한 정보": "무작위 혈당 250 mg/dL(채취 T-2h, 결과 T-1h)"}]
    out = H / "docs" / "EXPERT_SHEET_TEMPLATE.xlsx"
    build(rows, out, "예시")
    print("template", out)


def mimic(n, raters):
    sys.path.insert(0, str(H / "tools" / "real"))
    import run_mimic as RM
    recs, _st = RM.build_lab_cohort("T2D", 450 + n)
    recs = recs[450:450 + n]
    rows = []
    for r in recs:
        c = r["case"]
        info = "; ".join(f"{o.get('name')} {o.get('value')} {o.get('unit') or ''}(채취 {o.get('observed_at')}, 결과 {o.get('available_at')})" for o in c["observations"])
        rows.append({"사례 ID(해시)": hashlib.sha256(("ES|" + r["cid"]).encode()).hexdigest()[:12], "자료 출처": "MIMIC-IV DEV2(검사 구조화 자료)",
                     "판단 종류": "모의 가설(SIMULATED_HYPOTHESIS) — 실제 의료진 판단 기록 없음", "의료진 판단(질환)": "제2형 당뇨병", "판단 단계": "의심",
                     "의료진 제시 이유(기록상)": "없음(기록 없음)", "판단 시점": c["judgment"]["at"], "판단 시점까지 확인 가능한 정보": info or "확인된 검사 없음"})
    for k in range(1, raters + 1):
        build(rows, H / "local_protected" / f"expert_sheet_rater{k}.xlsx", k)
    print("built", len(rows), "cases ×", raters, "raters")


if __name__ == "__main__":
    if sys.argv[1] == "template":
        template()
    else:
        mimic(int(sys.argv[2]), int(sys.argv[3]))
