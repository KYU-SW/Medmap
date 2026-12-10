"""합성 입력 예시 생성(실제 환자 자료 없음). 제품 세션은 제품 직렬화 함수로 만들어 제품 계약을 그대로 통과하게 한다."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import b02paths  # noqa: F401
from medmap.patient_state import PatientState, negative, not_applicable, positive, unknown, value
from medmap.serialization import serialize_patient_state

OUT = Path(__file__).resolve().parent / "fixtures"


def product_sessions():
    a = PatientState(age=72, sex="F", initial_evidence="E_66",
                     answers={"E_66": positive(), "E_201": positive(), "E_45": negative(), "E_53": positive(), "E_55": value("V_14", "V_15"),
                              "E_56": value("6"), "E_87": positive(), "E_79": negative(), "E_204": unknown(), "E_91": negative()},
                     asked=("E_66", "E_201", "E_45", "E_53", "E_55", "E_56", "E_87", "E_79", "E_204", "E_91"))
    b = PatientState(age=40, sex="M", initial_evidence="E_201",
                     answers={"E_201": positive(), "E_53": positive(), "E_56": not_applicable()}, asked=("E_201", "E_53", "E_56"))
    return {"session_A": serialize_patient_state(a), "session_B": serialize_patient_state(b)}


def team_records():
    return [
        {"schema": "team-intake-record-v1", "patient_key": "synP1", "encounter_key": "enc:synP1", "record_id": "team:r1", "recorded_at": "2150-03-01T08:05:00+00:00",
         "extraction": {"symptoms": [
             {"name": "호흡곤란", "status": "present", "body_site": None, "onset": "어제부터", "onset_date": "2150-02-28", "severity": "심함", "frequency": None,
              "trend": "worsening", "source_text": "어제부터 숨이 많이 차요"},
             {"name": "기침", "status": "absent", "body_site": None, "onset": None, "onset_date": None, "severity": None, "frequency": None, "trend": None,
              "source_text": "기침은 없어요"},
             {"name": "흉통", "status": "uncertain", "body_site": "가슴", "onset": None, "onset_date": None, "severity": None, "frequency": None, "trend": None,
              "source_text": "가슴이 아픈 것 같기도 하고"},
             {"name": "가슴 답답함", "status": "present", "body_site": "가슴", "onset": None, "onset_date": None, "severity": None, "frequency": None,
              "trend": None, "source_text": "가슴이 답답해요"},
             {"name": "야간 호흡곤란", "status": "present", "body_site": None, "onset": None, "onset_date": None, "severity": None, "frequency": None,
              "trend": None, "source_text": "밤에 숨이 차서 깨요"}],
             "medications": ["메트포르민"], "allergies": ["페니실린"], "medical_history": ["당뇨병", "신장병"],
             "others_symptoms": [{"person": "어머니", "symptom": "기침", "source_text": "어머니도 기침해요"}],
             "profile": {"age": 72, "sex": "female", "pregnancy": None, "smoking": "former", "drinking": "no"},
             "unrecognized_fragments": ["요즘 다리가 무거워요"], "needs_user_confirmation": True}}]


def labs():
    return [
        {"test_code": "LOINC:2160-0", "state": "INDETERMINATE", "value": 1.9, "unit": "mg/dL", "reference_range": "0.5-1.1", "ordered_at": "2150-03-01T08:10:00+00:00",
         "collected_at": "2150-03-01T08:20:00+00:00", "result_available_at": "2150-03-01T09:05:00+00:00", "source": "EHR_LAB"},
        {"test_code": "CREATININE", "state": "INDETERMINATE", "value": 1.0, "unit": "mg/dL", "reference_range": "0.5-1.1", "ordered_at": "2150-01-10T08:00:00+00:00",
         "collected_at": "2150-01-10T08:10:00+00:00", "result_available_at": "2150-01-10T09:00:00+00:00", "source": "EHR_LAB"},
        {"test_code": "LOINC:89579-7", "state": "PENDING", "ordered_at": "2150-03-01T08:10:00+00:00", "source": "EHR_LAB"},
        {"test_code": "UACR", "state": "NOT_RECORDED", "source": "EHR_LAB"},
        {"test_code": "URINE_PROTEIN_DIPSTICK", "state": "POSITIVE", "value": "1+", "result_available_at": "2150-03-01T09:00:00+00:00", "source": "EHR_LAB"},
        {"test_code": "LOINC:2160-0", "state": "INDETERMINATE", "value": 2.4, "unit": "mg/dL", "reference_range": "0.5-1.1", "ordered_at": "2150-03-01T11:00:00+00:00",
         "collected_at": "2150-03-01T11:10:00+00:00", "result_available_at": "2150-03-01T12:00:00+00:00", "source": "EHR_LAB"}]


def wd_inputs():
    return [{"input_id": "wd1", "label": "폐색전증", "entered_at": "2150-03-01T09:30:00+00:00", "status": "WORKING_DIAGNOSIS", "certainty": "의심"},
            {"input_id": "wd2", "label": "급성 신손상", "entered_at": "2150-03-01T09:31:00+00:00", "status": "WORKING_DIAGNOSIS", "certainty": "가능성"},
            {"input_id": "wd3", "label": "폐색전증", "entered_at": "2150-03-01T10:30:00+00:00", "status": "WORKING_DIAGNOSIS", "action": "WITHDRAW", "supersedes": "wd1"}]


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    (OUT / "product_sessions.json").write_text(json.dumps(product_sessions(), ensure_ascii=False, indent=1), encoding="utf-8")
    (OUT / "team_records.json").write_text(json.dumps(team_records(), ensure_ascii=False, indent=1), encoding="utf-8")
    (OUT / "lab_v0.json").write_text(json.dumps(labs(), ensure_ascii=False, indent=1), encoding="utf-8")
    (OUT / "wd_inputs.json").write_text(json.dumps(wd_inputs(), ensure_ascii=False, indent=1), encoding="utf-8")
    print("FIXTURES_WRITTEN", sorted(p.name for p in OUT.iterdir()))
