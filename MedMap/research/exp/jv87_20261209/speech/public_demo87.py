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
from vcore import mds  # noqa: E402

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


def review(case, pack):
    idx = _obs_index(case["observations"])
    F = pack.get("findings") or {}
    out = {}
    for which in ("criteria", "refuting"):
        if not pack.get(which):
            out[which] = None
            continue
        root, leaves = mds.build_tree(pack, which)
        st, why = {}, {}
        for n, m in leaves.items():
            st[n], why[n] = leaf_status(m, F.get(n) or {}, idx)
        lg = mds.Logic(root, leaves, st)
        a = lg.analyze()
        label = {n: (F.get(n) or {}).get("label_ko") or (pack.get("observations") or {}).get(n) or n for n in leaves}
        out[which] = {"state": a["state"], "satisfied_or_missing_paths": [[f"{label[k]}{'' if v == 'T' else ' 없음'}" for k, v in p.items()] for p in a["sat_paths"][:4]],
                      "unknown": [label[x] for x in a["unknown_leaves"]], "evidence": {label[n]: f"{st[n]} · {why[n]}" for n in leaves if st[n] != "U"},
                      "paths_def": [{"id": c["id"], "label": c.get("label_ko"), "source": (c.get("source") or {}).get("id")} for c in pack.get(which) or []]}
    out["info_items"] = [{"item": i.get("item_ko"), "purpose": i.get("purpose"), "source": (i.get("source") or {}).get("id")} for i in pack.get("info_items") or []]
    out["differential"] = [{"candidate": d.get("candidate"), "why": d.get("why_ko"), "source": (d.get("source") or {}).get("id")} for d in pack.get("differential") or []
                           if any(idx.get(x) and any(o.get("polarity") == "PRESENT" for o in idx[x]) for x in d.get("when_any") or [])]
    out["safety"] = []
    for sfy in pack.get("safety") or []:
        sts = [leaf_status({"kind": "CODE" if str(x).startswith(("MM:", "OBS:")) and x not in F else (F.get(x) or {}).get("kind", "CODE"), "name": x}, F.get(x) or {}, idx)[0] for x in sfy["all_of"]]
        if all(s == "T" for s in sts):
            out["safety"].append({"label": sfy.get("label_ko"), "source": (sfy.get("source") or {}).get("id")})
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
