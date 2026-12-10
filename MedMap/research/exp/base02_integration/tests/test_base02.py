"""BASE-02 통합 의료정보 계층 시험(합성 입력만, 실데이터 없음)."""
from __future__ import annotations

import copy
import json
import os
import sys
import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

os.environ["MEDMAP_UNITTEST_NEVER_REALDATA"] = "1"
HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import b02paths  # noqa: E402,F401
import adapter_lab as AL  # noqa: E402
import adapter_mimic as AM  # noqa: E402
import adapter_product as AP  # noqa: E402
import adapter_team as AT  # noqa: E402
import hypothesis as H  # noqa: E402
import mapping_tables as M  # noqa: E402
import merge as MG  # noqa: E402
import ucontract as U  # noqa: E402
from contract import AssertionStatus as AS, MappingStatus as MS, PermittedUse as PU  # noqa: E402
from hybrid.schema import AssertedBy, DxStatus  # noqa: E402

F = HERE / "fixtures"
UTC = timezone.utc
T = datetime(2150, 3, 1, 10, 0, tzinfo=UTC)
PK, ENC = "synP1", "enc:synP1"


def team():
    return AT.convert(json.loads((F / "team_records.json").read_text(encoding="utf-8"))[0])


def product(name="session_A", include_not_asked=False):
    return AP.convert(json.loads((F / "product_sessions.json").read_text(encoding="utf-8"))[name], patient_key=PK, encounter_key=ENC,
                      session_id=f"prod:{name}", received_at=datetime(2150, 3, 1, 8, 30, tzinfo=UTC), include_not_asked=include_not_asked)


def labs(as_of=None):
    return [AL.convert(d, patient_key=PK, encounter_key=ENC, record_id=f"lab:{i}", as_of=as_of) for i, d in enumerate(json.loads((F / "lab_v0.json").read_text()))]


def wds(n=3):
    out = []
    for w in json.loads((F / "wd_inputs.json").read_text(encoding="utf-8"))[:n]:
        out.append(H.from_doctor_input(patient_key=PK, encounter_key=ENC, input_id=w["input_id"], label=w["label"], entered_at=datetime.fromisoformat(w["entered_at"]),
                                       concept_lookup={"폐색전증": "MM:PE"}, certainty=w.get("certainty", "UNKNOWN"), action=w.get("action", "SET"), supersedes=w.get("supersedes")))
    return out


def by(es, key):
    return {e.evidence_id: e for e in es}[key]


class FieldAndSemantics(unittest.TestCase):
    def test_original_fields_preserved_and_semantics_consistent(self):
        es = team() + product() + [e for e, _ in labs()]
        for e in es:
            self.assertEqual(U.check_semantics(e), [], e.evidence_id)
            self.assertIn("source_raw", e.provenance)
            self.assertTrue(e.provenance.get("mapping_basis") is not None)
        s0 = by(team(), "team:r1:sym0")
        d = s0.provenance["symptom_detail"]
        self.assertEqual((d["onset"], d["onset_date"], d["severity"], d["trend"], d["source_text"]), ("어제부터", "2150-02-28", "심함", "worsening", "어제부터 숨이 많이 차요"))
        self.assertEqual(s0.observed_at, datetime(2150, 3, 1, 8, 5, tzinfo=UTC))          # onset_date 를 관측 시각으로 쓰지 않음

    def test_multi_select_and_categorical_not_collapsed(self):
        p = product()
        self.assertEqual(by(p, "prod:session_A:E_55").provenance["values"], ["V_14", "V_15"])
        self.assertEqual(U.info_state_of(by(p, "prod:session_A:E_55")), "VALUE")
        self.assertEqual(by(p, "prod:session_A:E_56").provenance["values"], ["6"])

    def test_ten_states_distinct(self):
        p, t = product(), team()
        pb = product("session_B")
        st = {
            "PRESENT": U.info_state_of(by(p, "prod:session_A:E_201")), "ABSENT": U.info_state_of(by(p, "prod:session_A:E_45")),
            "UNCERTAIN": U.info_state_of(by(t, "team:r1:sym2")), "PAST": U.info_state_of(by(t, "team:r1:hx0")),
            "OTHER_PERSON": U.info_state_of(by(t, "team:r1:oth0")), "NOT_APPLICABLE": U.info_state_of(by(pb, "prod:session_B:E_56")),
            "PATIENT_UNKNOWN": U.info_state_of(by(p, "prod:session_A:E_204"))}
        for k, v in st.items():
            self.assertEqual(k, v)
        na = [e for e in product(include_not_asked=True) if U.info_state_of(e) == "NOT_ASKED"]
        self.assertGreater(len(na), 100)
        self.assertTrue(all(e.assertion_status is AS.NOT_MENTIONED for e in na))
        L = {e.evidence_id: e for e, _ in labs()}
        self.assertEqual(U.info_state_of(L["lab:2"]), "RESULT_PENDING")
        self.assertEqual(U.info_state_of(L["lab:3"]), "NOT_RECORDED")
        c = U.make(patient_key=PK, evidence_id="c1", source_record_key="c1", source_type="TEAM_APP_INTAKE", source_version="t", concept_id="MM:CC_COUGH",
                   concept_type="Symptom", mapping=MS.EXACT_MATCH, info_state="CONDITIONAL", source_raw="기침하면 병원에 오세요", usability="ENGINE_INPUT",
                   mapping_basis="t", available_at=T)
        back = U.from_legacy(U.to_legacy(c).evidence)
        self.assertEqual(back.assertion_status, AS.CONDITIONAL)
        self.assertEqual(U.info_state_of(back), "CONDITIONAL")
        missing = [e for e in product(include_not_asked=True) + [x for x, _ in labs()] if U.info_state_of(e) in ("NOT_ASKED", "NOT_RECORDED", "RESULT_PENDING",
                                                                                                                "PATIENT_UNKNOWN", "NOT_APPLICABLE")]
        self.assertFalse([e for e in missing if e.assertion_status is AS.ABSENT])                  # 미확인 → 음성 변환 없음
        self.assertEqual(by(t, "team:r1:oth0").experiencer, "FAMILY")


