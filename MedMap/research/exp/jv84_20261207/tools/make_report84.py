"""84회차 핵심 표 자동 생성(결과 파일 숫자만). 출력: docs/KEY_TABLES_84.md"""
import json
from pathlib import Path

H = Path(__file__).resolve().parents[1]
O = H / "outputs"


def J(p):
    p = Path(p)
    return json.loads(p.read_text()) if p.exists() else None


md = ["# 84회차 핵심 표(결과 파일에서 자동 생성) — 자체 개발 시험·실제 후향 평가 구분 표시", ""]
b, a = J(O / "test_p0_defects_BEFORE.json"), J(O / "test_p0_defects.json")
if b and a:
    md += ["## A. P0 결함 수정 전후(같은 시험, 수정 전 사본 vs 수정 후)", "", "| 시험 | 수정 전 | 수정 후 |", "|---|---|---|"]
    for x, y in zip(b["rows"], a["rows"]):
        md.append(f"| {x['name']} | {'통과' if x['pass'] else '실패'} | {'통과' if y['pass'] else '실패'} |")
    md.append("")
m2, m4 = J(H.parent / "jv_v02_20261207/outputs/real/agg_T2D_rule_v2.json"), J(O / "real/agg_T2D_rule_84.json")
if m2 and m4:
    md += ["## A-2. MIMIC T2D 재검 평가(같은 400 사례) — 83회차 코드 vs 84회차 수정 코드", "", "| 방법 | 83: 1개 후속·결정·3개 결정 | 84: 1개 후속·결정·3개 결정 |", "|---|---|---|"]
    for m in ("RANDOM", "YAML_ORDER", "MDS_ONLY", "MOST_CONNECTED", "NEW"):
        A, B = m2["methods"][m], m4["methods"][m]
        md.append(f"| {m} | {A['followup']}·{A['decided_all_cases']}·{A['k3_decided']} | {B['followup']}·{B['decided_all_cases']}·{B['k3_decided']} |")
    md.append("")
for tag, title in (("eval84_r1", "개발 1차"), ("eval84_r3", "개발 3차(H5 수정 후, K18 수정 전)"), ("eval84_r4", "개발 최종(K18 수정 후)"), ("eval84_holdout_prefix", "보류 사례 — 규칙 고정 후 1회"), ("eval84_holdout_postfix", "보류 사례 — H5 수정 후 재실행(개발 평가)"), ("eval84_holdout_postfix2", "보류 사례 — 최종 코드 재실행(개발 평가)")):
    e = J(O / f"{tag}.json")
    if not e:
        continue
    md += [f"## {title} ({tag})", ""]
    if "bidir" in e:
        md += ["| 양방향 구별 | " + " | ".join(e["bidir"]["agg"]) + " |", "|---|" + "---|" * len(e["bidir"]["agg"]),
               "| 통과 | " + " | ".join(f"{v['pass']}/{v['n']}" for v in e["bidir"]["agg"].values()) + " |", ""]
    if "full" in e:
        f = e["full"]
        pols = list(f["agg"])
        mods = sorted({m for d in f["agg"].values() for m in d})
        md += ["| 항목 | " + " | ".join(pols) + " |", "|---|" + "---|" * len(pols)]
        md += [f"| {m} | " + " | ".join(f"{f['agg'][p][m]['pass']}/{f['agg'][p][m]['n']}" if m in f["agg"][p] else "—" for p in pols) + " |" for m in mods]
        md += [f"| 모든 평가 가능 항목 동시 만족 | " + " | ".join(f"{f['all_items'][p]['pass']}/{f['all_items'][p]['n']}" for p in pols) + " |",
               f"| 사례당 확인 항목 | " + " | ".join(str(f["efficiency_per_case"][p]["items"]) for p in pols) + " |",
               f"| 사례당 활성 새 검사 | " + " | ".join(str(f["efficiency_per_case"][p]["new_tests"]) for p in pols) + " |",
               f"| 사례당 실행 초 | " + " | ".join(str(f["efficiency_per_case"][p]["sec"]) for p in pols) + " |", ""]
    if "alt_modes" in e:
        r = e["alt_modes"]
        md += ["| 대안 방식 | 필수 대안 | 동반 질환 포함 | 근거 없는 대안 없음 | 10개 밖 출처 후보 | 사례당 제시 |", "|---|---|---|---|---|---|"]
        for k in ("E0", "E1", "E2", "E3"):
            d = r["res"].get(k, {})
            md.append(f"| {k} | " + " | ".join(f"{d[m]['pass']}/{d[m]['n']}" if m in d else "—" for m in ("REQ", "COMORB_PRESENT", "NOISE_FREE", "OUTSIDE_FOUND")) + f" | {r['mean_presented'].get(k)} |")
        md.append("")
d2 = J(O / "d2_coverage.json")
if d2:
    md += ["## 우도비(D2) 적용 범위", "", json.dumps(d2["counts"], ensure_ascii=False), ""]
r = J(O / "real/real84.json")
if r:
    md += ["## 실제 환자(MIMIC-IV DEV2, " + r["selection"] + ")", "", "```", json.dumps(r["agg"], ensure_ascii=False, indent=1), "```",
           f"사례당 실행 초: {r['sec_per_case']} · {r['note']}", ""]
for name in ("test_p0_defects", "test_acquire84", "test_integration", "test_properties"):
    t = J(O / f"{name}.json")
    if t:
        md += [f"## {name}: 실패 {t['fails']}/{len(t['rows'])}", ""]
m = J(O / "mutation84_F2.json") or J(O / "mutation84.json")
if m:
    md += ["## 표적 변이 시험", "", "| ID | 변이 | 검출 | 검출 시험 |", "|---|---|---|---|"]
    md += [f"| {x['id']} | {x['title']} | {'예' if x.get('killed') else ('적용 안 됨' if not x['applied'] else '아니오')} | {', '.join(x.get('killed_by', []))} |" for x in m["mutants"]]
    md.append(f"\n검출 {sum(1 for x in m['mutants'] if x.get('killed'))}/{sum(1 for x in m['mutants'] if x['applied'])}")
(H / "docs" / "KEY_TABLES_84.md").write_text("\n".join(md) + "\n")
print("ok", len(md))
