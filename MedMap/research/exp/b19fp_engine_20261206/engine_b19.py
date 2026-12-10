"""BASE-19 MedMap 독립 엔진 v1 (S5, 2026-12-04). 외부 비교 모델(BASD·DiagAgent) 출력·코드 경로를 쓰지 않는다(시험 test_isolation).

한 번 호출 = 현재 시점까지의 환자 정보 + (있으면) 의사의 현재 판단 → 검토 결과 + 다음 질문·검사. 새 정보가 오면 prev 상태와 함께 다시 호출.
단계(각 단계 trace 에 모듈·입력 수·출력 수 기록):
  1 추출      extract/extractor_b19.extract(자유문, 02A 문맥 재사용) + structured 입력(검사·진단 코드·약물·활력)
  2 상태      시간별 근거 상태(추가·정정·철회) — 같은 개념의 최신 단언이 이전 단언을 대체, 철회 표시는 근거에서 제거(이력 보존)
  3 후보      경로 A(증상·소견)·B(진찰)·C(검사 이상)·D(기존 질환·약물 적응증)·E(의사 판단·감별)·F(병태생리 경로)·K(문헌 연관, 약한 경로)
              → 개념 묶음 기준 합집합, 후보마다 경로·근거 기록. 한 경로에 없다고 지우지 않음.
  4 근거 비교 후보 × 환자 근거 관계 표(지지 등급·반대·미확인·설명 안 됨). 같은 사건 1회, 같은 원 출처 1회.
  5 순위      쌍 비교(두 후보 모두 수치 가능도가 있는 근거만 수치, 나머지 서열) → 승수 순위 + '구별 불가' 묶음
  6 가설      의사 판단만 / 교체 / 기존+새 / 인과·합병증(지식 관계가 있을 때만) / 구별 불가 — 배타적 확률을 만들지 않음
  7 의사 판단 검토  SUPPORTED / NEEDS_CHECK / OPPOSE / INSUFFICIENT(지식 없음 = 반대 아님)
  8 질문·검사 MEDMAP 수식(BASE-16 b16_sim.medmap_scores 와 동일) — 의사 가설·대안 모두 수치 가능도가 있는 근거만 수치 모드, 아니면 서열 모드
  9 재확인    경고의 핵심 근거가 1개뿐이면 그 근거 확인 질문을 먼저(x8 방식)
  10 재추론   prev 상태와 비교: 같은 대안·같은 상태면 재경고 안 함
"""
from __future__ import annotations

import math
import os
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "extract"))
import knowledge_b19 as K  # noqa: E402
import extractor_b19 as X  # noqa: E402
import labs_b19 as LB  # noqa: E402

ENGINE_VERSION = "b19-engine-1.0.0"
ORD = {"DIRECT_MENTION": 6, "CRITERION": 5, "PHENO_STRONG": 4, "PHENO_FREQ": 3, "PHENO": 2, "UMLS_FINDING": 2, "MECH_PATH": 2, "LIT": 0}
EPS = 1e-4
# ---- b19fr(80회차 최종 수정 실험) 플래그: 모두 기본 꺼짐 = 원본 동작 ----
FR_TRACE = os.environ.get("B19FR_TRACE", "0") == "1"                    # 관찰 전용 추적(판단 불변)
FR_GENERIC = os.environ.get("B19FR_GENERIC_SEED_EXCLUDE", "0") == "1"   # 일반 분류 용어를 후보 확장 씨앗에서 제외(근거 기록은 유지)
FR_CC_CHIEF = os.environ.get("B19FR_CC_ONLY_CHIEF", "0") == "1"         # 주호소 통계는 입력이 주호소로 지정한 소견에만
FR_LABDIR = os.environ.get("B19FR_LABDIR", "0") == "1"                  # 검사 이상 상태의 질환별/전체 비(lift) 기록(수치 근거 방향)
FR_ASOF_STRICT = os.environ.get("B19FR_ASOF_STRICT", "0") == "1"        # 잘못된 as_of = 오류, 없음 = NO_AS_OF 명시
# 구체적 환자 소견이 아닌 일반 분류 용어(UMLS 개념). 'Pain'·'Lesion' 같은 실제 소견은 넣지 않음.
GENERIC_SEEDS = frozenset({"CUI_REDACTED",  # Symptoms
                           "CUI_REDACTED",  # Signs and Symptoms
                           "CUI_REDACTED",  # Finding
                           "CUI_REDACTED",  # Disease
                           "CUI_REDACTED",  # Abnormal
                           "CUI_REDACTED",  # Positive
                           "CUI_REDACTED",  # Negative
                           "CUI_REDACTED",  # Medical History
                           "CUI_REDACTED"})  # No relatives


@dataclass
class Trace:
    steps: list = field(default_factory=list)

    def log(self, step, module, n_in, n_out, note=""):
        self.steps.append({"step": step, "module": module, "n_in": n_in, "n_out": n_out, "note": note})


_FQ_SHRINK = os.environ.get("B19FQ_SHRINK", "0") == "1"


def _band_p(rel):
    """관계 → (하한, 상한) 빈도. 없으면 None. HPO %·n/m·범주, DisMech 범주."""
    if _FQ_SHRINK and rel.get("band") and "/" in str(rel["band"]):   # b19fq F3: 분자/분모가 있는 빈도만 표본 수 반영 평활
        try:
            n_, m_ = (int(x) for x in str(rel["band"]).split("/"))
            if m_ > 0 and 0 <= n_ <= m_:
                p_ = (n_ + 0.5) / (m_ + 1)
                return p_, p_
        except ValueError:
            pass
    if rel["lo"] is not None:
        return rel["lo"], rel["hi"] if rel["hi"] is not None else rel["lo"]
    return None


def _support_grade(rels, match):
    """질환-소견 관계 목록 → 지지 등급(서열). 반대 관계는 별도."""
    g = 0
    for r in rels:
        k = r["kind"]
        if k == "PHENO_FREQ":
            p = _band_p(r)
            g = max(g, ORD["PHENO_STRONG"] if p and p[0] >= 0.8 else ORD["PHENO_FREQ"])
        elif k in ORD:
            g = max(g, ORD[k])
    if match == "HIER" and g > 0:
        g -= 1  # 일반화 일치는 한 단계 낮춤
    return g


def evidence_view(evs, structured=None):
    """근거 목록 → 환자 상태: present/absent 소견 cid, 질환 언급(확정·의심·과거·배제), 약물, 검사 상태."""
    st = {"present": {}, "absent": {}, "uncertain": {}, "dx_mentions": defaultdict(list), "drugs": set(), "labs": {}, "history": set(), "labq": {}}
    for e in evs:
        if e.sense_status == "AMBIGUOUS" or e.experiencer != "PATIENT":
            continue
        qs_ = (e.attributes or {}).get("qual_state")
        if qs_ and (e.lab_group or e.concept_type == "lab"):   # 정성 결과는 검사 종류(test·lab)와 무관하게 검사 그룹 단위로 전달
            st["labq"][e.lab_group or e.concept_id] = (qs_, e.evidence_id)
        if e.concept_type == "lab" or (e.lab_group and e.numeric_value is not None):
            st["labs"][e.lab_group or e.concept_id] = (e.lab_state, e.numeric_value, e.measurement_unit, e.evidence_id)
            if e.concept_type == "lab":
                continue
        if e.concept_type == "drug" and e.assertion_status in ("PRESENT", "HISTORICAL"):
            st["drugs"].add(e.concept_id)
            continue
        if e.concept_type == "disease":
            st["dx_mentions"][e.concept_id].append((e.assertion_status, e.temporality, e.diagnosis_status, e.evidence_id))
            if e.assertion_status == "HISTORICAL" or (e.section or "").upper() in ("PAST MEDICAL HISTORY", "PMH"):
                st["history"].add(e.concept_id)
        tgt = {"PRESENT": "present", "ABSENT": "absent", "UNCERTAIN": "uncertain"}.get(e.assertion_status)
        if tgt and e.concept_type in ("finding", "disease", "test") and e.temporality != "PAST":
            st[tgt][e.concept_id] = e.evidence_id
    for x in (structured or {}).get("labs", []):
        st["labs"][x["lgid"]] = (x["state"], x.get("value"), x.get("unit"), x.get("eid", ""))
    for x in (structured or {}).get("history_dx", []):
        st["history"].add(x)
    for x in (structured or {}).get("drugs", []):
        st["drugs"].add(x)
    return st



def lab_findings(labs):
    """검사 상태 → 소견 개념(이상 방향과 이름이 맞는 HPO/UMLS 소견). 정상·미확인은 소견을 만들지 않음."""
    out = {}
    lex, _ = X.lexicon()
    for lg, (state, val, unit, eid) in labs.items():
        if not state or not str(state).startswith("ABNORMAL"):
            continue
        nm = " ".join(X.TOKRX.findall((LB.lab_name(lg) or "").lower()))
        nm = " ".join(w for w in nm.split() if w not in ("serum", "blood", "plasma", "level", "total", "measurement", "count"))
        words = {"ABNORMAL_HIGH": ("increased", "elevated", "high"), "ABNORMAL_LOW": ("decreased", "low", "reduced")}.get(state, ("abnormal",))
        for w in words:
            for key in (f"{w} {nm}", f"{nm} {w}", f"{w} circulating {nm} concentration", f"{w} {nm} level"):
                s = lex.get(key)
                if s:
                    out[s[0][0]] = eid
                    break
            else:
                continue
            break
    return out


STATS = Path.home() / "medmap_ext_data" / "cache" / "b19_stats" / "prior.sqlite"
K_SEL = Path(os.environ["B19_KSEL"]) if os.environ.get("B19_KSEL") else HERE / "stats" / "k_selected_dev.json"   # 79회차: 환자군별 k(개발 자료 5분할 교차 로그 우도, stats/k_select_dev.py) — 없으면 78회차 k=10(기준선)


def _k_for(kind, cohort, default=10.0):
    import json
    try:
        sel = json.loads(K_SEL.read_text())
    except Exception:  # noqa: BLE001
        return default, "fixed_k10_baseline"
    k = sel.get(kind, {}).get(cohort)
    return (float(k), "dev_selected") if k is not None else (default, "fixed_k10_baseline(no_dev_selection_for_cohort)")
COHORT_OF_SETTING = {"ED": "MIMIC4_ED", "INPT": "MIMIC4_INPT", "ICU": "EICU_ICU", "ED_MCMED": "MCMED_ED"}


