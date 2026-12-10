"""BASE-09 공통 소견 해석(선언형) — 질병 지식 묶음의 findings 를 literal 사건으로 만든다. 질병 이름별 코드 없음(종류 8가지만).

renal_interp·lab_interp_b04 와 같은 자리(post_interpret)·같은 출력 형식(해석 literal 사건 INT:B09:<literal>, provenance parents·why).
상태: PRESENT / ABSENT / UNCERTAIN(판정 보류 — 엔진 사실 UNKNOWN) / 사건 없음(자료 없음 = 미확인, 음성 아님).
  LAB_THRESHOLD  카탈로그 표준 단위로 정규화된 결과(b04_status RESULTED)의 최신값 비교. 단위가 표준 단위와 다르면 UNCERTAIN. uncertain_if_any 관찰이 PRESENT 면 UNCERTAIN(해석 제한)
  LAB_REF        최신 결과를 그 결과에 실린 검사실 참고범위와 비교(참고범위 없으면 UNCERTAIN)
  LAB_REF_ANY    여러 결과 중 하나라도 검사실 상한(또는 하한) 밖이면 PRESENT, 모든 결과가 범위 안이면 ABSENT
  COUNT_DISTINCT 하위 기준을 충족한 결과 수(같은 검사는 다른 채취 시각만 따로 셈, 다른 검사는 같은 시각도 셈) ≥ min → PRESENT, 1개 이상 min 미만 → UNCERTAIN(확인 검사 필요), 0 → ABSENT
  ANY            하위 literal 중 PRESENT 하나 → PRESENT, 전부 ABSENT → ABSENT, 그 밖 → UNCERTAIN(일부 미확인)
  OBS_THRESHOLD  관찰 수치(폐활량·LVEF·기간) 최신값 비교
  OBS_CATEGORY   관찰 범주값: match → PRESENT, uncertain → UNCERTAIN, known 의 나머지 → ABSENT, 모르는 값 → UNCERTAIN
  SERIAL_CHANGE_ASSERTED  유의 변화 판정 관찰(assert_code)이 있으면 그 값. 없으면 결과 2회 이상 + 상한 초과 → UNCERTAIN(변화 폭 기준 검사법별), 그 밖 → 사건 없음
판단 시점 이후 자료는 PatientRecord(R2)가 이미 제외한 rv.usable() 만 쓴다.
BASE-10A 수정(재현: repro/repro_defects_b10a.py):
  D1·D2 관찰 수치 유효 범위(valid) 밖 값(음수 비율·음수 기간 등) → UNCERTAIN(INVALID_VALUE) — 기준 판정에 쓰지 않음
  D3 검사 시간 창(window_hours): 판단 시점에서 창 밖 결과는 현재 판단에 쓰지 않음(이전 기록으로만 감사에 남김)
  D4 SERIAL_CHANGE_ASSERTED: 창 안 결과 2회 이상 + 상한 초과 1회 이상일 때만 판정 입력을 인정, 아니면 UNCERTAIN(반복 측정 근거 없음)
  D5 같은 시각 충돌: 최신 시각(또는 같은 검사·같은 시각 묶음)에 결과가 여럿이고 판정이 엇갈리면 UNCERTAIN(CONFLICTING_SAME_TIME) — 사건 id 순서로 고르지 않음
"""
from __future__ import annotations

import b09paths  # noqa: F401

INTERP_VERSION = "finding_interp_b10a@0.2.0"
STATUS_OK = ("PRESENT", "ABSENT", "UNCERTAIN")


def _p(e) -> dict:
    return dict(e.provenance or ())


def _cmp(v, op, x) -> bool:
    if op == ">=":
        return v >= x
    if op == ">":
        return v > x
    if op == "<":
        return v < x
    if op == "<=":
        return v <= x
    if op == "range_incl":
        return x[0] <= v <= x[1]
    raise ValueError(op)


def _latest_group(pts):
    """최신 관측 시각의 결과 묶음(같은 시각 여러 결과 포함)."""
    t = max(e.observed_at for e in pts)
    return [e for e in pts if e.observed_at == t]


