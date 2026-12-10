"""BASE-07B 비교 B2 — 공식 pyAKI(github.com/aidh-ms/pyAKI, MIT, 커밋 7b82978) 기본 설정 재실행. 별도 프로세스, 입력 파일만 읽음(정답 폴더 접근 차단).
pyAKI 코드는 신뢰하지 않는 내려받은 코드 — 저장소 폴더에서 실행하지 않고 sys.path 에 경로만 추가(python -I).
입력: hour_index → 기준 T0 + hour 시각, stay = case_key. 출력: outputs/<run>/pred_B2_pyaki_rerun.csv
B1(자료에 실린 machine_* 열 = 2024년 발표 당시 pyAKI 판정)은 정답 파일에 있으므로 채점 프로그램만 읽는다.
실행: ~/ai_env/bin/python -I pyaki_official_b07b.py <out_dir>"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import b07bpaths as P  # noqa: E402
import leak_guard_b07b as LG  # noqa: E402

PYAKI_REPO = P.DATA / "pyaki_code" / "repo"
PYAKI_COMMIT = "7b82978b894b3042425afac019c987bc2d39a812"


def main(out_dir: Path):
    LG.block_paths([P.LABELS])
    import pandas as pd
    sys.path.append(str(PYAKI_REPO))
    from pyaki.kdigo import Analyser
    from pyaki.utils import Dataset, DatasetType
    d = pd.read_csv(P.INPUTS / "pyaki_inputs.csv")
    LG.require_input_columns(list(d.columns), ("case_key", "hour_index", "urineoutput", "creat", "weight", "rrt_status"))
    keys = sorted(d["case_key"].unique())
    d["stay_id"] = d["case_key"].map({k: i for i, k in enumerate(keys)}).astype(int)        # 공식 시험과 같은 정수 stay_id(불투명 키 순번)
    d["charttime"] = pd.Timestamp("2150-01-01") + pd.to_timedelta(d["hour_index"], unit="h")
    v = d.set_index(["stay_id", "charttime"])
    data = [Dataset(DatasetType.URINEOUTPUT, v[["urineoutput"]]), Dataset(DatasetType.CREATININE, v[["creat"]]),
            Dataset(DatasetType.DEMOGRAPHICS, v[["weight"]].groupby("stay_id").first()), Dataset(DatasetType.RRT, v[["rrt_status"]])]
    # 공식 tests/test_analyser.py 와 같은 호출(preprocessors=[], 기본 probe 4종) — 기본 설정 재실행
    res = Analyser(data, preprocessors=[]).process_stays()
    res = res.reset_index()
    res["stay_id"] = res["stay_id"].map(dict(enumerate(keys)))
    res = res.reset_index()
    res["hour_index"] = ((res["charttime"] - pd.Timestamp("2150-01-01")).dt.total_seconds() // 3600).astype(int)
    res = res.rename(columns={"stay_id": "case_key", "urineoutput_stage": "uo", "abs_creatinine_stage": "abs", "rel_creatinine_stage": "rel",
                              "rrt_stage": "rrt", "stage": "stage"})
    keep = ["case_key", "hour_index"] + [c for c in ("abs", "rel", "uo", "rrt", "stage") if c in res.columns]
    out_dir.mkdir(parents=True, exist_ok=True)
    res[keep].to_csv(out_dir / "pred_B2_pyaki_rerun.csv", index=False)
    import json
    import subprocess
    head = subprocess.run(["git", "-C", str(PYAKI_REPO), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    if head != PYAKI_COMMIT:
        raise SystemExit(f"pyAKI 커밋 불일치: {head}")
    files = sorted(PYAKI_REPO.glob("pyaki/*.py")) + [Path(__file__).resolve(), out_dir / "pred_B2_pyaki_rerun.csv", P.INPUTS / "pyaki_inputs.csv"]
    fr = LG.freeze(files, {"pyaki_commit": head, "pandas": pd.__version__, "python": sys.version.split()[0], "call": "Analyser(data, preprocessors=[]).process_stays()"})
    (out_dir / "FREEZE_B2.json").write_text(json.dumps(fr, ensure_ascii=False, indent=1))
    print("B2_OK", len(res), list(res.columns))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
