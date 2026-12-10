"""85회차 전문가 판정 시트(지시 16절) — 연구 목표 15개 판정 항목. 84회차 시트(local_protected/expert_sheet_rater*.xlsx)는 보존(삭제·수정 안 함).
독립성: 시스템 출력·알고리즘 판정·최종 진단·판단 이후 정보를 넣지 않는다. 평가자별 파일(불일치 보존). 모르면 '판단 불가'.
사례 출처(시트에 종류 표시):
  ER   = ER-REASON sct_test 의 사후 전문가 감별 질환·근거(진료 당시 판단 아님) + 판단 전 기록 항목(주호소·현병력·과거력·분류 활력·진찰). 최종 진단·ED 경과·의사결정 기록 제외.
  MIMIC= MIMIC-IV-Ext-PE CTPA 시행 시점(간접 가설: PE 의심) + 그 시점까지 결과가 확인된 검사.
  SYN  = 실제 자료로 만들 수 없는 유형의 합성 사례(연구용 — 실제 환자 아님).
사용:
  python -I eval85/make_expert_sheet85.py template              → docs/EXPERT_SHEET85_TEMPLATE.xlsx(환자 자료 없음)
  python -I tools/safe_run.py sheet85 -- python -I eval85/make_expert_sheet85.py build <평가자수>
                                                                → local_protected/expert_sheet85_rater<k>.xlsx(제한 자료 — 세션·ZIP 제외)"""
import hashlib
import json
import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

H = Path(__file__).resolve().parents[1]
RATER_COLS = [
    ("J01 의료진 인용 사실이 기록과 일치하는가", ["일치", "일부 일치", "불일치", "인용 없음", "판단 불가"]),
    ("J02 인용 근거가 이 질환과 의료적으로 관련 있는가", ["직접 진단 근거", "의심 계기(비특이)", "위험인자", "관련 없음", "판단을 약화함", "판단 불가"]),
    ("J03 판단 단계(의심·확정·배제)가 적절한가", ["적절", "단계가 너무 앞섬", "단계가 너무 뒤짐", "판단 불가"]),
    ("J04 판단이 타당한가", ["타당", "부분 타당", "부적절", "판단 불가"]),
    ("J05 타당하거나 부족한 이유(자유 기재)", None),
    ("J06 실제로 부족한 근거(자유 기재, 없으면 '없음')", None),
    ("J07 판단과 상충하는 관측(자유 기재, 없으면 '없음')", None),
    ("J08 적절한 대안 질환 / 동반 질환(자유 기재 — '대안:' '동반:' 구분)", None),
    ("J09 각 대안과의 구별 근거(자유 기재 — 구별 불가면 '공통 소견뿐')", None),
    ("J10 필요한 질문·기록 확인(자유 기재, 없으면 '없음')", None),
    ("J11 질문이 필요한 이유(자유 기재)", None),
    ("J12 필요한 검사(자유 기재, 없으면 '없음')", None),
    ("J13 검사가 필요한 이유(자유 기재)", None),
    ("J14 검사 적용 조건·주의사항·한계(자유 기재)", None),
    ("J15 추가 검사가 불필요한가", ["불필요", "필요", "기존·대기 결과 확인만", "판단 불가"]),
    ("확신도", ["높음", "보통", "낮음"]),
]
INFO_COLS = ["사례 ID(해시)", "사례 종류", "의료진 판단(질환)", "판단 단계", "의료진 제시 이유", "판단 당시 환자 정보", "주의"]
GUIDE = ["작성 안내(독립 판정용) — 85회차",
         "1. 시스템 출력·알고리즘 판정·최종 진단·판단 이후 정보는 없습니다. 판단 당시 확인 가능한 정보만 보고 판정해 주세요.",
         "2. 사례 종류: ER = ER-REASON 사후 전문가 감별(실제 진료 당시 판단 아님) · MIMIC = 검사 시행으로 추정한 간접 가설(판단 이유 없음) · SYN = 연구용 합성 사례(실제 환자 아님).",
         "3. 평가자마다 파일이 따로 있습니다. 상의하지 말고 작성해 주세요(의견 불일치를 보존합니다).",
         "4. 모르는 항목은 '판단 불가'. 빈칸 = 미작성(정답으로 쓰지 않음).",
         "5. 제한 자료(ER·MIMIC)는 이 컴퓨터 밖으로 옮기지 마세요."]