def _in_window(e, T, f):
    w = f.get("window_hours")
    return w is None or (e.observed_at is not None and (T - e.observed_at).total_seconds() <= w * 3600)


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


class Interp:
    def __init__(self, rv, T, prior_literals: dict, catalog: dict):
        self.T = T
        self.cat = catalog
        self.ev = [e for e in rv.usable()]
        self.lits = dict(prior_literals)            # literal → (status, why, parents)
        self.raw_by_concept = {}
        for e in self.ev:
            self.raw_by_concept.setdefault(e.concept, []).append(e)

    def unresolved(self, concepts, f):
        """결과 미확정(PENDING — 대기 또는 같은 시각 충돌) 사건이 창 안에 있는가 → 있으면 '미충족(ABSENT)'을 '보류'로 낮춘다."""
        return [e for c in concepts for e in self.raw_by_concept.get(f"RAW:{c}", []) if e.status == "PENDING" and (e.observed_at is None or _in_window(e, self.T, f))]

    def guard(self, res, concepts, f):
        if res and res[0] == "ABSENT":
            u = self.unresolved(concepts, f)
            if u:
                return ("UNCERTAIN", res[1] + f" — 단 결과 미확정 {len(u)}건(대기·충돌) 있음", res[2] + tuple(e.event_id for e in u))
        if res is None:
            u = self.unresolved(concepts, f)
            if u:
                return ("UNCERTAIN", f"결과 미확정 {len(u)}건(대기·충돌)", tuple(e.event_id for e in u))
        return res

    # ── 원 사건 조회 ──
    def labs(self, concept):
        return [e for e in self.raw_by_concept.get(f"RAW:{concept}", []) if e.status == "PRESENT"]

    def resulted(self, concept):
        return [e for e in self.labs(concept) if _p(e).get("b04_status") == "RESULTED" and isinstance(e.value, (int, float))]

    def obs(self, code):
        return sorted(self.raw_by_concept.get(code, []), key=lambda e: (e.observed_at or self.T, e.event_id))

    def lit_status(self, lit):
        neg = lit.startswith("-")
        lit = lit.lstrip("-")
        if lit in self.lits:
            st, ids = self.lits[lit][0], self.lits[lit][2]
        else:
            evs = [e for e in self.raw_by_concept.get(lit, [])]
            pos = [e for e in evs if e.status == "PRESENT"]
            negs = [e for e in evs if e.status == "ABSENT"]
            if pos and negs:
                st, ids = "UNCERTAIN", tuple(e.event_id for e in evs)
            elif pos:
                st, ids = "PRESENT", tuple(e.event_id for e in pos)
            elif negs:
                st, ids = "ABSENT", tuple(e.event_id for e in negs)
            else:
                st, ids = None, ()
        if neg and st in ("PRESENT", "ABSENT"):
            st = "ABSENT" if st == "PRESENT" else "PRESENT"
        return st, ids

    # ── 종류별 ──
    def LAB_THRESHOLD(self, f):
        spec = self.cat["concepts"].get(f["concept"], {})
        allp = self.labs(f["concept"])
        pts = self.resulted(f["concept"])
        if not allp:
            return None
        if not pts:
            return ("UNCERTAIN", "NO_RESULTED_VALUE(단위·방법·값 계약 미통과)", tuple(e.event_id for e in allp))
        pts = [e for e in pts if _in_window(e, self.T, f)]
        if not pts:
            return None                                          # 창 밖(이전) 결과뿐 — 현재 판단 자료 없음(음성 아님)
        grp = _latest_group(pts)
        last = sorted(grp, key=lambda e: e.event_id)[0]
        if f.get("unit") and any(e.unit not in (f["unit"], spec.get("canonical_unit")) for e in grp):
            return ("UNCERTAIN", f"UNIT_NOT_STANDARD:{last.unit}", tuple(e.event_id for e in grp))
        for c in f.get("uncertain_if_any") or []:
            st, ids = self.lit_status(c)
            if st == "PRESENT":
                return ("UNCERTAIN", f"INTERPRETATION_LIMITED_BY:{c}", tuple(e.event_id for e in grp) + ids)
        hits = {_cmp(e.value, f["op"], f["value"]) for e in grp}
        if len(hits) > 1:
            return ("UNCERTAIN", "CONFLICTING_SAME_TIME:" + ",".join(str(e.value) for e in grp), tuple(e.event_id for e in grp))
        hit = hits.pop()
        return ("PRESENT" if hit else "ABSENT", f"VALUE={','.join(str(e.value) for e in grp)}{last.unit or ''} {f['op']} {f['value']}", tuple(e.event_id for e in grp))

    def LAB_REF(self, f):
        pts = self.resulted(f["concept"])
        if not pts:
            allp = self.labs(f["concept"])
            return ("UNCERTAIN", "NO_RESULTED_VALUE", tuple(e.event_id for e in allp)) if allp else None
        pts = [e for e in pts if _in_window(e, self.T, f)]
        if not pts:
            return None
        grp = _latest_group(pts)
        res = set()
        for e in grp:
            bound = e.ref_low if f["direction"] == "LOW" else e.ref_high
            if bound is None:
                return ("UNCERTAIN", "REFERENCE_UNKNOWN", tuple(x.event_id for x in grp))
            res.add(e.value < bound if f["direction"] == "LOW" else e.value > bound)
        if len(res) > 1:
            return ("UNCERTAIN", "CONFLICTING_SAME_TIME:" + ",".join(str(e.value) for e in grp), tuple(e.event_id for e in grp))
        return ("PRESENT" if res.pop() else "ABSENT", f"VALUE={','.join(str(e.value) for e in grp)} vs ref", tuple(e.event_id for e in grp))

    def LAB_REF_ANY(self, f):
        pts = [e for c in f["concepts"] for e in self.resulted(c) if _in_window(e, self.T, f)]
        allp = [e for c in f["concepts"] for e in self.labs(c) if e.observed_at is None or _in_window(e, self.T, f)]
        if not allp:
            return None
        if not pts:
            return ("UNCERTAIN", "NO_RESULTED_VALUE(검사법·단위 등 계약 미통과)", tuple(e.event_id for e in allp))
        hi = lambda e: (e.ref_high if f["direction"] == "HIGH" else e.ref_low)  # noqa: E731
        known = [e for e in pts if hi(e) is not None]
        if not known:
            return ("UNCERTAIN", "REFERENCE_UNKNOWN", tuple(e.event_id for e in pts))
        byt = {}
        for e in known:
            byt.setdefault(e.observed_at, []).append(e)
        bad = {t for t, g in byt.items() if len({(e.value > hi(e) if f["direction"] == "HIGH" else e.value < hi(e)) for e in g}) > 1}
        known = [e for e in known if e.observed_at not in bad]                     # 같은 시각 판정 충돌 묶음은 쓰지 않음
        out = [e for e in known if (e.value > hi(e) if f["direction"] == "HIGH" else e.value < hi(e))]
        if bad and not out:
            return ("UNCERTAIN", f"CONFLICTING_SAME_TIME:{sorted(str(t) for t in bad)}", tuple(e.event_id for e in pts))
        if out:
            return ("PRESENT", f"{len(out)}/{len(known)} 결과가 검사실 기준 밖", tuple(e.event_id for e in out))
        return ("ABSENT" if len(known) == len(pts) else "UNCERTAIN", f"0/{len(known)} 결과가 기준 밖", tuple(e.event_id for e in known))

    def COUNT_DISTINCT(self, f, finds):
        hits, seen_any, conflicts = [], False, []
        for sub in f["of"]:
            sf = finds[sub]
            if sf["kind"] != "LAB_THRESHOLD":
                raise ValueError("COUNT_DISTINCT 는 LAB_THRESHOLD 하위만")
            st_sub = self.lits.get(sub)
            if st_sub and st_sub[0] == "UNCERTAIN" and "INTERPRETATION_LIMITED_BY" in st_sub[1]:
                continue                                       # 해석 제한 결과는 세지 않음
            groups = {}
            for e in self.resulted(sf["concept"]):
                if _in_window(e, self.T, sf):
                    groups.setdefault(e.observed_at, []).append(e)
            for t, grp in groups.items():
                seen_any = True
                outc = {_cmp(e.value, sf["op"], sf["value"]) for e in grp}
                if len(outc) > 1:
                    conflicts.append((sub, t))                   # 같은 검사·같은 시각 판정 충돌 — 세지 않음
                    continue
                if outc.pop():
                    hits.append((sub, t, ",".join(e.event_id for e in grp)))
        distinct = {(s, t) for s, t, _ in hits}
        if conflicts and len(distinct) < f["min"]:
            return ("UNCERTAIN", f"CONFLICTING_SAME_TIME:{conflicts} — 이상 결과 {len(distinct)}개", tuple(i for _, _, i in hits))
        ids = tuple(i for _, _, i in hits)
        if len(distinct) >= f["min"]:
            return ("PRESENT", f"이상 결과 {len(distinct)}개(검사·시점 구분)", ids)
        if distinct:
            return ("UNCERTAIN", f"이상 결과 {len(distinct)}개 — 확인 검사 필요(≥{f['min']})", ids)
        if seen_any:
            allids = tuple(e.event_id for sub in f["of"] for e in self.resulted(finds[sub]["concept"]))
            return ("ABSENT", "이상 결과 0개", allids)
        return None

    def ANY(self, f):
        sts = [(s, self.lit_status(s)) for s in f["of"]]
        pres = [x for x in sts if x[1][0] == "PRESENT"]
        if pres:
            return ("PRESENT", "PRESENT:" + ",".join(s for s, _ in pres), tuple(i for _, (st, ids) in pres for i in ids))
        known = [x for x in sts if x[1][0] is not None]
        if not known:
            return None
        if all(x[1][0] == "ABSENT" for x in sts):
            return ("ABSENT", "ALL_ABSENT", tuple(i for _, (st, ids) in sts for i in ids))
        return ("UNCERTAIN", "SOME_UNKNOWN:" + ",".join(s for s, (st, _) in sts if st != "ABSENT"), tuple(i for _, (st, ids) in known for i in ids))

    def OBS_THRESHOLD(self, f):
        evs = [e for e in self.obs(f["code"]) if e.status == "PRESENT"]
        if not evs:
            return None
        grp = _latest_group(evs) if all(e.observed_at for e in evs) else [evs[-1]]
        vals = [_num(e.value) for e in grp]
        ids = tuple(e.event_id for e in grp)
        if any(v is None for v in vals):
            return ("UNCERTAIN", f"NOT_NUMERIC:{[e.value for e in grp]}", ids)
        lo, hi = (f.get("valid") or [None, None])
        if any((lo is not None and v < lo) or (hi is not None and v > hi) for v in vals):
            return ("UNCERTAIN", f"INVALID_VALUE:{vals} 유효 범위 {f.get('valid')} 밖 — 기준 판정에 쓰지 않음", ids)
        outc = {_cmp(v, f["op"], f["value"]) for v in vals}
        if len(outc) > 1:
            return ("UNCERTAIN", f"CONFLICTING_SAME_TIME:{vals}", ids)
        return ("PRESENT" if outc.pop() else "ABSENT", f"VALUE={vals} {f['op']} {f['value']}", ids)

    def OBS_CATEGORY(self, f):
        evs = [e for e in self.obs(f["code"]) if e.status == "PRESENT"]
        if not evs:
            return None
        grp = _latest_group(evs) if all(e.observed_at for e in evs) else [evs[-1]]
        if len({str(e.value or "").strip().upper() for e in grp}) > 1:
            return ("UNCERTAIN", f"CONFLICTING_SAME_TIME:{[e.value for e in grp]}", tuple(e.event_id for e in grp))
        last = grp[0]
        v = str(last.value or "").strip().upper()
        if v in f["match"]:
            return ("PRESENT", f"CATEGORY={v}", (last.event_id,))
        if v in (f.get("uncertain") or []):
            return ("UNCERTAIN", f"CATEGORY={v}", (last.event_id,))
        if v in (f.get("known") or []):
            return ("ABSENT", f"CATEGORY={v}", (last.event_id,))
        return ("UNCERTAIN", f"UNKNOWN_CATEGORY={v}", (last.event_id,))

    def SERIAL_CHANGE_ASSERTED(self, f):
        a = [e for e in self.obs(f["assert_code"]) if e.status in ("PRESENT", "ABSENT")]
        pts = [e for c in f["concepts"] for e in self.resulted(c) if _in_window(e, self.T, f)]
        serial = len({e.observed_at for e in pts}) >= 2
        above = any(e.ref_high is not None and e.value > e.ref_high for e in pts)
        if a:
            last = a[-1]
            if last.status == "ABSENT":
                return ("ABSENT", "ASSERTED:ABSENT", (last.event_id,) + tuple(e.event_id for e in pts))
            if serial and above:
                return ("PRESENT", f"ASSERTED:PRESENT + 창 안 반복 측정 {len(pts)}회(상한 초과 포함)", (last.event_id,) + tuple(e.event_id for e in pts))
            return ("UNCERTAIN", f"판정 입력은 있으나 창({f.get('window_hours')}h) 안 반복 측정 근거 없음(결과 {len(pts)}회, 상한 초과 {above})",
                    (last.event_id,) + tuple(e.event_id for e in pts))
        if serial and above:
            return ("UNCERTAIN", f"결과 {len(pts)}회·상한 초과 있음 — 유의 변화 폭은 검사법별(판정 입력 필요)", tuple(e.event_id for e in pts))
        if serial and not above:
            return ("ABSENT", f"창 안 반복 측정 {len(pts)}회 모두 상한 이내", tuple(e.event_id for e in pts))
        return None


