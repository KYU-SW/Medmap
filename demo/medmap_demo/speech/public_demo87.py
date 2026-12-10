"""MedMap 공개 데모(87회차) — 의사 발화 → 해석 → 지침 기반 진단 기준 검토 → 빠진 조건·확인 정보·감별·안전 항목.

공개 범위: 이 데모는 공개 가능한 구성만 쓴다.
- 발화 해석: speech/parse87.py + lexicon87.py(직접 작성). UMLS 개념 번호(cids87.json)·증상 NLU 모델은 쓰지 않음(MEDMAP_PUBLIC=1).
- 판단 지식: knowledge/diseases/*.yaml(지침 문장을 근거로 직접 구조화, 짧은 인용과 출처 표시).
- 논리: vcore/mds.py(진단 기준·기각 규칙의 3값 논리, 최소 충족·불충족 경로).
전체 엔진(대안 질환 탐색·근거 사실 대조·질문 효과 계산)은 UMLS 파생 지식 DB 가 필요해 공개 저장소에서 돌지 않는다(라이선스 보유자용 빌드 안내 별도).
판정: 진단 기준 충족 ≠ 확정 진단, 불충족 ≠ 배제. 임상 사용 금지(연구용).
사용: python -m speech.public_demo87 "흉통이랑 호흡곤란 있고 디다이머 양성이라 폐색전증 의심합니다"
"""
from __future__ import annotations

import json
import os
import sys
import time

os.environ.setdefault("MEDMAP_PUBLIC", "1")
os.environ.setdefault("MEDMAP_SPEECH_NLU", "0")
os.environ.setdefault("MEDMAP_SUFFICIENT_BACKEND", "vector")

from . import parse87 as P  # noqa: E402
from ..vcore import mds  # noqa: E402
from ..vcore import decisive  # noqa: E402
from ..vcore import fragility as FR  # noqa: E402
from ..vcore import conflict as CF  # noqa: E402

STATE_KO = {"MET": "충족", "NOT_MET": "불충족", "UNDETERMINED": "판정 불가(정보 부족)"}
STAGE_KO = {"SUSPECTED": "의심", "WORKING": "잠정", "CONFIRMED": "확정", "RULED_OUT": "배제"}
CMP = {"<": lambda a, b: a < b, "<=": lambda a, b: a <= b, ">": lambda a, b: a > b, ">=": lambda a, b: a >= b,
       "range_incl": lambda a, b: b[0] <= a <= b[1]}


def _obs_index(obs):
    idx = {}
    for o in obs:
        for k in (o.get("b09_code"), o.get("b09_test"), o.get("finding_code")):
            if k:
                idx.setdefault(k, []).append(o)
    return idx


