"""핵심 표 자동 생성(보고서 숫자 = 결과 파일에서만). 출력: docs/KEY_TABLES_V02.md"""
import json
from pathlib import Path

H = Path(__file__).resolve().parents[1]
O = H / "outputs"
V3 = H.parent / "verify_core_v03_20261206" / "outputs" / "real"


def J(p):
    p = Path(p)
    return json.loads(p.read_text()) if p.exists() else None


md = ["# JV v0.2 핵심 표(결과 파일에서 자동 생성)", ""]
# 1 후속 연결 반례
f = J(O / "test_followup_v2.json")
if f:
    md += ["## 1. 후속 반복 검사 연결 반례(기존 7 + 신규 4 + 경계 4) — 자체 개발 시험", "", "| 사례 | v0.2 통과 | v0.2 판정 | v0.3 규칙 연결 | JV v0.1 규칙 연결 | 정답 연결 |", "|---|---|---|---|---|---|"]
    for r in f["rows"]:
        md.append(f"| {r['case']} | {'예' if r['pass'] else '아니오'} | {', '.join(r['audit_codes'])} | {r['v03_linked']} | {r['v01_linked']} | {'예' if r['want'] else '아니오'} |")
    md += ["", f"실패 {f['fails']}/{f['n']}", ""]
# 2 MIMIC 재평가
a03, a2, orig = J(O / "real/agg_T2D_rule_v03.json"), J(O / "real/agg_T2D_rule_v2.json"), J(V3 / "agg_full_T2D.json")
if a03 and a2:
    md += ["## 2. MIMIC-IV DEV2 T2D 재평가(같은 400 사례, 모의 의심 — 실제 의료진 판단 아님)", "",
           "| 항목 | v0.3 원 결과(원 코어·원 규칙) | v0.2 코어 + v0.3 연결 규칙 | v0.2 코어 + 수정 연결 규칙 |", "|---|---|---|---|"]
    for m in ("RANDOM", "YAML_ORDER", "MDS_ONLY", "MOST_CONNECTED", "NEW"):
        g = lambda a, k: (a or {}).get("methods", {}).get(m, {}).get(k)
        md.append(f"| {m} 1개: 후속 확보 / 기준 결정 | {g(orig,'followup')} / {g(orig,'decided_all_cases')} | {g(a03,'followup')} / {g(a03,'decided_all_cases')} | {g(a2,'followup')} / {g(a2,'decided_all_cases')} |")
        md.append(f"| {m} 3개: 후속 확보 / 기준 결정 | {g(orig,'k3_any_followup')} / {g(orig,'k3_decided')} | {g(a03,'k3_any_followup')} / {g(a03,'k3_decided')} | {g(a2,'k3_any_followup')} / {g(a2,'k3_decided')} |")
    md.append(f"| 기본 기준 상태 | {orig.get('base_state') if orig else None} | {a03.get('base_state')} | {a2.get('base_state')} |")
    md.append(f"| 연결 판정 기록(수정 규칙) | — | — | {json.dumps(a2.get('link_audit'), ensure_ascii=False)} |")
    md += [""]
# 3 판단 타당성 비교
for tag in ("validity_eval_r1", "validity_eval_r2", "validity_eval_r4"):
    v = J(O / f"{tag}.json")
    if not v:
        continue
    md += [f"## 3. 판단 타당성 알고리즘 비교 — {tag}", "", "| 집합·항목 | V0 | V1 | V2 | V3 | V4 | V5 | V6 |", "|---|---|---|---|---|---|---|---|"]
    for s in ("VALIDITY", "CTRL47"):
        for m in ("STATE", "CITED_REASONING", "D3"):
            cells = []
            for a in ("V0", "V1", "V2", "V3", "V4", "V5", "V6"):
                x = v["agg"].get(f"{s}|{a}", {}).get(m)
                cells.append(f"{x['pass']}/{x['n']}" if x and x["n"] else "—")
            if any(c != "—" for c in cells):
                md.append(f"| {s} {m} | " + " | ".join(cells) + " |")
    md += [""]