class Prior:
    """자체 통계 모델 1(질환 기록 빈도, build_prior.py). 확률 아님 — 순위의 사전 정보로만. 기록 0 = '자료 없음'(+0.5 평활)."""

    def __init__(self):
        import sqlite3
        self.ok = STATS.exists()
        self.db = sqlite3.connect(f"file:{STATS}?mode=ro", uri=True, check_same_thread=False, timeout=600) if self.ok else None
        self.N = dict((c, n) for c, n, _ in self.db.execute("SELECT cohort, n_visit, n_pat FROM cohort")) if self.ok else {}
        self.cache = {}

    def count(self, cohort, d):
        k = (cohort, d)
        if k not in self.cache:
            ids = list(K.equiv(d))
            q = ",".join("?" * len(ids))
            r = self.db.execute(f"SELECT max(n_visit), max(n_pat) FROM prior WHERE cohort=? AND cid IN ({q})", [cohort, *ids]).fetchone() if self.ok else None
            self.cache[k] = (r[0] or 0, r[1] or 0) if r else (0, 0)
        return self.cache[k]

    def logr(self, cohort, d):
        if not self.ok or cohort not in self.N:
            return None
        nv, _ = self.count(cohort, d)
        return math.log((nv + 0.5) / self.N[cohort])


from functools import lru_cache as _fr_lru


@_fr_lru(maxsize=1)
def _fr_n_disease():
    return K.con().execute("SELECT count(*) FROM concept WHERE kind='disease'").fetchone()[0]


@_fr_lru(maxsize=200_000)
def _fr_ic_w(f):
    """b19fr: 소견 특이도 = 정규화 정보량 ln(N/n_f)/ln(N) ∈ (0,1]. n_f = 문헌 외 관계로 이어진 질환 수(최소 1)."""
    n = len({d for d, rk, _m in K.diseases_with_finding(f) if rk not in ("LIT", "PHENO_NOT")})
    N = _fr_n_disease()
    return math.log(N / max(n, 1)) / math.log(N)


def _related_hier(a: str, b: str, depth: int = 2) -> bool:
    """두 개념이 개념 계층(상위 2단계 안)으로 이어지는가 — 의사 판단 표현의 모호성 판정 전용(질환 통합에 쓰지 않음)."""
    def anc(x):
        out, fr = set(), {x}
        for _ in range(depth):
            fr = {p for y in fr for p in K.parents(y)} - out
            out |= fr
        return out
    return b in anc(a) or a in anc(b)


def _dep_key(f: str) -> str:
    """수치 근거 키 → 같은 관측 키: 'CC:x'·'NOT:x'·x 는 같은 소견 x 의 관측(지식 빈도·주호소 통계 = 같은 근거의 다른 출처), 'LAB:g:상태' 는 검사 g 1회."""
    if f.startswith(("LAB:", "LABQ:")):
        return "LAB:" + f.split(":")[1]   # 같은 검사 1회(수치·정성 표현은 같은 관측)
    for pre in ("CC:", "NOT:", "SC:", "SCNOT:"):
        if f.startswith(pre):
            return f[len(pre):]
    return f


def _dep_groups(terms: dict, mode: str = "group", a: str | None = None, b: str | None = None) -> dict:
    """ADD 3-2 근거 묶음(terms 키 = 이미 같은 관측끼리 합친 관측 키). mode:
    group      ① 개념 계층 — 소견 상위 개념(1단계) 공유
    group_mech ① + ② 기전 — 비교하는 두 질환(a·b) 중 하나의 DisMech 그래프에서 같은 기전 노드의 바로 하류 표현형인 소견
    group_corr ① + ③ 자료 상관 — 서로 다른 검사의 이상 상태가 개발 자료에서 강하게 같이 나타남(lab_corr, φ ≥ 사전 고정 0.5)
    group_all  ①+②+③
    같은 기전·상관이라도 모두 합치지는 않는다 — 방식별 DEV 비교로 과신 감소 대 정보 손실을 본다."""
    base = sorted(terms)
    par = {x: x for x in base}

    def find(x):
        while par[x] != x:
            par[x] = par[par[x]]
            x = par[x]
        return x

    def union(x, y):
        par[find(x)] = find(y)
    owner = {}
    for x in base:
        if x.startswith("LAB:"):
            continue
        for pa in K.parents(x):
            if pa in owner:
                union(x, owner[pa])
            else:
                owner[pa] = x
    if mode in ("group_mech", "group_all"):
        for d in (a, b):
            if not d:
                continue
            nodes = {x: _mech_nodes(d, x) for x in base if not x.startswith("LAB:")}
            own = {}
            for x, ns in nodes.items():
                for n in ns:
                    if n in own:
                        union(x, own[n])
                    else:
                        own[n] = x
    if mode in ("group_corr", "group_all"):
        labs = [x for x in base if x.startswith("LAB:")]
        corr = _lab_corr_pairs()
        for i, x in enumerate(labs):
            for y in labs[i + 1:]:
                if (x[4:], y[4:]) in corr or (y[4:], x[4:]) in corr:
                    union(x, y)
    out = defaultdict(list)
    for f, v in terms.items():
        out[find(f)].append(v)
    return out


_MECH = {}


def _mech_nodes(d: str, f: str) -> frozenset:
    """질환 d 의 DisMech 그래프에서 환자 소견 f(정확 일치 계열)에 해당하는 표현형의 바로 상류 기전 노드 집합."""
    key = (d, f)
    if key not in _MECH:
        out = set()
        g = K.mechanism_graph(d)
        if g:
            up = defaultdict(set)
            for x, y in g["edges"]:
                up[y].add(x)
            ex, _ = K.finding_family(f)
            fam = set(ex) | {f}
            for pn, ph in g["pheno"].items():
                if ph["hp"] and (ph["hp"] in fam or K.equiv(ph["hp"]) & fam):
                    out |= up.get(pn, set())
        _MECH[key] = frozenset(out)
    return _MECH[key]


_CORR = None
LAB_CORR = Path.home() / "medmap_ext_data" / "cache" / "b19_stats" / "labcorr.sqlite"


def _lab_corr_pairs(thr: float = 0.5) -> frozenset:
    """검사 그룹 쌍 중 같은 방문에서 이상 상태가 강하게 같이 나타나는 쌍(stats/build_labcorr.py, 개발 자료). 표가 없으면 빈 집합(= 상관 묶음 없음)."""
    global _CORR
    if _CORR is None:
        import sqlite3
        try:
            db = sqlite3.connect(f"file:{LAB_CORR}?mode=ro", uri=True)
            _CORR = frozenset((a, b) for a, b in db.execute("SELECT g1, g2 FROM lab_corr WHERE phi >= ? AND n_both >= 30", (thr,)))
        except Exception:  # noqa: BLE001
            _CORR = frozenset()
    return _CORR


def medmap_core(h, p_alt, alts, observed, cand_q, pfreq):
    """MEDMAP 질문 점수 핵심(BASE-16 b16_sim.medmap_scores 수식): 비교 대상 선택 + 수치 점수.
    비교 대상 = 의사 가설로 설명 안 되는 양성 소견(P(e|h)<0.05)을 P(e|a)≥0.3 으로 설명하는 대안(가중 순 상위 5), 없으면 주어진 alts.
    s(x) = Σ_i w_i · 0.5·[(ph+pa)|log(ph/pa)| + ((1−ph)+(1−pa))|log((1−ph)/(1−pa))|]. 가설·모든 비교 대상의 P(x|·) 가 있어야 수치(없으면 nonnum).
    반환: (num{x: 점수}, nonnum[x], 비교 대상 alts, 가중 w)."""
    tgt = []
    if h is not None:
        for a in (list(p_alt) or alts):
            for f in observed:
                ph_f, pa_f = pfreq(h, f), pfreq(a, f)
                if ph_f is not None and pa_f is not None and ph_f < 0.05 and pa_f >= 0.3:
                    tgt.append(a)
                    break
    tgt = sorted(set(tgt), key=lambda a: (-p_alt.get(a, 0), str(a)))[:5]
    if tgt:
        alts = tgt
    w = [max(p_alt.get(a, 0.0), 0.0) for a in alts]
    sw = sum(w)
    w = [x / sw for x in w] if sw > 0 else [1 / max(len(alts), 1)] * len(alts)
    num, nonnum = {}, []
    for x in cand_q:
        ph = pfreq(h, x) if h is not None else None
        pas = [pfreq(a, x) for a in alts]
        if ph is not None and all(pa is not None for pa in pas) and alts:
            ph_ = min(max(ph, EPS), 1 - EPS)
            s = 0.0
            for wi, pa in zip(w, pas):
                pa_ = min(max(pa, EPS), 1 - EPS)
                s += wi * 0.5 * ((ph_ + pa_) * abs(math.log(ph_ / pa_)) + ((1 - ph_) + (1 - pa_)) * abs(math.log((1 - ph_) / (1 - pa_))))
            num[x] = s
        else:
            nonnum.append(x)
    return num, nonnum, alts, w


