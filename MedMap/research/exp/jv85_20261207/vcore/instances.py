"""관측 인스턴스·상충 처리(v0.2 공통) — 사실 검증·근거 장부·진단 기준 변환이 같은 결과를 쓴다.

같은 관측(인스턴스) 판정 키 = (관측 대상 subject, 관측 대상 개념 target, 검체·관측 식별자)
  - target: 검사 = lab_group(없으면 cid) · 그 외 = 동의 묶음 대표 cid
  - 식별자: specimen_id(명시) > observed_at(명시 시각) > 없음(그 기록 단독 인스턴스 — 다른 기록과 같은 관측이라고 단정하지 않음)
  - 같은 시각이라도 specimen_id 가 다르면 다른 인스턴스(다른 검체를 합치지 않음)
값 비교: 검사 = (test_status, result_state, 표준 단위 값) — 단위 변환은 BASE-04(labs_b19.b04_normalize) 가 변환한 경우만, 아니면 (원 단위, 원 값)
해소: record_status 가 CORRECTED 이고 corrects 가 같은 인스턴스의 기록을 가리키면 그 정정 결과 사용 · FINAL 과 PRELIMINARY 가 섞이면 FINAL 사용 — 출처 보존(resolution)
      그 밖의 값 차이 = CONFLICT(해소 안 됨). 다른 시각 인스턴스 사이 값 변화 = 변화(상충 아님).
"""
from __future__ import annotations

from . import kbx, timepolicy as TP
from .record import norm_unit


def target(o):
    if o.get("obs_type") in ("lab", "test"):
        return ("LAB", o.get("lab_group") or o.get("cid") or o.get("name"))
    if o.get("cid"):
        return ("C", min(kbx.same(o["cid"])))
    if o.get("b09_code"):   # 개념 ID 없이 제품·기준 관찰 코드만 있는 구조화 관측
        return ("CODE", o["b09_code"])
    return ("OID", o["oid"])


def _LR():
    from . import ENG  # noqa: F401
    import labs_b19 as LB
    LR = LB._b04()
    return None if isinstance(LR, str) else LR


_CAT = {}


def lab_catalog():
    """JV v0.2: BASE-10B 와 같은 검사 카탈로그(BASE-05 카탈로그 + BASE-09 추가분 — registry_b09.catalog_b09 와 같은 두 파일·같은 병합)를
    BASE-04 계약 함수(load_catalog·_resolve)로 읽어 _OVERRIDE 에 쌓는다. 수정 전에는 사실 대조·인스턴스 값 비교가 BASE-04 기본 카탈로그만 써서
    BASE-10B(별도 실행기, b05+b09 카탈로그)와 단위 해석이 달랐다(예: 페리틴 ng/mL ≡ μg/L, CRP mg/dL ↔ mg/L). 같은 판을 쓰는지는 시험이 대조."""
    LR = _LR()
    if LR is None:
        return None
    if "cat" not in _CAT:
        import yaml
        from pathlib import Path
        exp = Path(__file__).resolve().parents[2]
        b05 = LR.load_catalog(exp / "base05_dx_review/knowledge/lab_catalog_b05.yaml")
        add = yaml.safe_load((exp / "base10b_general/knowledge/lab_catalog_b09_add.yaml").read_text(encoding="utf-8"))
        cat = dict(b05)
        cat["concepts"] = {**b05["concepts"], **add["concepts"]}
        cat["version"] = f"{b05['version']}+{add['version']}"
        _CAT["cat"] = LR._resolve(cat)
    cat = _CAT["cat"]
    if not (LR._OVERRIDE and LR._OVERRIDE[-1].get("version") == cat["version"]):
        LR._OVERRIDE.append(cat)
    return cat["version"]


def _loinc_of(short):
    if not short:
        return None
    from . import mds
    v = mds.lab_short_to_loinc().get(short)
    return (v[0] if isinstance(v, (list, tuple)) else v) if v else None


def _std_lab(o):
    """공통 검사 값 정규화(JV v0.2): BASE-10B 와 같은 카탈로그로 표준 단위 값. 카탈로그에 없는 검사·검증되지 않은 단위(예: 질량↔몰) → None(변환 추정 안 함).
    검사 식별 = 제품·기준 검사 코드(b09_test → LOINC) 우선, 없으면 이름."""
    if o.get("value") is None or not isinstance(o.get("value"), (int, float)) or not o.get("unit"):
        return None
    LR = _LR()
    if LR is None or lab_catalog() is None:
        return None
    code = _loinc_of(o.get("b09_test"))
    raw = {"event_id": "t", "patient_key": "p", "value": o["value"], "unit": o["unit"]}
    if code:
        raw["code"] = code
    else:
        raw["name"] = o.get("name") or ""
    try:
        r = LR.normalize(raw)
    except Exception:  # noqa: BLE001
        return None
    if r is None or getattr(r, "value_std", None) is None:
        return None
    return (round(float(r.value_std), 6), r.unit_std)


