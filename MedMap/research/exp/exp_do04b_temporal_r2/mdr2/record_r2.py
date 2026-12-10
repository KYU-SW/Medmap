"""04B-TEMPORAL-R2 기록 계층 = TemporalRecord(무수정) 하위 클래스. _build 만 다시 쓴다(아래 3건 외에는 같은 규칙).

수정 전 재현(outputs/repro_corr_before_*_v2, TEMP-B3 record_t):
  K04e 여러 단계 정정(x←c1←c2)을 역순으로 입력하면 c1 이 먼저 SUPERSEDED 로 표시되고, 'eid in excl' 검사 때문에 c1 의 x 대체가 건너뛰어져 x 가 되살아남
       (입력 순서 의존). → 정정 기록이 그 자체로 대체됐더라도(SUPERSEDED) 그 기록이 판단 시점에 알려졌으면 대상 대체는 유지. 건너뛰는 것은 미래·철회 정정뿐.
  K05  정정 기록이 철회되면 원 기록을 그대로 되살림 → 정정·철회 관계 불명 = 원 기록 미확인(CORRECTION_RETRACTED). 정정 기록 철회가 미래면 정정 유지.
  K08  같은 사건 id 를 제자리 수정(corrected_at 미래, supersedes 없음): 판단 시점에는 이전 판이 있었는데 내용을 모름 → 기존은 '기록 없음'(미래 제외)
       → 미확인(PRIOR_VERSION_CONTENT_UNKNOWN). 이전 판의 원래 가용 시점(available_at·documented_at·observed_at)이 판단 시점 이전일 때만.
F3(정정 시점 검사) 미검출 원인(코드): 정정 기록은 대체 단계 전에 이미 미래 제외(excl)·시각 불명(unc)으로 걸러지므로,
  대체 단계의 known() 에 도달하는 정정은 항상 가용 시점 ≤ T — correction_known 은 결과를 바꿀 수 없는 중복 검사. 제거하지 않고 둔다.
"""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime

import _paths  # noqa: F401
from mdtemp import record_t as RT

R2_POLICY = "record_r2@2026-11-27(" + RT.TIME_POLICY_VERSION + ")"


def base_availability(e):
    """제자리 수정 전 판의 가용 시점(corrected_at 제외)."""
    p = RT._prov(e)
    ts = [RT.parse_dt(e.available_at), RT.parse_dt(p.get("documented_at"))]
    if "INVALID" in ts:
        return "INVALID"
    ts = [x for x in ts if x is not None]
    return max(ts) if ts else RT.parse_dt(e.observed_at)


class R2Record(RT.TemporalRecord):
    def _build(self):
        self.excluded_reasons, self.uncertain_reasons = {}, {}
        prov = {e.event_id: RT._prov(e) for e in self.events}
        by_id = {e.event_id: e for e in self.events}

        def avail(e):
            if e.kind == "HYPOTHESIS" and e.hyp_origin == "EXPERIMENTAL" and RT.availability(e) is None:
                return self.as_of
            return RT.availability(e)

        unc, excl = {}, {}
        for e in self.events:
            t = avail(e)
            if t == "INVALID":
                unc[e.event_id] = "TIME_INVALID"
            elif t is None:
                unc[e.event_id] = "TIME_UNCERTAIN"
            elif RT.is_future(t, self.as_of):
                p = prov[e.event_id]
                b = base_availability(e)
                if p.get("corrected_at") and not p.get("supersedes") and isinstance(b, datetime) and b <= self.as_of:
                    unc[e.event_id] = "PRIOR_VERSION_CONTENT_UNKNOWN"          # K08
                else:
                    excl[e.event_id] = "AVAILABLE_AFTER_AS_OF"
        retracted_corr = set()
        for eid, p in prov.items():
            if eid in excl or eid in unc:
                continue
            if str(p.get("retracted", "")).lower() == "true":
                ra = RT.parse_dt(p.get("retracted_at"))
                if ra is None or ra == "INVALID":
                    unc[eid] = "RETRACTION_TIME_UNCERTAIN"
                elif RT.retraction_applies(ra, self.as_of):
                    excl[eid] = "RETRACTED"
                    if p.get("supersedes"):
                        retracted_corr.add(eid)
        for eid in sorted(prov):                                                 # 결정론적 순서(K04e)
            p = prov[eid]
            tgt = p.get("supersedes")
            if not tgt or tgt not in by_id:
                continue
            if excl.get(eid) == "AVAILABLE_AFTER_AS_OF":
                continue
            if eid in retracted_corr:
                if tgt not in excl:
                    unc[tgt] = "CORRECTION_RETRACTED"                              # K05
                continue
            if eid in unc:
                if unc[eid] in ("TIME_UNCERTAIN", "TIME_INVALID", "RETRACTION_TIME_UNCERTAIN") and tgt not in excl:
                    unc[tgt] = "CORRECTION_TIME_UNCERTAIN"
                continue
            if RT.correction_known(avail(by_id[eid]), self.as_of) and excl.get(tgt) not in ("RETRACTED",):
                excl[tgt] = "SUPERSEDED"
                unc.pop(tgt, None)
        self._index, self.merged_duplicates, self.excluded_after_as_of = {}, [], []
        seen_key = {}
        for e in sorted(self.events, key=lambda x: x.event_id):
            if e.event_id in excl:
                self.excluded_reasons[e.event_id] = excl[e.event_id]
                if excl[e.event_id] == "AVAILABLE_AFTER_AS_OF":
                    self.excluded_after_as_of.append(e.event_id)
                continue
            if e.kind in ("DISCHARGE_DX", "FINAL_DX"):
                self.excluded_after_as_of.append(e.event_id)
                self.excluded_reasons[e.event_id] = "POST_HOC_DIAGNOSIS"
                continue
            if e.event_id in unc:
                self.uncertain_reasons[e.event_id] = unc[e.event_id]
                e = replace(e, status="UNCERTAIN", available_at=None, observed_at=None, source_event_key=None,
                            provenance=tuple(e.provenance) + (("why", unc[e.event_id]),))
            if e.source_event_key:
                k = (e.source_event_key, e.concept, e.status)
                if k in seen_key:
                    self.merged_duplicates.append((seen_key[k], e.event_id))
                    continue
                seen_key[k] = e.event_id
            self._index.setdefault(e.concept, []).append(e)
        self._by_concept_all = {}
        for e in self.events:
            self._by_concept_all.setdefault(e.concept, []).append(e)
        directives = sorted((eid, str(p.get("supersedes", "")), str(p.get("retracted", "")), str(RT.utc(p.get("retracted_at"))),
                             str(RT.utc(p.get("corrected_at")))) for eid, p in prov.items()
                            if p.get("supersedes") or p.get("retracted") or p.get("corrected_at"))
        self._directives_hash = RT._h([R2_POLICY, directives])
        self._chash, self._sig = {}, {}
        self._orig = by_id

    def effective_signature(self, concept: str, logic_only: bool = False) -> str:
        return RT._h([R2_POLICY, super().effective_signature(concept, logic_only)])

    def time_points(self):
        pts = list(super().time_points())
        for e in self.events:
            ca = RT.parse_dt(RT._prov(e).get("corrected_at"))
            if isinstance(ca, datetime):
                pts.append((ca, e.concept))
        return pts


def as_r2(record) -> R2Record:
    if type(record) is R2Record:
        return record
    return R2Record(record.patient_id, record.as_of, tuple(record.events))
