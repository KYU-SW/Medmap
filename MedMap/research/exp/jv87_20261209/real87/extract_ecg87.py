"""87회차: MIMIC-IV-ECG 기계 판독문(machine_measurements report_0..17) → 범주(로컬 규칙). 출력 local_protected/ecg87.parquet, 화면 = 집계만.
규칙(결과 보기 전 고정):
  ischemic_st: ST 상승·하강·STEMI·급성 경색·허혈·손상 문구(부정 'no ' 앞 붙은 것 제외)
  q_wave: 'infarct'(age undetermined 포함)·'q wave' 문구
  tachycardia: 'tachycardia'
  af: 'atrial fibrillation'·'atrial flutter'
기계 판독은 의사 판독이 아니며 '새로운' 변화인지 알 수 없음 → 관측에 source=ECG_MACHINE 표시."""
import json, re
from pathlib import Path
import polars as pl
H = Path(__file__).resolve().parents[1]
ECG = Path.home() / "medmap_ext_data/mimic4/mimic-iv-ecg_1.0"
ISCH = re.compile(r"(st elevation|st depression|stemi|acute mi|acute infarct|injury|ischemi|st-t changes? (?:consistent|suggest)|st junctional depression)")
QW = re.compile(r"(infarct|q wave)")
OLD = re.compile(r"(age undetermined|old|prior|previous|cannot rule out|possible)")   # 87회차 심사: 오래된·불확실 경색 문구는 '새 Q파' 아님
TACH = re.compile(r"tachycardia")
AF = re.compile(r"atrial (?:fibrillation|flutter)")


def flag(lines, rx, exclude=None):
    for s in lines:
        if rx.search(s) and not re.match(r"\s*no\b", s) and not (exclude and exclude.search(s)):
            return True
    return False


def main():
    subj = set(pl.read_parquet(H / "local_protected/cohort87.parquet", columns=["subject_id"])["subject_id"].cast(pl.Utf8).unique().to_list())
    cols = ["subject_id", "study_id", "ecg_time"] + [f"report_{i}" for i in range(18)]
    m = pl.read_csv(ECG / "machine_measurements.csv", columns=cols, infer_schema_length=0).filter(pl.col("subject_id").is_in(list(subj)))
    rows = []
    for r in m.iter_rows(named=True):
        lines = [str(r[f"report_{i}"]).lower() for i in range(18) if r[f"report_{i}"]]
        rows.append({"subject_id": r["subject_id"], "study_id": r["study_id"], "ecg_time": r["ecg_time"], "ischemic_st": flag(lines, ISCH),
                     "q_wave": flag(lines, QW, OLD), "tachycardia": flag(lines, TACH), "af": flag(lines, AF)})
    df = pl.DataFrame(rows)
    df.write_parquet(H / "local_protected/ecg87.parquet")
    rep = {"ecgs": df.height, "subjects": df["subject_id"].n_unique(), **{k: int(df[k].sum()) for k in ("ischemic_st", "q_wave", "tachycardia", "af")}}
    (H / "outputs/real87/ecg87_counts.json").write_text(json.dumps(rep))
    print(json.dumps(rep))


if __name__ == "__main__":
    main()
