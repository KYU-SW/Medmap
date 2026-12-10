"""BASE-09 시험: 질환별 대표 사례·경계(expected_b09.yaml, 실행 전 손 계산) + 재평가 + 가설 자기 지지·누출·환자 혼입 + 새 질환 등록(코드 무수정) + 출처 대조 + BASE-08 동일 입력 일치."""
from __future__ import annotations

import copy
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import b09paths  # noqa: E402,F401
import yaml  # noqa: E402

import cases_b09 as CB  # noqa: E402
import registry_b09 as R  # noqa: E402
import service_b09 as S9  # noqa: E402

EXP = yaml.safe_load((HERE / "expected_b09.yaml").read_text(encoding="utf-8"))["cases"]
_OUT = {}


def run(cid):
    if cid not in _OUT:
        _OUT[cid] = S9.review(copy.deepcopy(CB.CASES[cid]))
    return _OUT[cid]


def ids(rows):
    return {x["event_id"] for x in rows}


class TestCases(unittest.TestCase):
    def check(self, cid):
        exp = EXP[cid]["expect"]
        o = run(cid)
        self.assertEqual(o["status"], "OK", cid)
        for pre in exp.get("dropped", []):
            self.assertTrue(any(str(d["reason"]).startswith(pre) for d in o["input_dropped"]), f"{cid} dropped {pre}: {o['input_dropped']}")
        if exp.get("unsupported"):
            self.assertTrue(o["unsupported_working_diagnoses"], cid)
            for b in o["reviews"]:                               # 미지원 질환 = 평가 불가 블록(BASE-05 설계), 미설명(E)·지지 판정 없음
                self.assertEqual(b["support_level"], "NOT_SUPPORTED", cid)
                self.assertEqual(b["existence"]["status"], "NOT_EVALUABLE", cid)
                self.assertEqual(b["unexplained"] + b["supporting"], [], cid)
            return
        if exp.get("multi"):
            got = {b["label"]: b["existence"]["status"] for b in o["reviews"]}
            for lab, pre in exp["multi"].items():
                self.assertTrue(got[lab].startswith(pre), f"{cid} {lab}: {got[lab]}")
            return
        self.assertEqual(len(o["reviews"]), 1, cid)
        b = o["reviews"][0]
        self.assertTrue(b["existence"]["status"].startswith(exp["existence"]), f"{cid}: {b['existence']['status']} (기대 {exp['existence']})")
        for cat, key in (("A", "supporting"), ("B", "compatible"), ("C", "weakening"), ("D", "contradicting")):
            if f"cat_{cat}" in exp:
                self.assertTrue(set(exp[f"cat_{cat}"]) <= ids(b[key]), f"{cid} {cat}: {ids(b[key])}")
        if "diff_has" in exp:
            got = {x["candidate"] for x in b["differential"]["candidates"]} | {x["candidate"] for x in b["differential"]["coexistence_reviews"]}
            self.assertTrue(set(exp["diff_has"]) <= got, f"{cid} diff {got}")
        if "info_has" in exp:
            items = " | ".join(i["item"] for k in ("criteria", "severity", "interpretation", "differential") for i in (b["info_needs"] or {}).get(k, []))
            for s in exp["info_has"]:
                self.assertIn(s, items, f"{cid} info")
        if "subtype" in exp:
            got = {x["id"] for x in (b["severity"] or {}).get("items", []) if x["status"] == "PRESENT"}
            self.assertTrue(set(exp["subtype"]) <= got, f"{cid} subtype {got}")
        if "pack_safety" in exp:
            self.assertTrue(set(exp["pack_safety"]) <= {x["id"] for x in b["pack_safety"] or []}, cid)
        if "excl" in exp:
            self.assertTrue(set(exp["excl"]) <= {x["literal"] for x in b["applicability_exclusions"] or []}, cid)
        # 공통 불변식: 가설 자기 지지 0, 확률 표현 없음, 연구용 표시
        self.assertEqual(o["hypothesis_leaks"], 0, cid)
        self.assertEqual(o["self_support_violations"], 0, cid)
        self.assertTrue(o["research_only"])


for _cid in EXP:
    setattr(TestCases, f"test_{_cid.replace('-', '_')}", (lambda c: lambda self: self.check(c))(_cid))