class LabLik:
    """자체 통계 모델 2(build_lablik.py): 질환 d 에서 검사 g 결과가 가용일 때 상태 분포. 시행 조건부(선택 시행 편향 가능 — 출력 표시).
    P(state|d) = (n_state + k·P_ALL(state)) / (n_interp + k), k = 10(사전 고정 — DEV 선택 미실시, 보고서에 표시). n_avail < 30 또는 n_interp < 30 → None."""

    def __init__(self, k=None, version="v3"):
        """version v2(79회차): lab_lik2 표(전체 검사·판단 시점별 환자군·정성 결과 해석) + 환자군별 DEV 선택 k + 환자 10명 기준. v1: 78회차 lab_lik(기준선)."""
        import sqlite3
        self.ok = STATS.exists()
        self.db = sqlite3.connect(f"file:{STATS}?mode=ro", uri=True, check_same_thread=False, timeout=600) if self.ok else None
        # v3(79회차 2차): lab_lik3 — 정성 상태 분리·부등호 구간 판정·검사 취소·시점 잔류 환자만. v2·v1 은 중간·기준선으로 선택 가능.
        self.table = {"v5": "lab_lik5", "v4": "lab_lik4", "v3": "lab_lik3", "v2": "lab_lik2"}.get(version, "lab_lik")
        try:
            self.db.execute(f"SELECT 1 FROM {self.table} LIMIT 1")
        except Exception:  # noqa: BLE001
            self.ok = False
        self.version = version
        self.k_fixed = k
        self.cache = {}

    def k_of(self, cohort):
        if self.k_fixed is not None or self.version == "v1":
            return (self.k_fixed if self.k_fixed is not None else 10.0), "fixed"
        return _k_for("lab", cohort)

    def _row(self, cohort, d, g):
        key = (cohort, d, g)
        if key not in self.cache:
            ids = list(K.equiv(d)) if d != "ALL" else ["ALL"]
            q = ",".join("?" * len(ids))
            if self.version in ("v2", "v3", "v4", "v5"):
                r = self.db.execute(f"SELECT n_avail, n_high, n_low, n_abn_other, n_norm FROM {self.table} WHERE cohort=? AND lgid=? AND cid IN ({q}) "
                                    f"AND (cid='ALL' OR n_pat_avail >= 10) ORDER BY n_avail DESC LIMIT 1", [cohort, g, *ids]).fetchone()
            else:
                r = self.db.execute(f"SELECT n_avail, n_high, n_low, n_abn_other, n_norm FROM lab_lik WHERE cohort=? AND lgid=? AND cid IN ({q}) ORDER BY n_avail DESC LIMIT 1",
                                    [cohort, g, *ids]).fetchone()
            self.cache[key] = r
        return self.cache[key]

    def p(self, cohort, d, g, state):
        if not self.ok:
            return None
        r, a = self._row(cohort, d, g), self._row(cohort, "ALL", g)
        if not r or not a:
            return None
        n_av, hi, lo, ab, no = r
        ni = hi + lo + ab + no
        if n_av < 30 or ni < 30:
            return None
        ai = sum(a[1:]) or 1
        col = {"ABNORMAL_HIGH": 1, "ABNORMAL_LOW": 2, "ABNORMAL": 3, "NORMAL": 4}.get(state)
        if col is None:
            return None
        if state == "ABNORMAL":
            n_s, a_s = hi + lo + ab, a[1] + a[2] + a[3]
        else:
            n_s, a_s = r[col], a[col]
        k = self.k_of(cohort)[0]
        return (n_s + k * a_s / ai) / (ni + k)

    def p_all(self, cohort, g, state):
        """b19fr: 같은 표의 ALL 행에서 그 상태 비율(평활 없음). 방향 판정 전용."""
        if not self.ok:
            return None
        a = self._row(cohort, "ALL", g)
        if not a:
            return None
        ai = sum(a[1:])
        if not ai:
            return None
        if state == "ABNORMAL":
            return (a[1] + a[2] + a[3]) / ai
        col = {"ABNORMAL_HIGH": 1, "ABNORMAL_LOW": 2}.get(state)
        return a[col] / ai if col else None

    def _qrow(self, cohort, d, g):
        key = ("Q", cohort, d, g)
        if key not in self.cache:
            r = None
            if self.version in ("v3", "v4", "v5"):
                ids = list(K.equiv(d)) if d != "ALL" else ["ALL"]
                q = ",".join("?" * len(ids))
                cols = ", ".join("n_" + x.lower() for x in QINTERP)
                r = self.db.execute(f"SELECT n_pat_avail, {cols} FROM {self.table} WHERE cohort=? AND lgid=? AND cid IN ({q}) "
                                    f"ORDER BY n_avail DESC LIMIT 1", [cohort, g, *ids]).fetchone()
            self.cache[key] = r
        return self.cache[key]

    def micro_of(self, g):
        """문장 검사 개념 → 미생물 검사 묶음(micro_map, build_micro_lik). 대응 없으면 None."""
        if "_micro" not in self.cache:
            try:
                self.cache["_micro"] = dict(self.db.execute("SELECT cid, lgid FROM micro_map"))
            except Exception:  # noqa: BLE001
                self.cache["_micro"] = {}
        return self.cache["_micro"].get(g)

    def pq(self, cohort, d, g, qstate):
        """정성 결과 상태 확률 P(상태 | 질환, 검사, 결과가 정성으로 해석됨) — 그 검사·그 질환에서 관측된 정성 분포(lab_lik3).
        양성이 질환 존재를, 음성이 부재를 뜻한다고 가정하지 않는다(관측 분포 그대로). 분모 30·환자 10 미달이면 None(미확인)."""
        if not self.ok or qstate not in QINTERP:
            return None
        r, a = self._qrow(cohort, d, g), self._qrow(cohort, "ALL", g)
        if not r or not a:
            return None
        nq, aq = sum(r[1:]), sum(a[1:])
        if nq < 30 or aq == 0 or (d != "ALL" and (r[0] or 0) < 10):
            return None
        i = QINTERP.index(qstate) + 1
        k = self.k_of(cohort)[0]
        return (r[i] + k * a[i] / aq) / (nq + k)

    def p_qpos(self, cohort, d, g):
        """검사 선택용: 정성 검사에서 '양성 계열(양성·검출·이상)' 결과가 나올 확률(시행·정성 결과 조건부)."""
        ps = [self.pq(cohort, d, g, s) for s in ("QPOS", "QDET", "QABNORMAL")]
        return None if any(x is None for x in ps) else sum(ps)

    def diseases_for_q(self, cohort, g, qstate, top=30):
        """후보 경로 H_DATA_LAB: 관측된 정성 상태가 환자군 전체보다 더 자주 나오는 질환(분모 30·환자 10·해당 상태 10 이상). 확률 아님 — 후보 경로만."""
        if not self.ok or self.version not in ("v3", "v4", "v5") or qstate not in QINTERP:
            return []
        col = "n_" + qstate.lower()
        cols = " + ".join("n_" + x.lower() for x in QINTERP)
        a = self.db.execute(f"SELECT {col}, {cols} FROM {self.table} WHERE cohort=? AND lgid=? AND cid='ALL'", (cohort, g)).fetchone()
        if not a or not a[1]:
            return []
        base = a[0] / a[1]
        if base <= 0:
            return []
        q = (f"SELECT cid, {col}, ({cols}) AS nq FROM {self.table} WHERE cohort=? AND lgid=? AND cid!='ALL' AND n_pat_avail >= 10 AND {col} >= 10 "
             f"AND ({cols}) >= 30 ORDER BY ({col} * 1.0 / ({cols})) DESC LIMIT ?")
        return [c for c, n, nq in self.db.execute(q, (cohort, g, top)) if (n / nq) / base > 1.0]


QINTERP = ("QPOS", "QNEG", "QDET", "QNOTDET", "QNORMAL", "QABNORMAL")


class SCLik:
    """자체 통계 모델 4(build_sclik.py): S_C(f|d) = 질환 d 입원 기록(현병력·ROS)에서 증상 f 가 '명시적 있음' / ('있음' + '없음').
    언급 없음은 분모 밖. 기록 조건부 긍정률 — 환자에게 물었을 때의 답변 확률 자체가 아님(출력에 표시). 분모(있음+없음) ≥ 30 이어야 값 반환."""

    COHORT = "MIMIC4_NOTE_HPI_ROS"

    def __init__(self, k=None):
        import sqlite3
        self.db = sqlite3.connect(f"file:{STATS}?mode=ro", uri=True, check_same_thread=False, timeout=600) if STATS.exists() else None
        try:
            self.db.execute("SELECT 1 FROM sc_lik LIMIT 1")
            self.ok = True
        except Exception:  # noqa: BLE001
            self.ok = False
        self.k_fixed = k
        self.cache = {}

    def k_of(self):
        return (self.k_fixed, "fixed") if self.k_fixed is not None else _k_for("sc", self.COHORT)

    def _cnt(self, d, f):
        key = (d, f)
        if key not in self.cache:
            ids = list(K.equiv(d)) if d != "ALL" else ["ALL"]
            fs = list(K.equiv(f))
            r = self.db.execute(f"SELECT cid, SUM(n_pos), SUM(n_neg) FROM sc_lik WHERE cohort=? AND cid IN ({','.join('?' * len(ids))}) "
                                f"AND fcid IN ({','.join('?' * len(fs))}) GROUP BY cid ORDER BY SUM(n_pos)+SUM(n_neg) DESC LIMIT 1",
                                [self.COHORT, *ids, *fs]).fetchone()
            self.cache[key] = (r[1], r[2]) if r else None
        return self.cache[key]

    def p_yes(self, d, f):
        if not self.ok:
            return None
        r, a = self._cnt(d, f), self._cnt("ALL", f)
        if not r or not a or (r[0] + r[1]) < 30 or (a[0] + a[1]) == 0:
            return None
        k = self.k_of()[0]
        return (r[0] + k * a[0] / (a[0] + a[1])) / (r[0] + r[1] + k)


class CCLik:
    """자체 통계 모델 3(build_cclik.py): P(주호소에 f 기록 | d) — '기록될 확률'(발생 확률 아님). 기록 없음은 음성 아님(반대 근거로 쓰지 않음).
    p = (n_df + k·n_f/N) / (n_d + k), k=10(사전 고정). lift = p / (n_f/N). n_d ≥ 30 인 행만 저장돼 있음."""

    def __init__(self, k=None):
        """k=None(79회차 기본): 환자군별 DEV 선택 k(k_selected_dev.json 'cc'), 없으면 10(78회차 기준선). k 를 주면 그 값 고정."""
        import sqlite3
        self.db = sqlite3.connect(f"file:{STATS}?mode=ro", uri=True, check_same_thread=False, timeout=600) if STATS.exists() else None
        try:
            self.db.execute("SELECT 1 FROM cc_lik LIMIT 1")
            self.ok = True
        except Exception:  # noqa: BLE001
            self.ok = False
        self.k_fixed = k
        self.cache = {}

    def k_of(self, cohort):
        return (self.k_fixed, "fixed") if self.k_fixed is not None else _k_for("cc", cohort)

    def p(self, cohort, d, f):
        if not self.ok:
            return None
        key = (cohort, d, f)
        if key not in self.cache:
            ids, fs = list(K.equiv(d)), list(K.equiv(f))
            r = self.db.execute(f"SELECT n_df, n_d, n_f, N FROM cc_lik WHERE cohort=? AND cid IN ({','.join('?' * len(ids))}) AND fcid IN ({','.join('?' * len(fs))}) "
                                "ORDER BY n_d DESC LIMIT 1", [cohort, *ids, *fs]).fetchone()
            k = self.k_of(cohort)[0]
            self.cache[key] = None if not r else ((r[0] + k * r[2] / r[3]) / (r[1] + k), (r[0] + k * r[2] / r[3]) / (r[1] + k) / (r[2] / r[3]), r[0])
        return self.cache[key]

    def diseases_for(self, cohort, f, min_n=10, top=30):
        if not self.ok:
            return []
        fs = list(K.equiv(f))
        q = (f"SELECT cid, n_df, n_d, n_f, N FROM cc_lik WHERE cohort=? AND fcid IN ({','.join('?' * len(fs))}) AND n_df >= ? "
             "ORDER BY (n_df * 1.0 / n_d) / (n_f * 1.0 / N) DESC LIMIT ?")
        return [r[0] for r in self.db.execute(q, [cohort, *fs, min_n, top]) if (r[1] / r[2]) / (r[3] / r[4]) > 1.0]