def build_wb(rows, out, rater):
    wb = Workbook()
    g = wb.active
    g.title = "안내"
    for i, t in enumerate(GUIDE, 1):
        g.cell(i, 1, t).font = Font(bold=(i == 1))
    g.column_dimensions["A"].width = 150
    ws = wb.create_sheet("판정")
    head = INFO_COLS + [c for c, _ in RATER_COLS]
    for j, h in enumerate(head, 1):
        c = ws.cell(1, j, h)
        c.font = Font(bold=True)
        c.alignment = Alignment(wrap_text=True, vertical="top")
        c.fill = PatternFill("solid", fgColor="EEEEF4" if j <= len(INFO_COLS) else "F7F2E6")
    for i, r in enumerate(rows, 2):
        for j, v in enumerate([r.get(k, "") for k in INFO_COLS], 1):
            ws.cell(i, j, v).alignment = Alignment(wrap_text=True, vertical="top")
    for j, (_c, opts) in enumerate(RATER_COLS, len(INFO_COLS) + 1):
        if opts:
            dv = DataValidation(type="list", formula1='"' + ",".join(opts) + '"', allow_blank=True)
            ws.add_data_validation(dv)
            col = ws.cell(1, j).column_letter
            dv.add(f"{col}2:{col}{max(2, len(rows) + 1)}")
    for j in range(1, len(head) + 1):
        ws.column_dimensions[ws.cell(1, j).column_letter].width = 26 if j > len(INFO_COLS) else (60 if j == 6 else 18)
    ws.freeze_panes = "C2"
    m = wb.create_sheet("평가자")
    m["A1"], m["B1"] = "평가자 번호", rater
    m["A2"], m["B2"] = "작성일", ""
    wb.save(out)


def template():
    out = H / "docs" / "EXPERT_SHEET85_TEMPLATE.xlsx"
    build_wb([{"사례 ID(해시)": "(예시 칸 — 환자 자료 없음)", "사례 종류": "ER / MIMIC / SYN"}], out, "-")
    print("template", out)


def syn_rows():
    """지시 16절 유형 중 실제 자료로 채울 수 없는 것 — 합성(연구용)."""
    S = [("비특이 소견만으로 확정", "폐색전증", "확정", "흉통", "흉통(오늘 시작). 다른 정보 없음."),
         ("기존 질환 + 새 질환 검토", "제2형 당뇨병", "확정", "당화혈색소 7.0%, 공복 혈당 130 mg/dL", "당화혈색소 7.0%, 공복 혈당 130 mg/dL, 페리틴 20 ug/L(참고 30–400)."),
         ("질문으로 해소 가능", "제2형 당뇨병", "의심", "무작위 혈당 250 mg/dL", "무작위 혈당 250 mg/dL. 증상 문진 기록 없음."),
         ("기존 결과 확인만 필요", "제2형 당뇨병", "의심", "당화혈색소", "당화혈색소 채취됨·결과 대기 중."),
         ("검사 적용 조건·주의 확인", "제2형 당뇨병", "의심", "혈당 250 mg/dL", "무작위 혈당 250 mg/dL, 겸상적혈구 형질(헤모글로빈 변이) 기록."),
         ("추가 질문·검사 불필요", "제2형 당뇨병", "확정", "당화혈색소 7.0%, 공복 혈당 130 mg/dL", "당화혈색소 7.0%, 공복 혈당 130 mg/dL."),
         ("인용 사실 상충", "제2형 당뇨병", "확정", "공복 혈당 140 mg/dL", "공복 혈당 130 mg/dL(기록), 당화혈색소 7.0%."),
         ("여러 질환 혼동", "심부전", "의심", "호흡곤란", "호흡곤란 악화(평소보다 증가). 다른 정보 없음.")]
    return [{"사례 ID(해시)": "S" + hashlib.sha256(t.encode()).hexdigest()[:10], "사례 종류": f"SYN(합성) — {t}", "의료진 판단(질환)": d, "판단 단계": st,
             "의료진 제시 이유": rs, "판단 당시 환자 정보": info, "주의": "합성 사례(실제 환자 아님)"} for t, d, st, rs, info in S]