class TestFlow(unittest.TestCase):
    def test_reevaluation_changes(self):
        o = S9.review({**copy.deepcopy(CB.REEVAL["current"]), "previous": copy.deepcopy(CB.REEVAL["previous"])})
        ch = {c["item"]: c for c in o["changes_from_previous"]["changes"]}
        self.assertIn("COPD 급성 악화", ch)
        self.assertTrue(ch["COPD 급성 악화"]["before"]["existence"].startswith("INSUFFICIENT"))
        self.assertEqual(ch["COPD 급성 악화"]["after"]["existence"], "CRITERIA_MET")

    def test_hypothesis_only_never_supports(self):
        """의사 가설만(환자 자료 없음) → 모든 묶음 질환에서 기준 충족·지지 근거 0, 가설 누출 0."""
        for p in R.packs():
            o = S9.review({"patient_id": "H", "as_of": CB.T, "working_diagnoses": [{"label": p["labels"][0], "entered_at": CB.W}]})
            b = o["reviews"][0]
            self.assertFalse(b["existence"]["status"].startswith("CRITERIA_MET"), p["disease"])
            self.assertEqual(b["supporting"], [], p["disease"])
            self.assertEqual(o["hypothesis_leaks"], 0, p["disease"])
            self.assertEqual(o["self_support_violations"], 0, p["disease"])

    def test_hypothesis_change_does_not_change_evidence(self):
        """같은 자료에서 가설만 바꿔도 소견 literal(근거 층)은 같아야 한다."""
        a = S9.review(copy.deepcopy(CB.CASES["G-MULTI"]))
        b = S9.review({**copy.deepcopy(CB.CASES["G-MULTI"]), "working_diagnoses": [{"label": "COPD", "entered_at": CB.W}]})
        self.assertEqual(a["finding_literals"], b["finding_literals"])

    def test_patient_mix_blocked(self):
        r = copy.deepcopy(CB.CASES["PE-S"])
        r["observations"].append(CB.o("OBS:CTPA_RESULT", "NORMAL", patient_id="OTHER"))
        o = S9.review(r)
        self.assertEqual(o["status"], "BLOCKED_PATIENT_MIX")

    def test_unregistered_observation_dropped(self):
        r = copy.deepcopy(CB.CASES["PE-S"])
        r["observations"].append(CB.o("MM:SOMETHING_NOT_REGISTERED"))
        o = S9.review(r)
        self.assertTrue(any(d["reason"] == "UNSUPPORTED_OBSERVATION_CODE" for d in o["input_dropped"]))

    def test_lab_without_available_at_not_backfilled(self):
        o = run("G-AVAIL")
        self.assertNotIn("L1", o["evidence_index"])                      # 가용 시각 없는 FPG 는 근거 색인에도 없음
        self.assertEqual(o["finding_literals"].get("fpg_ge_126"), None)

    def test_organ_systems_covered(self):
        systems = {p["organ_system"].split("(")[0].split("·")[0] for p in R.packs()} | {"신장"}
        for s in ("호흡기", "심혈관", "대사", "혈액", "신장"):
            self.assertIn(s, systems)

    def test_support_levels_declared(self):
        sup = S9.support_table()
        for k, v in sup.items():
            self.assertIn(v["level"], R.LEVELS, k)
            self.assertNotEqual(v["level"], "L4", f"{k}: 독립 임상 검증 없음 — L4 금지")


HAVE_SOURCES = any((HERE.parent / "sources_local").glob("*.txt")) if (HERE.parent / "sources_local").exists() else False


class TestKnowledge(unittest.TestCase):
    @unittest.skipUnless(HAVE_SOURCES, "지침 원문 사본(sources_local) 없음 — 저작권으로 패키지 미포함, docs/SOURCES_FETCH_B10A.md 로 받은 뒤 실행")
    def test_source_files_hash(self):
        for x in R.verify_source_files():
            self.assertTrue(x["ok"], x)

    @unittest.skipUnless(HAVE_SOURCES, "지침 원문 사본 없음")
    def test_all_quotes_verified(self):
        rep = R.validate(list(R.packs()))
        bad = [(d, r) for d, rows in rep.items() for r in rows if r["status"] not in ("VERIFIED", "NO_QUOTE")]
        self.assertEqual(bad, [])

    @unittest.skipUnless(HAVE_SOURCES, "지침 원문 사본 없음")
    def test_quote_mutation_rejected(self):
        p = copy.deepcopy(R.packs()[0])
        p["criteria"][0]["source"]["quote"] = p["criteria"][0]["source"]["quote"] + " (조작된 문구)"
        with self.assertRaises(R.RegistryError):
            R.validate([p])

    def test_risk_factor_as_criterion_rejected(self):
        p = copy.deepcopy(R.pack_by_concept()["MM:PE"])
        p["criteria"].append({"id": "CX", "label_ko": "x", "all_of": ["MM:HX_VTE"], "source": p["criteria"][0]["source"]})
        with self.assertRaises(R.RegistryError):
            R.validate([p] + [q for q in R.packs() if q["disease"] != "MM:PE"])

    def test_hypothesis_premise_rejected(self):
        p = copy.deepcopy(R.pack_by_concept()["MM:PE"])
        p["criteria"][0]["all_of"] = ["hyp:MM:PE"]
        with self.assertRaises(R.RegistryError):
            R.validate([p] + [q for q in R.packs() if q["disease"] != "MM:PE"])


