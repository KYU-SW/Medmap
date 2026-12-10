"""b19fq 빈도 실험 패치(엔진 사본 b19fq_engine_20261206 에만). 기본값 = b19fr 동작 그대로.
F1 fq_cont: 빈도 있는 직접 지지(등급 3·4)를 연속 등급 2+2p 로(빈도 없는 표현형 = 2 와 같은 축)
F2 fq_pair: 두 후보가 같은 소견의 지식 빈도를 모두 가지면 그 소견은 서열 차이에서 빼고 기존 로그 빈도비 항으로만 비교(이중 계산 제거)
F4 fq_nohier: 계층(HIER) 일치 지지는 순위 서열 점수에서 0(후보 생성·검토 표시는 유지)
F3 env B19FQ_SHRINK=1: 'n/m' 빈도는 (n+0.5)/(m+1)(Jeffreys 형 평활) — 분모 없는 빈도(HPO 범주·%)는 그대로"""
import sys
from pathlib import Path
ENG = Path(__file__).resolve().parents[2] / "b19fq_engine_20261206" / "engine_b19.py"
s = ENG.read_text(encoding="utf-8")
pairs = [
("""def _band_p(rel):
    \"\"\"관계 → (하한, 상한) 빈도. 없으면 None. HPO %·n/m·범주, DisMech 범주.\"\"\"
    if rel["lo"] is not None:""",
"""_FQ_SHRINK = os.environ.get("B19FQ_SHRINK", "0") == "1"


def _band_p(rel):
    \"\"\"관계 → (하한, 상한) 빈도. 없으면 None. HPO %·n/m·범주, DisMech 범주.\"\"\"
    if _FQ_SHRINK and rel.get("band") and "/" in str(rel["band"]):   # b19fq F3: 분자/분모가 있는 빈도만 표본 수 반영 평활
        try:
            n_, m_ = (int(x) for x in str(rel["band"]).split("/"))
            if m_ > 0 and 0 <= n_ <= m_:
                p_ = (n_ + 0.5) / (m_ + 1)
                return p_, p_
        except ValueError:
            pass
    if rel["lo"] is not None:"""),
("""        def ordinal(d):
            c = comp[d]
            if _fr_ic:""",
"""        _fq_cont, _fq_pair, _fq_nohier = (getattr(self, "fq_cont", False), getattr(self, "fq_pair", False), getattr(self, "fq_nohier", False))
        _fq_any = _fq_cont or _fq_pair or _fq_nohier
        _fq_contrib, _fq_ord = {}, {}

        def _fq_g(d, f, g, m):
            if _fq_nohier and m == "HIER":
                return 0.0
            if _fq_cont and m == "EXACT" and g in (ORD["PHENO_FREQ"], ORD["PHENO_STRONG"]):
                p = comp[d]["numeric"].get(f)
                if p is not None:
                    g = 2.0 + 2.0 * p
            return g * (_fr_ic_w(f) if (_fr_ic and m in ("EXACT", "HIER", "DATA_CC")) else 1.0)

        def _fq_c(d):
            if d not in _fq_contrib:
                cf = defaultdict(float)
                for f, g, m, _ in comp[d]["support"]:
                    cf[f] += _fq_g(d, f, g, m)
                _fq_contrib[d] = cf
            return _fq_contrib[d]

        def ordinal(d):
            c = comp[d]
            if _fq_any:   # b19fq 빈도 실험 경로(기본 꺼짐)
                if d not in _fq_ord:
                    _fq_ord[d] = sum(_fq_c(d).values()) - 3 * len(c["oppose"])
                return _fq_ord[d]
            if _fr_ic:"""),
("""                dord = ordinal(a) - ordinal(b)
                if mode == "weighted":""",
"""                dord = ordinal(a) - ordinal(b)
                if _fq_pair:   # b19fq F2: 두 후보 모두 지식 빈도가 있는 소견은 서열에서 빼고 로그 빈도비(dnum)로만
                    kf = [f for f in common if ":" not in f]
                    if kf:
                        ca_, cb_ = _fq_c(a), _fq_c(b)
                        dord -= sum(ca_.get(f, 0.0) for f in kf) - sum(cb_.get(f, 0.0) for f in kf)
                if mode == "weighted":"""),
]
for o, n in pairs:
    if s.count(o) != 1:
        sys.exit(f"일치 {s.count(o)}회: {o[:50]!r}")
    s = s.replace(o, n)
t = ENG.with_suffix(".py.tmp"); t.write_text(s, encoding="utf-8"); t.replace(ENG); print("patched fq")