def interpret(rv, T, packs, prior_literals: dict, catalog: dict):
    """반환: (literal 사건 목록, audit{literal: [status, why, parents]}). 여러 질환이 같은 literal 을 정의하면 정의가 같아야 한다(다르면 오류)."""
    from md04.patient import Event
    finds = {}
    for p in packs:
        for k, f in (p.get("findings") or {}).items():
            if k in finds and finds[k] != f:
                raise ValueError(f"literal {k} 정의 충돌")
            finds[k] = f
    it = Interp(rv, T, prior_literals, catalog)
    out, audit = [], {}
    pending = dict(finds)
    for _round in range(6):                                   # 합성 literal(ANY·COUNT)이 다른 literal 에 의존 — 정의 순서와 무관하게 수렴
        progressed = False
        for k, f in list(pending.items()):
            deps = [d.lstrip("-") for d in (f.get("of") or [])] + list(f.get("uncertain_if_any") or [])
            if any(d in pending and d != k for d in deps):
                continue
            kind = f["kind"]
            res = it.COUNT_DISTINCT(f, finds) if kind == "COUNT_DISTINCT" else getattr(it, kind)(f)
            if kind in ("LAB_THRESHOLD", "LAB_REF"):
                res = it.guard(res, [f["concept"]], f)
            elif kind == "LAB_REF_ANY":
                res = it.guard(res, f["concepts"], f)
            elif kind == "COUNT_DISTINCT":
                res = it.guard(res, [finds[x]["concept"] for x in f["of"]], f)
            del pending[k]
            progressed = True
            if res is None:
                continue
            it.lits[k] = res
            audit[k] = [res[0], res[1], list(res[2])]
        if not pending or not progressed:
            break
    if pending:
        raise ValueError(f"literal 순환 의존 {sorted(pending)}")
    av = {e.event_id: (e.available_at or e.observed_at) for e in rv.events}
    for name, (st, why, par) in sorted(audit.items()):
        ts = [av.get(i) for i in par if av.get(i) is not None]
        a = min(max(ts), T) if ts else T
        out.append(Event(f"INT:B09:{name}", rv.patient_id, name, st, kind="LAB", observed_at=None, available_at=a,
                         provenance=(("b09_interp", INTERP_VERSION), ("parents", ",".join(par)), ("why", why))))
    return out, audit