def leaf_status(meta, f, idx):
    """조건 1개 → T/F/U(관측 그대로만 판정 — 없는 값은 만들지 않음). 반환 (상태, 근거 설명)."""
    kind, name = meta["kind"], meta["name"]
    if kind == "STATE":
        return "U", "다른 질환 기준 판정에 의존"
    if kind == "CODE":
        os_ = idx.get(name, [])
        pols = {o.get("polarity") for o in os_}
        if "PRESENT" in pols and "ABSENT" in pols:
            return "C", "같은 관측 있음·없음 동시"
        if "PRESENT" in pols:
            return "T", "말한 관측: 있음"
        if "ABSENT" in pols:
            return "F", "말한 관측: 없음"
        return "U", "미확인"
    k = f.get("kind")
    if k == "OBS_CATEGORY":
        vs = [o.get("value") for o in idx.get(f["code"], []) if o.get("value") is not None]
        if not vs:
            return "U", "미확인"
        v = vs[-1]
        if v in (f.get("uncertain") or []):
            return "U", f"결과 {v}(불확실 범주)"
        if v in (f.get("match") or []):
            return "T", f"결과 {v}"
        if v in (f.get("known") or []):
            return "F", f"결과 {v}"
        return "U", f"결과 {v}(정의 밖)"
    if k in ("OBS_THRESHOLD", "LAB_THRESHOLD"):
        key = f.get("code") if k == "OBS_THRESHOLD" else f.get("concept")
        os_ = [o for o in idx.get(key, []) if isinstance(o.get("value"), (int, float))]
        if not os_:
            return "U", "미확인"
        o = os_[-1]
        if k == "LAB_THRESHOLD" and f.get("unit") and o.get("unit") and str(o["unit"]).lower() != str(f["unit"]).lower():
            return "U", f"단위 다름({o.get('unit')} vs 기준 {f.get('unit')}) — 변환하지 않음"
        fn = CMP.get(f.get("op"))
        if not fn:
            return "U", "비교 연산 미지원"
        ok = fn(float(o["value"]), f["value"])
        return ("T" if ok else "F"), f"{o['value']}{(' ' + o['unit']) if o.get('unit') else ''} {f.get('op')} {f.get('value')}"
    if k in ("LAB_REF", "LAB_REF_ANY"):
        return "U", "검사실 참고 범위 필요(발화로는 판정 안 함)"
    return "U", f"이 데모에서 판정하지 않는 조건 종류({k})"


ADAPTIVE_MAX_ITEMS = 8   # 화면 1초 안: 확인 항목이 이보다 많으면 적응형 정확 계산은 생략하고 정적 결정 집합만


def next_checks(pack, st, leaves, F):
    """88회차: 판정을 확정하는 확인 — 정적 결정 집합(어떤 결과든 확정)과 평균 확인 수 최소 적응형 첫 확인(vcore/decisive.py)."""
    t = decisive.targets_for(pack, st)
    stat = decisive.min_static_set([t])
    lab = {}
    for n, m in leaves.items():
        it = decisive.item_of(m)
        if it and it not in lab:
            lab[it] = (F.get(n) or {}).get("label_ko") or (pack.get("observations") or {}).get(n) or it
    out = {"decidable": stat["decidable"], "decisive_set": [lab.get(i, i) for i in stat.get("items") or []] if stat["decidable"] else [],
           "n_unknown_items": decisive.baseline_ask_all([t])}
    if stat["decidable"] and out["n_unknown_items"] <= ADAPTIVE_MAX_ITEMS:
        ad = decisive.adaptive_expected([t])
        out.update(first=lab.get(ad["first"], ad["first"]), expected=ad["expected"], fixed_order_expected=decisive.expected_fixed_order([t]))
    return out


def _state_label(n):
    """'state:MM:X_CRITERIA_MET'(다른 질환 기준 충족 조건) → 사람이 읽는 이름. 그 밖은 이름 그대로."""
    if str(n).startswith("state:"):
        code = n[len("state:"):].rsplit("_CRITERIA_MET", 1)[0]
        pk = mds.packs().get(code)
        return f"{pk.get('label_ko')} 진단 기준 충족" if pk else n
    return n


