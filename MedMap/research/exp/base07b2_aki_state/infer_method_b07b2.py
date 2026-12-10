"""BASE-07B-2 방법별 추론(격리 네임스페이스 안에서만 — launch_b07b2 가 실행). 방법 하나 = 실행 하나 = 예측 파일 하나(복사 금지).

방어: ① 네임스페이스 tmpfs 로 원자료·정답·/mnt/c·대화 기록 가림(launcher) ② 감사 훅 허용 목록(코드·파이썬·전용 환경·이 RUN 샌드박스 밖 열기 차단, 심볼릭 링크는 실제 경로로 판정)
③ 입력 해시·링크 수·허용 열·불투명 키·보호 키 검사 ④ 모든 파일 열기 기록 ⑤ 종료 시 PREFREEZE 코드 해시 재검사 ⑥ 예측에 방법 ID·실행 nonce 기록.
사용: python -I infer_method_b07b2.py <METHOD A|B2|C|D|E> <SANDBOX_RUN_DIR>"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import secrets
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ALLOWED_COLS = ("case_key", "hour_index", "urineoutput", "creat", "weight", "rrt_status")
OPEN_LOG = []


class Blocked(BaseException):
    """BaseException 계열 — 방법 코드의 일반 예외 처리(except Exception)가 차단을 삼켜 오류 행으로 바꾸지 못하게(RUN_B07B2_AKI_01 결함: E 1,849행 전부 차단이 오류 행으로 기록)."""


def install_guard(allowed_read: list, allowed_write: list):
    ar = [str(Path(p).resolve()) for p in allowed_read]
    aw = [str(Path(p).resolve()) for p in allowed_write]

    def under(p, roots):
        return any(p == r or p.startswith(r.rstrip("/") + "/") for r in roots)

    def hook(event, args):
        if event == "open" and args and isinstance(args[0], (str, bytes, os.PathLike)):
            raw = os.fsdecode(args[0])
            try:
                rp = str(Path(raw).resolve())                         # 심볼릭 링크 → 실제 경로
            except (OSError, RuntimeError, ValueError):
                rp = raw
            mode = str(args[1]) if len(args) > 1 else "r"
            write = any(c in mode for c in "wax+") or (isinstance(args[2] if len(args) > 2 else 0, int) and (args[2] if len(args) > 2 else 0) & (os.O_WRONLY | os.O_RDWR | os.O_CREAT))
            ok = under(rp, aw) if write else (under(rp, ar) or under(rp, aw))
            OPEN_LOG.append((rp, "W" if write else "R", ok))
            if not ok:
                raise Blocked(f"OPEN_OUTSIDE_ALLOWLIST:{'W' if write else 'R'}:{Path(rp).name}")
    sys.addaudithook(hook)


def code_hashes(files):
    return {f: hashlib.sha256(Path(f).read_bytes()).hexdigest() for f in files}


def load_input(sb: Path, pre: dict):
    f = sb / "input" / "inputs.csv"
    st = f.lstat()
    if not f.is_file() or f.is_symlink() or st.st_nlink != 1:
        raise Blocked("INPUT_NOT_PLAIN_FILE(심볼릭·하드 링크 금지)")
    if hashlib.sha256(f.read_bytes()).hexdigest() != pre["input_sha256"]:
        raise Blocked("INPUT_HASH_MISMATCH")
    rows = {}
    num = lambda x: float(x) if x not in ("", None) else None  # noqa: E731
    with open(f, newline="") as fh:
        rd = csv.DictReader(fh)
        if tuple(rd.fieldnames) != ALLOWED_COLS:
            raise Blocked(f"INPUT_COLUMNS:{rd.fieldnames}")
        for r in rd:
            rows.setdefault(r["case_key"], []).append({"hour": int(r["hour_index"]), "creat": num(r["creat"]), "urineoutput": num(r["urineoutput"]),
                                                        "weight": num(r["weight"]), "rrt_status": num(r["rrt_status"])})
    keys = set(rows)
    if keys & set(pre["protected_case_keys"]):
        raise Blocked("PROTECTED_PATIENT_IN_INPUT")
    if not keys <= set(pre["allowed_case_keys"]):
        raise Blocked("UNKNOWN_CASE_KEY_IN_INPUT")
    return {k: sorted(v, key=lambda r: r["hour"]) for k, v in rows.items()}


def method_A(rows):
    import kdigo_icu_ref_b07b as A
    for k, rs in rows.items():
        for a in A.stay_stages(rs):
            yield k, a["hour"], {c: a[c] for c in ("abs", "rel", "uo", "rrt", "stage")}


def method_B2(rows):
    import pyaki_bridge_b07b2 as E
    for k, rs in rows.items():
        st = E.run_pyaki([{"h": r["hour"], "creat": r["creat"], "urineoutput": r["urineoutput"], "weight": r["weight"],
                           "rrt_status": r["rrt_status"] if r["rrt_status"] is not None else 0} for r in rs])   # 공식 테스트와 같은 입력(원 표) — 결측 RRT = 0(원 설명)
        for r in rs:
            yield k, r["hour"], st[r["hour"]]


def method_C(rows):
    import medmap_icu_b07b as M
    for k, rs in rows.items():
        for r in rs:
            o = M.run_hour(rs, r["hour"], "detect")
            yield k, r["hour"], {**{c: o.get(c) for c in ("abs", "rel", "uo", "rrt", "stage")}, "label": o.get("label"), "error": o.get("error")}


def method_D(rows):
    from datetime import timedelta
    import aki_state_b07b2 as D
    import medmap_adapter_b07b2 as A2
    import runner_b06 as RN
    for k, rs in rows.items():
        for r in rs:
            h = r["hour"]
            T = A2.at(h) + timedelta(minutes=1)
            try:
                v, rr = RN.run_case(A2.build_case_v2(rs, h, "detect"), T)
                ser = D.series_from_engine(rr)
                Tm = A2.at(h)
                st = D.assess(ser, Tm)
                cc = D.criterion_current(ser, Tm)
                yield k, h, {**cc, "stage": st["current_stage"], "status": st["status"], "history_7d": st["history_7d"], "onset": st["onset_time"],
                             "peak": st["peak_stage_observed"], "recovering": st.get("recovering_from_peak"), "relapse": st["relapse"], "error": None}
            except Exception as e:  # noqa: BLE001
                yield k, h, {"error": type(e).__name__}


def method_E(rows):
    import pyaki_bridge_b07b2 as E
    for k, rs in rows.items():
        try:
            o = E.run_stay(rs)
        except Exception as e:  # noqa: BLE001
            for r in rs:
                yield k, r["hour"], {"error": type(e).__name__}
            continue
        for r in rs:
            x = o[r["hour"]]
            yield k, r["hour"], {**{c: x.get(c) for c in ("abs", "rel", "uo", "rrt", "stage")}, "evidence_n": sum(len(v) for v in x["evidence"].values()),
                                 "evidence": json.dumps(x["evidence"], separators=(",", ":"))}


def method_D2(rows):
    """BASE-08 자체 알고리즘 D2(exp/base08_cdss/aki_state_b08 + 어댑터 v3)."""
    from datetime import timedelta
    sys.path.insert(0, str(HERE.parent / "base08_cdss"))
    import adapter_b08 as A3
    import aki_state_b08 as D2
    import runner_b06 as RN
    for k, rs in rows.items():
        for r in rs:
            h = r["hour"]
            v, rr = RN.run_case(A3.build_case_v3(rs, h, "detect"), A3.at(h) + timedelta(minutes=1))
            ser = D2.series_from_engine(rr)
            st = D2.assess(ser, A3.at(h))
            cc = D2.criterion_current(ser, A3.at(h))
            yield k, h, {**cc, "stage": st["current_stage"], "status": st["status"], "history_7d": st["history_7d"], "onset": st["onset_time"],
                         "peak": st["peak_stage_observed"], "recovering": st.get("recovering_from_peak"), "relapse": st["relapse"], "error": None}


METHODS = {"A": method_A, "B2": method_B2, "C": method_C, "D": method_D, "E": method_E, "D2": method_D2}


def main(method: str, sb: Path):
    sys.dont_write_bytecode = True                                    # 코드 폴더에 .pyc 쓰기 없음(허용 목록 밖 쓰기)
    pre = json.loads((sb / "PREFREEZE.json").read_text())
    if method not in METHODS or method not in pre["methods"]:
        raise SystemExit(f"UNKNOWN_METHOD:{method}")
    sys.path[:0] = pre["sys_path_prefix"]
    out = sb / "out"
    install_guard(allowed_read=pre["allowed_read_roots"] + [str(sb)], allowed_write=[str(out), "/dev/null"])
    nonce = secrets.token_hex(12)
    t0 = time.time()
    rows = load_input(sb, pre)
    import b07b2spaths  # noqa: F401
    pf = out / f"pred_{method}.csv"
    cols = ["method", "nonce", "case_key", "hour_index", "abs", "rel", "uo", "rrt", "stage", "label", "status", "history_7d", "onset", "peak", "recovering",
            "relapse", "evidence_n", "evidence", "error"]
    n = 0
    with open(pf, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        for k, h, o in METHODS[method](rows):
            w.writerow({"method": method, "nonce": nonce, "case_key": k, "hour_index": h, **{c: o.get(c) for c in cols[4:] if c in o}})
            n += 1
    end_hash = code_hashes(list(pre["code_sha256"]))
    changed = sorted(f for f, h in end_hash.items() if h != pre["code_sha256"][f])
    rec = {"method": method, "nonce": nonce, "pid": os.getpid(), "started_utc": datetime.fromtimestamp(t0, timezone.utc).isoformat(),
           "ended_utc": datetime.now(timezone.utc).isoformat(), "seconds": round(time.time() - t0, 1), "n_rows": n,
           "prediction_sha256": hashlib.sha256(pf.read_bytes()).hexdigest(), "code_changed_during_run": changed,
           "opens_total": len(OPEN_LOG), "opens_blocked": sum(1 for x in OPEN_LOG if not x[2]),
           "opens_outside_code_env": sorted({x[0] for x in OPEN_LOG if not any(x[0].startswith(r) for r in pre["code_env_roots"])})}
    (out / f"runrecord_{method}.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1))
    print("METHOD_OK", method, n, "changed", len(changed))
    return 0 if not changed else 3


def probe_main(td: Path):
    """동결 전 탐침: 합성 입력(실제 환자 아님)으로 방법 전부를 끝까지 실행하며 연 파일을 기록만(차단 안 함). launch 가 동결·허용 목록을 만든다."""
    sys.dont_write_bytecode = True
    seen = set()

    def hook(event, args):
        if event == "open" and args and isinstance(args[0], (str, bytes, os.PathLike)):
            try:
                seen.add(str(Path(os.fsdecode(args[0])).resolve()))
            except (OSError, RuntimeError, ValueError):
                pass
    sys.addaudithook(hook)
    sys.path[:0] = [str(HERE), str(HERE.parent / "base07b_public_eval"), str(HERE.parent / "base07a_real_eval")]   # main 의 sys_path_prefix 와 같음(RUN_B07B2_AKI_02 실패: 미설정)
    import b07b2spaths  # noqa: F401
    rows = {"Kaaaaaaaaaa": [{"hour": h, "creat": 1.0 if h < 10 else 1.7, "urineoutput": 30.0 if h % 5 else None, "weight": 70.0, "rrt_status": 1.0 if 20 <= h < 24 else 0.0}
                            for h in range(30)]}
    for m, f in METHODS.items():
        for _ in f(rows):
            pass
    print(json.dumps(sorted(seen)))


if __name__ == "__main__":
    if sys.argv[1] == "--probe":
        probe_main(Path(sys.argv[2]))
        sys.exit(0)
    sys.exit(main(sys.argv[1], Path(sys.argv[2])))