# 4 통합 통제
for tag in ("ctrl2_r1", "ctrl2_final_B19", "ctrl2_final_SCAN", "ctrl2_final_LIST", "ctrl2_final_SETCOVER"):
    c = J(O / f"{tag}.json")
    if c:
        md += [f"## 4. 통합 진입점 통제 평가 — {tag}", "", "| 모듈 | 통과 |", "|---|---|"] + [f"| {m} | {x['pass']}/{x['n']} |" for m, x in sorted(c["module_pass"].items())]
        rows = c["rows"]
        md += [f"| 전체 과정 | {c['full_process']['pass']}/{c['full_process']['n']} |",
               f"| 사례 평균 A/B 대안 · 구별 질문 · 구별 검사 | {sum(r['n_alt_AB'] or 0 for r in rows)/len(rows):.2f} · {sum(r['n_dq'] or 0 for r in rows)/len(rows):.2f} · {sum(r['n_dt'] or 0 for r in rows)/len(rows):.2f} |", ""]
b = J(O / "ctrl_eval.json")
if b:
    md += ["## 4-0. 기준선(JV v0.1 재실행, 같은 47사례)", "", f"전체 과정 {b['full_process_JV']['pass']}/{b['full_process_JV']['n']} · 상태 " +
           ", ".join(f"{k} {x['STATE']['pass']}/{x['STATE']['n']}" for k, x in b["module_pass"].items() if "STATE" in x), ""]
# 5 실제 환자 변형(새 분할)
r = J(O / "real_ctrl_v02_off300.json")
if r:
    md += ["## 5. 실제 환자 기록 기반 변형 평가(MIMIC-IV DEV2 새 분할 300–449, 코드 해시 고정)", "", "| 코호트:알고리즘 | " + " | ".join(["BASE", "WRONGCITE", "PENDING", "NOTIME", "FUTURECITE", "TZSHIFT", "FAMILYDUP", "DUPROWS", "ORDERINV"]) + " |",
           "|---|" + "---|" * 9]
    for k, d in sorted(r["pass"].items()):
        md.append(f"| {k} | " + " | ".join(f"{d[v]['pass']}/{d[v]['n']}" if v in d else "—" for v in ["BASE", "WRONGCITE", "PENDING", "NOTIME", "FUTURECITE", "TZSHIFT", "FAMILYDUP", "DUPROWS", "ORDERINV"]) + " |")
    md += ["", f"후속 재검사 반영: {json.dumps(r.get('update'), ensure_ascii=False)}", f"확정 단계 상태 분포: {json.dumps(r.get('confirmed_stage'), ensure_ascii=False)}", ""]
# 6 시험·변이
for name in ("test_roles", "test_argumentation", "test_properties", "test_integration"):
    t = J(O / f"{name}.json")
    if t:
        md += [f"## 6. {name}: 실패 {t['fails']}/{len(t['rows'])}", ""] + [f"- {'PASS' if x['pass'] else 'FAIL'} {x['name']}" for x in t["rows"]] + [""]
for mt in ("mutation_F2", "mutation_F3"):
  m = J(O / f"{mt}.json")
  if m:
    md += [f"## 7. 변이 시험 — {mt}", ""]
    md += ["| ID | 변이 | 검출 | 검출 시험 |", "|---|---|---|---|"]
    for x in m["mutants"]:
        md.append(f"| {x['id']} | {x['title']} | {'예' if x.get('killed') else ('적용 안 됨' if not x['applied'] else '아니오')} | {', '.join(x.get('killed_by', []))} |")
    md += [""]
cp = J(O / "callpath.json")
if cp:
    md += ["## 8. 공통 함수 호출 경로", ""] + [f"- {k}: " + ", ".join(f"{c}({n})" for c, n in v.items()) for k, v in cp.items()] + [""]
e = J(O / "extract_specimen.json")
if e:
    md += ["## 9. 검체 번호 추출(원본 labevents)", "", json.dumps(e, ensure_ascii=False), ""]
(H / "docs" / "KEY_TABLES_V02.md").write_text("\n".join(md) + "\n")
print("ok", len(md))
