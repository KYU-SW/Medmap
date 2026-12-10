"""BASE-06 변이(시험 검증용). B06_MUTATION=<이름> 일 때만 실행 중 함수 교체로 결함 주입(코드 파일 변경 없음)."""
from __future__ import annotations

import os

import b06paths  # noqa: F401


def _n01():   # 가설 경로 분리를 BASE-05 차단 방식으로 되돌림(K_B06 = K_B05 방식)
    import hyp_guard_b05 as G5
    import hyp_guard_b06 as G6

    def sep(mods):
        out, rep = G5.guard(mods)
        return out, {"hypothesis_rules_renamed": [], "clones_added": [], "blocked_evidence_conclusions": [], "hypothesis_variant_literals": rep["tainted_literals"], "policy": "N01"}
    G6.separate = sep


def _n02():   # 지지·설명 결론도 @HYP 복제(가설이 근거 결론을 만듦)
    import hyp_guard_b06 as G6
    G6.CHAIN_OK = ("do:", "-do:", "info:", "noinfo:", "testcond:", "state:", "sup:", "cue:", "rec:", "sev:", "risk:", "expl:")


def _n03():   # 미설명 소견 → 감별 연결 제거
    import review_b06 as RV
    RV._augment_differential = lambda b: b["differential"]


def _n04():   # 메트포르민 맥락 확인 제거
    import review_b06 as RV
    RV._gate_safety = lambda r, s: {**s, "held_for_context": []}


def _n05():   # 반복 필요 무시(기존 결과 있으면 제외)
    import info_select_b06 as IS
    src = IS._need
    IS._need = lambda cands, item, wd, purpose, why, rule=None, repeat_required=False, guideline_required=False: src(cands, item, wd, purpose, why, rule, False, guideline_required)


def _n06():   # 결과 대기 검사도 반복 권고
    import info_select_b06 as IS
    src = IS.info_state

    def st(*a, **k):
        x = src(*a, **k)
        return dict(x, state="VALID_RESULT") if x["state"] == "PENDING" else x
    IS.info_state = st


def _n07():   # 원인 특정 검사 전제 조건 무시
    import info_select_b06 as IS
    IS._prereq_ok = lambda it, r, v=None: (True, None)


def _n08():   # 안전성 항목을 핵심 목록 개수 제한에 넣고 별도 목록 제거
    import info_select_b06 as IS
    src = IS.select

    def s(*a, **k):
        x = src(*a, **k)
        x["top"] = (x["safety"] + x["top"])[:3]
        x["safety"] = []
        return x
    IS.select = s


def _n09():   # 가정 입력 가용 시각을 판단 시점 뒤로(조건부 평가 무효화)
    import cases_b05 as C
    src = C.scr

    def scr(rid, v, h=0.0, d=0.0, unit="mg/dL", **kw):
        if rid.startswith("HYP_"):
            kw.pop("avail_at", None)
            kw["avail_min"] = 600
        return src(rid, v, h=h, d=d, unit=unit, **kw)
    C.scr = scr


def _n10():   # 과거 eGFR 상태 = 아무 기록이나 있으면 유효
    import info_select_b06 as IS
    src = IS.info_state

    def st(item_id, it, v, r):
        if item_id == "PAST_EGFR":
            return {"state": "VALID_RESULT", "events": [], "detail": "N10"}
        return src(item_id, it, v, r)
    IS.info_state = st


def _n11():   # 기존 정보 재사용 우선 제거(BASE-07A E5 이후 순위 규칙 = 재사용 묶음 — 이전 '행동 종류 순서 뒤집기'는 순위에 쓰이지 않아 등가 변이가 됨)
    import info_select_b06 as IS
    IS.REUSE_KINDS = ("REPEAT_TEST", "BLOOD_TEST", "URINE_TEST", "IMAGING")


def _n12():   # 체중 시나리오 범위 확인 제거
    import info_select_b06 as IS
    src = IS.scenarios

    def sc(item, v, r, T):
        if item == "BODY_WEIGHT":
            uo = [e for e in v["_deps"].events.values() if e.concept == "RAW:URINE_OUTPUT" and e.status == "PRESENT"]
            if uo:
                m = sum(e.value for e in uo) / len(uo)
                return [(f"체중({round(m / x, 1)} kg)", [IS.C.wt(f"HYP_w{x}", round(m / x, 1), d=0.5)]) for x in (0.8, 0.4, 0.2, 0.05)], None
        return src(item, v, r, T)
    IS.scenarios = sc


def _n13():   # 검증기 변이: 가설 누출 검사 항상 통과
    import engine_b06 as E6
    E6.hypothesis_leaks = lambda cx, r: []


def _n14():   # 부정 조건도 @HYP 로(가설이 근거 규칙을 막음) + 혼합 상태 근거 경로 제거
    import hyp_guard_b06 as G6
    src = G6.separate

    def sep(mods):
        out, rep = src(mods)
        from dataclasses import replace
        new = []
        for m in out:
            new.append(replace(m, rules=[r for r in m.rules if not (r.rule_id == "P2E")]))
        return new, rep
    G6.separate = sep