def review(case, pack):
    idx = _obs_index(case["observations"])
    F = pack.get("findings") or {}
    out = {}
    all_st = {}   # 89회차: 상충 분석용(진단 기준·기각 조건 상태 합본)
    for which in ("criteria", "refuting"):
        if not pack.get(which):
            out[which] = None
            continue
        root, leaves = mds.build_tree(pack, which)
        st, why = {}, {}
        for n, m in leaves.items():
            st[n], why[n] = leaf_status(m, F.get(n) or {}, idx)
        all_st.update(st)
        lg = mds.Logic(root, leaves, st)
        a = lg.analyze()
        if which == "criteria" and a["state"] == "UNDETERMINED":
            out["next_checks"] = next_checks(pack, st, leaves, F)
        label = {n: (F.get(n) or {}).get("label_ko") or (pack.get("observations") or {}).get(n) or _state_label(n) for n in leaves}
        if which == "criteria" and a["state"] in ("MET", "NOT_MET"):   # 89회차: 판정 취약성(바뀌려면 틀려야 하는 기록 사실 최소 수)
            fr = FR.fragility(root, leaves, st)
            out["fragility"] = {"min_flips": fr["min_flips"], "n_observed": fr["n_observed"], "exact": fr["exact"], "min_flips_gt": fr.get("min_flips_gt"),
                                "flip_sets": [{"facts": [f"{label[n]}({'있음' if st[n] == 'T' else '없음'})" for n in h["flip"]], "to": h["to"]} for h in fr["flip_sets"][:4]]}
        out[which] = {"state": a["state"], "satisfied_or_missing_paths": [[f"{label[k]}{'' if v == 'T' else ' 없음'}" for k, v in p.items()] for p in a["sat_paths"][:4]],
                      "unknown": [label[x] for x in a["unknown_leaves"]], "evidence": {label[n]: f"{st[n]} · {why[n]}" for n in leaves if st[n] != "U"},
                      "paths_def": [{"id": c["id"], "label": c.get("label_ko"), "source": (c.get("source") or {}).get("id")} for c in pack.get(which) or []]}
    out["info_items"] = [{"item": i.get("item_ko"), "purpose": i.get("purpose"), "source": (i.get("source") or {}).get("id")} for i in pack.get("info_items") or []]
    out["differential"] = [{"candidate": d.get("candidate"), "why": d.get("why_ko"), "source": (d.get("source") or {}).get("id")} for d in pack.get("differential") or []
                           if any(idx.get(x) and any(o.get("polarity") == "PRESENT" for o in idx[x]) for x in d.get("when_any") or [])]
    out["safety"] = []
    # 89회차: 중증도(severity) 규칙도 평가(전체판 jv/pipeline.urgent_items 와 같게 — 이전에는 safety 만 봐서 중증도 경고가 공개판에 안 나왔음)
    for sfy in [*(pack.get("severity") or []), *(pack.get("safety") or [])]:
        sts = [leaf_status({"kind": "CODE" if str(x).startswith(("MM:", "OBS:")) and x not in F else (F.get(x) or {}).get("kind", "CODE"), "name": x}, F.get(x) or {}, idx)[0] for x in sfy["all_of"]]
        if all(s == "T" for s in sts):
            out["safety"].append({"label": sfy.get("label_ko"), "source": (sfy.get("source") or {}).get("id")})
    # 89회차: 진단 기준과 지침상 기각 조합이 함께 충족(지식에 우선순위 없음 — 의사 판단)
    if (out.get("criteria") or {}).get("state") == "MET" and (out.get("refuting") or {}).get("state") == "MET":
        out["conflict"] = CF.analyze(pack, all_st) or {"note": "진단 기준과 지침상 기각 조합이 함께 충족 — 지식에 우선순위가 없어 의사가 판단"}
    return out


def run(text, at="2026-01-01T10:00:00"):
    t0 = time.perf_counter()
    parsed = P.parse(text, at=at)
    j = parsed["judgment"]
    res = {"input": text, "understood": {"judgments": [(x["disease_code"], STAGE_KO.get(x["stage"], x["stage"])) for x in parsed["judgments"]],
                                          "observations": [{"code": o.get("b09_code") or o.get("b09_test") or o.get("finding_code") or o.get("vital") or o.get("disease_code"),
                                                            "said": (o.get("source") or {}).get("text") or ("(지침 표 기반 파생)" if o.get("derived") else None), "polarity": o.get("polarity"), "value": o.get("value"), "unit": o.get("unit")}
                                                           for o in parsed["observations"]],
                                          "not_understood": [u["text"] for u in parsed["parse"]["unparsed"]]}}
    if not j:
        res["status"] = "NO_JUDGMENT_IN_UTTERANCE"
    else:
        pack = mds.pack_by_label(j["disease_code"]) or mds.packs().get(j["disease_code"])
        if not pack:
            res["status"] = "NO_KNOWLEDGE_PACK_FOR_DISEASE"
        else:
            res["status"] = "OK"
            res["judgment"] = {"disease": pack.get("label_ko"), "stage": STAGE_KO.get(j["stage"], j["stage"])}
            res["review"] = review({"observations": parsed["observations"]}, pack)
    res["ms"] = round((time.perf_counter() - t0) * 1000, 1)
    return res


