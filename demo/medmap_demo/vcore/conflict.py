"""89회차: 진단 기준과 지침상 기각 조합이 함께 충족(상충)됐을 때 — 무엇이 둘을 가르는가.

정확 계산(확률·가중치 없음):
  1) 양쪽 경로: 충족된 진단 기준 경로·기각 경로와 각 출처(지침 위치·인용·권고 등급이 적힌 이름 그대로).
  2) 가르는 관찰: 충족된 경로들이 쓰는 관찰(같은 검사 코드의 범주 조건은 한 관찰로 묶음)마다 다른 값을 가정해
     진단 쪽만 남는지 / 기각 쪽만 남는지 다시 계산한다. 범주 관찰(예: 임상 확률)은 지식에 나온 범주 값을 하나씩, 그 밖 조건은 참·거짓을 뒤집는다.
     '같은 관찰이 양쪽 조건을 동시에 만족'하는 경우(예: 임상 확률 '중간'이 진단 쪽 '중간·높음'과 기각 쪽 '낮음·중간' 모두)를 드러낸다.
  3) 확인 검사: 지식 묶음 info_items 중 그 관찰들을 확인하는 항목(resolves) — 출처 그대로.
판정을 바꾸지 않는다(의사 판단용 정보)."""
from __future__ import annotations

from . import mds

VALUE_KO = {"HIGH": "높음", "LOW": "낮음", "INTERMEDIATE": "중간", "LIKELY": "가능성 높음(2단계)", "UNLIKELY": "가능성 낮음(2단계)",
            "NORMAL": "정상", "NEGATIVE": "음성", "POSITIVE": "양성", "SEGMENTAL_OR_PROXIMAL_FILLING_DEFECT": "분절 이상 근위부 결손",
            "ISOLATED_SUBSEGMENTAL_DEFECT": "단독 아분절 결손", "HIGH_PROBABILITY": "고확률", "NORMAL_PERFUSION": "관류 정상",
            "NON_DIAGNOSTIC": "판정 불가"}


def _met(pack: dict, which: str, status: dict) -> list:
    out = []
    for c in pack.get(which) or []:
        q = dict(pack)
        q["criteria"] = [c]
        root, leaves = mds.build_tree(q, "criteria")
        st = {n: status.get(n, "U") for n in leaves}
        if mds.Logic(root, leaves, st).resolved()[0] == "T":
            out.append((c, root, leaves))
    return out


def _state(paths, status) -> bool:
    return any(mds.Logic(root, leaves, {n: status.get(n, "U") for n in leaves}).resolved()[0] == "T" for _c, root, leaves in paths)


def analyze(pack: dict, status: dict) -> dict | None:
    crit, ref = _met(pack, "criteria", status), _met(pack, "refuting", status)
    if not crit or not ref:
        return None
    F = pack.get("findings") or {}
    label = lambda n: (F.get(n) or {}).get("label_ko") or (pack.get("observations") or {}).get(n) or n  # noqa: E731
    all_crit = [mds.build_tree(dict(pack, criteria=[c]), "criteria") for c in pack.get("criteria") or []]
    all_ref = [mds.build_tree(dict(pack, criteria=[c]), "criteria") for c in pack.get("refuting") or []]
    crit_t = [(None, r, l) for r, l in all_crit]
    ref_t = [(None, r, l) for r, l in all_ref]
    used = {}
    for _c, root, leaves in crit + ref:
        for n in mds.leaf_names(root):
            used[n] = leaves[n]
    # 관찰 묶기: 같은 검사 코드의 범주 조건 = 한 관찰
    groups, cat_vals = {}, {}
    for n, m in used.items():
        if m.get("kind") == "OBS_CATEGORY" and m.get("code"):
            groups.setdefault(("CAT", m["code"]), []).append(n)
    for f in F.values():
        if f.get("kind") == "OBS_CATEGORY" and f.get("code"):
            cat_vals.setdefault(f["code"], set()).update(f.get("match") or [])
    grouped = {n for ns in groups.values() for n in ns}
    for n in used:
        if n not in grouped and status.get(n) in ("T", "F"):
            groups[("LEAF", n)] = [n]
    pivots = []
    for (kind, key), names in groups.items():
        alts = []
        if kind == "CAT":
            cat_leaves = {n: m for n, m in F.items() if m.get("kind") == "OBS_CATEGORY" and m.get("code") == key}
            cur = [n for n in cat_leaves if status.get(n) == "T"]
            for v in [*sorted(cat_vals.get(key, ())), "__OTHER__"]:
                st = dict(status)
                for n, m in cat_leaves.items():
                    st[n] = "T" if v in (m.get("match") or []) else "F"
                c_ok, r_ok = _state(crit_t, st), _state(ref_t, st)
                if c_ok != r_ok:
                    known = sorted(cat_vals.get(key, ()))
                    vko = (f"{VALUE_KO.get(known[0], known[0])} 아님" if v == "__OTHER__" and len(known) == 1 else "그 밖 값" if v == "__OTHER__" else VALUE_KO.get(v, v))
                    alts.append({"value": v, "value_ko": vko, "leaves_only": "CRITERIA" if c_ok else "REFUTING"})
            both = [n for n in cur if n in used]
            pivots.append({"fact": key, "labels": [label(n) for n in both], "current": "같은 관찰이 양쪽 조건을 함께 만족" if len({n for n in both}) > 1 else "현재 값",
                           "alternatives": alts, "leaves": names})
        else:
            n = names[0]
            st = dict(status)
            st[n] = "F" if status[n] == "T" else "T"
            if not mds.Logic(*mds.build_tree(dict(pack, criteria=[{"id": "_", "all_of": [n]}]), "criteria"), {n: st[n]}).consistent({}):
                continue
            c_ok, r_ok = _state(crit_t, st), _state(ref_t, st)
            if c_ok != r_ok:
                pivots.append({"fact": n, "labels": [label(n)], "current": "있음" if status[n] == "T" else "없음",
                               "alternatives": [{"value": "없음" if status[n] == "T" else "있음", "value_ko": "없음" if status[n] == "T" else "있음", "leaves_only": "CRITERIA" if c_ok else "REFUTING"}], "leaves": [n]})
    pivots = [p for p in pivots if p["alternatives"]]
    # 확인 검사: info_items 의 resolves(최상위 조건 이름) 를 조건으로 펼쳐 가르는 관찰과 겹치는 것
    piv_leaves = {n for p in pivots for n in p["leaves"]}
    checks = []
    for it in pack.get("info_items") or []:
        exp = set()
        for r in it.get("resolves") or []:
            exp |= mds.leaf_names(mds.build_tree(dict(pack, criteria=[{"id": "_", "all_of": [r]}]), "criteria")[0])
        if exp & piv_leaves:
            checks.append({"item": it.get("item_ko"), "source": (it.get("source") or {}).get("id")})
    src = lambda c: {"label": c.get("label_ko") or c["id"], "source": (c.get("source") or {}).get("id"),  # noqa: E731
                     "location": (c.get("source") or {}).get("location"), "quote": (c.get("source") or {}).get("quote")}
    return {"criteria_met": [src(c) for c, _r, _l in crit], "refuting_met": [src(c) for c, _r, _l in ref],
            "pivots": [{"fact": p["fact"], "labels": p["labels"], "current": p["current"], "alternatives": p["alternatives"]} for p in pivots],
            "checks": checks,
            "note": "진단 기준과 지침상 기각 조합이 함께 충족 — 지식에 우선순위가 없어 의사가 판단. 아래는 둘을 가르는 관찰과 확인 검사(확률 아님)."}