def to_unit(o, target_unit):
    """같은 검사의 값을 목표 단위로(공통 카탈로그의 검증 변환만). 같은 단위 표기면 그대로. 변환 불가 → None."""
    from .record import norm_unit
    if norm_unit(o.get("unit")) == norm_unit(target_unit):
        return o.get("value")
    a = _std_lab(o)
    b = _std_lab(dict(o, value=1.0, unit=target_unit))
    if not a or not b or a[1] != b[1] or not b[0]:
        return None
    return a[0] / b[0]


def value_key(o):
    if o.get("obs_type") in ("lab", "test"):
        std = _std_lab(o)
        if std:
            return ("LAB", o.get("test_status"), o.get("result_state"), std)
        return ("LAB", o.get("test_status"), o.get("result_state"), (o.get("value"), norm_unit(o.get("unit"))))
    return ("POL", o.get("polarity"))


def instance_id(o, tz=None):
    """v0.2(JV): 시각은 공통 규칙(TP.parse, case 시간대 반영)으로 정규화 — 같은 절대 시각의 다른 시간대 표현은 같은 인스턴스.
    시간대 없는 시각은 'N' 표시로 따로(시간대 있는 시각과 같다고 단정하지 않음)."""
    if o.get("specimen_id"):
        return ("SPEC", str(o["specimen_id"]))
    if o.get("observed_at"):
        d = TP.parse(o["observed_at"], tz)
        return ("T", (d.isoformat() + ("" if d.tzinfo else "|N")) if d else str(o["observed_at"]))
    return ("REC", o["oid"])


def build(obs, tz=None):
    """관측 목록 → 인스턴스 목록. 각 인스턴스: key, members, value, status(OK/CONFLICT/RESOLVED), resolution."""
    groups = {}
    for o in obs:
        k = (o.get("subject", "PATIENT"), target(o), instance_id(o, tz))
        groups.setdefault(k, []).append(o)
    out = []
    for k, ms in groups.items():
        vals = {str(value_key(m)) for m in ms}
        inst = {"key": k, "subject": k[0], "target": k[1], "id": k[2], "members": [m["oid"] for m in ms], "status": "OK", "resolution": None,
                "rep": ms[0], "time_explicit": k[2][0] != "REC"}
        if len(vals) > 1:
            corr = [m for m in ms if m.get("record_status") == "CORRECTED" and m.get("corrects") in {x["oid"] for x in ms}]
            final = [m for m in ms if m.get("record_status") == "FINAL"]
            prelim = [m for m in ms if m.get("record_status") == "PRELIMINARY"]
            if corr:
                inst["status"], inst["rep"] = "RESOLVED", corr[-1]
                inst["resolution"] = {"rule": "CORRECTED_RECORD", "by": corr[-1]["oid"], "corrects": corr[-1].get("corrects")}
            elif final and prelim and len({str(value_key(m)) for m in final}) == 1 and len(final) + len(prelim) == len(ms):
                inst["status"], inst["rep"] = "RESOLVED", final[0]
                inst["resolution"] = {"rule": "FINAL_OVER_PRELIMINARY", "by": final[0]["oid"], "superseded": [m["oid"] for m in prelim]}
            else:
                inst["status"] = "CONFLICT"
                inst["conflict_values"] = sorted(vals)
        out.append(inst)
    return out


def by_target(insts):
    g = {}
    for i in insts:
        g.setdefault((i["subject"], i["target"]), []).append(i)
    return g


def latest(insts, tz=None):
    """같은 대상 인스턴스들 중 판단 시점 기준 최신(명시 시각끼리만 정렬). 반환 (대표 인스턴스, 변화 여부, 시각 미상 불일치 여부)."""
    timed = [i for i in insts if i["time_explicit"]]
    untimed = [i for i in insts if not i["time_explicit"]]
    vals = {str(value_key(i["rep"])) for i in insts if i["status"] != "CONFLICT"}
    no_time_disagree = bool(untimed) and len(vals) > 1
    if timed:
        timed.sort(key=lambda i: TP.sort_key(i["rep"], tz))
        rep = timed[-1]
    else:
        rep = untimed[-1]
    changed = len({str(value_key(i["rep"])) for i in timed if i["status"] != "CONFLICT"}) > 1
    return rep, changed, no_time_disagree


# ---------------- 독립 반복 검사 판정(JV v0.2 공통 — 후속 검사 연결·기준 반복 횟수·실제 응답 반영이 모두 사용) ----------------
REPEAT_OK = "INDEPENDENT_REPEAT"


def _is_resulted(o):
    if o.get("test_status") in ("PENDING", "NOT_DONE"):
        return False
    return o.get("value") is not None or o.get("b09_code") is not None or (o.get("result_state") not in (None, "UNKNOWN", "PENDING", "NOT_DONE"))


def _is_correction(o):
    return bool(o.get("is_correction")) or o.get("status") == "CORRECTED" or o.get("record_status") == "CORRECTED"


def _patient(o):
    return o.get("subject", "PATIENT") == "PATIENT"


