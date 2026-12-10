"""합성 사례 A~J 실행 → 출력 파일(outputs/cases_b03_results.json, docs/CASES_B03.md — 표·본문 숫자는 결과 JSON 에서 생성).
지식↔규칙 대응표(outputs/KNOWLEDGE_RULE_MAP.csv)와 원문 대조표(docs/GUIDELINE_CROSSWALK.md, outputs/quote_verification.json)도 생성."""
from __future__ import annotations

import csv
import json
import os
import sys
from datetime import timedelta
from pathlib import Path

os.environ["MEDMAP_UNITTEST_NEVER_REALDATA"] = "1"
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import b03paths  # noqa: E402,F401
import cases_b03 as C  # noqa: E402
import engine_b03 as E  # noqa: E402
import kmod_v2 as KM  # noqa: E402
import verify_quotes as VQ  # noqa: E402

PK, ENC = "synCase", "enc:synCase"


def main():
    cx = E.context()
    res = {}
    for key, case in C.CASES.items():
        evs, labs, ws = C.build(case, PK, ENC)
        for off in case["T"]:
            T = C.T0 - timedelta(hours=off)
            r = E.run(cx, patient_key=PK, T=T, evidences=evs, lab_events=labs, working_diagnoses=ws, demographics=case["demo"], encounter_key=ENC)
            a = r["assessment"]
            a["source_event_inputs"] = [{"evidence_id": e.evidence_id, "concept": e.concept_id, "value": e.numeric_value, "unit": e.measurement_unit,
                                         "observed_at": e.observed_at.isoformat() if e.observed_at else None,
                                         "available_at": e.available_at.isoformat() if e.available_at else None,
                                         "permitted_use_after_merge": next((k.permitted_use.value for k in MG_kept(r, e.evidence_id)), None)} for e in evs]
            a["engine_decisions"] = r["decisions"]
            a["merge"] = {k: v for k, v in r["merge_report"].items() if k in ("merged_duplicates", "same_event_divergent", "corrections")}
            a["lab_audit"] = r["lab_audit"]
            res[f"{key}@T{'+' if off <= 0 else '-'}{abs(off)}h"] = {"title": case["title"], **a}
    (HERE / "outputs" / "cases_b03_results.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    write_md(res)
    rows = KM.knowledge_rows()
    with open(HERE / "outputs" / "KNOWLEDGE_RULE_MAP.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    q = VQ.verify()
    (HERE / "outputs" / "quote_verification.json").write_text(json.dumps(q, ensure_ascii=False, indent=1), encoding="utf-8")
    write_crosswalk(rows, q)
    print(len(res), "case-timepoints;", len(rows), "knowledge rows; quotes", q["status"], q["n_quotes"])


def MG_kept(r, eid):
    return []      # 병합 후 상태는 merge_report·lab_audit 에 있음(근거 객체는 결과에 넣지 않음)


def _fmt_crit(a):
    return "; ".join(f"{v['label']}={v['status']}" for v in a["criteria_applied"].values())


def write_md(res):
    L = ["# BASE-03 합성 사례 A~J 실행 결과(자동 생성 — outputs/cases_b03_results.json)", "",
         "합성 입력만. 자체 검증(독립 검증 아님). 의사 잠정 진단은 검토 대상 가설로만 들어가며 진단 근거로 쓰이지 않는다.", ""]
    L += ["| 사례@시점 | 의사 가설(엔진 반영) | AKI 판정 | AKI 최소 단계 | 더 높을 수 있음(미확인) | CKD 판정 | G·A 범주 | 엔진 결정(aki_b03/ckd04a) |", "|---|---|---|---|---|---|---|---|"]
    for k, a in res.items():
        hy = ", ".join(f"{h['id']} {h['label']} {h['action']}({'반영' if h['in_engine_at_T'] else ('미반영:' + ','.join(s[1] for s in h['skipped'])) if h['skipped'] else '미반영'})" for h in a["physician_hypotheses"])
        ak, ck = a["diseases"]["MM:AKI"], a["diseases"]["MM:CKD"]
        L.append(f"| {k} | {hy} | {ak['assessment']} | {ak['severity']['stage_at_least']} | {len(ak['severity']['may_be_higher_due_to_unknown'])}개 기준 | "
                 f"{ck['assessment']} | {'/'.join(ck['gfr_category']) or '-'} · {'/'.join(ck['albuminuria_category']) or '-'} | "
                 f"{a['engine_decisions'].get('aki_b03')}/{a['engine_decisions'].get('ckd04a')} |")
    for k, a in res.items():
        ak, ck = a["diseases"]["MM:AKI"], a["diseases"]["MM:CKD"]
        L += ["", f"## {k} — {a['title']}", "",
              f"- 의사 잠정 진단: " + ("; ".join(f"{h['label']} → {h['concept']} ({h['action']}, 입력 {h['asserted_at']}, T 반영={h['in_engine_at_T']})" for h in a["physician_hypotheses"]) or "없음"),
              f"- 적용 기준(AKI): {_fmt_crit(ak)}",
              f"- 지지 근거: " + ("; ".join(f"{s['criterion']}({s['why']}, 원본 {','.join(s['source_events'])})" for s in ak["supporting"]) or "없음"),
              f"- 기준 미충족(관측): " + ("; ".join(f"{s['criterion']}({s['why']})" for s in ak["not_met_observed"]) or "없음"),
              f"- 미확인: " + ("; ".join(ak["unknown"]) or "없음"),
              f"- 중증도: 최소 {ak['severity']['stage_at_least']}단계, 미확인으로 더 높을 수 있는 기준: {', '.join(ak['severity']['may_be_higher_due_to_unknown']) or '없음'}",
              f"- 위험 맥락(진단 근거 아님): {', '.join(ak['risk_context']) or '없음'}",
              f"- 다른 검토 질환: {', '.join(ak['other_conditions_to_review'] + ck['other_conditions_to_review']) or '없음'}",
              f"- 추가 확인(AKI): {', '.join(ak['further_info']) or '없음'}",
              f"- CKD: {ck['assessment']} — 적용 기준 {_fmt_crit(ck)}; G {ck['gfr_category'] or '-'} A {ck['albuminuria_category'] or '-'}; 보류 {ck['staging_withheld'] or '없음'}; 미확인 {ck['unknown'] or '없음'}; 추가 확인 {ck['further_info'] or '없음'}",
              f"- 안전성 권고: {', '.join(a['safety']['actions']) or '없음'}",
              f"- 적용 규칙 출처: " + "; ".join(f"{s['rule']}={s['source_id']} {s['location']}" for s in ak["rule_sources"] + ck["rule_sources"] + a["safety"]["rule_sources"]),
              f"- 기저치 사용: {json.dumps(a['baseline_used'], ensure_ascii=False) if a['baseline_used'] else '없음'}",
              f"- 해석 문제: {a['interp_issues'] or '없음'}",
              f"- 병합·정정: {json.dumps(a['merge'], ensure_ascii=False)} / 검사 사건 경로 {json.dumps(a['lab_audit'], ensure_ascii=False)}"]
    (HERE / "docs" / "CASES_B03.md").write_text("\n".join(L) + "\n", encoding="utf-8")


def write_crosswalk(rows, q):
    src = KM.sources()
    qs = {r["knowledge_id"]: r for r in q.get("rows", [])}
    L = ["# 공식 지침 원문 대조표(BASE-03, 자동 생성)", "",
         "원문: 로컬 PDF(ZIP 제외) — 인용은 PyMuPDF 추출 텍스트와 정규식 대조(verify_quotes.py). 발행 상태는 2026-11-29 KDIGO 공식 페이지 재확인(sources_b03.yaml).", "",
         "| 출처 | 문서 | 버전 | 발행 상태 | 실행 규칙 근거 사용 |", "|---|---|---|---|---|"]
    for sid in ("KDIGO-AKI-2012", "KDIGO-CKD-2024", "NKF-CKDEPI-2021", "KDIGO-AKI-AKD-2027-DRAFT", "KDIGO-CKD-2027-FU-DRAFT", "B03-OPDEF"):
        s = src[sid]
        L.append(f"| {sid} | {s['title']} | {s['version']} | {s['publication_status']} | {'예' if s['publication_status'] == 'FINAL' else '아니오'} |")
    L += ["", "| 지식 id | 모듈 | 종류 | 관계 | 출처·위치 | 원문 인용 | 인용 대조 | 실행 상태 | 규칙 | 필요 정보·제한 |", "|---|---|---|---|---|---|---|---|---|---|"]
    d = KM.doc()
    req = {it["id"]: it.get("required_inputs", []) for m in d["modules"] + d["extends"] for it in m.get("knowledge", [])}
    for r in rows:
        qv = qs.get(r["knowledge_id"])
        L.append(f"| {r['knowledge_id']} | {r['module']} | {r['kind']} | {r['relation']} | {r['source_id']} {r['source_location']} | "
                 f"{(qv['quote'] if qv else '-')} | {(qv['status'] if qv else '인용 없음')} | {r['execution_status']} | {r['rules'] or '-'} | "
                 f"{('입력: ' + ','.join(req.get(r['knowledge_id'], [])) + ' ') if req.get(r['knowledge_id']) else ''}{r['reason_or_note']} |")
    L += ["", f"인용 대조 {q['n_quotes']}건, 상태 {q['status']}, 불일치 {len(q['not_found'])}건."]
    (HERE / "docs" / "GUIDELINE_CROSSWALK.md").write_text("\n".join(L) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
