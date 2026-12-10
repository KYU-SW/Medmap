"""b19fr 엔진 사본(exp/b19fr_engine_20261206) 수정 — 원본 base19_engine 은 건드리지 않음.
모든 변경은 환경변수/속성으로 켜야 동작(기본 = 원본과 같은 동작). 각 치환은 정확히 1회 일치해야 하며 아니면 중단."""
import sys
from pathlib import Path

ENG = Path(__file__).resolve().parents[2] / "b19fr_engine_20261206"
assert ENG.name == "b19fr_engine_20261206" and "base19_engine" not in str(ENG)


def patch(path, pairs):
    p = ENG / path
    s = p.read_text(encoding="utf-8")
    for old, new in pairs:
        n = s.count(old)
        if n != 1:
            sys.exit(f"[patch] {path}: 일치 {n}회 — 중단: {old[:80]!r}")
        s = s.replace(old, new)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(s, encoding="utf-8")
    tmp.replace(p)
    print("patched", path, len(pairs))


E = "engine_b19.py"
patch(E, [
    # 0. 플래그
    ("EPS = 1e-4\n",
     "EPS = 1e-4\n"
     "# ---- b19fr(80회차 최종 수정 실험) 플래그: 모두 기본 꺼짐 = 원본 동작 ----\n"
     "FR_TRACE = os.environ.get(\"B19FR_TRACE\", \"0\") == \"1\"                    # 관찰 전용 추적(판단 불변)\n"
     "FR_GENERIC = os.environ.get(\"B19FR_GENERIC_SEED_EXCLUDE\", \"0\") == \"1\"   # 일반 분류 용어를 후보 확장 씨앗에서 제외(근거 기록은 유지)\n"
     "FR_CC_CHIEF = os.environ.get(\"B19FR_CC_ONLY_CHIEF\", \"0\") == \"1\"         # 주호소 통계는 입력이 주호소로 지정한 소견에만\n"
     "FR_LABDIR = os.environ.get(\"B19FR_LABDIR\", \"0\") == \"1\"                  # 검사 이상 상태의 질환별/전체 비(lift) 기록(수치 근거 방향)\n"
     "FR_ASOF_STRICT = os.environ.get(\"B19FR_ASOF_STRICT\", \"0\") == \"1\"        # 잘못된 as_of = 오류, 없음 = NO_AS_OF 명시\n"
     "# 구체적 환자 소견이 아닌 일반 분류 용어(UMLS 개념). 'Pain'·'Lesion' 같은 실제 소견은 넣지 않음.\n"
     "GENERIC_SEEDS = frozenset({\"CUI_REDACTED\",  # Symptoms\n"
     "                           \"CUI_REDACTED\",  # Signs and Symptoms\n"
     "                           \"CUI_REDACTED\",  # Finding\n"
     "                           \"CUI_REDACTED\",  # Disease\n"
     "                           \"CUI_REDACTED\",  # Abnormal\n"
     "                           \"CUI_REDACTED\",  # Positive\n"
     "                           \"CUI_REDACTED\",  # Negative\n"
     "                           \"CUI_REDACTED\",  # Medical History\n"
     "                           \"CUI_REDACTED\"})  # No relatives\n"),
    # 1. 후보 생성: 일반어 씨앗 제외
    ("            if K.kind(f) == \"disease\":\n                routes[f].add(\"A_MENTIONED_DISEASE\")\n                continue\n            for d, rk, match in K.diseases_with_finding(f):",
     "            if K.kind(f) == \"disease\":\n                routes[f].add(\"A_MENTIONED_DISEASE\")\n                continue\n"
     "            if FR_GENERIC and f in GENERIC_SEEDS:   # b19fr: 일반 분류 용어는 후보 씨앗으로 쓰지 않음(소견 기록·근거 비교는 유지)\n"
     "                st.setdefault(\"fr_seed_excluded\", []).append(f)\n                continue\n"
     "            for d, rk, match in K.diseases_with_finding(f):"),
    # 2. 후보 생성: 주호소 통계 경로
    ("            if K.kind(f) == \"finding\":\n                for d in self.cclik.diseases_for(self.cc_cohort, f):",
     "            if FR_GENERIC and f in GENERIC_SEEDS:\n                continue\n"
     "            if FR_CC_CHIEF and f not in st.get(\"chief_complaint\", ()):   # b19fr: 주호소로 지정된 소견에만\n                continue\n"
     "            if K.kind(f) == \"finding\":\n                for d in self.cclik.diseases_for(self.cc_cohort, f):"),
    # 3. 근거 비교: 주호소 통계
    ("        for f, eid in st[\"present\"].items():\n            if K.kind(f) != \"finding\":\n                continue\n            r = self.cclik.p(self.cc_cohort, d, f)",
     "        for f, eid in st[\"present\"].items():\n            if K.kind(f) != \"finding\":\n                continue\n"
     "            if FR_CC_CHIEF and f not in st.get(\"chief_complaint\", ()):   # b19fr\n                continue\n"
     "            r = self.cclik.p(self.cc_cohort, d, f)"),
    # 4. 근거 비교: 검사 방향(lift) 기록
    ("                pv = self.lablik.p(self.lab_cohort, d, g, lstate)\n                if pv is not None:\n                    numeric[f\"LAB:{g}:{lstate}\"] = pv\n",
     "                pv = self.lablik.p(self.lab_cohort, d, g, lstate)\n                if pv is not None:\n                    numeric[f\"LAB:{g}:{lstate}\"] = pv\n"
     "                    if FR_LABDIR and lstate != \"NORMAL\":   # b19fr: 기존 통계의 전체 분포 대비 비(>1 = 그 질환에서 더 흔한 이상)\n"
     "                        pa = self.lablik.p_all(self.lab_cohort, g, lstate)\n"
     "                        if pa:\n                            lab_dir[f\"{g}:{lstate}\"] = pv / pa\n"),
    ("        sup, opp, unk, numeric = [], [], [], {}\n        prof_idx = {}",
     "        sup, opp, unk, numeric = [], [], [], {}\n        lab_dir = {}\n        prof_idx = {}"),
    ("        return {\"support\": sup, \"oppose\": opp, \"unrelated\": unk, \"numeric\": numeric, \"n_prof\": len(prof)}",
     "        _c = {\"support\": sup, \"oppose\": opp, \"unrelated\": unk, \"numeric\": numeric, \"n_prof\": len(prof)}\n"
     "        if FR_LABDIR:\n            _c[\"lab_dir\"] = lab_dir\n        return _c"),
    # 5. as_of
    ("        if not inp.get(\"as_of\"):\n            return evs\n        import dataclasses",
     "        if FR_ASOF_STRICT:   # b19fr: 없음은 명시, 빈 문자열·잘못된 값은 오류\n"
     "            if \"as_of\" not in inp or inp[\"as_of\"] is None:\n"
     "                self._fr_time_status = \"NO_AS_OF\"\n"
     "                tr.log(2, \"temporal\", len(evs), len(evs), \"NO_AS_OF — 시간 정보 없음(근거 시점 유효성 미검증)\")\n"
     "                return evs\n"
     "            if not isinstance(inp[\"as_of\"], str) or not inp[\"as_of\"].strip():\n"
     "                raise ValueError(\"as_of INVALID(빈 값)\")\n"
     "        if not inp.get(\"as_of\"):\n            return evs\n        import dataclasses"),
    ("            tr.log(2, \"temporal(04B R2 via temporal_b19)\", len(evs), len(evs), \"as_of INVALID(시간대 필요) — 거르지 않음\")\n            return evs",
     "            if FR_ASOF_STRICT:\n                raise ValueError(\"as_of INVALID(시간대 있는 ISO 시각 필요)\")\n"
     "            tr.log(2, \"temporal(04B R2 via temporal_b19)\", len(evs), len(evs), \"as_of INVALID(시간대 필요) — 거르지 않음\")\n            return evs"),
    # 6. prepare: 주호소 입력 + why 보존
    ("        routes, why = self.candidates(st, doctor, tr)\n",
     "        if FR_CC_CHIEF:   # b19fr: 주호소 = 입력이 명시한 개념만(본문 소견을 주호소로 추정하지 않음)\n"
     "            st[\"chief_complaint\"] = set(inp.get(\"chief_complaint_cids\") or [])\n"
     "        routes, why = self.candidates(st, doctor, tr)\n"),
    ("        return {\"tr\": tr, \"st\": st, \"doctor\": doctor, \"routes\": routes, \"comp\": comp, \"strong\": strong}",
     "        return {\"tr\": tr, \"st\": st, \"doctor\": doctor, \"routes\": routes, \"comp\": comp, \"strong\": strong, \"why\": why,\n"
     "                \"time_status\": getattr(self, \"_fr_time_status\", None)}"),
    # 7. finish: 정렬 대상 변형(수치 근거 지지 · 계층 단독 후보 처리)
    ("        scored = [d for d in strong if comp[d][\"support\"] or d in doctor or \"D_HISTORY\" in routes[d]]\n",
     "        scored = [d for d in strong if comp[d][\"support\"] or d in doctor or \"D_HISTORY\" in routes[d]]\n"
     "        fr_numsup, fr_hier_aux = [], []\n"
     "        if getattr(self, \"fr_numeric_support\", False):   # b19fr 실험4: 지지 서열 근거는 없지만 측정된 이상 검사가 기존 통계상 그 질환에서 더 흔한(lift>1) 후보\n"
     "            _sc = set(scored)\n"
     "            fr_numsup = [d for d in strong if d not in _sc and any(v > 1.0 for v in comp[d].get(\"lab_dir\", {}).values())]\n"
     "            scored = scored + fr_numsup\n"
     "        _hm = getattr(self, \"fr_hier_mode\", \"A\")\n"
     "        if _hm in (\"C\", \"D\"):   # b19fr 실험6: 계층 확장으로만 들어온 후보 — C: 보조 후보군(주 순위 뒤) · D: 근거 충분(지지 2개 이상 또는 등급 3 이상)만 주 순위\n"
     "            _why = P.get(\"why\") or {}\n"
     "            def _hier_only(d):\n"
     "                return (d not in doctor and routes[d] <= {\"A_FINDING\", \"C_LAB\", \"K_LIT\"} and _why.get(d)\n"
     "                        and all(m == \"HIER\" for _f, _rk, m in _why[d]))\n"
     "            def _enough(d):\n"
     "                return len(comp[d][\"support\"]) >= 2 or max([g for _f, g, *_r in comp[d][\"support\"]] or [0]) >= 3\n"
     "            fr_hier_aux = [d for d in scored if _hier_only(d) and (_hm == \"C\" or not _enough(d))]\n"
     "            _ha = set(fr_hier_aux)\n"
     "            scored = [d for d in scored if d not in _ha]\n"),
    ("        order, wins, ties = self.rank(scored + lit_promoted, comp, cohort=cohort, mode=rank_mode)\n",
     "        order, wins, ties = self.rank(scored + lit_promoted, comp, cohort=cohort, mode=rank_mode)\n"
     "        if fr_hier_aux:   # b19fr: 보조 후보군은 주 순위 뒤(그들끼리 같은 규칙으로 정렬) — 삭제 아님\n"
     "            h_order, h_wins, _ = self.rank(fr_hier_aux, comp, cohort=cohort, mode=rank_mode)\n"
     "            for d in fr_hier_aux:\n                wins[d] = 0\n"
     "            order = order + h_order\n"),
    ("        n_before = len(order)\n        if dedup_mode == \"name\":",
     "        fr_order_pre_dedup = list(order)\n        n_before = len(order)\n        if dedup_mode == \"name\":"),
    # 8. finish: 출력 + 추적
    ("        return {\"graph\": graph, \"kg_claims\": kg[\"claims\"],",
     "        _out = {\"graph\": graph, \"kg_claims\": kg[\"claims\"],"),
    ("\"n_num\": len(comp[d][\"numeric\"])} for d in order[:20]}}\n",
     "\"n_num\": len(comp[d][\"numeric\"])} for d in order[:20]}}\n"
     "        if FR_ASOF_STRICT:\n            _out[\"time_status\"] = P.get(\"time_status\") or \"AS_OF_APPLIED\"\n"
     "        if FR_TRACE or getattr(self, \"fr_trace\", False):   # b19fr: 관찰 전용 — 읽기만(판단 객체 수정 없음)\n"
     "            _out[\"fr\"] = {\"order_full\": list(order), \"order_pre_dedup\": fr_order_pre_dedup, \"strong\": list(strong), \"scored\": list(scored),\n"
     "                          \"lit_only\": list(lit_only), \"lit_weak\": list(lit_weak), \"numsup\": list(fr_numsup), \"hier_aux\": list(fr_hier_aux),\n"
     "                          \"wins\": dict(wins), \"ties\": {k: len(v) for k, v in ties.items()}, \"comp\": comp, \"routes\": routes, \"why\": P.get(\"why\"),\n"
     "                          \"cohort\": cohort, \"seed_excluded\": list(st.get(\"fr_seed_excluded\", [])), \"pending_confirm\": pending_confirm,\n"
     "                          \"h\": h, \"top\": list(top), \"st\": st}\n"
     "        return _out\n"),
])
# LabLik 전체 분포 비율(기존 표의 ALL 행 재사용)
patch(E, [
    ("    def _qrow(self, cohort, d, g):",
     "    def p_all(self, cohort, g, state):\n"
     "        \"\"\"b19fr: 같은 표의 ALL 행에서 그 상태 비율(평활 없음). 방향 판정 전용.\"\"\"\n"
     "        if not self.ok:\n            return None\n"
     "        a = self._row(cohort, \"ALL\", g)\n"
     "        if not a:\n            return None\n"
     "        ai = sum(a[1:])\n"
     "        if not ai:\n            return None\n"
     "        if state == \"ABNORMAL\":\n            return (a[1] + a[2] + a[3]) / ai\n"
     "        col = {\"ABNORMAL_HIGH\": 1, \"ABNORMAL_LOW\": 2}.get(state)\n"
     "        return a[col] / ai if col else None\n\n"
     "    def _qrow(self, cohort, d, g):"),
])
patch("knowledge_b19.py", [
    ("@lru_cache(maxsize=1)\ndef con():", "import os as _os\n_FR_DET = _os.environ.get(\"B19FR_DETERM\", \"0\") == \"1\"   # b19fr: 개수 제한 위치에서 안정 정렬\n\n\n@lru_cache(maxsize=1)\ndef con():"),
    ("sab IN ({','.join('?' * len(HIER_SABS))}) LIMIT 300\"", "sab IN ({','.join('?' * len(HIER_SABS))})\" + (\" ORDER BY child LIMIT 300\" if _FR_DET else \" LIMIT 300\")"),
    ("        ids = list(ids)[:400]", "        ids = (sorted(ids) if _FR_DET else list(ids))[:400]"),
])