def er_rows(n):
    import polars as pl
    D = Path.home() / "medmap_ext_data/er-reason-1.1.0"
    st = pl.read_csv(D / "sct_test.csv", infer_schema_length=0)
    mapped = {json.loads(l)["enc"] for l in (H / "local_protected" / "er_reason85_rows.jsonl").open() if json.loads(l)["dz"]}
    rows = []
    for r in sorted(st.iter_rows(named=True), key=lambda r: hashlib.sha256(str(r["encounterkey"]).encode()).hexdigest()):
        if r["encounterkey"] not in mapped:
            continue
        info = "\n".join(f"[{k}] {r.get(k) or ''}" for k in ("chief_complaint", "history_present_illness", "past_medical_history", "triage_vitals", "physical_exam"))
        difs = [(r.get(f"differential_{i}"), r.get(f"evidence_{i}")) for i in range(1, 6) if r.get(f"differential_{i}")]
        if not difs:
            continue
        d, e = difs[0]
        rows.append({"사례 ID(해시)": "E" + hashlib.sha256(str(r["encounterkey"]).encode()).hexdigest()[:10], "사례 종류": "ER(사후 전문가 감별 — 진료 당시 판단 아님)",
                     "의료진 판단(질환)": d, "판단 단계": "의심(감별 후보)", "의료진 제시 이유": e or "", "판단 당시 환자 정보": info,
                     "주의": "최종 진단·ED 경과·의사결정 기록 제외"})
        if len(rows) >= n:
            break
    return rows


def mimic_rows(n):
    sys.path[:0] = [str(H / "eval85" / "real"), str(H / "tools"), str(H / "tools" / "real")]
    import mimic_tracks85 as MT
    rows = []
    for c in MT.build(n):
        obs = c["case"]["observations"]
        info = "; ".join(f"{o.get('b09_test') or o.get('b09_code')}={o.get('value')}{(' ' + o['unit']) if o.get('unit') else ''}(결과 확인 {o.get('available_at')})" for o in obs) or "판단 시점까지 확인된 해당 검사 없음"
        rows.append({"사례 ID(해시)": "M" + c["cid"][:10], "사례 종류": "MIMIC(간접 가설 — CTPA 시행으로 추정한 PE 의심, 판단 이유 없음)", "의료진 판단(질환)": "폐색전증",
                     "판단 단계": "의심", "의료진 제시 이유": "(기록 없음)", "판단 당시 환자 정보": f"판단 시점 {c['case']['judgment']['at']} · " + info,
                     "주의": "CTPA 결과·퇴원 진단 미포함 · 트로포닌 T(기존 방식)는 지식 범위 밖이라 표시 안 함"})
    return rows


def main():
    if sys.argv[1] == "template":
        template()
        return
    k = int(sys.argv[2])
    rows = er_rows(10) + mimic_rows(10) + syn_rows()
    for r in range(1, k + 1):
        build_wb(rows, H / "local_protected" / f"expert_sheet85_rater{r}.xlsx", r)
    cnt = {}
    for x in rows:
        t = x["사례 종류"].split("(")[0]
        cnt[t] = cnt.get(t, 0) + 1
    (H / "outputs" / "expert_sheet85_summary.json").write_text(json.dumps({"n_cases": len(rows), "by_source": cnt, "raters": k,
                                                                       "rater_items": [c for c, _ in RATER_COLS], "answers_received": 0}, ensure_ascii=False, indent=1))
    print("done")


if __name__ == "__main__":
    main()