def render(r):
    L = [f"발화: {r['input']}", f"알아들은 판단: {r['understood']['judgments'] or '없음'}"]
    for o in r["understood"]["observations"]:
        L.append(f"  - {o['said']} → {o['code']}" + (f" = {o['value']}{(' ' + o['unit']) if o.get('unit') else ''}" if o.get("value") is not None else "") + (f" ({o['polarity']})" if o.get("polarity") else ""))
    if r["understood"]["not_understood"]:
        L.append(f"  해석 못 한 부분: {r['understood']['not_understood']}")
    if r["status"] != "OK":
        L.append(f"결과: {r['status']}")
    else:
        rv = r["review"]
        L.append(f"판단: {r['judgment']['disease']} · {r['judgment']['stage']}")
        c = rv["criteria"]
        if c:
            L.append(f"  진단 기준: {STATE_KO.get(c['state'], c['state'])} (충족 ≠ 확정)")
            for k, v in c["evidence"].items():
                L.append(f"    근거 {k}: {v}")
            if c["state"] == "UNDETERMINED":
                for p in c["satisfied_or_missing_paths"]:
                    L.append(f"    충족하려면 필요: {' + '.join(p)}")
        cf = rv.get("conflict")
        if cf:
            L.append(f"  ⚠ 상충: {cf['note']}")
            for pv in cf.get("pivots") or []:
                alts = ", ".join(f"{a['value_ko']}이면 {'진단 쪽만' if a['leaves_only'] == 'CRITERIA' else '기각 쪽만'}" for a in pv["alternatives"])
                L.append(f"    가르는 관찰: {' / '.join(pv['labels'])} — {pv['current']}. {alts}")
            if cf.get("checks"):
                L.append(f"    구별·재확인: {' · '.join(c['item'] for c in cf['checks'])}")
        fr = rv.get("fragility")
        if fr and fr.get("min_flips"):
            L.append(f"  판정 취약성: 기록된 사실 {fr['min_flips']}개가 틀리면 판정이 바뀜 — 예: {' + '.join(fr['flip_sets'][0]['facts'])}")
        nc = rv.get("next_checks")
        if nc and nc.get("first"):
            L.append(f"  다음 확인(평균 확인 수 최소): {nc['first']} — 평균 {nc['expected']}개로 확정(파일 순서대로면 {nc['fixed_order_expected']}개)")
        if nc and nc.get("decisive_set"):
            L.append(f"  어떤 결과든 판정 확정: {' + '.join(nc['decisive_set'])}")
        rf = rv["refuting"]
        if rf:
            L.append(f"  기각 규칙: {STATE_KO.get(rf['state'], rf['state'])} (충족 = 지침상 기각 조합, 자동 배제 아님)")
        for d in rv["differential"]:
            L.append(f"  감별: {d['candidate']} — {d['why']} [{d['source']}]")
        for s in rv["safety"]:
            L.append(f"  ⚠ 안전: {s['label']} [{s['source']}]")
        for i in rv["info_items"]:
            L.append(f"  확인 정보: {i['item']} [{i['source']}]")
    L.append(f"처리 시간: {r['ms']} ms")
    return "\n".join(L)


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--json"]
    for u in args or ["흉통이랑 호흡곤란 있고 디다이머 양성이라 폐색전증 의심합니다"]:
        r = run(u)
        print(json.dumps(r, ensure_ascii=False, indent=1) if "--json" in sys.argv else render(r))
        print()