def _n15():   # 재평가에서 앞 시점을 뒤 시점 T 로 계산(시점 혼동)
    import info_select_b06 as IS
    src = IS.reevaluate
    IS.reevaluate = lambda cb, tb, ca, ta: src(ca, ta, ca, ta)


def _n16():   # E1 되돌림: 실제 체중 무시(70 kg)
    import info_select_b06 as IS
    src = IS.scenarios

    def sc(item, v, r, T):
        if item == "URINE_OUTPUT":
            out, why = src(item, v, r, T)
            if out is None:
                return out, why
            fixed = []
            for name, extra in out:
                new = []
                for it in extra:
                    if it.get("kind") == "UO":
                        d = dict(it["d"])
                        d["volume_ml"] = d["volume_ml"] / max(1e-9, _w(v)) * 70.0
                        it = dict(it, d=d)
                    new.append(it)
                fixed.append((name, new))
            return fixed, None
        return src(item, v, r, T)

    def _w(v):
        ws = [e.value for e in v["_deps"].events.values() if e.concept == "RAW:BODY_WEIGHT" and e.status == "PRESENT"]
        return ws[-1] if ws else 70.0
    IS.scenarios = sc


def _n17():   # E2 되돌림: CKD 만성성에 PAST_SCR(7일 기저치 항목) 사용
    import info_select_b06 as IS
    src = IS.candidates

    def c(v, r):
        out = src(v, r)
        if any(b["concept"] == "MM:CKD" and b["existence"]["status"] != "CHRONICITY_CRITERIA_MET" for b in v.get("reviews", [])):
            IS._need(out, "PAST_SCR", "w1", "DIAGNOSIS", "과거 크레아티닌으로 ≥3개월 eGFR 확인", "ckd04a:K01")
        return out
    IS.candidates = c


def _n18():   # E4 되돌림: 부분 조합 복제 제거(전체 치환 하나만)
    import itertools
    real = itertools.combinations

    def comb(xs, k):
        xs = list(xs)
        return [tuple(xs)] if k == len(xs) else []
    itertools.combinations = comb


def _n19():   # E5 되돌림: 같은 등급 안 행동 종류·id 순으로 상위 3개 자르기
    import info_select_b06 as IS
    src = IS.select

    def s(*a, **k):
        x = src(*a, **k)
        cand = [y for y in x["all_candidates"] if y["tier"] in (1, 2, 3)]
        x["top"] = [IS._present(y) for y in cand[:3]]
        x["top_groups"] = [{"tier": cand[i]["tier"], "reuse_existing": cand[i]["kind"] in IS.REUSE_KINDS, "items": [cand[i]["item"]], "tied": False} for i in range(min(3, len(cand)))]
        return x
    IS.select = s


def _n20():   # E3 되돌림: 전해질을 안전성 등급에서 제외
    import info_select_b06 as IS
    src = IS.select

    def s(*a, **k):
        x = src(*a, **k)
        x["safety"] = [y for y in x["safety"] if y["item"] != "ELECTROLYTES_ACIDBASE"]
        for y in x["all_candidates"]:
            if y["item"] == "ELECTROLYTES_ACIDBASE":
                y["tier"] = 4
        return x
    IS.select = s


MUTATIONS = {f"N{i:02d}": f for i, f in enumerate([_n01, _n02, _n03, _n04, _n05, _n06, _n07, _n08, _n09, _n10, _n11, _n12, _n13, _n14, _n15, _n16, _n17, _n18, _n19, _n20], 1)}
DESCR = {"N01": "가설 경로 분리를 BASE-05 방식으로", "N02": "지지·설명 결론도 가설로 복제", "N03": "미설명 소견 감별 연결 제거", "N04": "메트포르민 맥락 확인 제거",
         "N05": "반복 필요 무시", "N06": "결과 대기 검사 반복 권고", "N07": "원인 특정 검사 전제 조건 무시", "N08": "안전성을 개수 제한에 포함",
         "N09": "가정 입력 가용 시각 오류", "N10": "과거 eGFR 아무 기록이나 유효", "N11": "기존 정보 재사용 우선 제거(재사용 묶음 뒤집기)", "N12": "체중 시나리오 범위 확인 제거",
         "N13": "검증기: 가설 누출 검사 항상 통과", "N14": "혼합 상태의 근거 경로 제거", "N15": "재평가 시점 혼동",
         "N16": "E1 되돌림 — 실제 체중 무시(70 kg)", "N17": "E2 되돌림 — CKD 에 7일 기저치 항목", "N18": "E4 되돌림 — 혼합 검토 권고 복제 제거", "N19": "E5 되돌림 — id 순 상위 3개", "N20": "E3 되돌림 — 전해질 안전성 4등급"}


def apply():
    m = os.environ.get("B06_MUTATION")
    if m:
        MUTATIONS[m]()