class TimeSourceUnit(unittest.TestCase):
    def test_roundtrip_legacy_lossless(self):
        for e in team() + product() + [x for x, _ in labs()]:
            b = U.to_legacy(e)
            if b.evidence is None:
                continue
            self.assertEqual(U.from_legacy(b.evidence, b.measurement), e, e.evidence_id)

    def test_time_fields(self):
        L = {e.evidence_id: e for e, _ in labs()}
        e = L["lab:0"]
        self.assertEqual((e.observed_at, e.available_at), (datetime(2150, 3, 1, 8, 20, tzinfo=UTC), datetime(2150, 3, 1, 9, 5, tzinfo=UTC)))
        self.assertEqual(e.provenance["ordered_at"], "2150-03-01T08:10:00+00:00")
        p = by(product(), "prod:session_A:E_201")
        self.assertIsNone(p.observed_at)                                                            # 제품 세션 관측 시각 모름 — 대체 안 함
        rec = json.loads((F / "team_records.json").read_text())[0]
        rec["recorded_at"] = "2150-03-01T08:05:00"
        with self.assertRaises(U.ContractError):
            AT.convert(rec)                                                                         # 시간대 없는 시각은 추정하지 않음

    def test_as_of_projection_pending_not_negative(self):
        L = {e.evidence_id: (e, ev) for e, ev in labs(as_of=datetime(2150, 3, 1, 8, 30, tzinfo=UTC))}
        e, ev = L["lab:0"]
        self.assertEqual(U.info_state_of(e), "RESULT_PENDING")
        self.assertEqual(ev.status, "PENDING")
        self.assertIsNone(ev.value)

    def test_units_and_source(self):
        L = {e.evidence_id: (e, ev) for e, ev in labs()}
        e, ev = L["lab:0"]
        self.assertEqual((e.measurement_unit, ev.unit, ev.value, ev.concept), ("mg/dL", "mg/dL", 1.9, "RAW:CREATININE"))
        d = dict(json.loads((F / "lab_v0.json").read_text())[0], unit=None)
        e2, ev2 = AL.convert(d, patient_key=PK, encounter_key=ENC, record_id="lab:nu")
        self.assertIsNone(e2.measurement_unit)
        self.assertEqual(e2.test_status.value, "UNIT_UNKNOWN")                                     # 단위를 임의로 채우지 않음
        for x in team() + product():
            self.assertTrue(x.source_type in U.SOURCE_TYPES and x.source_record_key and x.source_version)


class Mapping(unittest.TestCase):
    def test_mapping_failures_preserved(self):
        t = team()
        self.assertEqual(by(t, "team:r1:sym3").concept_id, "UNMAPPED:TEAM_SYMPTOM:가슴_답답함")
        self.assertEqual(by(t, "team:r1:sym4").mapping_status, MS.UNMAPPED)                      # TRACK B CONFLICT 항목(야간 호흡곤란)
        self.assertEqual(by(t, "team:r1:sym4").provenance["source_raw"], "야간 호흡곤란")
        self.assertEqual(by(t, "team:r1:frag0").provenance["source_raw"], "요즘 다리가 무거워요")
        L = {e.evidence_id: (e, ev) for e, ev in labs()}
        self.assertEqual(U.usability_of(L["lab:4"][0]), "PRESERVED_ONLY")
        self.assertIsNone(L["lab:4"][1])
        w = wds(2)[1]
        self.assertEqual((w.mapping_status, w.concept_id), (MS.UNMAPPED, "UNMAPPED:DX:급성_신손상"))
        self.assertIsNone(H.to_engine_inputs(w)[1])                                                # 미매핑 진단은 엔진 가설 없음

    def test_usability_classes(self):
        u = {U.usability_of(e) for e in team() + product()}
        self.assertEqual(u, {"ENGINE_INPUT", "STANDARD_ONLY", "PRESERVED_ONLY"})
        with self.assertRaises(U.ContractError):
            U.make(patient_key=PK, evidence_id="x", source_record_key="x", source_type="TEAM_APP_INTAKE", source_version="t", concept_id="DDXPLUS:E_1",
                   concept_type="Symptom", mapping=MS.EXACT_MATCH, info_state="PRESENT", source_raw="x", usability="ENGINE_INPUT", mapping_basis="t")


