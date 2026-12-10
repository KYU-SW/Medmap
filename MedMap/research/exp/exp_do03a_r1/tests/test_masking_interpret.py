"""gate 1차 NEEDS_FIX 반영 검증: 공개 범위(판정 행 봉인), 두 변형·두 시점 통합 교차 가림 + 외부 공개 집합(01A 공개 PE_NEG 류) 역산,
8칸 초과 행, 구간화 사분위, 흐름 n 일관, 해석 규칙 수치, 대응 2×2, 층화, 코호트 불일치 시 공개 미작성, 재키 독립성, 즉시 중단."""
import copy
import random
import unittest
from datetime import timedelta

from _common import BASE, dx
import run_r1 as R
from r1.aggregate import (MASK, banded, case_rows, continuous, find_cross_leaks, interpret, paired_tables, public_aggregate,
                          sealed_aggregate)
from r1.structural import StructCase


def make_cases(n=30, icd9_idx=()):
    base = R.dry_run_cases()
    out = []
    for i in range(n):
        c = base[i % len(base)]
        k = f"c{i:03d}"
        rec = dx(k, "496", "ICD9CM") if i in icd9_idx else dx(k, "J449")
        out.append(StructCase(k, c.intime, c.t1, tuple(dict(r, case_key=k) for r in c.rows), (rec,)))
    return out


def run_both(cases):
    res, fl = {}, {}
    for v in R.VARIANTS_RUN:
        res[v], fl[v] = R.split_failed(R.evaluate(cases, v))
    return res, fl


MASKED_01A_TOKENS = ("DDIMER", "BNP", "SPO2", "TROPONIN", "TEMP", "SBP", "ECG", "COUGH", "HEMOPTYSIS", "SYNCOPE", "LEG", "UNILATERAL",
                     "ddimer", "bnp", "spo2", "hemoptysis", "unilateral", "within_7d", "|HR", "|RR", "conversion", "fidelity", "test_status",
                     "values_", "n_r1_evidence", "time_available", "excluded_after", "kg_outside", "|E|class", "|E|unknown", "inactive_rules", "Q4", "Q7")


