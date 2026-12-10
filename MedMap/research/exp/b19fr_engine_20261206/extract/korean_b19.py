"""BASE-19 S2-c — 한국어 환자 발언 → 통합 의료 개념(기존 기능 보존·확장, 2026-12-04).

경로(모두 기존 코드 무수정 호출):
  1) medmap/intake/mapper.IntakeMapper(정규식 별칭·부정 범위, LLM 없음) → DDXPlus 증상 코드(E_xx) + 양성/음성
  2) exp01b_graph_engine/ddxplus_adapter.build_mapping(STEP20 큐레이션 대응) → HPO ID(양성은 hp_ids, 음성은 negative_ok 일 때만)
  3) 통합 지식 저장소(HPO → 개념 묶음 cid) → 엔진 근거(Ev, 단언 PRESENT/ABSENT)
DDXPlus 코드는 '중간 표현'일 뿐 엔진 질환 범위와 무관(엔진은 cid 로만 추론). 대응 없는 코드는 UNMAPPED 로 보존.
한계(정직 표시): 별칭 사전 범위 = DDXPlus 223 증거 어휘 — 그 밖 한국어 표현은 추출 안 됨. 실제 한국어 임상 문장 정답 자료 없음 → 실제 성능 미검증(합성 통제 시험만).
"""
from __future__ import annotations

import sys
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
WT = HERE.parents[2]
sys.path.insert(0, str(WT))
sys.path.insert(0, str(WT / "exp" / "exp01b_graph_engine"))
EVID = Path.home() / "medmap" / "data" / "ddxplus" / "en" / "release_evidences.json"


@lru_cache(maxsize=1)
def _mapper():
    from medmap.intake.mapper import IntakeMapper
    return IntakeMapper(evidences_json=str(EVID))


@lru_cache(maxsize=1)
def _e2hp():
    import ddxplus_adapter as DA
    return DA.build_mapping()


def _hp_cid(hp):
    import sqlite3
    db = sqlite3.connect(f"file:{Path.home()}/medmap_ext_data/cache/b19_kb/kb.sqlite?mode=ro", uri=True)
    r = db.execute("SELECT cid FROM source_id WHERE sys='HPO' AND code=?", (hp,)).fetchone()
    return r[0] if r else hp


def extract_ko(text: str, patient_key: str = "", record_key: str = "ko"):
    import extractor_b19 as X
    out = []
    mp = _e2hp()
    for i, m in enumerate(_mapper().extract(text)):
        info = mp.get(m["evidence_id"], {})
        pos = m["status"] == "POSITIVE"
        if pos and info.get("used") and info.get("hp_ids"):
            hps = info["hp_ids"]
        elif (not pos) and info.get("negative_ok") and info.get("hp_ids"):
            hps = info["hp_ids"]
        else:
            hps = []
        for j, hp in enumerate(hps or [None]):
            cid = _hp_cid(hp) if hp else f"UNMAPPED:{m['evidence_id']}"
            out.append(X.Ev(patient_key=patient_key, evidence_id=f"{record_key}#{i}.{j}", source_record_key=record_key, concept_id=cid,
                            concept_type="finding", concept_name=hp or "", original_text=m["matched_text"], span=(0, 0),
                            assertion_status="PRESENT" if pos else "ABSENT", temporality="CURRENT", experiencer="PATIENT", section=None,
                            sense_status="RESOLVED" if hp else "AMBIGUOUS", sense_basis=f"ko_alias:{m.get('alias_id')}→{m['evidence_id']}→STEP20",
                            mapping_basis="KO_INTAKE_MAPPER"))
    return out
