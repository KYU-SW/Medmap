"""87회차 발화 파서 채점. 사용: python tests/test_speech87.py [DEV|HOLDOUT] — 사례별 판단·관측 정답 대조, 요약 숫자 출력.
판단 정답: 질환·단계 둘 다 일치. 관측: 정답 코드마다 (있음 + 극성/값 일치) = 정확. 값은 1% 이내. absent_codes 가 나오면 오류. ruled_out: 배제 관측(disease RULED_OUT) 존재."""
import json, sys
from pathlib import Path
H = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(H)); sys.path.insert(0, str(H / "tests"))
from speech import parse87 as P
import speech_cases87 as C


def key_of(o):
    return o.get("b09_code") or o.get("b09_test") or o.get("finding_code") or o.get("vital") or o.get("disease_code")


def score(cases, verbose=True):
    n_j = ok_j = n_o = ok_o = extra_bad = n_r = ok_r = 0
    fails = []
    for c in cases:
        out = P.parse(c["u"], at="2026-12-09T10:00:00+00:00")
        j = out["judgment"]
        got_j = (j["disease_code"], j["stage"]) if j else None
        n_j += 1
        okj = got_j == tuple(c["j"]) if c.get("j") else got_j is None
        ok_j += okj
        obs = {}
        for o in out["observations"]:
            if o.get("obs_type") == "disease" and o.get("dx_status") == "RULED_OUT":
                continue
            obs.setdefault(key_of(o), []).append(o)
        bad = []
        for k, want in c["obs"].items():
            n_o += 1
            got = obs.get(k, [])
            if isinstance(want, float):
                hit = any(o.get("value") is not None and abs(float(o["value"]) - want) <= max(abs(want) * 0.01, 1e-6) for o in got)
            elif want in ("PRESENT", "ABSENT", "UNCERTAIN"):
                hit = any(o.get("polarity") == want for o in got)
            else:
                hit = any(o.get("value") == want for o in got)
            ok_o += hit
            if not hit:
                bad.append((k, want, [(o.get("polarity"), o.get("value")) for o in got]))
        for k in c.get("absent_codes", []):
            if [o for o in obs.get(k, []) if o.get("polarity") == "PRESENT"]:
                extra_bad += 1
                bad.append(("NOT_EXPECTED", k))
        for frag in c.get("text_must_not", []):
            if frag in out["parse"]["normalized"]:
                bad.append(("NORMALIZE_CORRUPTED", frag))
        ro = {o.get("disease_code") for o in out["observations"] if o.get("dx_status") == "RULED_OUT"}
        for d in c.get("ruled_out", []):
            n_r += 1
            ok_r += d in ro
            if d not in ro:
                bad.append(("RULED_OUT_MISSING", d))
        if not okj or bad:
            fails.append({"id": c["id"], "u": c["u"], "judgment": (got_j, tuple(c["j"]) if c.get("j") else None), "bad": bad,
                          "unparsed": [u["text"] for u in out["parse"]["unparsed"]]})
    summ = {"cases": len(cases), "judgment_exact": f"{ok_j}/{n_j}", "obs_correct": f"{ok_o}/{n_o}", "unexpected_obs": extra_bad, "ruled_out": f"{ok_r}/{n_r}",
            "cases_all_correct": len(cases) - len(fails)}
    if verbose:
        for f in fails:
            print(json.dumps(f, ensure_ascii=False))
    return summ, fails


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "DEV"
    s, f = score(getattr(C, which))
    print(which, json.dumps(s, ensure_ascii=False))