class PublicMasking(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.G = set(range(25, 30))                                   # '양성군' 대역(외부 공개물이 여집합을 드러낸다고 가정)
        cls.cases = make_cases(30, icd9_idx=cls.G)
        cls.res, cls.fl = run_both(cls.cases)
        cls.flow = R.build_flow(30, 0, 30, cls.fl, cls.res)
        cls.keys = [c.case_key for c in cls.cases]
        cls.ext = [frozenset(f"c{i:03d}" for i in range(30) if i not in cls.G)]

    def _universe(self, extra=()):
        allk = sorted(set(self.keys) | {k for e in extra for k in e})
        idx = {k: i for i, k in enumerate(allk)}
        return lambda st: sum(1 << idx[k] for k in st)

    def _public_cells(self, pub, bits):
        rows = {}
        for v, ss in self.res.items():
            r, _e, _k = case_rows(ss)
            for name, cols in r.items():
                rows[f"{v}|{name}"] = cols
        cells = [(r, bits(rows[r][c]), pub["rows"][r][c] != MASK) for r in pub["rows"] for c in pub["rows"][r]]
        cells.append(("FLOW|n_struct", bits(self.keys), True))
        for v, ss in self.res.items():
            for tp in ("T0", "T1"):
                cells.append((f"FLOW|{v}|{tp}", bits({s["case_key"] for s in ss if s["tp"] == tp}), pub["flow"][v][tp]["n_ok"] != MASK))
        return cells, rows

    def test_enumerated_public_names_avoid_01a_masked_concepts(self):
        pub = public_aggregate(self.res, self.flow, external_cells=self.ext, struct_keys=self.keys)
        names = list(pub["rows"]) + list(pub["events"]) + list(pub["rates"])
        self.assertTrue(names)
        for n in names:
            for tok in MASKED_01A_TOKENS:
                self.assertNotIn(tok, n, n)
        allrows = {f"X|{r}" for ss in self.res.values() for r in case_rows(ss)[0]}
        self.assertTrue(any("ddimer" in r for r in allrows))           # 봉인 쪽에는 있음(열거가 실제로 그 행을 만든다)

    def test_invariants_and_no_leak_with_flow_and_external(self):
        pub = public_aggregate(self.res, self.flow, external_cells=self.ext, struct_keys=self.keys)
        for r, cols in pub["rows"].items():
            for v in cols.values():
                self.assertTrue(v == MASK or v == 0 or v >= 10, r)
            if any(v == MASK for v in cols.values()):
                self.assertTrue(all(v == MASK for v in cols.values()), r)
        bits = self._universe(self.ext)
        cells, _rows = self._public_cells(pub, bits)
        pubflow = {b for r, b, p in cells if r.startswith("FLOW") and p} | {bits(e) for e in self.ext}
        bad = [lk for lk in find_cross_leaks(cells + [("EXT|0", bits(self.ext[0]), True)], all_pairs=True)
               if not (lk[0].split("|")[0] in ("EXT", "FLOW") and lk[1].split("|")[0] in ("EXT", "FLOW") and "FLOW|n_struct" in (lk[0], lk[1]))
               and not ((lk[0].split("|")[0] not in ("EXT", "FLOW")) ^ (lk[1].split("|")[0] not in ("EXT", "FLOW"))
                        and (lk[3] if lk[0].split("|")[0] not in ("EXT", "FLOW") else lk[4]) in pubflow)]
        self.assertEqual(bad, [])

    def test_attack_total_minus_01a_pe_neg_ddimer(self):
        """공격 재현: '전체 D-dimer 결과 있음 − 01A 공개 PE_NEG|ddimer_result_available_at_T1=True' = 양성군 D-dimer 수(1~9).
        R1 이 D-dimer 결과 행을 공개하면 역산되고(봉인 행으로 확인), 실제 공개물에는 그런 칸이 없다."""
        rng = random.Random(3)
        dd = {i for i in range(30) if rng.random() < 0.7} | {25, 26, 27}
        base = R.dry_run_cases()
        cases = []
        for i in range(30):
            c = base[1]                                                  # 01A 합성 사례 2: D-dimer 행 있음
            k = f"c{i:03d}"
            rows = tuple(dict(r, case_key=k) for r in c.rows if (r["concept"] != "DDIMER" or i in dd))
            cases.append(StructCase(k, c.intime, c.t1, rows, (dx(k, "J449"),)))
        res, fl = run_both(cases)
        flow = R.build_flow(30, 0, 30, fl, res)
        ext_pe_neg_dd = frozenset(f"c{i:03d}" for i in dd if i not in self.G)       # 01A 공개 PE_NEG|ddimer True 에 해당
        rows = case_rows(res["LOCAL_TERM_CONFIRMED"])[0]
        allk = sorted({c.case_key for c in cases})
        idx = {k: i for i, k in enumerate(allk)}
        bits = lambda st: sum(1 << idx[k] for k in st)  # noqa: E731
        dd_cell = rows["T1|E|key|ddimer_positive"]["PRESENT|"] if "PRESENT|" in rows["T1|E|key|ddimer_positive"] else set()
        leak_if_public = find_cross_leaks([("T1|E|key|ddimer_positive", bits(dd_cell), True), ("EXT|0", bits(ext_pe_neg_dd), True)])
        self.assertTrue(leak_if_public)                                  # 공개했다면 역산 가능
        pub = public_aggregate(res, flow, external_cells=[ext_pe_neg_dd], struct_keys=allk)
        self.assertFalse([r for r in pub["rows"] if "ddimer" in r.lower()])
        per_v = {v: case_rows(ss)[0] for v, ss in res.items()}
        for r, cols in pub["rows"].items():
            v, name = r.split("|", 1)
            for c, val in cols.items():
                if val != MASK:
                    self.assertNotEqual(set(per_v[v][name][c]), set(dd_cell), r)

    def test_flow_external_leak_rule(self):
        res = {v: [s for s in ss if not (s["case_key"] in ("c000", "c001"))] for v, ss in self.res.items()}      # 2명 실패로 가정
        fl = {v: {"T0|ValueError": 2, "T1|ValueError": 2} for v in res}
        flow = R.build_flow(30, 0, 30, fl, res)
        ext = [frozenset(f"c{i:03d}" for i in range(2, 30) if i not in (2, 3, 4, 5, 6, 7))]            # 22명 ⊆ n_ok(28): 차 6
        pub = public_aggregate(res, flow, external_cells=ext, struct_keys=self.keys)
        for v in res:
            for tp in ("T0", "T1"):
                x = pub["flow"][v][tp]
                self.assertEqual(x["n_ok"], MASK)
                self.assertEqual(x["n_failed"], MASK)
                self.assertEqual(list(x["failed_by_type"]), ["TOTAL"])
                self.assertEqual(pub["rates"][f"{v}|{tp}|no_failure_rate"], MASK)
        self.assertEqual(pub["flow"]["n_struct"], 30)
        self.assertIn("_sealed_suppression", pub)

    def test_side_channel_moved_to_sealed(self):
        chk = {"n_cases_from_01a_loader": 30, "excluded_t1_not_before_reference": 0, "matches_01a_reported_counts": True}
        sd, pd = R.build_outputs("T", self.cases, chk, {}, self.ext, self.res, self.fl, {})
        txt = repr(pd)
        for tok in ("masked_rows", "wide_rows", "_sealed_suppression", "cross_suppression", "skipped_same"):
            self.assertNotIn(tok, txt)
        self.assertIn("masked_rows", sd["public_suppression"])

    def test_wide_rows_not_truncated(self):
        with self.assertRaises(ValueError):
            find_cross_leaks([("r", 1 << i, True) for i in range(9)])

    def test_banded_quartiles_and_flow_exact(self):
        pub = public_aggregate(self.res, self.flow, external_cells=self.ext, struct_keys=self.keys)
        for k, v in pub["continuous"].items():
            if v != MASK:
                self.assertRegex(v["median"], r"^\d+-\d+$")
                self.assertEqual(v["band_width"], 10)
        f = pub["flow"]
        for v in R.VARIANTS_RUN:
            for tp in ("T0", "T1"):
                if f[v][tp]["n_ok"] != MASK:
                    self.assertEqual(f[v][tp]["n_ok"] + f[v][tp]["n_failed"], f["n_struct"])
        self.assertEqual(banded({"T1|B|n_nodes": {"n": 12, "q1": 18, "median": 23, "q3": 31}})["T1|B|n_nodes"]["median"], "20-30")
        self.assertEqual(banded({"T1|B|n_nodes": {"n": 5, "q1": 1, "median": 2, "q3": 3}})["T1|B|n_nodes"], MASK)


class SealedExtras(unittest.TestCase):
    def test_paired_stratified_and_interpret(self):
        cases = make_cases(12, icd9_idx={0, 1, 2})
        res, fl = run_both(cases)
        p = paired_tables(res["LOCAL_TERM_CONFIRMED"], res["COHORT_DEFINITION"], "LOCAL_TERM_CONFIRMED", "COHORT_DEFINITION")
        self.assertEqual(p["discordant_code_systems"].get("T1|ICD9_ONLY"), 3)
        self.assertEqual(p["tables"]["T1|copd_record_reached_module|LOCAL_TERM_CONFIRMED=noxCOHORT_DEFINITION=yes"], 3)
        s = sealed_aggregate(res["LOCAL_TERM_CONFIRMED"])
        self.assertTrue(any("EXAC_WITHOUT_PRESENT" in k for k in s["stratified_by_exac_without_present"]))
        self.assertEqual(s["rows"]["T1|EXAC|hypothesis_active_without_copd_present"]["yes"], 3)
        it = interpret(res["LOCAL_TERM_CONFIRMED"], 12, fl["LOCAL_TERM_CONFIRMED"])
        self.assertIn("A", it["verdict"])
        self.assertNotIn("C", it["verdict"])                            # PRESERVED_UNVERIFIED(ICD-9 보존)는 C 아님
        bad = copy.deepcopy(res["LOCAL_TERM_CONFIRMED"])
        bad[0]["B"]["foreign"] = 1
        self.assertEqual(interpret(bad, 12, fl["LOCAL_TERM_CONFIRMED"])["verdict"], ["C"])
        lost = copy.deepcopy(res["LOCAL_TERM_CONFIRMED"])
        lost[0]["A"]["copd_records_lost"] = 1
        self.assertEqual(interpret(lost, 12, fl["LOCAL_TERM_CONFIRMED"])["verdict"], ["C"])
        ce = copy.deepcopy(res["LOCAL_TERM_CONFIRMED"])
        ce[0]["A"]["contract_errors"] = 1                               # 1/12 ≥ 5% → C
        self.assertEqual(interpret(ce, 12, fl["LOCAL_TERM_CONFIRMED"])["verdict"], ["C"])

    def test_t0_eq_t1_sealed_only(self):
        res, _fl = run_both(make_cases(10))
        s = sealed_aggregate(res["LOCAL_TERM_CONFIRMED"])
        self.assertIn("T1|T0EQ|t0_equals_t1", s["rows"])

    def test_cohort_mismatch_no_public(self):
        cases = make_cases(10)
        res, fl = run_both(cases)
        chk = {"n_cases_from_01a_loader": 10, "excluded_t1_not_before_reference": 0, "matches_01a_reported_counts": False}
        sd, pd = R.build_outputs("T", cases, chk, {}, [], res, fl, {})
        self.assertIsNone(pd)
        self.assertIn("interpretation", sd)


class RekeyAndAbort(unittest.TestCase):
    def _fake(self, labels):
        cases, cap = [], {"copd_latest": []}
        for i, lab in enumerate(labels):
            t = (BASE + timedelta(days=i)).replace(tzinfo=None)
            cases.append({"key": f"case_{i + 1:04d}", "label": lab, "intime": BASE + timedelta(days=i), "t1": BASE + timedelta(days=i, hours=3),
                          "ref_available_at": BASE + timedelta(days=i, hours=4), "rows": [{"case_key": f"case_{i + 1:04d}", "row_id": "1",
                                                                                            "concept": "CC_DYSPNEA", "value_category": "PRESENT",
                                                                                            "available_at": (BASE + timedelta(days=i)).isoformat()}]})
            cap["copd_latest"].append((t, t - timedelta(days=30), [(0, "adm", "J449", "10", t - timedelta(days=30))]))
        return cases, cap

    def test_rekey_independent_of_labels(self):
        from r1.cohort import to_struct
        labs1 = ["PE_NEG"] * 20 + ["PE_POS"] * 5                         # 01A 순서(라벨→시각)
        labs2 = ["PE_POS"] * 5 + ["PE_NEG"] * 20
        c1, cap1 = self._fake(labs1)
        c2, cap2 = self._fake(labs2)
        s1, chk1, ext1 = to_struct(c1, cap1, rng=random.Random(7))
        s2, _chk2, _ext2 = to_struct(c2, cap2, rng=random.Random(7))
        m1 = {c.intime: c.case_key for c in s1}
        m2 = {c.intime: c.case_key for c in s2}
        self.assertEqual(m1, m2)                                         # 같은 난수 → 같은 키: 라벨이 키 배정에 영향 없음
        order = [c.intime for c in s1]                                   # 새 키 순서 ≠ 01A 순서
        self.assertNotEqual(order, sorted(order))
        self.assertTrue(all(k.startswith("r1c_") for k in m1.values()))
        self.assertTrue(all(r["case_key"] == c.case_key for c in s1 for r in c.rows))
        self.assertTrue(all(d.patient_key == c.case_key and d.event_key.startswith(c.case_key) for c in s1 for d in c.copd_records))
        self.assertEqual(sorted(len(e) for e in ext1), [5, 20])
        self.assertNotIn("old_key", repr(chk1))
        self.assertFalse(any("case_0" in repr(c) for c in s1))         # 01A 키(라벨 순서) 미보존

    def test_rekey_differs_between_runs(self):
        from r1.cohort import new_keys
        self.assertNotEqual(new_keys(50), new_keys(50))

    def test_patient_mix_aborts_run(self):
        import r1.structural as S
        from r1.copd_mapping import PatientMixError
        orig = S.run_case

        def boom(*a, **k):
            raise PatientMixError("x")
        S.run_case = boom
        try:
            with self.assertRaises(PatientMixError):
                R.evaluate(make_cases(2), "LOCAL_TERM_CONFIRMED")
        finally:
            S.run_case = orig

    def test_hypothesis_id_patient_prefixed(self):
        from r1.structural import research_hypothesis
        self.assertTrue(research_hypothesis("r1c_0001", BASE).evidence_id.startswith("r1c_0001:"))


class RuleBoundary(unittest.TestCase):
    def _fake(self, n, t0_fail=(), t1_fail=(), pe_unknown=(), copd_unknown=()):
        ss = []
        for tp, fails in (("T0", t0_fail), ("T1", t1_fail)):
            for i in range(n):
                if i in fails:
                    continue
                ss.append({"tp": tp, "case_key": f"k{i}", "A": {"contract_errors": 0, "copd_records_lost": 0},
                           "B": {"kg_built": True, "foreign": 0, "source_missing": 0, "validator_formal_errors": {}},
                           "C": {"pe": {"status": "UNKNOWN" if i in pe_unknown else "SUPPORTED"},
                                 "copd": {"status": "UNKNOWN" if i in copd_unknown else "SUPPORTED"}},
                           "D": {"M2": {"pe": "HELD_UNKNOWN" if i in pe_unknown else "RETAINED", "copd": "HELD_UNKNOWN" if i in copd_unknown else "RETAINED"}}})
        failed = {**({"T0|X": len(t0_fail)} if t0_fail else {}), **({"T1|X": len(t1_fail)} if t1_fail else {})}
        return ss, failed

    def test_A_per_timepoint_not_case_joint(self):
        ss, f = self._fake(20, t0_fail={0}, t1_fail={1})                  # 시점별 19/20 = 0.95, 두 시점 결합 사례 단위면 18/20
        self.assertIn("A", interpret(ss, 20, f)["verdict"])

    def test_B_per_module_not_union(self):
        ss, f = self._fake(10, pe_unknown={0, 1, 2, 3}, copd_unknown={4, 5, 6, 7})   # 모듈별 0.4·0.4(합집합이면 0.8)
        self.assertNotIn("B", interpret(ss, 10, f)["verdict"])
        ss, f = self._fake(10, pe_unknown={0, 1, 2, 3, 4})               # PE 0.5 → B
        self.assertIn("B", interpret(ss, 10, f)["verdict"])

    def test_B_withheld_when_failures(self):
        ss, f = self._fake(20, t0_fail={0}, t1_fail={0}, pe_unknown=set(range(1, 15)))   # 실패 1/20 = 0.05
        v = interpret(ss, 20, f)["verdict"]
        self.assertIn("B_WITHHELD_FAILURES", v)
        self.assertNotIn("B", v)

    def test_rule_text_identical_in_three_places(self):
        from pathlib import Path
        from r1.aggregate import RULE_TEXT
        from _common import ROOT
        proto = (ROOT / "PROTOCOL.md").read_text(encoding="utf-8")
        self.assertIn(RULE_TEXT, proto)
        import yaml
        mf = ROOT.parents[1] / ".research-guardian/experiments/EXP-DO-03A-R1/manifest.yaml"
        self.assertIn(RULE_TEXT, yaml.safe_load(Path(mf).read_text(encoding="utf-8"))["success_criterion"])
        ss, f = self._fake(10)
        self.assertEqual(interpret(ss, 10, f)["rule"], RULE_TEXT)



class MinimalPublicFile(unittest.TestCase):
    """4차 공개 정책: 공개 파일 = 허용 키 5개, 수치 0, 실패·T1 제외·코호트 불일치면 미작성, 라벨 대역과 무관."""
    @classmethod
    def setUpClass(cls):
        cls.cases = make_cases(20)
        cls.res, cls.fl = run_both(cls.cases)
        cls.chk = {"n_cases_from_01a_loader": 20, "excluded_t1_not_before_reference": 0, "matches_01a_reported_counts": True}

    def _numbers(self, x):
        if isinstance(x, bool) or x is None or isinstance(x, str):
            return 0
        if isinstance(x, (int, float)):
            return 1
        if isinstance(x, dict):
            return sum(self._numbers(v) for v in x.values())
        if isinstance(x, (list, tuple)):
            return sum(self._numbers(v) for v in x)
        return 1

    def test_keys_exact_and_no_numbers(self):
        _sd, pd = R.build_outputs("T", self.cases, self.chk, {}, [], self.res, self.fl, {})
        self.assertEqual(tuple(pd), R.PUBLIC_KEYS)
        self.assertEqual(self._numbers(pd), 0)
        for labels in pd["interpretation_verdict"].values():
            self.assertTrue(set(labels) <= {"A", "B", "C", "B_WITHHELD_FAILURES", "NONE_OF_A_B"})
        for phrase in ("모듈 추가 ≠ CDSS 완성", "후향·단일기관", "356 은 독립 표본 아님"):
            self.assertIn(phrase, pd["interpretation_scope"])

    def _with_failure(self, fail_key):
        res = {v: [s for s in ss if not (s["case_key"] == fail_key and s["tp"] == "T1")] for v, ss in self.res.items()}
        fl = {v: {"T1|ValueError": 1} for v in res}
        return res, fl

    def test_failure_or_exclusion_blocks_public_file(self):
        res, fl = self._with_failure("c003")
        sd, pd = R.build_outputs("T", self.cases, self.chk, {}, [], res, fl, {})
        self.assertIsNone(pd)
        self.assertEqual(sd["public_file"]["blocked_by"], ["CASE_FAILURE_NONZERO"])
        chk = dict(self.chk, excluded_t1_not_before_reference=1)
        sd, pd = R.build_outputs("T", self.cases, chk, {}, [], self.res, self.fl, {})
        self.assertIsNone(pd)
        self.assertIn("T1_EXCLUSION_NONZERO", sd["public_file"]["blocked_by"])

    def test_public_output_label_independent(self):
        keys = [c.case_key for c in self.cases]
        band_a = [frozenset(keys[:15]), frozenset(keys[15:])]          # 실패 사례가 '음성' 대역
        band_b = [frozenset(keys[5:]), frozenset(keys[:5])]            # 실패 사례가 '양성' 대역
        res, fl = self._with_failure("c003")
        o1 = R.build_outputs("T", self.cases, self.chk, {}, band_a, res, fl, {})[1]
        o2 = R.build_outputs("T", self.cases, self.chk, {}, band_b, res, fl, {})[1]
        self.assertEqual(o1, o2)                                        # 둘 다 미작성
        p1 = R.build_outputs("T", self.cases, self.chk, {}, band_a, self.res, self.fl, {})[1]
        p2 = R.build_outputs("T", self.cases, self.chk, {}, band_b, self.res, self.fl, {})[1]
        self.assertEqual(p1, p2)
        self.assertIsNotNone(p1)

    def test_rule_boundaries_A_below_and_C_at_threshold(self):
        rb = RuleBoundary()
        ss, f = rb._fake(20, t0_fail={0, 1})                            # T0 18/20 = 0.90 < 0.95 → A 아님
        self.assertNotIn("A", interpret(ss, 20, f)["verdict"])
        ss, f = rb._fake(20)
        ss[0]["A"]["contract_errors"] = 1                               # T0 계약 오류 1/20 = 0.05(분모 n_ok) → C
        self.assertEqual(interpret(ss, 20, f)["verdict"], ["C"])
        ss, f = rb._fake(21)
        ss[0]["A"]["contract_errors"] = 1                               # 1/21 < 0.05 → C 아님
        self.assertNotEqual(interpret(ss, 21, f)["verdict"], ["C"])

    def test_B_withheld_single_timepoint_boundary(self):
        rb = RuleBoundary()
        ss, f = rb._fake(20, t0_fail={0}, pe_unknown=set(range(1, 15)))      # T0 만 실패 1/20 = 0.05 → B 보류
        self.assertIn("B_WITHHELD_FAILURES", interpret(ss, 20, f)["verdict"])
        ss, f = rb._fake(21, t0_fail={0}, pe_unknown=set(range(1, 16)))      # 1/21 < 0.05 → 보류 아님
        v = interpret(ss, 21, f)["verdict"]
        self.assertIn("B", v)
        self.assertNotIn("B_WITHHELD_FAILURES", v)

    def test_A_boundary_at_n_struct_178(self):
        rb = RuleBoundary()
        ss, f = rb._fake(178)
        for s_ in ss:
            if s_["tp"] == "T0" and int(s_["case_key"][1:]) < 9:
                s_["B"]["kg_built"] = False                                # 169/178 = 0.949 → A 아님
        self.assertNotIn("A", interpret(ss, 178, f)["verdict"])
        ss, f = rb._fake(178)
        for s_ in ss:
            if s_["tp"] == "T0" and int(s_["case_key"][1:]) < 8:
                s_["B"]["kg_built"] = False                                # 170/178 = 0.955 → A
        self.assertIn("A", interpret(ss, 178, f)["verdict"])

    def test_public_verdict_only_C_A_AB_under_public_conditions(self):
        _sd, pd = R.build_outputs("T", self.cases, self.chk, {}, [], self.res, self.fl, {})
        for labels in pd["interpretation_verdict"].values():
            self.assertIn(sorted(labels), (["C"], ["A"], ["A", "B"]))

    def test_preview_continuous_has_no_n(self):
        sd, _pd = R.build_outputs("T", self.cases, self.chk, {}, [], self.res, self.fl, {})
        for k, v in sd["masked_preview_internal"]["continuous"].items():
            if v != MASK:
                self.assertNotIn("n", v, k)


if __name__ == "__main__":
    unittest.main()