class MergeAndIdentity(unittest.TestCase):
    def test_patient_mix_rejected(self):
        es = team()
        other = replace(es[0], patient_key="synP2", evidence_id="z")
        with self.assertRaises(MG.PatientMixError):
            MG.assemble(PK, es + [other])

    def test_duplicates_repeats_corrections_disagreement(self):
        es = team() + product()
        dup = replace(by(es, "team:r1:sym0"), evidence_id="team:r1:sym0#resend", source_type="PRODUCT_SESSION")
        kept, rep = MG.assemble(PK, es + [dup])
        self.assertEqual(len(rep["merged_duplicates"]), 1)
        self.assertEqual(by(kept, "team:r1:sym0").provenance["also_from"][0]["evidence_id"], "team:r1:sym0#resend")
        L = [e for e, _ in labs()]
        kept, rep = MG.assemble(PK, L)
        self.assertIn(("LAB:CREATININE", 3), rep["repeated_measurements"])                       # 반복 검사는 합치지 않음
        old = L[0]
        corr = replace(old, evidence_id="lab:0#corr", clinical_event_key="lab:0#corr", numeric_value=1.7, provenance={**old.provenance, "corrects": "lab:0"})
        kept, rep = MG.assemble(PK, L + [corr])
        self.assertEqual(by(kept, "lab:0").permitted_use, PU.DEPRECATED)
        self.assertEqual(by(kept, "lab:0").numeric_value, 1.9)                                   # 이전 값 삭제·덮어쓰기 없음
        self.assertNotIn("lab:0", {e.evidence_id for e in MG.active_for_engine(kept)})
        kept, rep = MG.assemble(PK, team() + product())
        self.assertIn("MM:CC_COUGH", [c for c, _p, _n in rep["source_disagreements"]])           # 팀 '없음' vs 제품 '있음' 둘 다 보존

    def test_hypothesis_revision_and_withdrawal(self):
        ws = wds(3)
        act = H.active_hypotheses(ws)
        self.assertEqual([h.assertion_id for h in act], ["wd2"])                                  # wd1 은 wd3(WITHDRAW)으로 대체, 삭제 아님
        self.assertEqual(len(ws), 3)
        with self.assertRaises(ValueError):
            H.WorkingDiagnosis("x", ENC, "PE", DxStatus.WORKING_DIAGNOSIS, AssertedBy.PHYSICIAN, T, patient_key=PK, action="WITHDRAW")

    def test_hypothesis_sources_strict(self):
        base = dict(encounter_id=ENC, diagnosis_label="Pulmonary embolism", asserted_at=T, concept_id="MM:PE", patient_key=PK, mapping_status=MS.EXACT_MATCH)
        model = H.WorkingDiagnosis("m", status=DxStatus.DIFFERENTIAL_DIAGNOSIS, asserted_by=AssertedBy.MODEL_EXTRACTED, **base)
        emr = H.WorkingDiagnosis("r", status=DxStatus.HISTORICAL_DIAGNOSIS, asserted_by=AssertedBy.EMR_RECORD, **base)
        with self.assertRaises(ValueError):
            H.to_engine_inputs(model)
        with self.assertRaises(ValueError):
            H.to_engine_inputs(emr)
        with self.assertRaises(ValueError):
            H.WorkingDiagnosis("m2", status=DxStatus.CONFIRMED_DIAGNOSIS, asserted_by=AssertedBy.MODEL_EXTRACTED, **base)
        sim = H.WorkingDiagnosis("s", status=DxStatus.WORKING_DIAGNOSIS, asserted_by=AssertedBy.SIMULATED, **base)
        e, hi = H.to_engine_inputs(sim)
        self.assertIsNone(hi)
        self.assertEqual(U.to_legacy(e).hypothesis.origin, "EXPERIMENTAL_ASSIGNED")              # 연구자 가설은 의사 가설이 아님
        phys = H.WorkingDiagnosis("p", status=DxStatus.WORKING_DIAGNOSIS, asserted_by=AssertedBy.PHYSICIAN, **base)
        self.assertEqual(H.to_engine_inputs(phys)[1].origin, "PHYSICIAN_RECORDED")
        da = phys.to_diagnosis_assertion()
        self.assertEqual((da.diagnosis_label, da.status, da.asserted_by), ("Pulmonary embolism", DxStatus.WORKING_DIAGNOSIS, AssertedBy.PHYSICIAN))


