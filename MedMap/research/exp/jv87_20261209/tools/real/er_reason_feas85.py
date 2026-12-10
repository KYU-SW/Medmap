"""85회차 ER-REASON 활용 가능 범위 집계(결정적 로컬 처리 · 제한 자료 — safe_run 으로만 실행, 세션은 outputs JSON 숫자만).
sct_reasoning(전문의 판단 갱신 점수 −2~+2) 의 감별 질환 문자열 → 지식 묶음 10질환(라벨·names_b09 이름) 정확·단어 경계 대응,
근거(evidence) 문장 → 기존 추출기(extractor_b19) 개념 → 지식 묶음 확인 정보 키 대응. 행 단위 결과는 local_protected 에만."""
import json, re, sys
from collections import Counter, defaultdict
from pathlib import Path
import polars as pl
import yaml
H = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(H))
D = Path.home() / "medmap_ext_data/er-reason-1.1.0"
sr = pl.read_csv(D / "sct_reasoning.csv", infer_schema_length=0)
packs = {}
for p in sorted((H / "knowledge/diseases").glob("*.yaml")):
    d = yaml.safe_load(p.read_text(encoding="utf-8"))
    packs[d["disease"]] = {str(x).lower() for x in d.get("labels") or []}
C = Counter()
rows = []
names = yaml.safe_load((H.parent / "base10b_general/knowledge/names_b09.yaml").read_text(encoding="utf-8"))["names"]
for k, v in names.items():
    if v in packs:
        packs[v].add(str(k).lower())
from vcore import judgment as JG, kbx  # noqa: E402
from jv import differential as DF  # noqa: E402
PCID = {dz: DF.pack_cid(dz) for dz in packs}
_cache = {}


def dz_of(s):
    """감별 질환 문자열 → 지식 묶음 질환(엔진의 판단 문구 연결과 같은 함수: 기존 추출기 개념 → 같은 질환·하위 개념)."""
    s = (s or "").strip()
    if s in _cache:
        return _cache[s]
    cid, st, _c = JG.link_text(s, kinds=("disease",))
    hit = [dz for dz, pc in PCID.items() if cid and pc and kbx.is_same_disease(pc, cid)]
    if not hit:
        low = s.lower()
        hit = [dz for dz, ls in packs.items() if any(low == l or re.search(r"\b" + re.escape(l) + r"\b", low) for l in ls if len(l) >= 3)]
    _cache[s] = hit
    C["link_" + ("OK" if cid else str(st).split("(")[0])] += 1   # 상태 범주만(연결기 문구에 원문 조각이 들어 있어 텍스트 제외 — 85회차 노출 사고 후 수정)
    return hit
for r in sr.iter_rows(named=True):
    dz = dz_of(r["differential"])
    rows.append({"enc": r["encounterkey"], "dz": dz, "ev": r["evidence"], "upd": r["dxupdate"]})
    C["rows"] += 1
    C["rows_mapped_" + ("1" if len(dz) == 1 else ("0" if not dz else "multi"))] += 1
by_pack = Counter(d for x in rows for d in x["dz"] if len(x["dz"]) == 1)
enc_dz = defaultdict(set)
for x in rows:
    if len(x["dz"]) == 1:
        enc_dz[x["enc"]].add(x["dz"][0])
# 같은 진료·같은 근거 문장이 두 개 이상 대응 질환에 점수 받은 경우(질환 간 구별 방향 정답 후보)
ev_dz = defaultdict(dict)
for x in rows:
    if len(x["dz"]) == 1:
        ev_dz[(x["enc"], x["ev"])][x["dz"][0]] = x["upd"]
pair_items = [v for v in ev_dz.values() if len(v) >= 2]
upd = Counter(x["upd"] for x in rows if len(x["dz"]) == 1)
out = {"source": "ER-REASON v1.1.0 sct_reasoning (전문의 2인 + 조정 합의 — 데이터 설명서)", "n_rows": C["rows"], "n_encounters": sr["encounterkey"].n_unique(),
       "rows_differential_mapped_to_1_pack": C["rows_mapped_1"], "rows_mapped_multi": C["rows_mapped_multi"], "rows_unmapped": C["rows_mapped_0"],
       "mapped_rows_by_pack": dict(by_pack), "encounters_with_any_mapped": len(enc_dz), "encounters_with_2plus_mapped_differentials": sum(1 for v in enc_dz.values() if len(v) >= 2),
       "evidence_items_scored_for_2plus_mapped_differentials": len(pair_items),
       "pair_items_with_opposite_direction": sum(1 for v in pair_items if any(int(a) > 0 for a in v.values()) and any(int(a) < 0 for a in v.values())),
       "dxupdate_dist_mapped": dict(upd), "differential_link_status": {k: v for k, v in C.items() if k.startswith("link_")}, "mapping": "judgment.link_text + kbx.is_same_disease(지식 묶음 개념) · 실패 시 라벨 문자열"}
lp = H / "local_protected" / "er_reason85_rows.jsonl"
with lp.open("w") as f:
    for x in rows:
        f.write(json.dumps(x, ensure_ascii=False) + "\n")
(H / "outputs" / "real").mkdir(parents=True, exist_ok=True)
(H / "outputs" / "real" / "er_reason85_feasibility.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
print("done")
