"""외부 공유용 공개본: 이전 공개본(BASE-03 RUN_01)의 관련 지표와 차이가 1~9 인 v2 칸을 추가로 가리고(보수적 — 포함 관계는 아님), 보완 가림·기계 점검을 다시 적용.
입력 = 공개본만(봉인 파일 읽지 않음). 출력 = outputs/avail_v2_public_<RUN>_release.json."""
import json, sys
from pathlib import Path
H = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(H / "avail"))
import public_avail_b04 as PA
P8 = PA.P8
run = sys.argv[1] if len(sys.argv) > 1 else "RUN_B04AVAIL_02"
pub = json.loads((H / "outputs" / f"avail_v2_public_{run}.json").read_text(encoding="utf-8"))
extra = ["ED24:UACR:E", "ED24:UACR:F", "ED24:CKD_DETAIL:A_CATEGORY"]   # 48시간 쌍(v1 ref_scr_48h 대 v2 RETRO 48H)은 정의가 양방향으로 달라(지표 이전 값 포함·저장 시각 조건) 차이가 특정 집단이 아님 — 가리지 않음
c = pub["counts_v2"]
for k in extra:
    for s in ("YES", "NO"):
        if f"{k}:{s}" in c:
            c[f"{k}:{s}"] = P8.MASK
pub["counts_v2"] = P8.complementary(c)
pub["near_total_ranges"] = {k: v for k, v in pub.get("near_total_ranges", {}).items() if pub["counts_v2"].get(k) == P8.MASK}
pub["release_note"] = "이전 공개본과의 관련 지표 차이 1~9 칸 추가 가림: " + ", ".join(extra) + " (cross_release_check.json)"
bad = PA.check(pub)
if bad:
    print("RELEASE_CHECK_FAILED", bad[:5]); sys.exit(2)
(H / "outputs" / f"avail_v2_public_{run}_release.json").write_text(json.dumps(pub, ensure_ascii=False, indent=1), encoding="utf-8")
print("RELEASE_WRITTEN")