class Mimic(unittest.TestCase):
    def test_event_roundtrip_on_synthetic_v3(self):
        import run_06 as R6
        from src import synth_v3 as SV
        n = 0
        for p, _e, _c in SV.cohort_v3():
            C = R6.V5.assemble(SV.emulate_01a(p), p["tables"], p["subject"], p["stay"])
            for ev in C["extra"]:
                r = AM.event_to_r1(ev)
                self.assertEqual(AM.r1_to_event(r), ev)
                self.assertEqual(U.check_semantics(r), [])
                n += 1
        self.assertGreater(n, 50)


class EngineConnection(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import bridge as B
        cls.B = B
        cls.cx = B.context()

    def run_(self, evs, labs_=(), ws=(), demo=None):
        return self.B.run_engine(self.cx, patient_key=PK, T=T, evidences=evs, lab_events=labs_, working_diagnoses=ws, demographics_for_egfr=demo)

    def test_full_path_team_product_lab_wd(self):
        L = labs()
        r = self.run_(team() + product() + [e for e, _ in L], [ev for _, ev in L if ev], wds(2), {"age": 72, "sex": "F"})
        self.assertEqual(set(r["decisions"]), {"copd", "pe", "ckd04a", "t2d04a"})
        self.assertIn("hyp:MM:PE|PHYSICIAN", r["hypotheses_in_record"])
        self.assertGreaterEqual(r["wd_fact_events_dropped"], 1)                                    # 의사 입력은 사실 사건이 되지 않음
        self.assertFalse([c for c in r["engine_concepts"] if c.startswith("dx:MM:PE")])
        for eid in ("team:r1:sym0", "prod:session_A:E_66", "prod:session_A:E_201", "team:r1:age65"):
            self.assertIn(eid, r["consumed_evidence_ids"])
        self.assertNotIn("team:r1:sym3", r["consumed_evidence_ids"])                              # 보존만 된 근거는 엔진이 쓰지 않음
        self.assertIn("RAW:CREATININE", r["engine_concepts"])
        self.assertEqual(r["n_egfr_derived"], 2)                                                  # 12:00 결과(판단 시점 이후)는 파생 안 됨
        self.assertEqual(r["contract_errors"], [])
        self.assertEqual(r["roundtrip_field_loss"], {})

    def test_unknown_propagates_when_no_knowledge(self):
        r = self.run_([by(team(), "team:r1:sym2")], ws=wds(2)[1:2])
        self.assertEqual(r["decisions"]["pe"], "UNKNOWN")
        self.assertEqual(r["decisions"]["ckd04a"], "UNKNOWN")
        self.assertEqual(r["hypotheses_in_record"], [])                                          # 미매핑 AKI 가설은 엔진에 없음(임의 연결 안 함)

    def test_other_patient_lab_rejected(self):
        _e, ev = labs()[0]
        with self.assertRaises(MG.PatientMixError):
            self.run_(team(), [replace(ev, patient_id="synP2")])

    def test_engine_conflict_from_source_disagreement(self):
        r = self.run_([by(team(), "team:r1:sym1"), by(product(), "prod:session_A:E_201")])
        self.assertIn("MM:CC_COUGH", r["engine_concepts"])
        self.assertEqual(r["merge_report"]["source_disagreements"][0][0], "MM:CC_COUGH")


class Extensibility(unittest.TestCase):
    def test_new_engine_mapping_via_table_only(self):
        old = dict(M.DDXPLUS_TO_ENGINE)
        try:
            M.DDXPLUS_TO_ENGINE["E_91"] = ("MM:FEVER_TEST_ONLY", "Symptom")
            e = by(product(), "prod:session_A:E_91")
            self.assertEqual((e.concept_id, U.usability_of(e)), ("MM:FEVER_TEST_ONLY", "ENGINE_INPUT"))
        finally:
            M.DDXPLUS_TO_ENGINE.clear()
            M.DDXPLUS_TO_ENGINE.update(old)

    def test_new_lab_concept_resolves_from_04a_table(self):
        self.assertEqual(M.lab_concept_of("LOINC:62238-1")[0], "EGFR")
        self.assertEqual(M.lab_concept_of("UACR")[0], "UACR")
        self.assertIsNone(M.lab_concept_of("LOINC:0000-0")[0])


if __name__ == "__main__":
    unittest.main()