class MedMapEngine:
    def __init__(self, cand_limit=60, use_prior=True, rank_mode="weighted", use_criteria=True, confirm_c=1):
        self.cand_limit = cand_limit
        self.confirm_c = confirm_c
        self.prior_lambda = 0.25   # DEV 535 사례 상위20 포함률 최대(outputs/s8_lambda_dev)
        # 79회차(2026-12-05 사용자 지시 4·5항) 비교 설정 — 기존 동작은 lit_mode='exclude'·dedup_mode='name'·doctor_link='first'(수정 전)로 재현
        self.use_qual = os.environ.get("B19_QUAL", "0") == "1"   # 정성 검사 결과 추론 연결(79회차 2차 지시 3항) — 현재 평가 종료 뒤 기본값 전환 예정
        self.use_sc = os.environ.get("B19_SC", "0") == "1"   # 증상 기록 통계 S_C 를 증상 질문 수치 계산에 사용(지식 빈도 없을 때, 같은 출처끼리만)
        self.sclik = SCLik(k=float(os.environ["B19_SC_K"]) if os.environ.get("B19_SC_K") else None)
        self.graph_method = os.environ.get("B19_GRAPH") or None
        self.use_kg_generic = True         # EXP-DO-04 일반화 환자 그래프 출력(표시·재검토용)
        self.ablate = set()                # 79회차 기존 모듈 제거 실험(엔진이 쓰는 BASE-11 출력 단위): b11_criteria · b11_b05 · b11_combo · b11_susp · b11_unconfirmed_q
        self.dep_mode = "indep"            # 근거 의존성(ADD 3-2): indep(독립 합, 기준선) · group(같은 관측·같은 상위 소견 묶음당 최대 1개) · calib(α·합, α=dep_alpha DEV 선택)
        self.dep_alpha = 1.0
        self.lit_mode = "exclude"          # exclude(계획 v2 13절 기준선) · weak(목록 끝 약한 후보로 보존) · promote(다른 지식+환자 근거 확보 시 정상 순위)
        self.dedup_mode = "exact"          # exact(공식 동일 관계 EXACT 만 통합 — 결함 수정) · name(78회차: 표시 이름 같으면 통합) · none
        self.doctor_link = "prefer_kb"     # prefer_kb(같은 표현 의미 중 지식 관계 있는 질환 우선, 78회차 수정) · first(수정 전)
        self.use_criteria = use_criteria
        self.rank_mode = rank_mode
        self.prior = Prior() if use_prior else None
        # 79회차 원인 분리용 환경 설정(기본값 불변): B19_LAB_VERSION=v1/v2/v3 · B19_LAB_K·B19_CC_K = 고정 k(없으면 DEV 선택값)
        self.lablik = LabLik(version=os.environ.get("B19_LAB_VERSION", "v3"), k=float(os.environ["B19_LAB_K"]) if os.environ.get("B19_LAB_K") else None)
        self.lab_cohort = "MCMED_ED"
        self.cclik = CCLik(k=float(os.environ["B19_CC_K"]) if os.environ.get("B19_CC_K") else None)
        self.cc_cohort = "MCMED_ED"

    # ---------- 3 후보 ----------
    def candidates(self, st, doctor, trace):
        routes = defaultdict(set)
        why = defaultdict(list)
        present = dict(st["present"])
        present.update(lab_findings(st["labs"]))
        st["present_all"] = present
        for f in present:
            if K.kind(f) == "disease":
                routes[f].add("A_MENTIONED_DISEASE")
                continue
            if FR_GENERIC and f in GENERIC_SEEDS:   # b19fr: 일반 분류 용어는 후보 씨앗으로 쓰지 않음(소견 기록·근거 비교는 유지)
                st.setdefault("fr_seed_excluded", []).append(f)
                continue
            for d, rk, match in K.diseases_with_finding(f):
                if rk == "PHENO_NOT":
                    continue
                r = "K_LIT" if rk == "LIT" else ("C_LAB" if f not in st["present"] else "A_FINDING")
                routes[d].add(r)
                why[d].append((f, rk, match))
        for f in present:   # 경로 H: 실제 환자 기록(주호소↔진단) 통계 — 기록 비율이 전체보다 높은 질환
            if FR_GENERIC and f in GENERIC_SEEDS:
                continue
            if FR_CC_CHIEF and f not in st.get("chief_complaint", ()):   # b19fr: 주호소로 지정된 소견에만
                continue
            if K.kind(f) == "finding":
                for d in self.cclik.diseases_for(self.cc_cohort, f):
                    routes[d].add("H_DATA_CC")
                    why[d].append((f, "DATA_CC", "EXACT"))
        if self.use_qual:   # 경로 H_DATA_LAB: 정성 검사 결과가 전체보다 더 자주 관측되는 질환(자료 경로, 확률 아님)
            for g, (qs_, eid) in st.get("labq", {}).items():
                for d in self.lablik.diseases_for_q(self.lab_cohort, g, qs_):
                    routes[d].add("H_DATA_LAB")
                    why[d].append((g, f"DATA_LABQ:{qs_}", "EXACT"))
        for h in st["history"]:
            routes[h].add("D_HISTORY")
        for dr in st["drugs"]:
            for d in K.drug_indications(dr):
                routes[d].add("D_DRUG_INDICATION")
        for h in doctor:
            routes[h].add("E_DOCTOR")
            for d in K.differentials(h):
                routes[d].add("E_DIFFERENTIAL")
        trace.log(3, "candidates(routes A,C,D,E,K; F in compare)", len(present), len(routes), f"routes={dict(Counter(r for v in routes.values() for r in v))}")
        return routes, why

    # ---------- 4 근거 비교 ----------
    def compare(self, d, st):
        prof = K.disease_profile(d)
        present = st["present_all"]
        sup, opp, unk, numeric = [], [], [], {}
        lab_dir = {}
        prof_idx = {}
        for x, rels in prof.items():
            prof_idx[x] = rels
        for f, eid in present.items():
            ex, gen = K.finding_family(f)
            best, best_rels, m = 0, None, None
            for match, fam in (("EXACT", ex), ("HIER", gen)):
                for x in fam:
                    rels = prof_idx.get(x)
                    if not rels:
                        continue
                    if any(r["kind"] in ("PHENO_NOT", "UMLS_EXCLUDES") for r in rels) and match == "EXACT":
                        opp.append((f, "PHENO_NOT_PRESENT", eid))
                    g = _support_grade([r for r in rels if r["kind"] not in ("PHENO_NOT", "UMLS_EXCLUDES")], match)
                    if g > best:
                        best, best_rels, m = g, rels, match
                if best and m == "EXACT":
                    break
            if best >= 2:
                sup.append((f, best, m, eid))
                ps = [_band_p(r) for r in best_rels if r["kind"] == "PHENO_FREQ" and _band_p(r)]
                if ps and m == "EXACT":
                    numeric[f] = sum((a + b) / 2 for a, b in ps) / len(ps)
            elif best == 0 and f in st["present"]:
                unk.append(f)
        for f, eid in st["absent"].items():
            ex, _ = K.finding_family(f)
            for x in ex:
                for r in prof_idx.get(x, ()):
                    p = _band_p(r) if r["kind"] == "PHENO_FREQ" else None
                    if p and p[0] >= 0.8:
                        opp.append((f, "STRONG_PHENO_ABSENT", eid))
                    if p:
                        numeric.setdefault(f"NOT:{f}", 1 - (p[0] + p[1]) / 2)
        # 자체 통계 모델 3: 주호소 기록 확률(증상 — 기록 없음은 근거로 쓰지 않음)
        sup_f = {f for f, *_ in sup}
        for f, eid in st["present"].items():
            if K.kind(f) != "finding":
                continue
            if FR_CC_CHIEF and f not in st.get("chief_complaint", ()):   # b19fr
                continue
            r = self.cclik.p(self.cc_cohort, d, f)
            if r is not None:
                pv, lift, n_df = r
                numeric[f"CC:{f}"] = pv
                if lift > 1.0 and n_df >= 10 and f not in sup_f:
                    sup.append((f, ORD["PHENO_FREQ"], "DATA_CC", eid))
        # 자체 통계 모델 2: 가용 검사 결과 상태의 질환별 확률(정상·높음·낮음 모두 근거 — 정상도 '측정된 정상'일 때만)
        for g, (lstate, val, unit, eid) in st["labs"].items():
            if lstate in ("ABNORMAL_HIGH", "ABNORMAL_LOW", "ABNORMAL", "NORMAL"):
                pv = self.lablik.p(self.lab_cohort, d, g, lstate)
                if pv is not None:
                    numeric[f"LAB:{g}:{lstate}"] = pv
                    if FR_LABDIR and lstate != "NORMAL":   # b19fr: 기존 통계의 전체 분포 대비 비(>1 = 그 질환에서 더 흔한 이상)
                        pa = self.lablik.p_all(self.lab_cohort, g, lstate)
                        if pa:
                            lab_dir[f"{g}:{lstate}"] = pv / pa
        if self.use_sc:   # 증상 기록 통계 S_C: 지식 빈도가 없는 소견만(같은 관측 1개 — _dep_key 'SC:' 접두)
            for f in st["present"]:
                if K.kind(f) == "finding" and f not in numeric:
                    pv = self.sclik.p_yes(d, f)
                    if pv is not None:
                        numeric[f"SC:{f}"] = pv
            for f in st["absent"]:
                if K.kind(f) == "finding" and f"NOT:{f}" not in numeric:
                    pv = self.sclik.p_yes(d, f)
                    if pv is not None:
                        numeric[f"SCNOT:{f}"] = 1 - pv
        if self.use_qual:   # 정성 검사 결과(양성·음성·검출·미검출·정상·이상): 그 검사·그 질환의 관측 정성 분포 확률
            for g, (qs_, eid) in st.get("labq", {}).items():
                pv = self.lablik.pq(self.lab_cohort, d, g, qs_)
                if pv is not None:
                    numeric[f"LABQ:{g}:{qs_}"] = pv
        # 직접 진단 언급(기록·검사 결과에 이 질환(동의·하위 개념)이 환자 현재 상태로 언급) — 의심 표현은 한 단계 낮춤, 부정은 반대 근거
        fam = set(K.equiv(d))
        for x in list(fam):
            fam |= K.children(x)
        for m, ments in st["dx_mentions"].items():
            if m in fam or K.equiv(m) & fam:
                for a, tmp, dxs, eid in ments:
                    if a == "PRESENT" and tmp != "PAST" and dxs not in ("RULED_OUT", "WITHDRAWN"):
                        sup.append((m, ORD["DIRECT_MENTION"] if dxs != "SUSPECTED" else ORD["CRITERION"], "MENTION", eid))
                    elif a == "UNCERTAIN" or dxs == "SUSPECTED":
                        sup.append((m, ORD["PHENO_FREQ"], "MENTION_SUSPECTED", eid))
                    elif a == "ABSENT" or dxs in ("RULED_OUT", "WITHDRAWN"):
                        opp.append((m, "MENTION_NEGATED_OR_RULED_OUT", eid))
        _c = {"support": sup, "oppose": opp, "unrelated": unk, "numeric": numeric, "n_prof": len(prof)}
        if FR_LABDIR:
            _c["lab_dir"] = lab_dir
        return _c

    # ---------- 5 순위(쌍 비교) ----------
    def rank(self, cands, comp, tau=1.0, cohort=None, mode=None, prior_cap=2.0):
        """mode: numeric_first(수치+기록빈도 우선, 서열은 보조) · evidence_first(서열 근거 차이가 있으면 먼저, 기록빈도는 동률 해소) ·
        prior_capped(수치 우선이되 기록 빈도 차이를 ±prior_cap 로 제한). 선택은 DEV 에서만."""
        mode = mode or self.rank_mode
        ids = list(cands)
        lp = {d: (self.prior.logr(cohort, d) if (self.prior and cohort) else None) for d in ids}
        wins = Counter()
        ties = defaultdict(set)

        _fr_ic = getattr(self, "fr_rank_variant", None) == "ic"

        _fq_cont, _fq_pair, _fq_nohier = (getattr(self, "fq_cont", False), getattr(self, "fq_pair", False), getattr(self, "fq_nohier", False))
        _fq_prof = getattr(self, "fq_profnorm", False)
        _fq_m1 = getattr(self, "fq_mention_once", False)   # b19fp M1: 같은 질환 언급은 질환당 1회(최고 등급)만 — 반복 언급 이중 계산 제거
        _fq_any = _fq_cont or _fq_pair or _fq_nohier or _fq_prof or _fq_m1
        _fq_med = (sorted(max(comp[d].get("n_prof", 0), 1) for d in ids)[len(ids) // 2] if (_fq_prof and ids) else 1)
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
                _pf = min(1.0, math.sqrt(_fq_med / max(comp[d].get("n_prof", 0), 1))) if _fq_prof else 1.0   # b19fp P1: 관계 많은 질환 보정
                _mbest = 0.0
                for f, g, m, _ in comp[d]["support"]:
                    if _fq_m1 and m in ("MENTION", "MENTION_SUSPECTED"):
                        _mbest = max(_mbest, _fq_g(d, f, g, m))
                        continue
                    cf[f] += _fq_g(d, f, g, m) * (_pf if m in ("EXACT", "HIER", "DATA_CC") else 1.0)
                if _fq_m1 and _mbest:
                    cf["__MENTION__"] += _mbest
                _fq_contrib[d] = cf
            return _fq_contrib[d]

        def ordinal(d):
            c = comp[d]
            if _fq_any:   # b19fq 빈도 실험 경로(기본 꺼짐)
                if d not in _fq_ord:
                    _fq_ord[d] = sum(_fq_c(d).values()) - 3 * len(c["oppose"])
                return _fq_ord[d]
            if _fr_ic:   # b19fr 순위 실험: 소견 기반 지지만 특이도 가중
                return sum(g * (_fr_ic_w(f) if m in ("EXACT", "HIER", "DATA_CC") else 1.0) for f, g, m, _ in c["support"]) - 3 * len(c["oppose"])
            return sum(g for _, g, _, _ in c["support"]) - 3 * len(c["oppose"])
        for i, a in enumerate(ids):
            for b in ids[i + 1:]:
                ca, cb = comp[a], comp[b]
                common = set(ca["numeric"]) & set(cb["numeric"])
                raw = {f: math.log(max(ca["numeric"][f], EPS) / max(cb["numeric"][f], EPS)) for f in common}
                # 79회차 2차 지시 6항 기본 수정: 같은 환자 관측(같은 소견의 지식 빈도·주호소 통계 = 여러 출처, 같은 검사 1회)은 비교 방식과 무관하게 1개로(최대 |값|)
                obs = defaultdict(list)
                for f, v in raw.items():
                    obs[_dep_key(f)].append(v)
                terms = {k: max(v, key=abs) for k, v in obs.items()}
                if self.dep_mode == "raw":   # 78회차 방식 재현(같은 관측 이중 계산) — 비교 기준선 전용
                    dnum = sum(raw.values())
                elif self.dep_mode.startswith("group") and len(terms) > 1:
                    dnum = sum(max(v, key=abs) for v in _dep_groups(terms, self.dep_mode, a, b).values())
                else:
                    dnum = sum(terms.values())
                    if self.dep_mode == "calib":
                        dnum *= self.dep_alpha
                dprior = (lp[a] - lp[b]) if (lp[a] is not None and lp[b] is not None) else 0.0
                if mode == "prior_capped":
                    dprior = max(-prior_cap, min(prior_cap, dprior))
                dord = ordinal(a) - ordinal(b)
                if _fq_pair:   # b19fq F2: 두 후보 모두 지식 빈도가 있는 소견은 서열에서 빼고 로그 빈도비(dnum)로만
                    kf = [f for f in common if ":" not in f]
                    if kf:
                        ca_, cb_ = _fq_c(a), _fq_c(b)
                        dord -= sum(ca_.get(f, 0.0) for f in kf) - sum(cb_.get(f, 0.0) for f in kf)
                if mode == "weighted":   # 근거(서열+수치) + λ·기록 빈도 차이 — λ 는 진료 환경별 DEV 에서 선택(prior_lambda)
                    tot = dord + dnum + self.prior_lambda * dprior
                    if abs(tot) >= 1e-9:
                        wins[a if tot > 0 else b] += 1
                    else:
                        ties[a].add(b)
                        ties[b].add(a)
                    continue
                if mode == "evidence_first":
                    first, second = (dord, dnum + dprior)
                    if first != 0:
                        wins[a if first > 0 else b] += 1
                        continue
                    if abs(second) >= tau:
                        wins[a if second > 0 else b] += 1
                        continue
                    ties[a].add(b)
                    ties[b].add(a)
                    continue
                dnum += dprior   # 기록 빈도(자체 통계 모델) 사전 정보
                if abs(dnum) >= tau:
                    wins[a if dnum > 0 else b] += 1
                elif dord != 0:
                    wins[a if dord > 0 else b] += 1
                else:
                    ties[a].add(b)
                    ties[b].add(a)
        order = sorted(ids, key=lambda d: (-wins[d], -ordinal(d), -len(comp[d]["support"]), d))
        return order, wins, ties

    # ---------- 8 질문(MEDMAP 수식 보존) ----------
    def questions(self, h, alts, p_alt, comp, st, k=3):
        """BASE-16 b16_sim.medmap_scores 수식 그대로:
        s(e) = Σ_i w_i · 0.5·[(ph+pa)|log(ph/pa)| + ((1−ph)+(1−pa))|log((1−ph)/(1−pa))|],  ph=P(e|h), pa=P(e|대안 i), w = 대안 가중(정규화).
        수치 모드 = h 와 대안 모두 그 소견의 빈도(HPO %·DisMech 범주)가 있을 때만. 아니면 서열 모드(양쪽 관계가 '알려졌고' 서로 다를 때만)."""
        asked = set(st["present_all"]) | set(st["absent"]) | set(st["uncertain"])
        prof_h = K.disease_profile(h) if h else {}
        cand_q = set()
        for d in [h] + alts:
            if d:
                for x, rels in K.disease_profile(d).items():
                    if any(r["kind"] in ("PHENO_FREQ", "PHENO") for r in rels) and K.kind(x) == "finding" and x not in asked:
                        cand_q.add(x)

        def pfreq(d, x):
            ps = [_band_p(r) for r in K.disease_profile(d).get(x, ()) if r["kind"] == "PHENO_FREQ" and _band_p(r)]
            return sum((a + b) / 2 for a, b in ps) / len(ps) if ps else None

        def known(d, x):
            return x in K.disease_profile(d)
        num, ordq = {}, {}
        # 비교 대상·수치 점수 = medmap_core(79회차 분리 — 동작 동일, DDXPlus 퇴행 시험이 같은 함수를 49 모델 가능도로 호출)
        num, nonnum, alts, w = medmap_core(h, p_alt, alts, st["present_all"], cand_q, pfreq)
        num_sc = {}
        if self.use_sc and nonnum:   # 지식 빈도가 없는 질문: 가설·모든 비교 대상이 S_C 를 가질 때만 같은 수식(출처 혼합 금지)
            num_sc, nonnum2, _a2, _w2 = medmap_core(h, p_alt, alts, [], nonnum, self.sclik.p_yes)
            nonnum = nonnum2
        for x in cand_q:
            if x in nonnum:
                kh = known(h, x) if h else False
                score = 0
                for a in alts:
                    ka = known(a, x)
                    if kh and ka:
                        continue  # 둘 다 관계 있음 — 서열상 구별 못 함
                    if (kh or ka) and (K.disease_profile(h).get(x) and any(r["kind"] in ("PHENO_NOT", "UMLS_EXCLUDES") for r in K.disease_profile(h).get(x, ()))
                                       or any(r["kind"] in ("PHENO_NOT", "UMLS_EXCLUDES") for r in K.disease_profile(a).get(x, ()))):
                        score += 2  # 한쪽은 지지, 다른 쪽은 명시 반대 — 실제 구별 근거
                if score:
                    ordq[x] = score
        top_num = sorted(num, key=lambda x: (-num[x], x))[:k]
        top_ord = sorted(ordq, key=lambda x: (-ordq[x], x))[:k]
        qs = [{"concept": x, "name": K.name(x), "mode": "NUMERIC_MEDMAP", "score": round(num[x], 4)} for x in top_num]
        if num_sc:   # S_C 수치 질문은 지식 빈도 수치 질문과 점수 척도를 섞지 않고 따로 상위 k(기록 조건부 긍정률 기반 표시)
            qs += [{"concept": x, "name": K.name(x), "mode": "NUMERIC_MEDMAP_SC(기록 조건부 긍정률 — 답변 확률 근사)", "score": round(num_sc[x], 4)}
                   for x in sorted(num_sc, key=lambda x: (-num_sc[x], x))[:k] if x not in top_num]
        qs += [{"concept": x, "name": K.name(x), "mode": "ORDINAL_EXPLICIT_OPPOSITION", "score": ordq[x]} for x in top_ord if x not in top_num]
        tests = []
        if h and alts and self.lablik.ok:
            done = set(st["labs"]) | set(st.get("labq", {}))   # 정성 결과가 이미 있는 검사도 다시 추천하지 않음
            # 79회차: '가용 많은 상위 120 검사' 제한 제거(사용자 지시 2항 — 임의 상위 N 금지). 이 환자군 통계가 있는 모든 검사 그룹을 후보로 하고,
            # 가설·대안 모두 최소 표본 기준을 넘는 검사만 수치 점수(아래 None 검사). v1(기준선)은 기존 방식 유지.
            lim = " LIMIT 120" if self.lablik.version == "v1" else ""
            cands_g = [g for (g,) in self.lablik.db.execute(f"SELECT lgid FROM {self.lablik.table} WHERE cohort=? AND cid='ALL' ORDER BY n_avail DESC{lim}", (self.lab_cohort,)) if g not in done]
            tsc = {}
            for g in cands_g:
                ph = self.lablik.p(self.lab_cohort, h, g, "ABNORMAL")
                pas = [self.lablik.p(self.lab_cohort, a, g, "ABNORMAL") for a in alts]
                if self.use_qual and (ph is None or any(pa is None for pa in pas)):   # 정성 검사: 양성 계열 결과 확률로 같은 수식
                    ph = self.lablik.p_qpos(self.lab_cohort, h, g)
                    pas = [self.lablik.p_qpos(self.lab_cohort, a, g) for a in alts]
                if ph is None or any(pa is None for pa in pas):
                    continue
                ph_ = min(max(ph, EPS), 1 - EPS)
                sc = 0.0
                for wi, pa in zip(w, pas):
                    pa_ = min(max(pa, EPS), 1 - EPS)
                    sc += wi * 0.5 * ((ph_ + pa_) * abs(math.log(ph_ / pa_)) + ((1 - ph_) + (1 - pa_)) * abs(math.log((1 - ph_) / (1 - pa_))))
                tsc[g] = sc
            for g in sorted(tsc, key=lambda x: -tsc[x])[:3]:
                tests.append({"test": LB.lab_name(g), "mode": "NUMERIC_MEDMAP(lab, 시행 조건부)", "score": round(tsc[g], 4), "cohort": self.lab_cohort})
        for d in [h] + alts[:2]:
            if d:
                for t in K.dx_tests(d)[:3]:
                    tests.append({"for": K.name(d), "test": t, "source": "DisMech"})
        return qs, tests, {"n_numeric_candidates": len(num), "n_ordinal_candidates": len(ordq), "n_question_pool": len(cand_q)}

    def _temporal_filter(self, evs, inp, tr):
        """79회차(2차 지시 1항): 판단 시점 inp['as_of'](시간대 포함 ISO)가 있으면 04B 공통 시간 처리(temporal_b19.common = R2Record 무수정)로
        추출 근거를 거른다 — 질환 무관(개념 단위). 문서 i 의 가용 시각 = documents[i].available_at.
        inp['provenance'] = {문서번호: {supersedes: 문서번호, retracted: 'true', retracted_at, corrected_at, documented_at}} — 문서 단위 정정·철회는
        같은 개념의 이전 문서 근거를 대상으로 연결. 결과: 미래·대체·철회 근거 제거, 시각 불명·정정 불명 근거 = 미확인(UNCERTAIN)."""
        if FR_ASOF_STRICT:   # b19fr: 없음은 명시, 빈 문자열·잘못된 값은 오류
            if "as_of" not in inp or inp["as_of"] is None:
                self._fr_time_status = "NO_AS_OF"
                tr.log(2, "temporal", len(evs), len(evs), "NO_AS_OF — 시간 정보 없음(근거 시점 유효성 미검증)")
                return evs
            if not isinstance(inp["as_of"], str) or not inp["as_of"].strip():
                raise ValueError("as_of INVALID(빈 값)")
        if not inp.get("as_of"):
            return evs
        import dataclasses
        from temporal_b19 import common as TC
        R, _ = TC._load()
        as_of = R.RT.parse_dt(inp["as_of"])
        if not isinstance(as_of, type(R.RT.parse_dt("2000-01-01T00:00:00+00:00"))):
            if FR_ASOF_STRICT:
                raise ValueError("as_of INVALID(시간대 있는 ISO 시각 필요)")
            tr.log(2, "temporal(04B R2 via temporal_b19)", len(evs), len(evs), "as_of INVALID(시간대 필요) — 거르지 않음")
            return evs
        prov = {str(k): v for k, v in (inp.get("provenance") or {}).items()}
        doc_of = {e.evidence_id: e.source_record_key.rsplit(":d", 1)[-1] for e in evs}
        by_doc_concept = {}
        for e in evs:
            by_doc_concept.setdefault((doc_of[e.evidence_id], e.concept_id), []).append(e.evidence_id)
        items = []
        for e in evs:
            st_ = e.assertion_status if e.assertion_status in ("PRESENT", "ABSENT", "UNCERTAIN") else None
            if st_ is None:
                continue
            p = dict(prov.get(doc_of[e.evidence_id], {}))
            if p.get("supersedes") is not None:
                tgt = by_doc_concept.get((str(p["supersedes"]), e.concept_id))
                p["supersedes"] = tgt[0] if tgt else None
            av = e.available_at if e.available_at is not None else None
            items.append({"event_id": e.evidence_id, "concept": e.concept_id, "status": st_, "available_at": av, "observed_at": av,
                          "provenance": {k: v for k, v in p.items() if v is not None}})
        r = TC.effective(items, as_of, pid=inp.get("patient_key") or "P")
        out = []
        for e in evs:
            if e.evidence_id in r["excluded"]:
                continue
            if e.evidence_id in r["uncertain"] and e.assertion_status != "UNCERTAIN":
                e = dataclasses.replace(e, assertion_status="UNCERTAIN")
            out.append(e)
        tr.log(2, "temporal(04B R2 via temporal_b19)", len(evs), len(out),
               f"excluded={len(r['excluded'])} uncertain={len(r['uncertain'])} future_leak={r['future_leak']}")
        return out

    # ---------- 전체 실행 ----------
    def prepare(self, inp: dict, prev: dict | None = None):
        """1~4단계(추출·상태·의사 판단 연결·후보·근거 비교). finish() 가 5~10단계."""
        tr = Trace()
        setting = inp.get("setting", "INPT")
        # 진료 환경별 자체 통계 선택(ADD-2): 검사 = ED→MC-MED ED, INPT→MIMIC-IV 입원 / 주호소 = ED→MC-MED, INPT→MIMIC-IV-ED(입원 주호소 없음 = 이식 추정)
        if self.lablik.version in ("v2", "v3", "v4", "v5"):
            # 79회차: 판단 시점별 환자군(사용자 지시 3항). 기본 = 기존 비교 기준(ED 퇴실 결정 · 입원 24시간). 과제별 decision_point 로 지정:
            #   ED: A2H·A4H·DISPO / INPT: T06·T24·T48·EDOUT. ICU 자체 검사 통계는 아직 없음 → 입원 T24 이식(표시).
            dp = inp.get("decision_point") or ("DISPO" if setting in ("ED", "ED_MCMED") else "T24")
            self.lab_cohort = (f"MCMED_ED_{dp}" if setting in ("ED", "ED_MCMED") else f"MIMIC4_INPT_{dp}")
        else:
            self.lab_cohort = {"ED": "MCMED_ED", "ED_MCMED": "MCMED_ED", "INPT": "MIMIC4_INPT", "ICU": "MIMIC4_INPT"}.get(setting, "MIMIC4_INPT")
        self.cc_cohort = {"ED": "MCMED_ED", "ED_MCMED": "MCMED_ED"}.get(setting, "MIMIC4_ED")
        # 원인 분리 전용(기본값 불변): 78회차 λ 실행 당시처럼 통계 환자군 고정
        self.lab_cohort = os.environ.get("B19_LAB_COHORT") or self.lab_cohort
        self.cc_cohort = os.environ.get("B19_CC_COHORT") or self.cc_cohort
        self.stats_note = {"lab_cohort": self.lab_cohort, "cc_cohort": self.cc_cohort, "lab_k": self.lablik.k_of(self.lab_cohort), "cc_k": self.cclik.k_of(self.cc_cohort),
                           "transported": setting not in ("ED", "ED_MCMED") and True}
        evs = []
        for i, doc in enumerate(inp.get("documents", [])):
            if doc.get("lang") == "ko":   # 한국어 환자 발언: 기존 intake mapper → STEP20 대응 → 통합 개념(korean_b19)
                import korean_b19 as KO
                evs += KO.extract_ko(doc["text"], inp.get("patient_key", ""), f"{inp.get('case_id', '')}:d{i}")
                continue
            evs += X.extract(doc["text"], inp.get("patient_key", ""), f"{inp.get('case_id', '')}:d{i}", doc.get("available_at"))
        tr.log(1, "extract/extractor_b19(02A context reuse)+labs_b19", len(inp.get("documents", [])), len(evs),
               f"ambiguous={sum(e.sense_status == 'AMBIGUOUS' for e in evs)}")
        evs = self._temporal_filter(evs, inp, tr)
        st = evidence_view(evs, inp.get("structured"))
        if self.use_qual and st.get("labq"):   # 문장 검사 개념(예: 혈액 배양) → 미생물 검사 묶음(MICRO:…) — 대응 있을 때만
            st["labq"] = {(self.lablik.micro_of(g) or g): v for g, v in st["labq"].items()}
        # 2 상태(정정·철회): prev 근거 + 새 근거, retract 목록은 제거
        if prev:
            for k in ("present", "absent", "uncertain"):
                merged = dict(prev["state"][k])
                merged.update(st[k])
                st[k] = merged
            for f in st["absent"]:
                st["present"].pop(f, None)
            for f in st["present"]:
                st["absent"].pop(f, None)
            st["history"] |= set(prev["state"]["history"])
            st["drugs"] |= set(prev["state"]["drugs"])
            lb = dict(prev["state"]["labs"])
            lb.update(st["labs"])
            st["labs"] = lb
        for f in inp.get("retract", []):
            for k in ("present", "absent", "uncertain"):
                st[k].pop(f, None)
        tr.log(2, f"stats_cohort {self.stats_note}", 0, 0)
        tr.log(2, "state(merge prev, correction, retraction)", len(evs), len(st["present"]) + len(st["absent"]), f"retract={len(inp.get('retract', []))}")
        doctor = []
        for h in inp.get("doctor", {}).get("hypotheses", []):
            if h.get("cid"):
                doctor.append(h["cid"])
            else:
                # prefer_kb2(79회차 3차 결함 수정): 의사 판단 문장은 진단 진술 — 다의 표현(AMBIGUOUS)도 버리지 않고 아래 '지식 관계 있는 질환 의미 우선'으로 고름
                #   (이전: 모호 표현 전부 제외 → 'acute kidney injury'·'heart failure' 가 의사 판단 없음으로 처리됨)
                ds = [e for e in X.extract(h["text"], "", "doc") if e.concept_type in ("disease", "finding")
                      and (e.sense_status != "AMBIGUOUS" or self.doctor_link == "prefer_kb2") and e.assertion_status != "ABSENT"]
                ds.sort(key=lambda e: (e.concept_type != "disease", -(e.span[1] - e.span[0])))
                n_doc0 = len(doctor)
                # prefer_kb2(79회차 결함 수정): 첫 표현이 모호해 보류되면 같은 문장의 다음 표현으로 진행(이전: 첫 표현에서 포기 → 의사 판단 없음 30→43)
                for e0 in (ds if self.doctor_link == "prefer_kb2" else ds[:1]):
                    # 같은 표현의 다른 의미(사전 후보) 중 지식 관계가 있는 질환 개념 우선 — 소견(HPO) 개념으로 연결돼 검토가 막히는 것 방지
                    lexs = X.lexicon()[0].get(" ".join(X.TOKRX.findall(e0.original_text.lower())), ())
                    alts = [s_[0] for s_ in lexs if s_[1] == "disease" and K.disease_profile(s_[0])]
                    if self.doctor_link == "prefer_kb2" and e0.sense_status == "AMBIGUOUS":
                        # 79회차 4차 지시 4항: 모호한 표현은 '지식 관계 있는 질환 의미가 서로 다른 개념 1개'일 때만 연결, 여러 개면 보류(강제 확정 금지)
                        uniq = sorted({c for c in alts})
                        # 의미 묶기(모호성 판정 전용 — 질환 통합에 쓰지 않음): 동의 관계(equiv) 또는 정식 이름 정규화가 같으면 같은 의미
                        par_ = {c: c for c in uniq}

                        def _f(x):
                            while par_[x] != x:
                                x = par_[x]
                            return x
                        for i_, a_ in enumerate(uniq):
                            for b_ in uniq[i_ + 1:]:
                                if b_ in K.equiv(a_) or " ".join(K.name(a_).lower().split()) == " ".join(K.name(b_).lower().split()) \
                                        or _related_hier(a_, b_):
                                    par_[_f(a_)] = _f(b_)
                        grp = {_f(c) for c in uniq}
                        if len(grp) == 1:
                            doctor.append(max(uniq, key=lambda c: (c.startswith("C"), len(K.disease_profile(c)), c)))
                        else:
                            self._doctor_unresolved = getattr(self, "_doctor_unresolved", 0) + 1
                    elif (self.doctor_link in ("prefer_kb2", "prefer_kb") and not K.disease_profile(e0.concept_id) and alts):
                        doctor.append(max(alts, key=lambda c: (c.startswith("C"), len(K.disease_profile(c)), c)))
                    else:
                        doctor.append(e0.concept_id)
                    if len(doctor) > n_doc0:
                        break
        tr.log(2, "doctor_judgment(link)", len(inp.get("doctor", {}).get("hypotheses", [])), len(doctor))
        if FR_CC_CHIEF:   # b19fr: 주호소 = 입력이 명시한 개념만(본문 소견을 주호소로 추정하지 않음)
            st["chief_complaint"] = set(inp.get("chief_complaint_cids") or [])
        routes, why = self.candidates(st, doctor, tr)
        # 문헌 연관(K_LIT)만으로 들어온 후보는 '약한 후보'로 목록에만 두고 근거 비교·순위에서 제외(계획: 단독으로 상위 진입 불가)
        strong = [d for d, r in routes.items() if r - {"K_LIT"}]
        comp = {d: self.compare(d, st) for d in strong}
        tr.log(4, "compare(knowledge_b19.disease_profile)", len(routes), sum(1 for c in comp.values() if c["support"]), f"lit_only_weak={len(routes) - len(strong)}")
        return {"tr": tr, "st": st, "doctor": doctor, "routes": routes, "comp": comp, "strong": strong, "why": why,
                "time_status": getattr(self, "_fr_time_status", None)}

    def run(self, inp: dict, prev: dict | None = None, rank_mode=None, use_prior=None) -> dict:
        return self.finish(self.prepare(inp, prev), inp, prev, rank_mode, use_prior)

    def finish(self, P, inp, prev=None, rank_mode=None, use_prior=None, lit_mode=None, dedup_mode=None):
        import copy
        lit_mode = lit_mode or self.lit_mode
        dedup_mode = dedup_mode or self.dedup_mode
        tr = Trace(steps=list(P["tr"].steps))
        st, doctor = P["st"], P["doctor"]
        routes = defaultdict(set, {k: set(v) for k, v in P["routes"].items()})   # 마무리마다 복사(같은 준비 결과로 여러 변형 계산 시 원본 불변)
        strong = list(P["strong"])
        comp = dict(P["comp"])
        saved_prior = self.prior
        if use_prior is False:
            self.prior = None
        # 질환별 진단 기준(BASE-09/10B service_b09.review, 별도 프로세스) — 묶음이 있는 질환(의사 판단 + 지지 근거 상위 40)만
        crit = {}
        if self.use_criteria:
            import criteria_b09_bridge as CB
            pool = list(dict.fromkeys(doctor + sorted([d for d in strong if comp[d]["support"]], key=lambda d: -len(comp[d]["support"]))[:40]))
            crit, cinfo = CB.assess(st, pool)
            combo_b11 = crit.pop("_combo", []) if isinstance(crit, dict) else []
            susp_b11 = crit.pop("_suspicion", []) if isinstance(crit, dict) else []
            self._combo_hyps = crit.pop("_combo_hypotheses", []) if isinstance(crit, dict) else []
            pk_map, _ = CB.maps()
            ab = self.ablate
            if "b11_combo" in ab:
                combo_b11, self._combo_hyps = [], []
            if "b11_susp" in ab:
                susp_b11 = []
            for x in combo_b11 + susp_b11:   # BASE-11 복합질환·의심 후보 → 후보 경로 I_B11(엔진 후보에 추가, 근거 비교는 엔진 공통)
                for dcid in (sorted(pk_map.get(x["label"], ())) if os.environ.get("B19FR_DETERM", "0") == "1" else list(pk_map.get(x["label"], ())))[:1]:   # b19fr: 집합 첫 원소 대신 안정 정렬
                    routes[dcid].add("I_B11_COMBO" if x in combo_b11 else "I_B11_SUSPICION")
                    if dcid not in comp:
                        comp[dcid] = self.compare(dcid, st)
                        strong.append(dcid)
            for d, v in crit.items():
                c = dict(comp.get(d) or self.compare(d, st))
                if "b11_criteria" not in ab:
                    c["support"] = list(c["support"]) + [(f"CRIT:{v['pack']}:{i}", ORD["CRITERION"], "CRITERION", "b09") for i in range(v["met"])]
                b5 = (v.get("b05") or {}) if "b11_b05" not in ab else {}
                c["support"] = list(c["support"]) + [(f"B05_SUPPORT:{v['pack']}:{i}", ORD["PHENO_FREQ"], "B05", "b05") for i in range(b5.get("supporting", 0))]
                c["oppose"] = list(c["oppose"]) + [(f"B05_CONTRA:{v['pack']}:{i}", "B05_CONTRADICTING", "b05") for i in range(b5.get("contradicting", 0))] \
                    + [(f"B05_WEAK:{v['pack']}:{i}", "B05_WEAKENING", "b05") for i in range(b5.get("weakening", 0))]
                c["b05_unexplained"] = b5.get("unexplained", 0)
                if "b11_criteria" not in ab:
                    c["oppose"] = list(c["oppose"]) + [(f"CRIT_NOT_MET:{v['pack']}:{i}", "CRITERION_NOT_MET_OBSERVED", "b09") for i in range(v["not_met"])] \
                        + [(f"CRIT_CONTRA:{v['pack']}:{i}", "CRITERION_CONTRADICTING", "b09") for i in range(v["contradicting"])]
                comp[d] = c
            tr.log(6, "criteria(BASE-09/10B service_b09.review via b09_worker)", len(pool), len(crit), str(cinfo))
        # 후보 정리: 근거가 전혀 없는(지지 0) 비-의사 후보는 순위 대상에서 뒤로(삭제 아님 — 'routes' 에 남김)
        scored = [d for d in strong if comp[d]["support"] or d in doctor or "D_HISTORY" in routes[d]]
        fr_numsup, fr_hier_aux = [], []
        if getattr(self, "fr_numeric_support", False):   # b19fr 실험4: 지지 서열 근거는 없지만 측정된 이상 검사가 기존 통계상 그 질환에서 더 흔한(lift>1) 후보
            _sc = set(scored)
            fr_numsup = [d for d in strong if d not in _sc and any(v > 1.0 for v in comp[d].get("lab_dir", {}).values())]
            scored = scored + fr_numsup
        _hm = getattr(self, "fr_hier_mode", "A")
        if _hm in ("C", "D"):   # b19fr 실험6: 계층 확장으로만 들어온 후보 — C: 보조 후보군(주 순위 뒤) · D: 근거 충분(지지 2개 이상 또는 등급 3 이상)만 주 순위
            _why = P.get("why") or {}
            def _hier_only(d):
                return (d not in doctor and routes[d] <= {"A_FINDING", "C_LAB", "K_LIT"} and _why.get(d)
                        and all(m == "HIER" for _f, _rk, m in _why[d]))
            def _enough(d):
                return len(comp[d]["support"]) >= 2 or max([g for _f, g, *_r in comp[d]["support"]] or [0]) >= 3
            fr_hier_aux = [d for d in scored if _hier_only(d) and (_hm == "C" or not _enough(d))]
            _ha = set(fr_hier_aux)
            scored = [d for d in scored if d not in _ha]
        cohort = COHORT_OF_SETTING.get(inp.get("setting", "INPT"), "MIMIC4_INPT")
        # 문헌 연관(K_LIT)만으로 들어온 후보 처리(79회차 사용자 승인 변형 — 문헌 공출현은 확률·가능도비·인과로 쓰지 않음, 순위 근거 점수에 넣지 않음)
        lit_only = [d for d, r in routes.items() if r == {"K_LIT"} and d not in scored and d not in doctor]
        lit_weak, lit_promoted = [], []
        if lit_mode in ("weak", "promote") and lit_only:
            cl = P.setdefault("comp_lit", {})
            for d in lit_only:
                if d not in cl:
                    cl[d] = self.compare(d, st)
                comp[d] = cl[d]
            for d in lit_only:
                if lit_mode == "promote" and comp[d]["support"]:   # 문헌 외 지식 관계로 환자 근거가 확인된 경우만(문헌 자체는 점수 0)
                    lit_promoted.append(d)
                    routes[d].add("K_LIT_CORROBORATED")
                else:
                    lit_weak.append(d)
        order, wins, ties = self.rank(scored + lit_promoted, comp, cohort=cohort, mode=rank_mode)
        if fr_hier_aux:   # b19fr: 보조 후보군은 주 순위 뒤(그들끼리 같은 규칙으로 정렬) — 삭제 아님
            h_order, h_wins, _ = self.rank(fr_hier_aux, comp, cohort=cohort, mode=rank_mode)
            for d in fr_hier_aux:
                wins[d] = 0
            order = order + h_order
        if lit_weak:   # 약한 후보: 모든 정상 후보 뒤에(같은 순위 규칙으로 그들끼리만 정렬)
            w_order, w_wins, _ = self.rank(lit_weak, comp, cohort=cohort, mode=rank_mode)
            for d in lit_weak:
                wins[d] = 0
            order = order + w_order
        tr.log(5, "lit_only_candidates", len(lit_only), len(lit_promoted) + len(lit_weak), f"mode={lit_mode} promoted={len(lit_promoted)} weak={len(lit_weak)}")
        # 같은 질환 중복 정리. exact: 공식 동일 관계(crel EXACT, 1단계)로 확인된 것만 상위 하나로 통합 — 이름만 같거나 불확실 연결(NAME_SAME·UNCERTAIN)·
        # 상하위·급성/만성·부위·원인·중증도 차이는 합치지 않음. name: 78회차 방식(표시 이름 일치). 빠진 후보는 all_candidates 에 보존.
        fr_order_pre_dedup = list(order)
        n_before = len(order)
        if dedup_mode == "name":
            seen_nm, dedup = set(), []
            for d in order:
                nm = " ".join(K.name(d).lower().split())
                if nm in seen_nm and d not in doctor:
                    continue
                seen_nm.add(nm)
                dedup.append(d)
            order = dedup
        elif dedup_mode == "exact":
            kept, dedup = [], []
            for d in order:
                if d not in doctor and any(K.exact_same(d, x) for x in kept):
                    continue
                kept.append(d)
                dedup.append(d)
            order = dedup
        tr.log(5, "dedup", n_before, len(order), f"mode={dedup_mode}")
        self.prior = saved_prior
        tr.log(5, "rank(pairwise numeric/ordinal + record-frequency prior)", len(scored), len(order), f"cohort={cohort} prior={'on' if self.prior and self.prior.ok else 'off'}")
        # 대안 가중(질문 수식용): 쌍 비교 승수의 상대 비율(확률 아님 — 'weight' 로만 표시)
        top = [d for d in order if d not in doctor][:5]
        tot = sum(wins[d] + 1 for d in top) or 1
        w_alt = {d: (wins[d] + 1) / tot for d in top}
        h = doctor[0] if doctor else (order[0] if order else None)
        # 7 의사 판단 검토
        review = {"state": "NO_DOCTOR_JUDGMENT"}
        if doctor:
            c = comp.get(h) or self.compare(h, st)
            comp[h] = c
            expl = {f for f, *_ in c["support"]}
            unexpl = [f for f in st["present_all"] if f not in expl and K.kind(f) == "finding"]
            alt_expl = [a for a in top[:3] if {f for f, *_ in comp[a]["support"]} & set(unexpl)]
            if c["n_prof"] == 0:
                state = "INSUFFICIENT"
            elif c["oppose"]:
                state = "OPPOSE"
            elif alt_expl and (not order or order.index(h) > order.index(alt_expl[0]) if h in order else True):
                state = "NEEDS_CHECK"
            else:
                state = "SUPPORTED"
            review = {"state": state, "doctor": K.name(h), "support": [(K.name(f), g, m) for f, g, m, _ in c["support"]][:15],
                      "oppose": [(K.name(f), why_) for f, why_, _ in c["oppose"]][:10], "unexplained": [K.name(f) for f in unexpl][:15],
                      "alternatives_explaining_unexplained": [K.name(a) for a in alt_expl], "knowledge_rel_count": c["n_prof"]}
        tr.log(7, "doctor_review", len(doctor), 1, review["state"])
        # 6 가설 구성
        hyps = []
        if doctor:
            hyps.append({"type": "DOCTOR_ONLY", "set": [K.name(h)]})
            for a in top[:3]:
                hyps.append({"type": "REPLACE", "set": [K.name(a)]})
                if set(f for f, *_ in comp[a]["support"]) - set(f for f, *_ in (comp.get(h) or {"support": []})["support"]):
                    hyps.append({"type": "DOCTOR_PLUS_NEW", "set": [K.name(h), K.name(a)]})
            if ties.get(h):
                hyps.append({"type": "INDISTINGUISHABLE", "set": [K.name(h)] + [K.name(x) for x in (sorted(ties[h]) if os.environ.get("B19FR_DETERM", "0") == "1" else list(ties[h]))[:3]]})
        if getattr(self, "_combo_hyps", None):   # BASE-11 복합질환 검토 가설(결정 규칙 T1~T3, 확률 아님) — 엔진 가설 목록에 원 형태로 첨부
            hyps.append({"type": "BASE11_COMBO_REVIEW", "set": self._combo_hyps[:6]})
            self._combo_hyps = []
        # 8 질문·검사
        qs, tests, qinfo = self.questions(h, top[:3], w_alt, comp, st)
        if h in crit and crit[h]["unconfirmed"] and "b11_unconfirmed_q" not in self.ablate:
            qs = [{"concept": None, "name": str(u)[:120], "mode": "CRITERION_UNCONFIRMED(BASE-09)", "score": None} for u in crit[h]["unconfirmed"][:3]] + qs
        tr.log(8, "questions(MEDMAP formula, numeric/ordinal)", qinfo["n_question_pool"], len(qs), str(qinfo))
        # 9 핵심 근거 재확인(BASE-18 x8 규칙 이식): 경고 조건이면 경고에 가장 크게 기여한 관측 근거 c 개를 먼저 확인.
        #   기여도 = 수치 근거: |log P(e|대안)/P(e|h)| (두 가설 모두 빈도가 있을 때) · 서열 근거: (대안 지지 등급 − h 지지 등급), 반대 근거는 3.
        #   확인 답은 다음 호출의 새 정보(정정·철회 포함)로 들어오고, 다시 계산한 상태가 여전히 경고면 경고(alert_new).
        confirm = None
        if review.get("state") in ("NEEDS_CHECK", "OPPOSE") and h:
            ch = comp.get(h) or {"support": [], "oppose": [], "numeric": {}}
            contrib = {}
            for f, why_, _ in ch["oppose"]:
                if not str(f).startswith("CRIT"):
                    contrib[f] = max(contrib.get(f, 0), 3.0)
            alt = top[0] if top else None
            if alt:
                ca = comp[alt]
                gh = {f: g for f, g, _, _ in ch["support"]}
                for f, g, m, _ in ca["support"]:
                    if str(f).startswith("CRIT") or m in ("MENTION", "MENTION_SUSPECTED"):
                        continue
                    if f in ca["numeric"] and f in ch["numeric"]:
                        v = abs(math.log(max(ca["numeric"][f], EPS) / max(ch["numeric"][f], EPS)))
                    else:
                        v = float(g - gh.get(f, 0))
                    if v > 0:
                        contrib[f] = max(contrib.get(f, 0), v)
            top_c = sorted(contrib, key=lambda f: (-contrib[f], str(f)))[: self.confirm_c]
            if top_c:
                confirm = {"confirm_evidence": [K.name(f) for f in top_c], "confirm_cids": top_c, "contribution": [round(contrib[f], 3) for f in top_c],
                           "rule": f"x8(c={self.confirm_c})", "alert_deferred": True}
        tr.log(9, "confirm_before_alert", 1, int(bool(confirm)))
        # 10 재경고 억제
        sig = (review.get("state"), tuple(top[:3]))
        confirmed = set(inp.get("confirmed", []))   # 이미 확인된 근거(이전 호출에서 확인 질문 답변 완료)
        pending_confirm = bool(confirm) and not set(confirm["confirm_cids"]) <= confirmed
        alerted_before = (prev or {}).get("alerted_sig")
        alert_new = review.get("state") in ("NEEDS_CHECK", "OPPOSE") and not pending_confirm and alerted_before != sig
        tr.log(10, "re-alert suppression", 1, int(alert_new))
        # 환자 그래프 판단 연결(79회차 3·4차 지시 7항, 설정 B19_GRAPH=g_cover/g_union/g_mech 등 — 기본 꺼짐, 최종 방식은 DEV G0~G8 비교로)
        graph = None
        if self.graph_method:
            import graph_b19 as GR
            for d_ in st["history"]:   # 기록된 기존 질환도 설명 기준에 포함(근거 비교만 계산, 순위 점수에는 넣지 않음)
                if d_ not in comp:
                    comp[d_] = self.compare(d_, st)
            Dk = list(dict.fromkeys(doctor + [d_ for d_ in st["history"]]))
            Pg = {"comp": comp, "st": st}
            F = {f for f in st["present_all"] if K.kind(f) == "finding"}
            exD = set().union(*[GR.explains(comp[d_]) for d_ in Dk if d_ in comp]) if Dk else set()
            fn = {"g_cover": GR.g_cover, "g_union": GR.g_union, "g_mech": GR.g_mech}.get(self.graph_method)
            Sg, added = fn(Pg, Dk, order) if fn else (set(Dk), [])
            graph = {"method": self.graph_method, "basis": [K.name(x) for x in Dk], "explained_by_basis": len(F & exD), "unexplained": [K.name(f) for f in sorted(F - exD)][:20],
                     "added": [K.name(x) for x in added], "added_cids": added,
                     "added_explains": {K.name(x): [K.name(f) for f in sorted(GR.explains(comp[x]) & (F - exD))][:10] for x in added}}
            if added:   # 판단 검토 강화: 의사 판단·기존 질환으로 설명 안 되는 소견을 설명하는 추가 질환 — 확인 필요 표시(상태값은 유지)
                review["additional_disease_check"] = [K.name(x) for x in added]
                hyps.append({"type": "GRAPH_BASIS_PLUS_ADDED", "set": graph["basis"] + graph["added"]})
            tr.log(7, f"graph({self.graph_method}) basis=doctor+known", len(Dk), len(added), f"unexplained={len(F - exD)}")
        # EXP-DO-04 일반화 환자 그래프(kg_generic_b19, 79회차): 의사 판단 + 상위 10 후보의 논증 상태와 이전 실행 대비 변화(재검토). 점수에 다시 더하지 않음.
        kg = {"claims": {}, "changed": []}
        if self.use_kg_generic:
            try:
                import kg_generic_b19 as KGG
                kg = KGG.assess(st, list(dict.fromkeys(doctor + order[:10])), doctor, prev_claims=(prev or {}).get("kg_claims"))
            except Exception as e:  # noqa: BLE001 — 실패는 숨기지 않고 출력에 남김
                kg = {"claims": {}, "changed": [], "error": type(e).__name__}
            tr.log(7, "patient_graph(EXP-DO-04 md04 B5 via kg_generic_b19)", len(doctor) + min(10, len(order)), sum(1 for v in kg["claims"].values() if v != "NO_KB_RULE"),
                   f"changed={len(kg['changed'])} err={kg.get('error')}")
        _out = {"graph": graph, "kg_claims": kg["claims"], "kg_changed": kg["changed"], "engine": ENGINE_VERSION, "ranked": order[: self.cand_limit], "routes": {d: sorted(routes[d]) for d in order[: self.cand_limit]},
                "all_candidates": list(routes), "review": review, "hypotheses": hyps, "questions": qs, "tests": tests, "confirm": confirm,
                "alert_new": alert_new, "doctor_cids": doctor, "trace": tr.steps,
                "state": {k: (dict(v) if isinstance(v, dict) else sorted(v) if isinstance(v, set) else v) for k, v in st.items() if k in ("present", "absent", "uncertain", "history", "drugs", "labs")},
                "sig": sig, "alerted_sig": sig if alert_new else (prev or {}).get("alerted_sig"), "criteria": {K.name(d): {k: v for k, v in x.items() if k != "unconfirmed"} for d, x in crit.items()}, "comp_summary": {d: {"n_sup": len(comp[d]["support"]), "n_opp": len(comp[d]["oppose"]), "n_num": len(comp[d]["numeric"])} for d in order[:20]}}
        if FR_ASOF_STRICT:
            _out["time_status"] = P.get("time_status") or "AS_OF_APPLIED"
        if FR_TRACE or getattr(self, "fr_trace", False):   # b19fr: 관찰 전용 — 읽기만(판단 객체 수정 없음)
            _out["fr"] = {"order_full": list(order), "order_pre_dedup": fr_order_pre_dedup, "strong": list(strong), "scored": list(scored),
                          "lit_only": list(lit_only), "lit_weak": list(lit_weak), "numsup": list(fr_numsup), "hier_aux": list(fr_hier_aux),
                          "wins": dict(wins), "ties": {k: len(v) for k, v in ties.items()}, "comp": comp, "routes": routes, "why": P.get("why"),
                          "cohort": cohort, "seed_excluded": list(st.get("fr_seed_excluded", [])), "pending_confirm": pending_confirm,
                          "h": h, "top": list(top), "st": st}
        return _out