def repeat_status(o, priors, tz=None, require_prior=True, t_ref=None):
    """관측 o 가 같은 검사의 기존 측정(priors)과 '독립된 다른 채취'인가. 반환 (상태, 설명).
    priors = 같은 환자·같은 검사의 기존 측정(호출 측이 환자·검사 일치를 보장). 상태:
      INDEPENDENT_REPEAT · NO_PRIOR_TEST · NOT_RESULTED · CORRECTION_RECORD · RESULT_TIME_UNKNOWN · RESULT_BEFORE_COLLECTION ·
      NO_COLLECTION_TIME · SAME_SPECIMEN · SAME_COLLECTION_TIME · TIME_INCOMPARABLE
    규칙: 결과 있음 · 정정 기록 아님 · 결과 시각 있음 · 결과 ≥ 채취(시각 순서) · 채취 시각 있음 · 기존 측정과 검체 번호 다름 ·
          기존 측정의 채취 시각과 '같은 절대 시각이 아님'이 증명됨(비교 불가면 판정 보류 — 임의 시간대 금지)."""
    # 84회차: 입력 계약을 함수 안에서 강제(호출자 검증에 의존하지 않음) — 환자 본인 관측만, 이전 '결과'는 환자 본인·결과 있음·정정 아님·
    # 기준 시점(t_ref)까지 확인된 것만. 같은 채취 판정(중복·늦은 결과)에는 대기 중인 이전 채취도 포함.
    if not _patient(o):
        return "NOT_PATIENT", "환자 본인 관측 아님(가족·타인)"
    priors = [p for p in priors if _patient(p)]
    if not _is_resulted(o):
        return "NOT_RESULTED", "결과 없음(대기·미시행)"
    if _is_correction(o):
        return "CORRECTION_RECORD", "정정 기록 — 독립 결과 아님"
    if not o.get("available_at"):
        return "RESULT_TIME_UNKNOWN", "결과 확인 시각 없음(채취 시각으로 대체하지 않음)"
    ordr = TP.time_order(o, tz)
    if ordr == TP.ORDER_INVALID:
        return "RESULT_BEFORE_COLLECTION", "결과 확인 시각이 채취 시각보다 빠름(자료 정의상 비정상)"
    if not o.get("observed_at"):
        return "NO_COLLECTION_TIME", "채취 시각 없음 — 다른 시점 채취인지 확인 불가"
    if ordr == TP.TZ_INCOMPARABLE:
        return "TIME_INCOMPARABLE", "결과·채취 시각의 시간대 표기가 달라 순서 확인 불가"
    def _prior_result(p):
        if not _is_resulted(p) or _is_correction(p) or not p.get("available_at"):
            return False
        if t_ref is not None:
            c = TP.cmp(p["available_at"], t_ref, tz)
            if c is None or c > 0:
                return False
        return True
    if require_prior and not [p for p in priors if _prior_result(p)]:
        return "NO_PRIOR_TEST", "기준 시점까지 확인된 같은 검사 결과 없음(대기·판단 이후 확인·가족 결과는 이전 결과로 세지 않음) — 반복 검사 아님"
    for p in priors:
        if o.get("specimen_id") and p.get("specimen_id") and str(o["specimen_id"]) == str(p["specimen_id"]):
            return "SAME_SPECIMEN", f"기존 측정과 같은 검체 번호({p['specimen_id']})"
    for p in priors:
        if not p.get("observed_at"):
            if o.get("specimen_id") and p.get("specimen_id"):
                continue   # 검체 번호가 서로 다르면 시각 없이도 다른 채취
            return "TIME_INCOMPARABLE", "기존 측정의 채취 시각·검체 번호가 없어 다른 채취인지 확인 불가"
        c = TP.cmp(o["observed_at"], p["observed_at"], tz)
        if c is None:
            return "TIME_INCOMPARABLE", "기존 측정과 채취 시각 비교 불가(시간대 있는 값과 없는 값)"
        if c == 0:
            return "SAME_COLLECTION_TIME", "기존 측정과 같은 절대 채취 시각(시간대 표현만 다를 수 있음)"
    return REPEAT_OK, "기존 측정과 다른 검체·다른 채취 시각"


def distinct_collections(measures, tz=None):
    """같은 검사 측정 목록 → 서로 다른 채취(검체 번호 또는 정규화한 절대 채취 시각) 대표 목록과 판정 기록.
    결과 없음·정정·결과 시각 없음·시각 순서 비정상·채취 시각 없음은 세지 않음. 시간대 비교 불가 쌍이 있으면 그 측정은 '보류'(세지 않음)."""
    kept, audit = [], []
    for o in sorted(measures, key=lambda x: (str(x.get("observed_at")), str(x.get("specimen_id")), str(x.get("oid")))):
        st, why = repeat_status(o, kept, tz, require_prior=False)
        audit.append({"oid": o.get("oid"), "status": st, "why": why})
        if st == REPEAT_OK:
            kept.append(o)
    return kept, audit