class TestRegistration(unittest.TestCase):
    """새 질환 등록 = 지식 파일만(질병 지식 묶음 YAML + 개념 1줄 + 이름). 공통 엔진·검토·서비스 코드 수정 없음."""

    def test_new_disease_by_files_only(self):
        import cases_b05 as C
        import engine_b09 as E9
        import review_b09 as RV
        from md04.model import module_from_dict
        from ontology.store import load_module
        tmp = Path(tempfile.mkdtemp(prefix="b09reg_"))
        pack = {"disease": "MM:TEST_ONLY_DISEASE", "module_id": "b09_testonly", "version": "0", "label_ko": "시험 전용 합성 질환(의학 지식 아님)", "labels": ["시험전용질환"],
                "priority": "TEST", "organ_system": "시험", "target_level": "L2", "activity_type": "CHRONIC",
                "definition": {"text_ko": "등록 경로 시험", "source": {"id": "B09-POLICY", "location": "시험", "quote": ""}},
                "findings": {"test_marker_high": {"kind": "OBS_THRESHOLD", "code": "OBS:TEST_MARKER", "op": ">=", "value": 10, "label_ko": "시험 표지 ≥ 10", "valid": [0, 1000],
                                                  "source": {"id": "B09-POLICY", "location": "시험", "quote": ""}}},
                "observations": {"OBS:TEST_MARKER": "시험 표지"},
                "differential_gap": {"kind": "KNOWLEDGE_GAP", "reason_ko": "시험 전용"}, "safety_scope": {"status": "NA", "reason_ko": "시험 전용"},
                "criteria": [{"id": "C1", "label_ko": "시험 표지 ≥ 10", "all_of": ["test_marker_high"], "source": {"id": "B09-POLICY", "location": "시험", "quote": ""}}]}
        (tmp / "test_only.yaml").write_text(yaml.safe_dump(pack, allow_unicode=True), encoding="utf-8")
        (tmp / "concepts.yaml").write_text(yaml.safe_dump({"module": "b09_test_concepts", "version": "0", "description": "시험", "sources": [],
                                                           "concepts": [{"concept_id": "MM:TEST_ONLY_DISEASE", "concept_type": "Disease", "label": "test only"}]},
                                                          allow_unicode=True), encoding="utf-8")
        p = R.load_pack(tmp / "test_only.yaml")
        R.validate(list(R.packs()) + [p])
        mod = module_from_dict(R.compile_module(p))
        cx = E9.context(extra_modules=[mod])
        load_module(cx.store03, tmp / "concepts.yaml")
        cx.b09_packs = tuple(R.packs()) + (p,)
        RV._INSTALLED.discard(id(cx))
        C.LOOKUP["시험전용질환"] = "MM:TEST_ONLY_DISEASE"
        for val, want in ((12, "CRITERIA_MET"), (5, "CRITERIA_NOT_MET")):
            case = S9.to_case({"patient_id": "R", "as_of": CB.T, "working_diagnoses": [{"label": "시험전용질환", "entered_at": CB.W}]})
            case["items"].append({"kind": "OBS", "rid": "O0", "code": "OBS:TEST_MARKER", "status": "PRESENT", "value": val, "at": S9.S8._dt("2150-03-10T08:00:00+00:00"),
                                  "available_at": S9.S8._dt("2150-03-10T08:00:00+00:00"), "patient": None})
            evs, labs, ws = S9.build(case, "PR")
            r = E9.run(cx, patient_key="PR", T=case["_T"], evidences=evs, lab_events=labs, working_diagnoses=ws, demographics={"age": 60, "sex": "M"}, encounter_key="E1")
            v = RV.review(cx, r, ws, case["_T"])
            b = v["reviews"][0]
            self.assertTrue(b["existence"]["status"].startswith(want), b["existence"]["status"])
            self.assertEqual(b["knowledge_status"], "B09_PACK_EXECUTABLE")
        del C.LOOKUP["시험전용질환"]


class TestBase08Parity(unittest.TestCase):
    """기존 AKI·CKD 경로: 같은 입력이면 BASE-08 서비스와 존재 판정·충족 기준이 같아야 한다(관찰 없음·가용 시각 있음)."""

    def test_aki_ckd_same_as_base08(self):
        import service_b08 as S8
        reqs = [{"patient_id": "A", "as_of": CB.T, "labs": [CB.lab("SCR", 1.0, "mg/dL", "2150-03-09T04:00:00+00:00", "2150-03-09T05:00:00+00:00"), CB.lab("SCR", 1.6, "mg/dL")],
                 "working_diagnoses": [{"label": "급성 신손상", "entered_at": CB.W}]},
                {"patient_id": "C", "as_of": CB.T, "demographics": {"age": 70, "sex": "M"},
                 "labs": [CB.lab("SCR", 1.6, "mg/dL", "2149-08-01T08:00:00+00:00", "2149-08-01T12:00:00+00:00"), CB.lab("SCR", 1.7, "mg/dL", "2149-12-01T08:00:00+00:00", "2149-12-01T12:00:00+00:00"),
                          CB.lab("SCR", 1.65, "mg/dL")], "working_diagnoses": [{"label": "만성 신장병", "entered_at": CB.W}]}]
        for q in reqs:
            a, b = S8.review(copy.deepcopy(q)), S9.review(copy.deepcopy(q))
            for x, y in zip(a["reviews"], b["reviews"]):
                self.assertEqual(x["existence"]["status"], y["existence"]["status"])
                self.assertEqual(sorted(map(str, x["certainty"]["criteria_met"])), sorted(map(str, y["certainty"]["criteria_met"])))
                self.assertEqual(ids(x["supporting"]), ids(y["supporting"]))


if __name__ == "__main__":
    unittest.main()
