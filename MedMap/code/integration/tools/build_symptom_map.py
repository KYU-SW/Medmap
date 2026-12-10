"""팀 환자 앱 증상 이름(vocabulary.json) → 제품 DDXPlus binary evidence 매핑표 생성(결정적, 학습·LLM 없음).

출처 우선순위(항목마다 source 기록):
  1. TEAM_VOCAB_CODE : 팀 vocabulary.json 의 symptoms[].ddxplus 에 팀이 직접 적은 코드
  2. PRODUCT_ALIAS   : 제품 intake 매퍼(medmap/intake/mapper.py, aliases_ko.json)를 고정 문장 "<이름>이/가 있어요"와
                       팀 설명 문구(listed[이름]+"요")에 돌려 POSITIVE 로 나온 evidence 가 정확히 1개일 때
  둘이 다르면 CONFLICT 로 남기고 매핑하지 않는다. 어느 쪽도 없으면 UNMAPPED.
다대일(여러 이름 → 같은 evidence)은 표에 표시한다. 변환기는 다대일 evidence 의 '없음'을 음성으로 쓰지 않는다
(예: "흉통 없음"은 E_53 '어딘가 통증' 전체의 음성이 아니다).

실행: ~/ai_env/bin/python integration/tools/build_symptom_map.py <vocabulary.json> > integration/medmap_integration/mappings/mm2_symptom_ddxplus.json
"""
from __future__ import annotations

import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from medmap.evidence import EvidenceCatalog  # noqa: E402
from medmap.intake.mapper import extract  # noqa: E402


def product_alias(name: str, hint: str) -> list[str]:
    found = set()
    phrases = [f"{name}이 있어요", f"{name}가 있어요", f"{name} 있어요"] + ([hint + "요"] if hint else [])
    for phrase in phrases:
        for f in extract(phrase):
            if f["status"] == "POSITIVE":
                found.add(f["evidence_id"])
    return sorted(found)


def main(vocab_path: str) -> dict:
    raw = Path(vocab_path).read_bytes()
    vocab = json.loads(raw)
    catalog = EvidenceCatalog()
    names: dict[str, dict] = {}
    for name, hint in vocab["listed"].items():
        names.setdefault(name, {"hint": hint, "team_code": None})
    for item in vocab["symptoms"]:
        names.setdefault(item["name"], {"hint": "", "team_code": None})
        if item.get("ddxplus"):
            names[item["name"]]["team_code"] = item["ddxplus"]
    rows = {}
    for name, info in names.items():
        alias = product_alias(name, info["hint"])
        team = info["team_code"]
        row = {"evidence_id": None, "source": "UNMAPPED", "team_code": team, "product_alias": alias}
        if team and (team not in catalog.questions or catalog.is_excluded(team) or catalog.questions[team].answer_type != "BINARY"):
            row["source"] = "TEAM_CODE_INVALID"
        elif team and alias and alias != [team]:
            row["source"] = "CONFLICT"
        elif team:
            row.update(evidence_id=team, source="TEAM_VOCAB_CODE")
        elif len(alias) == 1:
            row.update(evidence_id=alias[0], source="PRODUCT_ALIAS")
        elif len(alias) > 1:
            row["source"] = "AMBIGUOUS_ALIAS"
        rows[name] = row
    per_eid = Counter(r["evidence_id"] for r in rows.values() if r["evidence_id"])
    for r in rows.values():
        r["many_to_one"] = bool(r["evidence_id"] and per_eid[r["evidence_id"]] > 1)
    return {
        "schema": "medmap.integration.mm2_symptom_ddxplus/1",
        "generated_from": {"vocabulary_sha256": hashlib.sha256(raw).hexdigest(),
                           "aliases_ko_sha256": hashlib.sha256((ROOT / "medmap/intake/aliases_ko.json").read_bytes()).hexdigest()},
        "summary": dict(Counter(r["source"] for r in rows.values())),
        "symptoms": dict(sorted(rows.items())),
    }


if __name__ == "__main__":
    print(json.dumps(main(sys.argv[1]), ensure_ascii=False, indent=1))
