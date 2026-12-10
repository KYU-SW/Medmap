"""rg.py deviation 래퍼: 승인자 미지정, 증적 없는 'user' 기록을 거부한다. EXP-DO-02 전용."""
import argparse, subprocess, sys
from pathlib import Path

RG = Path.home() / ".claude/research-guardian/bin/rg.py"

def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--exp", required=True); p.add_argument("--field", required=True)
    p.add_argument("--reason", required=True)
    p.add_argument("--approved-by", required=True,
                   help="실제 승인자. 승인 없으면 NONE_PENDING_USER_APPROVAL")
    p.add_argument("--user-confirmed-at", help="approved-by 가 user 일 때 사용자 확인 시각(필수)")
    a = p.parse_args(argv)
    if a.approved_by.strip().lower() == "user" and not a.user_confirmed_at:
        print("REFUSED: approved_by=user 에는 --user-confirmed-at 증적이 필요", file=sys.stderr); return 2
    reason = a.reason + (f" [user_confirmed_at={a.user_confirmed_at}]" if a.user_confirmed_at else "") \
        + " [주의: rg.py 는 status 를 항상 APPROVED 로 기록함 — 승인 여부는 approved_by 로만 판단]"
    return subprocess.call([sys.executable, str(RG), "deviation", "--exp", a.exp, "--field", a.field,
                            "--reason", reason, "--approved-by", a.approved_by])

if __name__ == "__main__":
    sys.exit(main())
